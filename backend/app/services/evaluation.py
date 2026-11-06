"""성능 평가 — 독립 정답 라벨 기준

원칙
- 정답은 ground_truth_labels(사람이 단 독립 라벨)만 쓴다. XML 이벤트는 후보 구간 입력일 뿐 정답이 아니다.
- 모델 판정은 events(VLM 출력)이다. candidate_source가 xml인 작업은 '후보 구간을 알려 준 조건부 실험'으로 표시한다.
- 모듈 점수와 전체 시스템 성능을 나눈다.
    vlm    : VLM이 이상행동으로 판정한 사건 전부 (검증 전)
    system : 근거 검증까지 통과한(SUPPORTED) 사건만 탐지로 본다.
             판단 보류(unclear, 검증 INSUFFICIENT)와 반박(CONTRADICTED)은 탐지로 세지 않고 따로 집계한다.
- 사건 매칭: 같은 유형이고 시간 IoU ≥ iou_threshold이면 일치 (기본 0.3, 팀 합의 필요).
- 영상 단위 분할(split)로 평가셋을 고른다. 같은 영상이 dev/test에 동시에 들어갈 수 없다.
"""
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ABNORMAL_TYPES, AnalysisJob, Event, GroundTruthLabel, Report, Video
from app.serializers import job_is_mock
from app.services.review import latest_decision
from app.utils import loads

MAX_LISTED = 200


def iou(a: tuple[float, float], b: tuple[float, float]) -> float:
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    if union <= 0:  # 길이 0인 두 구간이 같은 시점이면 일치로 본다
        return 1.0 if a[0] == b[0] else 0.0
    return inter / union


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _f1(p: float | None, r: float | None) -> float | None:
    if p is None or r is None:
        return None
    return round(2 * p * r / (p + r), 4) if p + r else 0.0


@dataclass
class _Match:
    tp: list[tuple[Event, GroundTruthLabel]] = field(default_factory=list)
    fp: list[Event] = field(default_factory=list)
    fn: list[GroundTruthLabel] = field(default_factory=list)
    wrong_type: int = 0


def match(preds: list[Event], gts: list[GroundTruthLabel], threshold: float) -> _Match:
    """유형별로 IoU가 큰 쌍부터 1:1로 맞춘다 (greedy)."""
    out = _Match()
    used_p, used_g = set(), set()
    pairs = sorted(
        (
            (iou((p.start_sec, p.end_sec), (g.start_sec, g.end_sec)), pi, gi)
            for pi, p in enumerate(preds)
            for gi, g in enumerate(gts)
            if p.event_type == g.event_type
        ),
        reverse=True,
    )
    for score, pi, gi in pairs:
        if score < threshold or pi in used_p or gi in used_g:
            continue
        used_p.add(pi)
        used_g.add(gi)
        out.tp.append((preds[pi], gts[gi]))
    out.fp = [p for i, p in enumerate(preds) if i not in used_p]
    out.fn = [g for i, g in enumerate(gts) if i not in used_g]
    # 위치는 맞는데 유형이 틀린 경우 (오탐·누락에 모두 포함된 상태에서 따로 센다)
    for p in out.fp:
        if any(iou((p.start_sec, p.end_sec), (g.start_sec, g.end_sec)) >= threshold for g in out.fn):
            out.wrong_type += 1
    return out


def _latest_job(db: Session, video: Video, experiment_id: str | None) -> AnalysisJob | None:
    stmt = select(AnalysisJob).where(AnalysisJob.video_id == video.id, AnalysisJob.status == "SUCCEEDED")
    if experiment_id is not None:
        stmt = stmt.where(AnalysisJob.experiment_id == experiment_id)
    return db.scalars(stmt.order_by(AnalysisJob.created_at.desc())).first()


def _is_abstained(e: Event) -> bool:
    return e.event_type == "unclear" or (e.event_type in ABNORMAL_TYPES and e.verification_status == "INSUFFICIENT")


def _level_preds(events: list[Event], level: str) -> list[Event]:
    abnormal = [e for e in events if e.event_type in ABNORMAL_TYPES]
    if level == "vlm":
        return abnormal
    return [e for e in abnormal if e.verification_status == "SUPPORTED"]


def _evidence(tp: list[tuple[Event, GroundTruthLabel]], tolerance: float) -> dict:
    frames_total = frames_in = events_all_in = 0
    for e, g in tp:
        ts = [f.timestamp_sec for f in e.evidence_frames]
        inside = [t for t in ts if g.start_sec - tolerance <= t <= g.end_sec + tolerance]
        frames_total += len(ts)
        frames_in += len(inside)
        events_all_in += bool(ts) and len(inside) == len(ts)
    return {
        "matched_events": len(tp),
        "frame_accuracy": _rate(frames_in, frames_total),  # 근거 프레임이 정답 구간 안에 있는 비율
        "event_accuracy": _rate(events_all_in, len(tp)),  # 근거 프레임이 모두 정답 구간 안에 있는 사건 비율
        "tolerance_sec": tolerance,
    }


def _ungrounded_claims(events: list[Event]) -> dict:
    claims = [c for e in events for c in loads(e.claims_json, [])]
    no_frame = sum(1 for c in claims if not c.get("frame_ids"))
    return {"claims": len(claims), "without_frames": no_frame, "rate": _rate(no_frame, len(claims))}


def _summarize(rows: list[dict], threshold: float, tolerance: float, level: str) -> dict:
    """rows: 영상별 {video, gts, preds, match}"""
    per_type = {}
    for t in ABNORMAL_TYPES:
        gt = sum(1 for r in rows for g in r["gts"] if g.event_type == t)
        tp = sum(1 for r in rows for e, _ in r["match"].tp if e.event_type == t)
        fp = sum(1 for r in rows for e in r["match"].fp if e.event_type == t)
        neg_videos = [r for r in rows if not any(g.event_type == t for g in r["gts"])]
        alarmed = sum(1 for r in neg_videos if any(e.event_type == t for e in r["preds"]))
        recall, precision = _rate(tp, gt), _rate(tp, tp + fp)
        per_type[t] = {
            "gt": gt, "tp": tp, "fn": gt - tp, "fp": fp,
            "recall": recall, "precision": precision, "f1": _f1(precision, recall),
            # 이 유형 정답이 없는 영상 중 이 유형으로 오탐한 영상 비율
            "false_alarm_rate": _rate(alarmed, len(neg_videos)),
            "evidence": _evidence([m for r in rows for m in r["match"].tp if m[0].event_type == t], tolerance),
        }
    gt_all = sum(len(r["gts"]) for r in rows)
    tp_all = sum(len(r["match"].tp) for r in rows)
    fp_all = sum(len(r["match"].fp) for r in rows)
    normal = [r for r in rows if not r["gts"]]
    f1s = [v["f1"] for v in per_type.values() if v["gt"] and v["f1"] is not None]
    recall, precision = _rate(tp_all, gt_all), _rate(tp_all, tp_all + fp_all)
    return {
        "level": level,
        "overall": {
            "gt": gt_all, "tp": tp_all, "fn": gt_all - tp_all, "fp": fp_all,
            "recall": recall, "precision": precision, "f1": _f1(precision, recall),
            "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
            "wrong_type": sum(r["match"].wrong_type for r in rows),
            "normal_videos": len(normal),
            # 이상행동이 없는 정상 영상에서 하나라도 탐지한 비율
            "normal_video_false_positive_rate": _rate(sum(1 for r in normal if r["preds"]), len(normal)),
        },
        "per_type": per_type,
        "evidence": _evidence([m for r in rows for m in r["match"].tp], tolerance),
    }


def _abstention(rows: list[dict], threshold: float) -> dict:
    """판단 보류가 작동했는지: 보류 건이 실제 이상행동 위에서 났는지, 정상 위에서 났는지."""
    total = on_true = 0
    gt_only_abstained = 0
    for r in rows:
        abstained = [e for e in r["events"] if _is_abstained(e)]
        total += len(abstained)
        for e in abstained:
            on_true += any(iou((e.start_sec, e.end_sec), (g.start_sec, g.end_sec)) >= threshold for g in r["gts"])
        for g in r["system_fn"]:
            gt_only_abstained += any(
                iou((e.start_sec, e.end_sec), (g.start_sec, g.end_sec)) >= threshold for e in abstained
            )
    return {
        "abstained_events": total,
        "on_true_event": on_true,  # 실제 이상행동 구간에서 보류 → 점주 확인으로 넘어감
        "on_normal": total - on_true,  # 정상 구간에서 보류 → 확인 부담 증가
        "missed_but_abstained": gt_only_abstained,  # 시스템 탐지는 놓쳤지만 보류로 남은 정답
        "rejected_by_verification": sum(
            1 for r in rows for e in r["events"]
            if e.event_type in ABNORMAL_TYPES and e.verification_status == "CONTRADICTED"
        ),
    }


def _scenarios(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for r in rows:
        for tag in loads(r["video"].scenario_tags_json, []):
            s = out.setdefault(tag, {"videos": 0, "gt": 0, "tp": 0, "fp": 0, "normal_videos": 0, "normal_alarmed": 0})
            s["videos"] += 1
            s["gt"] += len(r["gts"])
            s["tp"] += len(r["match"].tp)
            s["fp"] += len(r["match"].fp)
            if not r["gts"]:
                s["normal_videos"] += 1
                s["normal_alarmed"] += bool(r["preds"])
    for s in out.values():
        s["fn"] = s["gt"] - s["tp"]
        s["recall"] = _rate(s["tp"], s["gt"])
        s["normal_video_false_positive_rate"] = _rate(s["normal_alarmed"], s["normal_videos"])
        del s["normal_alarmed"]
    return dict(sorted(out.items()))


def _citations(db: Session, jobs: list[AnalysisJob]) -> dict:
    """승인된 사건 리포트의 법령·절차 인용이 실제 검색 결과(문서 조각)와 맞는지."""
    reports = items = cited_ok = bad = uncited = no_url = 0
    for job in jobs:
        for e in job.events:
            dec = latest_decision(db, e.id)
            if dec is None or dec.decision != "APPROVED":
                continue
            report = db.scalars(
                select(Report).where(Report.decision_id == dec.id, Report.status == "SUCCEEDED")
                .order_by(Report.created_at.desc())
            ).first()
            if report is None:
                continue
            reports += 1
            sources = {s.id: s for s in report.sources}
            for g in loads(report.content_json, {}).get("guidance", []):
                items += 1
                ids = g.get("citation_ids") or []
                if not ids:
                    uncited += 1
                    continue
                for cid in ids:
                    s = sources.get(cid)
                    if s is None or not s.cited:
                        bad += 1
                    elif not (s.chunk.document.source_url or "").strip():
                        no_url += 1
                    else:
                        cited_ok += 1
    return {
        "reports": reports,
        "guidance_items": items,
        "guidance_without_citation": uncited,
        "valid_citations": cited_ok,
        "invalid_citations": bad,  # 리포트의 검색 결과에 없는 인용
        "citations_without_source_url": no_url,
    }


def evaluate(
    db: Session,
    experiment_id: str | None = None,
    split: str | None = "test",
    iou_threshold: float = 0.3,
    tolerance_sec: float = 1.0,
) -> dict[str, Any]:
    stmt = select(Video).where(Video.label_status == "LABELED")
    if split is not None:
        stmt = stmt.where(Video.split == split)
    videos = db.scalars(stmt.order_by(Video.created_at)).all()

    rows, jobs, not_run = [], [], []
    for v in videos:
        job = _latest_job(db, v, experiment_id)
        if job is None:
            not_run.append(v.dataset_video_id or v.id)
            continue
        jobs.append(job)
        gts = list(v.labels)
        events = list(job.events)
        rows.append({"video": v, "job": job, "gts": gts, "events": events})

    levels = {}
    for level in ("vlm", "system"):
        level_rows = []
        for r in rows:
            preds = _level_preds(r["events"], level)
            level_rows.append({**r, "preds": preds, "match": match(preds, r["gts"], iou_threshold)})
        levels[level] = level_rows
    for r, s in zip(rows, levels["system"], strict=True):
        r["system_fn"] = s["match"].fn

    sys_rows = levels["system"]
    configs = [loads(j.config_json, {}) for j in jobs]
    candidate_counts: dict[str, int] = {}
    for r in rows:
        for e in r["events"]:
            candidate_counts[e.candidate_source] = candidate_counts.get(e.candidate_source, 0) + 1
    uses_xml = candidate_counts.get("xml", 0) > 0
    unverified = sum(
        1 for r in rows for e in r["events"]
        if e.event_type in ABNORMAL_TYPES and e.verification_status == "PENDING"
    )

    return {
        "experiment_id": experiment_id,
        "split": split,
        "iou_threshold": iou_threshold,
        "is_mock": any(job_is_mock(j) for j in jobs),
        "label_source": "independent",
        "runs": {
            "videos_labeled": len(videos),
            "videos_evaluated": len(rows),
            "videos_without_run": not_run[:MAX_LISTED],
            "frame_strategies": sorted({c.get("frame_strategy", "uniform") for c in configs}),
            "prompt_versions": sorted({str(c.get("prompt_version")) for c in configs if c.get("prompt_version")}),
            "num_frames": sorted({c["num_frames"] for c in configs if c.get("num_frames")}),
            "candidate_sources": candidate_counts,
            "uses_xml_candidates": uses_xml,
            # 근거 검증을 거치지 않은 이상행동 판정 수. 0이 아니면 system 수준 결과는 아직 의미가 없다.
            "unverified_abnormal_events": unverified,
            "note": (
                "XML 이벤트 구간을 후보로 준 조건부 실험입니다. 자동 사건 탐지 성능과 구분해서 보고하세요."
                if uses_xml else "후보 구간 없이 영상 전체에서 판정한 결과입니다."
            ),
        },
        "vlm": _summarize(levels["vlm"], iou_threshold, tolerance_sec, "vlm"),
        "system": _summarize(sys_rows, iou_threshold, tolerance_sec, "system"),
        "abstention": _abstention(rows, iou_threshold),
        "ungrounded_claims": _ungrounded_claims([e for r in rows for e in _level_preds(r["events"], "vlm")]),
        "scenarios": _scenarios(sys_rows),
        "citations": _citations(db, jobs),
        "errors": {
            "missed": [
                {"video_id": r["video"].id, "dataset_video_id": r["video"].dataset_video_id,
                 "event_type": g.event_type, "start_sec": g.start_sec, "end_sec": g.end_sec,
                 "abstained": any(iou((e.start_sec, e.end_sec), (g.start_sec, g.end_sec)) >= iou_threshold
                                  for e in r["events"] if _is_abstained(e))}
                for r in sys_rows for g in r["match"].fn
            ][:MAX_LISTED],
            "false_positives": [
                {"event_id": e.id, "video_id": r["video"].id, "dataset_video_id": r["video"].dataset_video_id,
                 "event_type": e.event_type, "start_sec": e.start_sec, "end_sec": e.end_sec,
                 "candidate_source": e.candidate_source, "confidence": e.confidence}
                for r in sys_rows for e in r["match"].fp
            ][:MAX_LISTED],
        },
    }


def compare(db: Session, experiment_ids: list[str], **kwargs) -> dict[str, Any]:
    """실험별 핵심 지표를 나란히 (프레임 선택·프롬프트 변경의 기여 비교용)."""
    rows = []
    for exp in experiment_ids:
        r = evaluate(db, experiment_id=exp, **kwargs)
        rows.append({
            "experiment_id": exp,
            "videos_evaluated": r["runs"]["videos_evaluated"],
            "frame_strategies": r["runs"]["frame_strategies"],
            "prompt_versions": r["runs"]["prompt_versions"],
            "uses_xml_candidates": r["runs"]["uses_xml_candidates"],
            "is_mock": r["is_mock"],
            "vlm_recall": r["vlm"]["overall"]["recall"],
            "vlm_macro_f1": r["vlm"]["overall"]["macro_f1"],
            "system_recall": r["system"]["overall"]["recall"],
            "system_precision": r["system"]["overall"]["precision"],
            "system_macro_f1": r["system"]["overall"]["macro_f1"],
            "normal_video_false_positive_rate": r["system"]["overall"]["normal_video_false_positive_rate"],
            "evidence_frame_accuracy": r["system"]["evidence"]["frame_accuracy"],
            "abstained_events": r["abstention"]["abstained_events"],
            "recall_by_type": {t: v["recall"] for t, v in r["system"]["per_type"].items()},
        })
    return {
        "split": kwargs.get("split", "test"),
        "iou_threshold": kwargs.get("iou_threshold", 0.3),
        "experiments": rows,
    }
