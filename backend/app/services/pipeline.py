"""분석 파이프라인 실행기

지금은 단계별 상태만 바꾸는 자리표시자다.
각 단계 함수는 vlm/ · rag/ 모듈이 준비되면 실제 호출로 교체한다.
입출력 형식은 AI 모듈 연결 규격 확정 후 맞춘다.
"""
from datetime import datetime

from app.db import SessionLocal
from app.models import AnalysisJob, JobStatus

STEPS = [
    (JobStatus.PREPROCESSING, 20),  # vlm/: 구간 선정
    (JobStatus.ANALYZING, 50),      # vlm/: Video VLM 분석
    (JobStatus.VERIFYING, 70),      # rag/: 근거 검증
    (JobStatus.RETRIEVING, 90),     # rag/: 대응 문서 검색
]


def run_pipeline(job_id: int) -> None:
    db = SessionLocal()
    job = db.get(AnalysisJob, job_id)
    if job is None:
        db.close()
        return
    try:
        for status, progress in STEPS:
            job.status = status
            job.progress = progress
            db.commit()
            # TODO: 단계별 모듈 호출

        job.status = JobStatus.COMPLETED
        job.progress = 100
    except Exception as e:  # noqa: BLE001
        job.status = JobStatus.FAILED
        job.error_message = str(e)
    finally:
        job.finished_at = datetime.utcnow()
        db.commit()
        db.close()
