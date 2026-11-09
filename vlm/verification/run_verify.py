"""맥에서 근거 검증 일괄 실행 — VLM 결과(run_batch JSONL)의 이상행동 사건마다 주장별 판정을 만든다.

    python vlm/verification/run_verify.py --inputs vlm_inputs_400.json --vlm-results results/vlm_B0.jsonl \\
        --experiment B0 --out results/verify_B0.jsonl --backend mlx --path-map <입력 경로>=<맥 경로>

    # 결과를 백엔드에 붙이기 (backend/에서)
    python -m app.scripts.import_verifications --experiment B0 --file ../results/verify_B0.jsonl

- 출력 1줄 = 사건 1건 = 백엔드 import_verifications 형식
  {video_id, start_sec, end_sec, event_type, verdicts[{claim_id, verdict, reason, source}], latency_sec,
   model_version, prompt_version} + 확인용 필드(status, preview_strict, preview_majority, raw_text, errors ...)
- status: ok(모든 판정이 모델·규칙에서 나옴) / filled(빠진 판정을 INSUFFICIENT로 채움) / error(모델 호출 실패)
- 한 건마다 바로 저장하고, 다시 실행하면 ok·filled인 사건은 건너뛴다 (error는 다시 실행).
- 모델 백엔드 mlx·transformers는 vlm/batch/run_batch.py의 것을 그대로 불러 쓴다.
- --model을 비우면 VLM 결과에 기록된 모델(model_version)을 그대로 쓴다 (분석과 같은 모델 + 블라인드 프롬프트).
- --context-frames 기본 0 (근거 프레임만). 값은 결과에 기록되어 summarize.py에서 비교할 수 있다.
- dummy는 모델 없이 형식만 확인하는 리허설용이다 (모든 판정 INSUFFICIENT, 평가에 쓰지 않는다).
"""
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from verify_core import (  # noqa: E402
    aggregate_majority,
    aggregate_strict,
    build_prompt,
    event_key,
    extract_events,
    fill_missing,
    ordered_verdicts,
    parse_verdicts,
    precheck,
    select_frames,
)


# ── 입력 ─────────────────────────────────────────────────
def load_records(path: str | Path) -> list[dict]:
    """JSON 배열 / {"inputs"|"videos"|"results": [...]} / JSONL (백엔드 vlm_import.load_records와 같은 형식)."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("inputs", "videos", "vlm_inputs", "results", "data"):
                if isinstance(data.get(key), list):
                    return data[key]
            return [data]
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def map_path(path: str, mapping: list[tuple[str, str]]) -> str:
    for old, new in mapping:
        if path.startswith(old):
            return new + path[len(old):]
    return path


# ── 모델 ─────────────────────────────────────────────────
class DummyVerifier:
    """모델 없이 형식만 맞춘 출력 (모든 주장 INSUFFICIENT)."""

    model_version = "dummy"

    def __init__(self, *_args, **_kwargs):
        pass

    def generate(self, prompt: str, images: list[str], item: dict) -> str:
        return json.dumps({"verdicts": [{"claim_id": c["claim_id"], "reason": "[DUMMY] 리허설용 가짜 판정",
                                         "verdict": "INSUFFICIENT"} for c in item["claims"]]}, ensure_ascii=False)


def find_vlm_batch_dir(arg: str | None) -> Path | None:
    for c in [arg, HERE.parent / "batch"]:  # 기본: 같은 vlm/ 아래의 batch/
        if c and (Path(c) / "run_batch.py").is_file():
            return Path(c)
    return None


def analysis_model(records: list[dict]) -> str:
    """VLM 결과에 기록된 분석 모델. 하나로 정해지지 않으면 --model을 직접 달라고 한다."""
    models = {r.get("model_version") for r in records if r.get("status") == "ok"} - {None, "", "dummy"}
    if len(models) != 1:
        sys.exit(f"--model을 지정하세요 (VLM 결과의 모델: {sorted(models) or '없음'})")
    return models.pop()


def load_model(backend: str, model: str, max_tokens: int, vlm_batch_dir: str | None):
    if backend == "dummy":
        return DummyVerifier()
    d = find_vlm_batch_dir(vlm_batch_dir)
    if d is None:
        sys.exit("vlm/batch/run_batch.py를 찾지 못했습니다. --vlm-batch-dir <vlm/batch 폴더>를 주세요.")
    spec = importlib.util.spec_from_file_location("run_batch", d / "run_batch.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.BACKENDS[backend](model, max_tokens)


# ── 실행 ─────────────────────────────────────────────────
def done_keys(out: Path) -> set[str]:
    if not out.exists():
        return set()
    keys = set()
    for line in out.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("status") in ("ok", "filled"):
                keys.add(r["event_key"])
    return keys


def verify_event(event: dict, frames: list[dict], model, template: str, context: int, max_retries: int) -> dict:
    """사건 1건 검증 -> 출력 레코드 (model_version·prompt_version·experiment는 호출한 쪽에서 붙인다)."""
    claims = event["claims"]
    ruled, to_model = precheck(claims, {f["frame_id"]: f for f in frames})
    record = {"video_id": event["video_id"], "segment_id": event.get("segment_id"),
              "start_sec": event["start_sec"], "end_sec": event["end_sec"], "event_type": event["event_type"],
              "event_key": event_key(event), "latency_sec": 0.0, "model_calls": 0, "raw_text": "", "errors": []}
    if event.get("perturbation"):
        record["perturbation"] = event["perturbation"]

    got: dict[str, dict] = {}
    if to_model:
        shown = select_frames(to_model, frames, context)
        record["frame_ids_shown"] = [f["frame_id"] for f in shown]
        missing_files = [f["frame_path"] for f in shown if not Path(f["frame_path"]).is_file()]
        if missing_files and not isinstance(model, DummyVerifier):
            record.update(status="error", verdicts=[], errors=[f"프레임 파일 없음: {missing_files[:3]}"])
            return record
        prompt = build_prompt(template, to_model, shown)
        images = [f["frame_path"] for f in shown]
        model_ids = [c["claim_id"] for c in to_model]
        ok_call = False
        for _ in range(max_retries + 1):
            record["model_calls"] += 1
            t0 = time.perf_counter()
            try:
                raw = model.generate(prompt, images, {"claims": to_model})
            except Exception as e:  # noqa: BLE001 — 모델 오류도 기록
                record["latency_sec"] += time.perf_counter() - t0
                record["errors"] = [f"{type(e).__name__}: {e}"]
                continue
            record["latency_sec"] += time.perf_counter() - t0
            ok_call = True
            parsed, errors = parse_verdicts(raw, model_ids)
            if len(parsed) >= len(got):  # 재시도 중 가장 많이 판정한 출력을 쓴다
                got, record["raw_text"], record["errors"] = parsed, raw, errors
            if not errors:
                break
        if not ok_call:
            record.update(status="error", verdicts=[], latency_sec=round(record["latency_sec"], 3))
            return record
        got = fill_missing(got, model_ids)

    verdicts = ordered_verdicts(claims, ruled, got)
    record["verdicts"] = verdicts
    record["status"] = "filled" if any(v["source"] == "filled" for v in verdicts) else "ok"
    record["latency_sec"] = round(record["latency_sec"], 3)
    # 미리보기 — 백엔드에 반영되는 사건 상태는 백엔드 aggregate 규칙을 따른다
    record["preview_strict"] = aggregate_strict(verdicts)
    record["preview_majority"] = aggregate_majority(verdicts)
    return record


def run(args) -> dict:
    mapping = [tuple(m.split("=", 1)) for m in args.path_map]
    inputs = {}
    for item in load_records(args.inputs):
        frames = [{**f, "frame_path": map_path(f["frame_path"], mapping)} for f in item.get("frames", [])]
        inputs[item["video_id"]] = sorted(frames, key=lambda f: float(f["timestamp_sec"]))
    vlm_records = load_records(args.vlm_results)
    events = [e for r in vlm_records for e in extract_events(r)]
    if args.videos:
        wanted = {v.strip() for v in Path(args.videos).read_text(encoding="utf-8").splitlines() if v.strip()}
        events = [e for e in events if e["video_id"] in wanted]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = done_keys(out)
    todo = [e for e in events if event_key(e) not in done]
    if args.limit:
        todo = todo[:args.limit]
    finished = sum(event_key(e) in done for e in events)
    print(f"검증할 사건 {len(events)}건 (완료 {finished}건, 이번 실행 {len(todo)}건)", flush=True)

    template = Path(args.prompt).read_text(encoding="utf-8")
    if todo and args.backend != "dummy" and not args.model:
        args.model = analysis_model(vlm_records)  # 분석과 같은 모델로 검증
        print(f"검증 모델: {args.model} (VLM 결과와 같은 모델)", flush=True)
    model = load_model(args.backend, args.model, args.max_tokens, args.vlm_batch_dir) if todo else None
    counts = {"ok": 0, "filled": 0, "error": 0}
    with out.open("a", encoding="utf-8") as f:
        for n, event in enumerate(todo, 1):
            frames = inputs.get(event["video_id"])
            if frames is None:
                record = {"video_id": event["video_id"], "start_sec": event["start_sec"], "end_sec": event["end_sec"],
                          "event_type": event["event_type"], "event_key": event_key(event), "status": "error",
                          "verdicts": [], "errors": ["VLM 입력 파일에 이 영상이 없습니다"]}
            else:
                record = verify_event(event, frames, model, template, args.context_frames, args.max_retries)
            record.update(model_version=getattr(model, "model_version", args.model),
                          prompt_version=args.prompt_version, experiment_id=args.experiment,
                          context_frames=args.context_frames)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            counts[record["status"]] += 1
            summary = " ".join(f"{v['claim_id']}={v['verdict'][0]}" for v in record.get("verdicts", []))
            print(f"[{n}/{len(todo)}] {event['video_id']} {event['event_type']} {record['status']} "
                  f"{record.get('latency_sec', 0)}s {summary}", flush=True)
    print(json.dumps(counts, ensure_ascii=False))
    return counts


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--inputs", required=True, help="VLM 입력 JSON (프레임 경로)")
    p.add_argument("--vlm-results", required=True, help="run_batch.py 결과 JSONL")
    p.add_argument("--prompt", default=str(HERE / "prompts" / "verify_v1.txt"))
    p.add_argument("--prompt-version", default="verify_v1")
    p.add_argument("--experiment", required=True, help="VLM 결과와 같은 실험 ID (예: B0)")
    p.add_argument("--out", required=True, help="검증 결과 JSONL (있으면 이어서 추가)")
    p.add_argument("--backend", choices=["dummy", "mlx", "transformers"], default="mlx")
    p.add_argument("--model", default="", help="모델 이름 또는 경로 (비우면 VLM 결과와 같은 모델)")
    p.add_argument("--vlm-batch-dir", help="vlm/batch 폴더 (기본: 이 폴더 옆의 batch/)")
    p.add_argument("--max-tokens", type=int, default=1024)
    p.add_argument("--max-retries", type=int, default=1, help="형식 오류·누락 시 다시 호출할 횟수")
    p.add_argument("--context-frames", type=int, default=0, help="근거 프레임 앞뒤로 함께 줄 맥락 프레임 수")
    p.add_argument("--path-map", action="append", default=[], help="프레임 경로 바꾸기 OLD=NEW (여러 번 가능)")
    p.add_argument("--videos", help="실행할 video_id 목록 파일 (줄마다 1개)")
    p.add_argument("--limit", type=int, default=0, help="앞에서부터 N건만 (0이면 전부)")
    return run(p.parse_args(argv))


if __name__ == "__main__":
    main()
