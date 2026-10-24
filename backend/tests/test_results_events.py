import copy

import pytest
from sqlalchemy import func, select

from app.models import AnalysisJob, Event
from app.schemas import VlmSegmentResult
from app.services.results import ResultValidationError, save_vlm_results
from app.utils import dumps
from tests.helpers import NORMAL, PREPROCESSING, SUSPICIOUS, make_job, seed_results


def test_saved_results_and_event_list(client, sample_video, db):
    job_id = make_job(client, sample_video)
    event_id, normal_id = seed_results(db, job_id, [SUSPICIOUS, NORMAL])

    # 기본 목록은 normal 제외, include_normal=true면 전체
    assert [e["id"] for e in client.get(f"/analysis-jobs/{job_id}/events").json()] == [event_id]
    all_ids = [e["id"] for e in client.get(f"/analysis-jobs/{job_id}/events?include_normal=true").json()]
    assert all_ids == [event_id, normal_id]

    detail = client.get(f"/events/{event_id}").json()
    assert detail["verification_status"] == "PENDING"  # high여도 자동 SUPPORTED 아님
    assert detail["review_status"] == "PENDING_REVIEW"
    assert detail["latest_decision"] is None
    assert [c["claim_id"] for c in detail["claims"]] == ["c1", "c2"]
    assert detail["uncertain_points"] == SUSPICIOUS["uncertain_points"]
    # f-2를 두 주장이 써도 근거 행은 하나
    frames = detail["evidence_frames"]
    assert [f["frame_id"] for f in frames] == ["f-1", "f-2"]
    assert frames[0]["description"] == "진열대 앞"
    assert frames[0]["storage_key"] == "frames/f-1.jpg"
    assert frames[0]["timestamp_sec"] == 0.5


def test_get_missing_event_404(client):
    assert client.get("/events/nope").status_code == 404


def _bad(**changes):
    r = copy.deepcopy(SUSPICIOUS)
    r.update(changes)
    return r


@pytest.mark.parametrize(
    "result, message",
    [
        (_bad(segment_id="seg-x"), "등록되지 않은 구간"),
        (_bad(end_sec=99.0), "영상 길이"),
        (_bad(start_sec=1.2, end_sec=1.0), "start_sec"),
        (_bad(claims=[{"claim_id": "c1", "text": "a", "frame_ids": ["f-3"]}]), "이 구간에 전달한 프레임이 아닙니다"),
        (_bad(claims=[{"claim_id": "c1", "text": "a", "frame_ids": ["f-404"]}]), "전처리에서 만든 프레임이 아닙니다"),
        (
            _bad(claims=[
                {"claim_id": "c1", "text": "a", "frame_ids": ["f-1"]},
                {"claim_id": "c1", "text": "b", "frame_ids": ["f-2"]},
            ]),
            "중복",
        ),
        (_bad(frame_descriptions={"f-2": "x"}, claims=[{"claim_id": "c1", "text": "a", "frame_ids": ["f-1"]}]),
         "어떤 claim에서도 사용되지 않습니다"),
    ],
)
def test_invalid_vlm_results_are_rejected_atomically(client, sample_video, db, result, message):
    job_id = make_job(client, sample_video)
    job = db.get(AnalysisJob, job_id)
    job.preprocessing_json = dumps(PREPROCESSING.model_dump())
    db.commit()

    results = [VlmSegmentResult.model_validate(NORMAL), VlmSegmentResult.model_validate(result)]
    with pytest.raises(ResultValidationError) as exc:
        save_vlm_results(db, job, results)
    db.rollback()
    assert message in str(exc.value)
    assert db.scalar(select(func.count()).select_from(Event)) == 0


@pytest.mark.parametrize(
    "field, value",
    [("event_type", "theft"), ("confidence", "very_high"), ("people_count", -1)],
)
def test_vlm_schema_rejects_disallowed_values(field, value):
    with pytest.raises(ValueError):
        VlmSegmentResult.model_validate(_bad(**{field: value}))
