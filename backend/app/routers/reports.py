from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Event, EventDecision, ExecutionLog, Report
from app.schemas import ExecutionLogOut, ReportOut
from app.serializers import log_out, report_out
from app.services.pipeline import run_report
from app.services.review import ReportNotAllowed, create_report, latest_decision

router = APIRouter(tags=["reports"])


@router.post("/decisions/{decision_id}/reports", response_model=ReportOut, status_code=202)
def request_report(decision_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    """승인 결정으로 리포트 생성을 요청한다. 여러 번 요청하면 새 리포트 행을 만든다."""
    decision = db.get(EventDecision, decision_id)
    if decision is None:
        raise HTTPException(404, "승인 이력을 찾을 수 없습니다")
    try:
        report = create_report(db, decision)
    except ReportNotAllowed as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    out = report_out(report)
    background.add_task(run_report, report.id)
    return out


@router.get("/events/{event_id}/report", response_model=ReportOut)
def get_event_report(event_id: str, db: Session = Depends(get_db)):
    """승인된 사건의 최신 리포트. 최신 결정이 승인이 아니면 409, 아직 없으면 404."""
    if db.get(Event, event_id) is None:
        raise HTTPException(404, "사건을 찾을 수 없습니다")
    decision = latest_decision(db, event_id)
    if decision is None or decision.decision != "APPROVED":
        raise HTTPException(409, "승인된 사건이 아닙니다")
    report = db.scalars(
        select(Report).where(Report.decision_id == decision.id).order_by(Report.created_at.desc()).limit(1)
    ).first()
    if report is None:
        raise HTTPException(404, "리포트가 아직 생성되지 않았습니다")
    return report_out(report)


@router.get("/decisions/{decision_id}/reports", response_model=list[ReportOut])
def list_decision_reports(decision_id: int, db: Session = Depends(get_db)):
    if db.get(EventDecision, decision_id) is None:
        raise HTTPException(404, "승인 이력을 찾을 수 없습니다")
    reports = db.scalars(
        select(Report).where(Report.decision_id == decision_id).order_by(Report.created_at)
    ).all()
    return [report_out(r) for r in reports]


@router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: str, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "리포트를 찾을 수 없습니다")
    return report_out(report)


@router.get("/reports/{report_id}/logs", response_model=list[ExecutionLogOut])
def list_report_logs(report_id: str, db: Session = Depends(get_db)):
    if db.get(Report, report_id) is None:
        raise HTTPException(404, "리포트를 찾을 수 없습니다")
    logs = db.scalars(
        select(ExecutionLog).where(ExecutionLog.report_id == report_id).order_by(ExecutionLog.started_at)
    ).all()
    return [log_out(log) for log in logs]
