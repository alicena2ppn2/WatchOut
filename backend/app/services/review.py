"""점주 승인·리포트 생성 규칙"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EventDecision, Report


def latest_decision(db: Session, event_id: str) -> EventDecision | None:
    """사건별 가장 큰 id가 최신 결정이다."""
    return db.scalars(
        select(EventDecision)
        .where(EventDecision.event_id == event_id)
        .order_by(EventDecision.id.desc())
        .limit(1)
    ).first()


def review_status(decision: EventDecision | None) -> str:
    return "PENDING_REVIEW" if decision is None else decision.decision


class ReportNotAllowed(ValueError):
    pass


def ensure_report_allowed(db: Session, decision: EventDecision) -> None:
    """리포트는 APPROVED 결정에만, 그 결정이 현재 최신일 때만 생성한다."""
    if decision.decision != "APPROVED":
        raise ReportNotAllowed("승인(APPROVED)된 결정에만 리포트를 생성할 수 있습니다")
    latest = latest_decision(db, decision.event_id)
    if latest is None or latest.id != decision.id:
        raise ReportNotAllowed("이 결정 이후 새 결정이 있어 리포트를 생성할 수 없습니다")


def create_report(db: Session, decision: EventDecision) -> Report:
    ensure_report_allowed(db, decision)
    report = Report(decision_id=decision.id, status="QUEUED", guidance_status="PENDING")
    db.add(report)
    db.flush()
    return report
