from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import evaluation

router = APIRouter(prefix="/evaluation", tags=["evaluation"])

SplitParam = Literal["dev", "test", "all"]


@router.get("")
def get_evaluation(
    experiment_id: str | None = Query(default=None, description="비우면 영상별 최신 성공 작업"),
    split: SplitParam = "test",
    iou: float = Query(default=0.3, gt=0, le=1, description="사건 일치로 볼 시간 IoU 기준"),
    tolerance_sec: float = Query(default=1.0, ge=0, le=10, description="근거 프레임 허용 오차(초)"),
    db: Session = Depends(get_db),
):
    """독립 정답 라벨 기준 성능: 모듈(VLM)·전체 시스템 구분, 유형별 재현율·오탐률·근거 정확도,
    판단 보류, 시나리오별 결과, 법령 인용 검사, 누락·오탐 목록."""
    return evaluation.evaluate(
        db, experiment_id=experiment_id, split=None if split == "all" else split,
        iou_threshold=iou, tolerance_sec=tolerance_sec,
    )


@router.get("/compare")
def compare_experiments(
    experiments: str = Query(description="쉼표로 구분한 실험 ID. 예: B0,B1,B2,B3"),
    split: SplitParam = "test",
    iou: float = Query(default=0.3, gt=0, le=1),
    tolerance_sec: float = Query(default=1.0, ge=0, le=10),
    db: Session = Depends(get_db),
):
    ids = [e.strip() for e in experiments.split(",") if e.strip()]
    if not ids or len(ids) > 10:
        raise HTTPException(400, "실험 ID를 1~10개 지정하세요")
    return evaluation.compare(
        db, ids, split=None if split == "all" else split, iou_threshold=iou, tolerance_sec=tolerance_sec,
    )
