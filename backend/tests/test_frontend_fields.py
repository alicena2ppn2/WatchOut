"""프론트 관제 화면용 필드: 주장별 검증 결과, 카메라 이름, 실제 시각"""
from tests.conftest import upload


def test_event_fields_for_console(client, sample_video):
    video = upload(client, sample_video, recorded_at="2026-11-05T10:43:00+09:00",
                   camera_name="2번 카메라 (스낵/음료 매대)").json()
    assert video["camera_name"] == "2번 카메라 (스낵/음료 매대)"
    job = client.post("/analysis-jobs", json={"video_id": video["id"],
                                              "config": {"mock": {"verify": "contradict_then_support"}}}).json()
    event = client.get(f"/analysis-jobs/{job['id']}/events").json()[0]
    assert event["camera_name"] == "2번 카메라 (스낵/음료 매대)"
    assert event["start_at"].startswith("2026-11-05T01:43:00")  # UTC

    detail = client.get(f"/events/{event['id']}").json()
    # 재분석 후 최종 검증 결과가 주장별로 붙는다
    assert [(c["claim_id"], c["verdict"]) for c in detail["claims"]] == [("c1", "SUPPORTED"), ("c2", "SUPPORTED")]
    assert detail["claims"][0]["verdict_reason"]

    # 촬영 시각을 모르면 실제 시각은 null, 카메라 이름은 나중에 수정 가능
    other = upload(client, sample_video).json()
    r = client.patch(f"/videos/{other['id']}", json={"camera_name": "1번 카메라"})
    assert r.json()["camera_name"] == "1번 카메라"
    job = client.post("/analysis-jobs", json={"video_id": other["id"], "config": {"mock": {"verify": "insufficient"}}})
    detail = client.get(f"/events/{client.get(f'/analysis-jobs/{job.json()['id']}/events').json()[0]['id']}").json()
    assert detail["start_at"] is None and detail["camera_name"] == "1번 카메라"
    assert {c["verdict"] for c in detail["claims"]} == {"INSUFFICIENT"}
