from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AnalysisJob, Video
from app.schemas import JobCreate, JobOut
from app.services.pipeline import run_pipeline

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=202)
def create_job(body: JobCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    if db.get(Video, body.video_id) is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")

    job = AnalysisJob(video_id=body.video_id)
    db.add(job)
    db.commit()
    db.refresh(job)

    # TODO: 분석이 길어지면 BackgroundTasks → 별도 작업 큐·워커로 교체
    background.add_task(run_pipeline, job.id)
    return job


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(AnalysisJob, job_id)
    if job is None:
        raise HTTPException(404, "분석 작업을 찾을 수 없습니다")
    return job
