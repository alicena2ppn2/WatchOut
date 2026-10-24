"""시스템 평가 지표 — 처리 시간, 작업 성공률, 호출량·비용

execution_logs와 analysis_jobs·reports의 시각을 집계한다.
토큰·비용은 기록된 값만 더하고, 기록이 없으면(mock 포함) null로 둔다.
"""
from datetime import datetime
from statistics import mean, median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AnalysisJob, Event, ExecutionLog, Report
from app.serializers import job_is_mock


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _seconds(start: str | None, end: str | None) -> float | None:
    a, b = _ts(start), _ts(end)
    return round((b - a).total_seconds(), 3) if a and b else None


def _usage(logs: list[ExecutionLog]) -> dict:
    def total(attr: str):
        values = [getattr(log, attr) for log in logs if getattr(log, attr) is not None]
        return round(sum(values), 6) if values else None

    currencies = sorted({log.currency for log in logs if log.currency})
    return {
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "cost": total("cost"),
        "currency": currencies[0] if len(currencies) == 1 else (currencies or None),
        "logs_with_usage": sum(1 for log in logs if log.input_tokens is not None or log.cost is not None),
    }


def _stages(logs: list[ExecutionLog]) -> dict:
    out: dict[str, dict] = {}
    for log in logs:
        s = out.setdefault(log.stage, {"runs": 0, "failed": 0, "total_sec": 0.0})
        s["runs"] += 1
        s["failed"] += log.status == "FAILED"
        s["total_sec"] = round(s["total_sec"] + (_seconds(log.started_at, log.finished_at) or 0.0), 3)
    return out


def job_metrics(db: Session, job: AnalysisJob) -> dict:
    logs = db.scalars(select(ExecutionLog).where(ExecutionLog.analysis_job_id == job.id)).all()
    events = db.scalars(select(Event.event_type).where(Event.analysis_job_id == job.id)).all()
    by_type: dict[str, int] = {}
    for t in events:
        by_type[t] = by_type.get(t, 0) + 1
    return {
        "job_id": job.id,
        "video_id": job.video_id,
        "is_mock": job_is_mock(job),
        "status": job.status,
        "stage": job.stage,
        "video_duration_sec": job.video.duration_sec,
        "queue_wait_sec": _seconds(job.created_at, job.started_at),
        "processing_sec": _seconds(job.started_at, job.finished_at),
        "stages": _stages(logs),
        "reanalysis_count": sum(1 for log in logs if log.stage == "REANALYZING"),
        "events": {"total": len(events), "by_type": by_type},
        "usage": _usage(logs),
        "error_message": job.error_message,
    }


def _stats(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "avg": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return {
        "count": len(values),
        "avg": round(mean(values), 3),
        "median": round(median(values), 3),
        "p95": round(p95, 3),
        "max": round(ordered[-1], 3),
    }


def _rate(succeeded: int, failed: int) -> float | None:
    done = succeeded + failed
    return round(succeeded / done, 4) if done else None


def summary(db: Session, include_mock: bool = True) -> dict:
    jobs = [j for j in db.scalars(select(AnalysisJob)).all() if include_mock or not job_is_mock(j)]
    job_ids = {j.id for j in jobs}

    job_status: dict[str, int] = {}
    for j in jobs:
        job_status[j.status] = job_status.get(j.status, 0) + 1

    succeeded = [j for j in jobs if j.status == "SUCCEEDED"]
    durations = [d for j in succeeded if (d := _seconds(j.started_at, j.finished_at)) is not None]
    per_minute = [
        d / (j.video.duration_sec / 60)
        for j in succeeded
        if (d := _seconds(j.started_at, j.finished_at)) is not None and j.video.duration_sec > 0
    ]

    job_logs = [
        log for log in db.scalars(select(ExecutionLog).where(ExecutionLog.analysis_job_id.is_not(None))).all()
        if log.analysis_job_id in job_ids
    ]
    stage_secs: dict[str, list[float]] = {}
    for log in job_logs:
        if log.status == "SUCCEEDED" and (d := _seconds(log.started_at, log.finished_at)) is not None:
            stage_secs.setdefault(log.stage, []).append(d)

    reports = [r for r in db.scalars(select(Report)).all() if r.decision.event.analysis_job_id in job_ids]
    report_status: dict[str, int] = {}
    for r in reports:
        report_status[r.status] = report_status.get(r.status, 0) + 1
    report_logs = [
        log for log in db.scalars(select(ExecutionLog).where(ExecutionLog.report_id.is_not(None))).all()
        if log.report_id in {r.id for r in reports}
    ]

    return {
        "include_mock": include_mock,
        "jobs": {
            "total": len(jobs),
            "mock": sum(1 for j in jobs if job_is_mock(j)),
            "by_status": job_status,
            "success_rate": _rate(job_status.get("SUCCEEDED", 0), job_status.get("FAILED", 0)),
            "processing_sec": _stats(durations),
            "processing_sec_per_video_minute": _stats(per_minute),
            "stage_sec": {stage: _stats(v) for stage, v in sorted(stage_secs.items())},
        },
        "reports": {
            "total": len(reports),
            "by_status": report_status,
            "success_rate": _rate(report_status.get("SUCCEEDED", 0), report_status.get("FAILED", 0)),
            "guidance_not_found": sum(1 for r in reports if r.guidance_status == "NOT_FOUND"),
            "processing_sec": _stats(
                [d for r in reports if r.status == "SUCCEEDED" and (d := _seconds(r.created_at, r.finished_at))]
            ),
        },
        "usage": _usage(job_logs + report_logs),
    }
