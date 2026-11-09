"""근거 검증(Evidence Verification) 핵심 로직 — 모델 호출 없이 테스트할 수 있는 부분.

흐름 (사건 1건):
    VLM 출력(run_batch JSONL) -> 사건 추출 -> 규칙 사전 검사 -> 프롬프트 -> 검증 VLM -> 출력 파싱
    -> 빠진 주장 채우기 -> 백엔드 import_verifications 형식 레코드

판정 기준은 criteria.md, 프롬프트는 prompts/verify_v1.txt.
"""
import json
import re

VERDICTS = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT")
# 백엔드 app/models.ABNORMAL_TYPES와 같게 유지 (normal·unclear는 검증 대상 아님)
ABNORMAL_TYPES = ("unpaid_exit", "vandalism", "long_stay", "smoking", "abandonment")

REASON_NO_FRAMES = "근거 프레임이 없어 확인할 수 없음 (규칙 판정)"
REASON_UNKNOWN_FRAMES = "근거 프레임이 입력 프레임 목록에 없어 확인할 수 없음 (규칙 판정)"
REASON_NO_TEXT = "주장 문장이 비어 있어 확인할 수 없음 (규칙 판정)"
REASON_MISSING = "검증 모델 출력에 이 주장의 판정이 없어 확인할 수 없음 (자동 채움)"


# ── VLM 출력 -> 검증할 사건 ──────────────────────────────
def parse_json_text(raw: str):
    """모델 원문 -> JSON. ```json 코드블록만 벗긴다 (백엔드 parse_vlm_output과 같은 규칙)."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return json.loads(text)


def _num(v):
    return round(float(v), 3) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def extract_events(record: dict) -> list[dict]:
    """run_batch 결과 1줄 -> 검증할 사건 목록. status가 ok가 아니거나 읽을 수 없으면 빈 목록.

    시간은 start_sec/end_sec (없으면 숫자 start_time/end_time)를 백엔드처럼 소수 3자리로 반올림한다.
    import_verifications는 video_id + 이 시간(허용 오차 0.01초) + event_type으로 사건을 찾는다.
    """
    if record.get("status") != "ok":
        return []
    try:
        data = parse_json_text(record.get("raw_text", ""))
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict) and set(data) <= {"events"}:
        data = data.get("events", [])
    if isinstance(data, dict):
        data = [data]
    events = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or item.get("event_type") not in ABNORMAL_TYPES:
            continue
        start = _num(item.get("start_sec", item.get("start_time")))
        end = _num(item.get("end_sec", item.get("end_time")))
        if start is None or end is None:
            continue
        claims = [{"claim_id": str(c.get("claim_id", "")), "text": str(c.get("text") or "").strip(),
                   "frame_ids": [str(f) for f in (c.get("frame_ids") or [])]}
                  for c in item.get("claims") or [] if isinstance(c, dict) and c.get("claim_id")]
        events.append({
            "video_id": item.get("video_id") or record.get("video_id"),
            "segment_id": item.get("segment_id"),
            "event_type": item["event_type"],
            "start_sec": start,
            "end_sec": end,
            "claims": claims,
            "perturbation": record.get("perturbation") or {},  # perturb_claims.py로 만든 경우만
        })
    return events


def event_key(e: dict) -> str:
    """이어 실행(resume)용 사건 식별자."""
    return f"{e['video_id']}|{e.get('segment_id')}|{e['event_type']}|{e['start_sec']:.3f}|{e['end_sec']:.3f}"


# ── 규칙 사전 검사 ───────────────────────────────────────
def precheck(claims: list[dict], frame_index: dict[str, dict]) -> tuple[dict[str, dict], list[dict]]:
    """모델 없이 판정할 수 있는 주장 -> ({claim_id: verdict}, 모델에 보낼 주장).

    모델에 보낼 주장의 frame_ids는 입력 프레임 목록에 있는 것만 남긴다.
    """
    ruled, to_model = {}, []
    for c in claims:
        valid = [f for f in c["frame_ids"] if f in frame_index]
        if not c["text"]:
            reason = REASON_NO_TEXT
        elif not c["frame_ids"]:
            reason = REASON_NO_FRAMES
        elif not valid:
            reason = REASON_UNKNOWN_FRAMES
        else:
            to_model.append({**c, "frame_ids": valid})
            continue
        ruled[c["claim_id"]] = {"claim_id": c["claim_id"], "verdict": "INSUFFICIENT", "reason": reason,
                                "source": "rule"}
    return ruled, to_model


# ── 프롬프트 ─────────────────────────────────────────────
def select_frames(claims: list[dict], all_frames: list[dict], context: int = 0) -> list[dict]:
    """주장들이 근거로 든 프레임 (+ 앞뒤 context장씩 맥락 프레임), 시각 순서.

    all_frames: 영상의 입력 프레임 [{frame_id, timestamp_sec, frame_path}] (시각 순서)
    반환: [{..., "role": "근거" | "맥락"}]
    """
    order = sorted(all_frames, key=lambda f: float(f["timestamp_sec"]))
    pos = {f["frame_id"]: i for i, f in enumerate(order)}
    cited = {f for c in claims for f in c["frame_ids"] if f in pos}
    picked = set(cited)
    for f in cited:
        i = pos[f]
        picked.update(order[j]["frame_id"] for j in range(max(0, i - context), min(len(order), i + context + 1)))
    return [{**f, "role": "근거" if f["frame_id"] in cited else "맥락"} for f in order if f["frame_id"] in picked]


def build_prompt(template: str, claims: list[dict], frames: list[dict]) -> str:
    """{frame_list}: 'N. frame_id: t초 (근거|맥락)' — N번째 이미지와 같은 순서. {claims}: 주장과 근거 프레임.

    요약·사건 유형·확신도·불확실 사항은 일부러 넣지 않는다 (원래 결론을 따라가지 않게 하는 블라인드 검증).
    """
    frame_list = "\n".join(f"{i}. {f['frame_id']}: {float(f['timestamp_sec']):.1f}초 ({f['role']})"
                           for i, f in enumerate(frames, 1))
    claim_list = "\n".join(f"- {c['claim_id']}: {c['text']} (근거: {', '.join(c['frame_ids'])})" for c in claims)
    return template.replace("{frame_list}", frame_list).replace("{claims}", claim_list)


# ── 검증 모델 출력 ───────────────────────────────────────
def parse_verdicts(raw: str, expected_ids: list[str]) -> tuple[dict[str, dict], list[str]]:
    """검증 모델 원문 -> ({claim_id: verdict}, 오류). 기대하지 않은 claim_id·잘못된 값은 버리고 오류로 남긴다."""
    try:
        data = parse_json_text(raw)
    except json.JSONDecodeError as e:
        return {}, [f"JSON 파싱 실패: {e.msg}"]
    items = data.get("verdicts") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return {}, ["verdicts 배열이 없습니다"]
    expected, got, errors = set(expected_ids), {}, []
    for v in items:
        if not isinstance(v, dict):
            errors.append("verdicts 항목이 객체가 아닙니다")
            continue
        cid, verdict = str(v.get("claim_id", "")), str(v.get("verdict", "")).strip().upper()
        if cid not in expected:
            errors.append(f"모르는 claim_id '{cid}'")
        elif verdict not in VERDICTS:
            errors.append(f"{cid}: verdict '{v.get('verdict')}'는 {'/'.join(VERDICTS)} 중 하나여야 합니다")
        elif cid in got:
            errors.append(f"{cid}: 판정이 두 번 나옴 (첫 번째 사용)")
        else:
            got[cid] = {"claim_id": cid, "verdict": verdict, "reason": str(v.get("reason") or "").strip(),
                        "source": "model"}
    missing = [c for c in expected_ids if c not in got]
    if missing:
        errors.append(f"판정 없는 주장: {', '.join(missing)}")
    return got, errors


def fill_missing(got: dict[str, dict], expected_ids: list[str]) -> dict[str, dict]:
    """재시도 후에도 빠진 주장은 INSUFFICIENT로 채운다 (하나라도 빠지면 백엔드가 사건 기록 전체를 버리므로)."""
    return {**{c: {"claim_id": c, "verdict": "INSUFFICIENT", "reason": REASON_MISSING, "source": "filled"}
               for c in expected_ids if c not in got}, **got}


def ordered_verdicts(claims: list[dict], *parts: dict[str, dict]) -> list[dict]:
    merged = {k: v for p in parts for k, v in p.items()}
    return [merged[c["claim_id"]] for c in claims if c["claim_id"] in merged]


# ── 사건 종합 (미리보기 — 실제 상태는 백엔드 services/verification.aggregate가 정한다) ──
def aggregate_strict(verdicts: list[dict]) -> str:
    """백엔드 임시 규칙: 반박 1개 -> CONTRADICTED, 판단불가 1개 -> INSUFFICIENT, 전부 지지 -> SUPPORTED."""
    values = {v["verdict"] for v in verdicts}
    if not values:
        return "INSUFFICIENT"
    if "CONTRADICTED" in values:
        return "CONTRADICTED"
    return "INSUFFICIENT" if "INSUFFICIENT" in values else "SUPPORTED"


def aggregate_majority(verdicts: list[dict]) -> str:
    """제안 규칙: 반박 1개 -> CONTRADICTED, 반박 없이 지지가 과반 -> SUPPORTED, 나머지 INSUFFICIENT."""
    if any(v["verdict"] == "CONTRADICTED" for v in verdicts):
        return "CONTRADICTED"
    supported = sum(v["verdict"] == "SUPPORTED" for v in verdicts)
    return "SUPPORTED" if verdicts and supported * 2 > len(verdicts) else "INSUFFICIENT"


# ── 일부러 틀린 주장 (환각 검출률 측정용) ─────────────────
COUNT_RE = re.compile(r"(\d+)\s*(개|명|병|봉지|점|캔|갑)")


def perturb_claim(claim: dict, frames: list[dict], start_sec: float, end_sec: float) -> tuple[dict, str] | None:
    """주장 1개를 틀리게 바꾼다. 개수가 있으면 개수를 바꾸고, 없으면 사건 구간에서 가장 먼 프레임으로 근거를 바꾼다.

    반환: (바뀐 주장, 종류 'count' | 'far_frame'), 바꿀 수 없으면 None.
    정답 기대값: SUPPORTED가 아니어야 한다 (far_frame은 우연히 같은 장면일 수 있어 근사치).
    """
    m = COUNT_RE.search(claim["text"])
    if m:
        n = int(m.group(1))
        wrong = n + 3 if n < 3 else max(1, n - 2) if n > 3 else 1
        text = claim["text"][:m.start(1)] + str(wrong) + claim["text"][m.end(1):]
        return {**claim, "text": text}, "count"
    mid = (start_sec + end_sec) / 2
    outside = [f for f in frames if not start_sec <= float(f["timestamp_sec"]) <= end_sec]
    if not outside:
        return None
    far = max(outside, key=lambda f: abs(float(f["timestamp_sec"]) - mid))
    return {**claim, "frame_ids": [far["frame_id"]]}, "far_frame"
