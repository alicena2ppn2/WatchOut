"""맥 검증 결과 가져오기"""
import json

from app.models import Event
from app.scripts import import_verifications as script
from app.services.verification_import import import_verifications
from app.services.vlm_import import ImportOptions, import_results
from tests.test_vlm_import import _event, _input


def _two_claims(vid, **kw):
    e = _event(vid, **kw)
    e["claims"] = [{"claim_id": "c1", "text": "담배를 입에 묾", "frame_ids": ["f_0003"]},
                   {"claim_id": "c2", "text": "연기가 보임", "frame_ids": ["f_0005"]}]
    return e


def test_import_verifications(client, db, tmp_path):
    import_results(db, [_input("A1"), _input("A2"), _input("N1")],
                   [_two_claims("A1"), _two_claims("A2", start=40, end=50),
                    {"video_id": "N1", "output": _event("N1", etype="normal")}],
                   ImportOptions(experiment_id="B0"))
    records = [
        {"video_id": "A1", "start_sec": 12.0, "end_sec": 31.0, "model_version": "qwen3-vl-8b", "latency_sec": 2.5,
         "verdicts": [{"claim_id": "c1", "verdict": "SUPPORTED", "reason": "f_0003에 담배"},
                      {"claim_id": "c2", "verdict": "SUPPORTED", "reason": "f_0005에 연기"}]},
        {"video_id": "A2", "start_sec": 40, "end_sec": 50, "event_type": "smoking",
         "verdicts": [{"claim_id": "c1", "verdict": "SUPPORTED", "reason": "-"},
                      {"claim_id": "c2", "verdict": "CONTRADICTED", "reason": "연기 아님"}]},
        {"video_id": "A2", "start_sec": 1, "end_sec": 2, "verdicts": []},                       # 없는 사건
        {"video_id": "A1", "start_sec": 12, "end_sec": 31, "verdicts": [{"claim_id": "c1", "verdict": "OK"}]},
        {"video_id": "N1", "start_sec": 12, "end_sec": 31, "verdicts": []},                     # normal
    ]
    s = import_verifications(db, records, "B0")
    assert (s["applied"], s["not_found"], s["invalid"]) == (2, 1, 2)
    assert s["by_status"] == {"SUPPORTED": 1, "CONTRADICTED": 1}

    a1 = db.query(Event).filter_by(start_sec=12.0, event_type="smoking").first()
    detail = client.get(f"/events/{a1.id}").json()
    assert detail["verification_status"] == "SUPPORTED"
    assert detail["claims"][0]["verdict"] == "SUPPORTED" and detail["claims"][0]["verdict_reason"] == "f_0003에 담배"
    logs = client.get(f"/analysis-jobs/{a1.analysis_job_id}/logs").json()
    v = [log for log in logs if log["stage"] == "VERIFYING"]
    assert v[0]["model_version"] == "qwen3-vl-8b" and v[0]["result"]["is_mock"] is False

    # 다른 실험에는 붙지 않음
    assert import_verifications(db, records[:1], "B1")["not_found"] == 1


def test_verified_events_count_in_system_metrics(client, db, tmp_path):
    import_results(db, [_input("A1")], [_two_claims("A1")], ImportOptions(experiment_id="B0"))
    client.post("/labels/import", json={"annotator": "a", "guideline_version": "v1", "videos": [
        {"dataset_video_id": "A1", "split": "test",
         "events": [{"event_type": "smoking", "start_sec": 10, "end_sec": 30}]}]})
    assert client.get("/evaluation?experiment_id=B0").json()["system"]["overall"]["tp"] == 0
    f = tmp_path / "v.jsonl"
    f.write_text(json.dumps({"video_id": "A1", "start_sec": 12, "end_sec": 31, "verdicts": [
        {"claim_id": "c1", "verdict": "SUPPORTED"}, {"claim_id": "c2", "verdict": "SUPPORTED"}]}), encoding="utf-8")
    assert script.main(["--experiment", "B0", "--file", str(f)])["applied"] == 1
    ev = client.get("/evaluation?experiment_id=B0").json()
    assert ev["system"]["overall"]["tp"] == 1 and ev["runs"]["unverified_abnormal_events"] == 0
