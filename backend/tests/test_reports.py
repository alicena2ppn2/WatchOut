from app.models import EventDecision
from app.services.pipeline import run_report
from app.services.review import create_report
from tests.helpers import SUSPICIOUS, make_job, seed_results


def _event(client, sample_video, db) -> str:
    job_id = make_job(client, sample_video)
    [event_id] = seed_results(db, job_id, [SUSPICIOUS])
    return event_id


def test_decision_history_and_review_status(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    a = client.post(f"/events/{event_id}/decisions", json={"decision": "APPROVED", "note": "확인함"})
    assert a.status_code == 201
    r = client.post(f"/events/{event_id}/decisions", json={"decision": "REJECTED"})
    assert r.json()["id"] > a.json()["id"]

    history = client.get(f"/events/{event_id}/decisions").json()
    assert [h["decision"] for h in history] == ["APPROVED", "REJECTED"]

    detail = client.get(f"/events/{event_id}").json()
    assert detail["review_status"] == "REJECTED"
    assert detail["latest_decision"]["id"] == r.json()["id"]
    # 점주 결정은 verification_status를 바꾸지 않는다
    assert detail["verification_status"] == "PENDING"


def test_invalid_decision_value_422(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    assert client.post(f"/events/{event_id}/decisions", json={"decision": "MAYBE"}).status_code == 422


def test_report_for_latest_approval(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    d = client.post(f"/events/{event_id}/decisions", json={"decision": "APPROVED"}).json()

    r = client.post(f"/decisions/{d['id']}/reports")
    assert r.status_code == 202
    assert r.json()["status"] == "QUEUED"

    report = client.get(f"/reports/{r.json()['id']}").json()
    assert report["status"] == "SUCCEEDED"
    assert report["event_id"] == event_id
    assert report["is_mock"] is True
    assert report["guidance_status"] == "NOT_FOUND"  # 문서가 없어 mock 검색 결과 없음
    assert report["sources"] == []
    assert report["content"]["guidance"] == []
    content = report["content"]
    assert content["uncertain_points"] == SUSPICIOUS["uncertain_points"]
    assert content["evidence_frame_ids"] == ["f-1", "f-2"]

    logs = client.get(f"/reports/{report['id']}/logs").json()
    assert [(log["stage"], log["status"], log["event_id"]) for log in logs] == [
        ("RETRIEVAL", "SUCCEEDED", event_id), ("REPORT", "SUCCEEDED", event_id),
    ]

    # 여러 번 생성하면 새 리포트 행
    client.post(f"/decisions/{d['id']}/reports")
    assert len(client.get(f"/decisions/{d['id']}/reports").json()) == 2


def test_report_rejected_decision_409(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    d = client.post(f"/events/{event_id}/decisions", json={"decision": "REJECTED"}).json()
    assert client.post(f"/decisions/{d['id']}/reports").status_code == 409


def test_report_stale_approval_409(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    old = client.post(f"/events/{event_id}/decisions", json={"decision": "APPROVED"}).json()
    client.post(f"/events/{event_id}/decisions", json={"decision": "REJECTED"})
    assert client.post(f"/decisions/{old['id']}/reports").status_code == 409


def test_report_fails_if_decision_superseded_before_completion(client, sample_video, db):
    event_id = _event(client, sample_video, db)
    d = client.post(f"/events/{event_id}/decisions", json={"decision": "APPROVED"}).json()

    report = create_report(db, db.get(EventDecision, d["id"]))
    db.commit()
    client.post(f"/events/{event_id}/decisions", json={"decision": "REJECTED"})

    run_report(report.id)
    out = client.get(f"/reports/{report.id}").json()
    assert out["status"] == "FAILED"
    assert "새 결정" in out["error_message"]


def test_missing_decision_and_report_404(client):
    assert client.post("/decisions/999/reports").status_code == 404
    assert client.get("/reports/nope").status_code == 404
