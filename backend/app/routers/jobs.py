from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AnalysisJob, Event, ExecutionLog, Video
from app.schemas import EventOut, ExecutionLogOut, JobCreate, JobOut
from app.serializers import event_out, job_out, log_out
from app.ai.registry import validate_experiment_config, validate_job_config
from app.services.pipeline import DEFAULT_JOB_CONFIG, run_analysis
from app.utils import dumps

router = APIRouter(prefix="/analysis-jobs", tags=["analysis-jobs"])


def _get_job(db: Session, job_id: str) -> AnalysisJob:
    job = db.get(AnalysisJob, job_id)
    if job is None:
        raise HTTPException(404, "분석 작업을 찾을 수 없습니다")
    return job


@router.post("", response_model=JobOut, status_code=202)
def create_job(body: JobCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    video = db.get(Video, body.video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")

    config = {**DEFAULT_JOB_CONFIG, **(body.config or {})}
    try:
        validate_job_config(config)
        validate_experiment_config(config, duration_sec=video.duration_sec)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    job = AnalysisJob(
        video_id=body.video_id, status="QUEUED", config_json=dumps(config),
        experiment_id=config.get("experiment_id"),
    )
    db.add(job)
    db.commit()
    out = job_out(job)

    # TODO: 분석이 길어지면 BackgroundTasks → 별도 작업 큐·워커로 교체
    background.add_task(run_analysis, job.id)
    return out


@router.get("", response_model=list[JobOut])
def list_jobs(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
              db: Session = Depends(get_db)):
    jobs = db.scalars(select(AnalysisJob).order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())
                      .offset(offset).limit(limit)).all()
    return [job_out(job) for job in jobs]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db)):
    return job_out(_get_job(db, job_id))


@router.get("/{job_id}/events", response_model=list[EventOut])
def list_job_events(job_id: str, include_normal: bool = False, db: Session = Depends(get_db)):
    """의심 사건 목록 — 확인 우선순위(priority) 높은 순, 같으면 시작 시점 순.

    기본은 normal 제외, include_normal=true면 전체 구간 결과(평가용).
    priority 산정 기준은 팀 합의 전이라 현재 모든 사건이 0이다.
    """
    _get_job(db, job_id)
    stmt = select(Event).where(Event.analysis_job_id == job_id)
    if not include_normal:
        stmt = stmt.where(Event.event_type != "normal")
    events = db.scalars(stmt.order_by(Event.priority.desc(), Event.start_sec, Event.created_at)).all()
    return [event_out(db, e) for e in events]


@router.get("/{job_id}/logs", response_model=list[ExecutionLogOut])
def list_job_logs(job_id: str, db: Session = Depends(get_db)):
    _get_job(db, job_id)
    logs = db.scalars(
        select(ExecutionLog)
        .where(ExecutionLog.analysis_job_id == job_id)
        .order_by(ExecutionLog.started_at)
    ).all()
    return [log_out(log) for log in logs]
