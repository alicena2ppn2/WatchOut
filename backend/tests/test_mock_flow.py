"""mock 기반 전체 흐름: 업로드 → mock 분석 → 사건·근거 조회 → 승인 → mock 리포트 (외부 AI 호출 없음)"""
import pytest

from app.config import settings
from app.scripts import seed_mock_documents
from app.services import storage
from tests.conftest import upload


def _run(client, sample_video, mock=None, segment_count=None):
    video = upload(client, sample_video).json()
    config = {}
    if mock is not None:
        config["mock"] = mock
    if segment_count is not None:
        config["segment_count"] = segment_count
    r = client.post("/analysis-jobs", json={"video_id": video["id"], "config": config})
    assert r.status_code == 202, r.text
    return video, client.get(f"/analysis-jobs/{r.json()['id']}").json()


def _events(client, job_id, include_normal=False):
    q = "?include_normal=true" if include_normal else ""
    return client.get(f"/analysis-jobs/{job_id}/events{q}").json()


def test_full_mock_flow(client, sample_video):
    video, job = _run(client, sample_video)
    assert job["status"] == "SUCCEEDED", job
    assert job["is_mock"] is True
    pre = job["preprocessing"]
    assert pre["generator"] == "mock-preprocessor"
    assert len(pre["segments"]) == 3 and len(pre["frames"]) == 6
    assert pre["dwell_sec_by_track"] == {}  # mock은 체류 계산 안 함
    for f in pre["frames"]:
        assert storage.resolve(f["storage_key"]).is_file()  # 근거 이미지는 실제로 존재하는 파일

    # 의심 사건 목록(normal 제외)과 전체 결과
    events = _events(client, job["id"])
    assert [e["event_type"] for e in events] == ["unpaid_exit", "unclear"]
    assert all(e["is_mock"] and e["summary"].startswith("[MOCK]") for e in events)
    assert [e["event_type"] for e in _events(client, job["id"], True)] == ["unpaid_exit", "normal", "unclear"]

    # 시간: mock은 구간 기준 초로 내고 → 원본 기준 초로 변환되어 저장
    seg1 = pre["segments"][0]
    unpaid = events[0]
    span = seg1["end_sec"] - seg1["start_sec"]
    assert unpaid["start_sec"] == pytest.approx(seg1["start_sec"] + span * 0.1, abs=1e-3)
    seg3 = pre["segments"][2]
    assert events[1]["start_sec"] >= seg3["start_sec"]  # 3번째 구간 결과가 원본 기준으로 옮겨짐

    # 검증 결과: 지지 / 판단 불가 / normal은 검증 안 함
    detail = client.get(f"/events/{unpaid['id']}").json()
    assert detail["verification_status"] == "SUPPORTED"
    assert detail["confidence"] == "high"
    assert detail["review_status"] == "PENDING_REVIEW"  # high여도 자동 승인 없음
    assert [c["claim_id"] for c in detail["claims"]] == ["c1", "c2"]
    assert client.get(f"/events/{events[1]['id']}").json()["verification_status"] == "INSUFFICIENT"
    normal = [e for e in _events(client, job["id"], True) if e["event_type"] == "normal"][0]
    normal_detail = client.get(f"/events/{normal['id']}").json()
    assert normal_detail["verification_status"] == "PENDING"
    assert "검증 대상 아님" in normal_detail["verification_reason"]

    # 근거 프레임 이미지·원본 영상
    frame = detail["evidence_frames"][0]
    img = client.get(frame["image_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert img.content[:2] == b"\xff\xd8"
    vid = client.get(video["file_url"])
    assert vid.status_code == 200 and vid.headers["content-type"] == "video/mp4"
    part = client.get(video["file_url"], headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100

    # 로그: 단계별 시간 기록, mock 비용·토큰은 기록하지 않음
    logs = client.get(f"/analysis-jobs/{job['id']}/logs").json()
    stages = [log["stage"] for log in logs]
    assert stages[:2] == ["PREPROCESSING", "ANALYZING"] and stages.count("VERIFYING") == 2
    assert all(log["started_at"] and log["finished_at"] for log in logs)
    assert all(log["input_tokens"] is None and log["cost"] is None for log in logs)
    claim_log = next(log for log in logs if log["stage"] == "VERIFYING" and log["event_id"] == unpaid["id"])
    assert {c["claim_id"] for c in claim_log["result"]["claims"]} == {"c1", "c2"}

    # 승인 → mock 리포트 (문서가 없으면 NOT_FOUND)
    d = client.post(f"/events/{unpaid['id']}/decisions", json={"decision": "APPROVED"}).json()
    rep = client.get(f"/reports/{client.post(f'/decisions/{d['id']}/reports').json()['id']}").json()
    assert rep["status"] == "SUCCEEDED" and rep["guidance_status"] == "NOT_FOUND"
    assert rep["content"]["guidance"] == [] and rep["content"]["is_mock"] is True

    # mock 문서를 넣으면 근거 인용이 있는 안내 생성
    seed_mock_documents.main()
    seed_mock_documents.main()  # 두 번 실행해도 중복 없음
    rep = client.get(f"/reports/{client.post(f'/decisions/{d['id']}/reports').json()['id']}").json()
    assert rep["status"] == "SUCCEEDED" and rep["guidance_status"] == "AVAILABLE"
    cited_ids = {s["id"] for s in rep["sources"] if s["cited"]}
    assert cited_ids
    for g in rep["content"]["guidance"]:
        assert g["text"].startswith("[MOCK]")
        assert set(g["citation_ids"]) <= cited_ids
    assert rep["content"]["uncertain_points"] == detail["uncertain_points"]


def test_rejected_event_cannot_get_report(client, sample_video):
    _, job = _run(client, sample_video)
    event = _events(client, job["id"])[0]
    d = client.post(f"/events/{event['id']}/decisions", json={"decision": "REJECTED"}).json()
    r = client.post(f"/decisions/{d['id']}/reports")
    assert r.status_code == 409
    assert client.get(f"/decisions/{d['id']}/reports").json() == []


def test_empty_vlm_result_is_success(client, sample_video):
    _, job = _run(client, sample_video, mock={"vlm": "empty"})
    assert job["status"] == "SUCCEEDED"
    assert _events(client, job["id"], True) == []
    analyzing = next(log for log in client.get(f"/analysis-jobs/{job['id']}/logs").json() if log["stage"] == "ANALYZING")
    assert {s["status"] for s in analyzing["result"]["segments"]} == {"EMPTY"}


@pytest.mark.parametrize(
    "mode, message",
    [
        ("invalid_json", "PARSE_ERROR"),
        ("bad_schema", "SCHEMA_ERROR"),
        ("unknown_frame", "VLM 결과 검증 실패"),
        ("time_out_of_range", "VLM 결과 검증 실패"),
        ("error", "mock VLM 호출 실패"),
    ],
)
def test_bad_vlm_output_fails_job(client, sample_video, mode, message):
    _, job = _run(client, sample_video, mock={"vlm": mode})
    assert job["status"] == "FAILED"
    assert job["stage"] == "ANALYZING"
    assert message in job["error_message"]
    assert _events(client, job["id"], True) == []  # 일부만 저장되지 않음
    last = client.get(f"/analysis-jobs/{job['id']}/logs").json()[-1]
    assert last["status"] == "FAILED" and last["stage"] == "ANALYZING"


def test_unknown_frame_and_time_details_logged(client, sample_video):
    _, job = _run(client, sample_video, mock={"vlm": "unknown_frame"})
    detail = client.get(f"/analysis-jobs/{job['id']}/logs").json()[-1]["result"]["detail"]
    assert any("전처리에서 만든 프레임이 아닙니다" in e for e in detail["errors"])
    _, job = _run(client, sample_video, mock={"vlm": "time_out_of_range"})
    detail = client.get(f"/analysis-jobs/{job['id']}/logs").json()[-1]["result"]["detail"]
    assert any("영상 길이" in e for e in detail["errors"])


def test_contradiction_triggers_reanalysis(client, sample_video):
    _, job = _run(client, sample_video, mock={"verify": "contradict_then_support"})
    unpaid = _events(client, job["id"])[0]
    detail = client.get(f"/events/{unpaid['id']}").json()
    assert detail["verification_status"] == "SUPPORTED"
    assert detail["summary"].startswith("[MOCK 재분석]")
    stages = [(log["stage"], log["event_id"]) for log in client.get(f"/analysis-jobs/{job['id']}/logs").json()]
    assert ("REANALYZING", unpaid["id"]) in stages


def test_reanalysis_limit(client, sample_video, monkeypatch):
    monkeypatch.setattr(settings, "max_reanalysis_attempts", 2)
    _, job = _run(client, sample_video, mock={"verify": "always_contradict"})
    unpaid = _events(client, job["id"])[0]
    detail = client.get(f"/events/{unpaid['id']}").json()
    assert detail["verification_status"] == "CONTRADICTED"
    assert "재분석 2회 후에도 반박" in detail["verification_reason"]
    logs = client.get(f"/analysis-jobs/{job['id']}/logs").json()
    assert sum(1 for log in logs if log["stage"] == "REANALYZING" and log["event_id"] == unpaid["id"]) == 2


def test_insufficient_scenario(client, sample_video):
    _, job = _run(client, sample_video, mock={"verify": "insufficient"})
    unpaid = _events(client, job["id"])[0]
    assert client.get(f"/events/{unpaid['id']}").json()["verification_status"] == "INSUFFICIENT"


def test_rag_empty_vs_error(client, sample_video):
    seed_mock_documents.main()
    results = {}
    for mode in ("empty", "error"):
        _, job = _run(client, sample_video, mock={"rag": mode})
        event = _events(client, job["id"])[0]
        d = client.post(f"/events/{event['id']}/decisions", json={"decision": "APPROVED"}).json()
        rid = client.post(f"/decisions/{d['id']}/reports").json()["id"]
        results[mode] = (client.get(f"/reports/{rid}").json(), client.get(f"/reports/{rid}/logs").json())

    empty, _ = results["empty"]
    assert empty["status"] == "SUCCEEDED" and empty["guidance_status"] == "NOT_FOUND"
    failed, logs = results["error"]
    assert failed["status"] == "FAILED" and "검색 장애" in failed["error_message"]
    assert failed["sources"] == []
    assert logs[-1]["stage"] == "RETRIEVAL" and logs[-1]["result"]["kind"] == "retrieval_error"


@pytest.mark.parametrize(
    "config",
    [
        {"provider": "gemini"},
        {"mock": {"vlm": "nope"}},
        {"mock": {"unknown": "default"}},
        {"segment_count": 0},
    ],
)
def test_invalid_job_config_400(client, sample_video, config):
    video = upload(client, sample_video).json()
    assert client.post("/analysis-jobs", json={"video_id": video["id"], "config": config}).status_code == 400


def test_evidence_image_404_cases(client, sample_video):
    _, job = _run(client, sample_video)
    event = client.get(f"/events/{_events(client, job['id'])[0]['id']}").json()
    # 이 사건의 근거가 아닌 프레임
    assert client.get(f"/events/{event['id']}/frames/f_03_2/image").status_code == 404
    # 파일이 지워졌으면 근거처럼 내주지 않음
    frame = event["evidence_frames"][0]
    storage.resolve(frame["storage_key"]).unlink()
    assert client.get(frame["image_url"]).status_code == 404
