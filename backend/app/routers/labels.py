from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import LabelImport
from app.services.labels import LabelImportError, import_labels

router = APIRouter(prefix="/labels", tags=["evaluation"])


@router.post("/import")
def import_ground_truth(body: LabelImport, db: Session = Depends(get_db)):
    """독립 정답 라벨 가져오기 — 영상별로 기존 라벨을 교체하고 LABELED로 표시한다.

    events가 빈 영상은 '이상행동 없음(정상)'으로 라벨링된 것으로 보고 오탐 계산에 쓴다.
    event_type은 백엔드 코드(unpaid_exit 등) 또는 데이터셋 클래스명(theft·damage·smoking·dumping) — dumping은 abandonment로 저장을 받는다.
    """
    try:
        result = import_labels(db, body)
    except LabelImportError as e:
        db.rollback()
        raise HTTPException(422, {"message": "라벨을 저장하지 않았습니다", "errors": e.errors}) from e
    db.commit()
    return result
