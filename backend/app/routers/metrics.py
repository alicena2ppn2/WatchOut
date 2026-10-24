from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AnalysisJob
from app.services import metrics

router = APIRouter(tags=["metrics"])


@router.get("/analysis-jobs/{job_id}/metrics")
def get_job_metrics(job_id: str, db: Session = Depends(get_db)):
    """작업 1건의 처리 시간·단계별 시간·재분석 횟수·사건 수·호출량."""
    job = db.get(AnalysisJob, job_id)
    if job is None:
        raise HTTPException(404, "분석 작업을 찾을 수 없습니다")
    return metrics.job_metrics(db, job)


@router.get("/metrics/summary")
def get_metrics_summary(include_mock: bool = True, db: Session = Depends(get_db)):
    """전체 작업·리포트의 성공률, 처리 시간 통계, 호출량·비용 합계."""
    return metrics.summary(db, include_mock=include_mock)
