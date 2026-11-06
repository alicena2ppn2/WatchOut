"""맥에서 돌린 근거 검증 결과 가져오기

VLM 결과를 import_vlm_results로 먼저 가져온 뒤, 같은 실험의 사건에 주장별 판정을 붙인다.

검증 결과 1건 (JSON 배열 또는 JSONL)
    {"video_id": "C_3_12_1",                      ← VLM 입력의 video_id
     "start_sec": 12.0, "end_sec": 31.0,           ← 사건 찾기: VLM 출력의 시간 (또는 "event_id")
     "event_type": "unpaid_exit",                  ← 선택 (같은 시간 사건이 여럿일 때 구분)
     "verdicts": [{"claim_id": "c1", "verdict": "SUPPORTED" | "CONTRADICTED" | "INSUFFICIENT", "reason": "..."}],
     "latency_sec": 3.1, "model_version": "qwen3-vl-8b", "prompt_version": "verify-v1"}   ← 선택

- 판정은 services/verification.aggregate(팀 합의 전 임시 규칙)로 사건 상태를 정한다.
- 반박된 사건의 재분석은 맥에서 다시 추론한 결과를 import_vlm_results로 가져오는 방식으로 한다.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.interfaces import ClaimVerdict
from app.models import ABNORMAL_TYPES, AnalysisJob, Event, Video
from app.services.logs import finish_log, start_log
from app.services.verification import aggregate
from app.utils import loads

VERDICTS = ("SUPPORTED", "CONTRADICTED", "INSUFFICIENT")
TIME_TOLERANCE = 0.01


@dataclass
class VerificationImportSummary:
    applied: int = 0
    not_found: int = 0
    invalid: int = 0
    by_status: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _latest_job(db: Session, video_key: str, experiment_id: str) -> AnalysisJob | None:
    return db.scalars(
        select(AnalysisJob).join(Video)
        .where(Video.dataset_video_id == video_key, AnalysisJob.experiment_id == experiment_id,
               AnalysisJob.status == "SUCCEEDED")
        .order_by(AnalysisJob.created_at.desc())
    ).first()


def _find_event(db: Session, job: AnalysisJob, r: dict) -> list[Event]:
    if r.get("event_id"):
        e = db.get(Event, r["event_id"])
        return [e] if e is not None and e.analysis_job_id == job.id else []
    return [
        e for e in job.events
        if abs(e.start_sec - float(r["start_sec"])) <= TIME_TOLERANCE
        and abs(e.end_sec - float(r["end_sec"])) <= TIME_TOLERANCE
        and (not r.get("event_type") or e.event_type == r["event_type"])
    ]


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def import_verifications(db: Session, records: list[dict], experiment_id: str) -> dict:
    s = VerificationImportSummary()
    for i, r in enumerate(records):
        where = f"[{i}] {r.get('video_id')}"
        if not r.get("video_id") or not (r.get("event_id") or ("start_sec" in r and "end_sec" in r)):
            s.invalid += 1
            s.errors.append(f"{where}: video_id와 event_id 또는 start_sec/end_sec가 필요합니다")
            continue
        job = _latest_job(db, r["video_id"], experiment_id)
        events = _find_event(db, job, r) if job else []
        if len(events) != 1:
            s.not_found += 1
            s.errors.append(f"{where}: 사건을 {'찾지 못했습니다' if not events else '하나로 정할 수 없습니다'}"
                            f" (실험 {experiment_id})")
            continue
        event = events[0]
        if event.event_type not in ABNORMAL_TYPES:
            s.invalid += 1
            s.errors.append(f"{where}: {event.event_type} 사건은 검증 대상이 아닙니다")
            continue
        claim_ids = {c["claim_id"] for c in loads(event.claims_json, [])}
        verdicts, bad = [], []
        for v in r.get("verdicts") or []:
            if v.get("claim_id") not in claim_ids:
                bad.append(f"없는 claim_id '{v.get('claim_id')}'")
            elif v.get("verdict") not in VERDICTS:
                bad.append(f"verdict '{v.get('verdict')}'는 {'/'.join(VERDICTS)} 중 하나여야 합니다")
            else:
                verdicts.append(ClaimVerdict(v["claim_id"], v["verdict"], str(v.get("reason") or "")))
        missing = claim_ids - {v.claim_id for v in verdicts}
        if bad or missing:
            s.invalid += 1
            s.errors.append(f"{where}: " + "; ".join(bad + ([f"판정 없는 주장: {', '.join(sorted(missing))}"]
                                                           if missing else [])))
            continue

        status, reason = aggregate(verdicts)
        finished = datetime.now(timezone.utc)
        log = start_log(db, stage="VERIFYING", analysis_job_id=job.id, event_id=event.id,
                        model_version=r.get("model_version"), prompt_version=r.get("prompt_version"))
        log.started_at = _iso(finished - timedelta(seconds=float(r.get("latency_sec") or 0)))
        finish_log(log, status="SUCCEEDED", result={
            "event_id": event.id, "attempt": r.get("attempt", 1), "status": status, "is_mock": False,
            "source": "import",
            "claims": [{"claim_id": v.claim_id, "verdict": v.verdict, "reason": v.reason} for v in verdicts],
        })
        log.finished_at = _iso(finished)
        event.verification_status, event.verification_reason = status, reason
        s.applied += 1
        s.by_status[status] = s.by_status.get(status, 0) + 1
    db.commit()
    return {"experiment_id": experiment_id, "applied": s.applied, "not_found": s.not_found,
            "invalid": s.invalid, "by_status": s.by_status, "errors": s.errors[:50]}
