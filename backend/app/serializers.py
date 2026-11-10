"""ORM 객체 → 응답 스키마 (JSON 컬럼은 파싱해서 내려준다)"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.registry import PROVIDERS, get_providers
from app.models import AnalysisJob, Event, ExecutionLog, Report, Video
from app.schemas import (
    ClaimOut,
    DecisionOut,
    EventDetail,
    EventOut,
    EvidenceFrameOut,
    ExecutionLogOut,
    JobOut,
    ReportOut,
    ReportSourceOut,
    VideoOut,
)
from app.services.review import latest_decision, review_status
from app.utils import loads


def job_is_mock(job: AnalysisJob) -> bool:
    provider = loads(job.config_json, {}).get("provider")
    return provider in PROVIDERS and get_providers(provider).is_mock


def video_out(v: Video) -> VideoOut:
    return VideoOut(
        id=v.id,
        original_name=v.original_name,
        duration_sec=v.duration_sec,
        recorded_at=v.recorded_at,
        created_at=v.created_at,
        file_url=f"/videos/{v.id}/file",
        camera_name=v.camera_name,
        dataset_video_id=v.dataset_video_id,
        split=v.split,
        source=v.source,
        license_note=v.license_note,
        scenario_tags=loads(v.scenario_tags_json, []),
        label_status=v.label_status,
    )


def job_out(job: AnalysisJob) -> JobOut:
    return JobOut(
        id=job.id,
        video_id=job.video_id,
        is_mock=job_is_mock(job),
        status=job.status,
        stage=job.stage,
        config=loads(job.config_json, {}),
        preprocessing=loads(job.preprocessing_json),
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


def _wall_clock(recorded_at: str | None, sec: float) -> str | None:
    if not recorded_at:
        return None
    start = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
    return (start + timedelta(seconds=sec)).astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")


def _claim_verdicts(db: Session, event_id: str) -> dict[str, dict]:
    logs = db.scalars(
        select(ExecutionLog)
        .where(ExecutionLog.event_id == event_id, ExecutionLog.stage == "VERIFYING",
               ExecutionLog.status == "SUCCEEDED")
        .order_by(ExecutionLog.started_at.desc(), ExecutionLog.id.desc())
    ).all()
    # UUID order cannot establish chronology when reanalysis finishes in the same millisecond.
    log = max(logs, key=lambda row: (row.started_at,
              (loads(row.result_json, {}) or {}).get("attempt", 0)), default=None)
    claims = (loads(log.result_json, {}) or {}).get("claims", []) if log else []
    return {c["claim_id"]: c for c in claims}


def _event_base(db: Session, e: Event) -> dict:
    latest = latest_decision(db, e.id)
    video = e.job.video
    return dict(
        id=e.id,
        analysis_job_id=e.analysis_job_id,
        video_id=e.job.video_id,
        camera_name=video.camera_name,
        start_at=_wall_clock(video.recorded_at, e.start_sec),
        end_at=_wall_clock(video.recorded_at, e.end_sec),
        is_mock=job_is_mock(e.job),
        segment_id=e.segment_id,
        candidate_source=e.candidate_source,
        candidate_start_sec=e.candidate_start_sec,
        candidate_end_sec=e.candidate_end_sec,
        event_type=e.event_type,
        start_sec=e.start_sec,
        end_sec=e.end_sec,
        summary=e.summary,
        confidence=e.confidence,
        people_count=e.people_count,
        priority=e.priority,
        verification_status=e.verification_status,
        review_status=review_status(latest),
        created_at=e.created_at,
    ), latest


def event_out(db: Session, e: Event) -> EventOut:
    base, _ = _event_base(db, e)
    return EventOut(**base)


def event_detail(db: Session, e: Event) -> EventDetail:
    base, latest = _event_base(db, e)
    verdicts = _claim_verdicts(db, e.id)
    return EventDetail(
        **base,
        claims=[
            ClaimOut(**c, verdict=v.get("verdict"), verdict_reason=v.get("reason"))
            for c in loads(e.claims_json, [])
            for v in [verdicts.get(c["claim_id"], {})]
        ],
        uncertain_points=loads(e.uncertain_points_json, []),
        verification_reason=e.verification_reason,
        evidence_frames=[
            EvidenceFrameOut(
                id=f.id,
                frame_id=f.frame_id,
                storage_key=f.storage_key,
                timestamp_sec=f.timestamp_sec,
                description=f.description,
                image_url=f"/events/{e.id}/frames/{f.frame_id}/image",
            )
            for f in e.evidence_frames
        ],
        latest_decision=DecisionOut.model_validate(latest) if latest else None,
    )


def report_out(r: Report) -> ReportOut:
    return ReportOut(
        id=r.id,
        decision_id=r.decision_id,
        event_id=r.decision.event_id,
        is_mock=job_is_mock(r.decision.event.job),
        status=r.status,
        content=loads(r.content_json),
        guidance_status=r.guidance_status,
        error_message=r.error_message,
        created_at=r.created_at,
        finished_at=r.finished_at,
        sources=[
            ReportSourceOut(
                id=s.id,
                chunk_id=s.chunk_id,
                document_id=s.chunk.document_id,
                document_title=s.chunk.document.title,
                locator=s.chunk.locator,
                rank=s.rank,
                score=s.score,
                cited=bool(s.cited),
            )
            for s in r.sources
        ],
    )


def log_out(log: ExecutionLog) -> ExecutionLogOut:
    return ExecutionLogOut(
        id=log.id,
        analysis_job_id=log.analysis_job_id,
        report_id=log.report_id,
        event_id=log.event_id,
        stage=log.stage,
        model_version=log.model_version,
        prompt_version=log.prompt_version,
        status=log.status,
        started_at=log.started_at,
        finished_at=log.finished_at,
        input_tokens=log.input_tokens,
        output_tokens=log.output_tokens,
        cost=log.cost,
        currency=log.currency,
        result=loads(log.result_json),
    )
