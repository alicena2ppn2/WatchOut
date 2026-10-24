from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Event, EventDecision, EvidenceFrame
from app.schemas import DecisionCreate, DecisionOut, EventDetail
from app.serializers import event_detail
from app.services import storage
from app.services.pipeline import run_report
from app.services.review import create_report

router = APIRouter(prefix="/events", tags=["events"])


def _get_event(db: Session, event_id: str) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(404, "사건을 찾을 수 없습니다")
    return event


@router.get("/{event_id}", response_model=EventDetail)
def get_event(event_id: str, db: Session = Depends(get_db)):
    """사건 상세: 주장·확인 불가 사항·근거 프레임·최신 승인 결정."""
    return event_detail(db, _get_event(db, event_id))


@router.get("/{event_id}/frames/{frame_id}/image", response_class=FileResponse)
def get_evidence_image(event_id: str, frame_id: str, db: Session = Depends(get_db)):
    """근거 프레임 이미지. 사건에 연결된 근거가 아니거나 파일이 없으면 404."""
    _get_event(db, event_id)
    frame = db.scalars(
        select(EvidenceFrame).where(EvidenceFrame.event_id == event_id, EvidenceFrame.frame_id == frame_id)
    ).first()
    if frame is None:
        raise HTTPException(404, "이 사건의 근거 프레임이 아닙니다")
    try:
        path = storage.resolve(frame.storage_key)
    except ValueError as e:
        raise HTTPException(404, "근거 이미지 경로가 올바르지 않습니다") from e
    if not path.is_file():
        raise HTTPException(404, "근거 이미지 파일이 저장소에 없습니다")
    media = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    return FileResponse(path, media_type=media.get(path.suffix.lower(), "application/octet-stream"))


@router.post("/{event_id}/decisions", response_model=DecisionOut, status_code=201)
def create_decision(
    event_id: str, body: DecisionCreate, background: BackgroundTasks, db: Session = Depends(get_db)
):
    """승인·미승인을 새 이력으로 저장한다. 승인하면 검색·리포트 생성을 바로 시작한다.

    점주 결정은 verification_status를 바꾸지 않는다.
    """
    _get_event(db, event_id)
    decision = EventDecision(event_id=event_id, decision=body.decision, note=body.note)
    db.add(decision)
    db.flush()
    report = create_report(db, decision) if body.decision == "APPROVED" else None
    db.commit()
    if report is not None:
        background.add_task(run_report, report.id)
    out = DecisionOut.model_validate(decision)
    out.report_id = report.id if report else None
    return out


@router.get("/{event_id}/decisions", response_model=list[DecisionOut])
def list_decisions(event_id: str, db: Session = Depends(get_db)):
    _get_event(db, event_id)
    return db.scalars(
        select(EventDecision).where(EventDecision.event_id == event_id).order_by(EventDecision.id)
    ).all()
