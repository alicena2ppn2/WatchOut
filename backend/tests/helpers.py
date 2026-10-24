"""분석 결과가 있는 상태를 만드는 헬퍼 (실제 VLM 대신 고정 결과 사용)"""
from app.models import AnalysisJob
from app.schemas import Preprocessing, VlmSegmentResult
from app.services.results import save_vlm_results
from app.utils import dumps

from tests.conftest import upload

PREPROCESSING = Preprocessing.model_validate(
    {
        "segments": [
            {"segment_id": "seg-1", "start_sec": 0.0, "end_sec": 1.5},
            {"segment_id": "seg-2", "start_sec": 1.5, "end_sec": 3.0},
        ],
        "frames": [
            {"frame_id": "f-1", "segment_id": "seg-1", "timestamp_sec": 0.5, "storage_key": "frames/f-1.jpg"},
            {"frame_id": "f-2", "segment_id": "seg-1", "timestamp_sec": 1.0, "storage_key": "frames/f-2.jpg"},
            {"frame_id": "f-3", "segment_id": "seg-2", "timestamp_sec": 2.0, "storage_key": "frames/f-3.jpg"},
        ],
        "dwell_sec_by_track": {"track-1": 2.5},
    }
)

SUSPICIOUS = {
    "segment_id": "seg-1",
    "start_sec": 0.2,
    "end_sec": 1.4,
    "event_type": "unpaid_exit",
    "summary": "상품을 들고 결제 없이 출입문으로 이동",
    "claims": [
        {"claim_id": "c1", "text": "상품을 집어 가방에 넣음", "frame_ids": ["f-1", "f-2"]},
        {"claim_id": "c2", "text": "출입문 쪽으로 이동", "frame_ids": ["f-2"]},
    ],
    "confidence": "high",
    "people_count": 1,
    "uncertain_points": ["결제 단말 화면이 가려져 결제 여부 확인 불가"],
    "frame_descriptions": {"f-1": "진열대 앞"},
}

NORMAL = {
    "segment_id": "seg-2",
    "start_sec": 1.5,
    "end_sec": 3.0,
    "event_type": "normal",
    "summary": "특이사항 없음",
    "claims": [],
    "confidence": "medium",
    "people_count": 0,
    "uncertain_points": [],
}


def make_job(client, sample_video, mock: dict | None = None) -> str:
    """분석 작업 생성. 기본은 사건이 생기지 않는 mock(vlm=empty) — seed_results로 결과를 직접 넣을 때 사용."""
    video = upload(client, sample_video).json()
    config = {"mock": mock if mock is not None else {"vlm": "empty"}}
    r = client.post("/analysis-jobs", json={"video_id": video["id"], "config": config})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def seed_results(db, job_id: str, results: list[dict]) -> list[str]:
    job = db.get(AnalysisJob, job_id)
    job.preprocessing_json = dumps(PREPROCESSING.model_dump())
    events = save_vlm_results(db, job, [VlmSegmentResult.model_validate(r) for r in results])
    db.commit()
    return [e.id for e in events]
