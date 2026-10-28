"""execution_logs 기록 헬퍼"""
from typing import Any

from sqlalchemy.orm import Session

from app.models import Event, ExecutionLog, Report
from app.utils import dumps, utc_now


def start_log(
    db: Session,
    *,
    stage: str,
    analysis_job_id: str | None = None,
    report_id: str | None = None,
    event_id: str | None = None,
    model_version: str | None = None,
    prompt_version: str | None = None,
) -> ExecutionLog:
    if (analysis_job_id is None) == (report_id is None):
        raise ValueError("실행 로그는 분석 작업 또는 리포트 중 정확히 하나에 연결해야 합니다")

    if event_id is not None:
        # 로그의 사건 참조는 연결된 분석 작업 또는 리포트의 사건과 일치해야 한다.
        event = db.get(Event, event_id)
        if event is None:
            raise ValueError("존재하지 않는 사건입니다")
        if analysis_job_id is not None and event.analysis_job_id != analysis_job_id:
            raise ValueError("사건이 해당 분석 작업에 속하지 않습니다")
        if report_id is not None:
            report = db.get(Report, report_id)
            if report is None or report.decision.event_id != event_id:
                raise ValueError("사건이 해당 리포트와 연결되어 있지 않습니다")

    log = ExecutionLog(
        stage=stage,
        analysis_job_id=analysis_job_id,
        report_id=report_id,
        event_id=event_id,
        model_version=model_version,
        prompt_version=prompt_version,
        status="RUNNING",
        started_at=utc_now(),
    )
    db.add(log)
    db.flush()
    return log


def finish_log(log: ExecutionLog, *, status: str, result: Any = None, usage: Any = None) -> None:
    """usage: app.ai.interfaces.Usage. 모르는 값(mock 포함)은 None 그대로 둔다."""
    log.status = status
    log.finished_at = utc_now()
    if result is not None:
        log.result_json = dumps(result)
    if usage is not None:
        log.input_tokens = usage.input_tokens
        log.output_tokens = usage.output_tokens
        log.cost = usage.cost
        log.currency = usage.currency
