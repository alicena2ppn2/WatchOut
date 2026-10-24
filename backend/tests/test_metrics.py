"""평가 지표: 작업별·단계별 처리 시간, 성공률, 호출량·비용 집계"""
import csv
import sys

from app.models import ExecutionLog
from app.scripts import export_metrics
from tests.conftest import upload


def _job(client, sample_video, mock=None) -> str:
    video = upload(client, sample_video).json()
    body = {"video_id": video["id"], "config": {"mock": mock} if mock else {}}
    return client.post("/analysis-jobs", json=body).json()["id"]


def test_job_metrics(client, sample_video):
    job_id = _job(client, sample_video, mock={"verify": "contradict_then_support"})
    m = client.get(f"/analysis-jobs/{job_id}/metrics").json()
    assert m["status"] == "SUCCEEDED" and m["is_mock"] is True
    assert m["processing_sec"] >= 0 and m["queue_wait_sec"] >= 0
    assert {"PREPROCESSING", "ANALYZING", "VERIFYING"} <= set(m["stages"])
    assert m["reanalysis_count"] >= 1
    assert m["events"]["total"] == sum(m["events"]["by_type"].values()) > 0
    # mock은 비용을 기록하지 않는다 → 0이 아니라 null
    assert m["usage"]["cost"] is None and m["usage"]["input_tokens"] is None
    assert m["usage"]["logs_with_usage"] == 0


def test_job_metrics_404(client):
    assert client.get("/analysis-jobs/nope/metrics").status_code == 404


def test_summary_success_rate_and_reports(client, sample_video):
    ok = _job(client, sample_video)
    _job(client, sample_video, mock={"vlm": "invalid_json"})

    event = client.get(f"/analysis-jobs/{ok}/events").json()[0]
    client.post(f"/events/{event['id']}/decisions", json={"decision": "APPROVED"})

    s = client.get("/metrics/summary").json()
    assert s["jobs"]["total"] == 2 and s["jobs"]["mock"] == 2
    assert s["jobs"]["by_status"] == {"SUCCEEDED": 1, "FAILED": 1}
    assert s["jobs"]["success_rate"] == 0.5
    assert s["jobs"]["processing_sec"]["count"] == 1
    assert "PREPROCESSING" in s["jobs"]["stage_sec"]
    assert s["reports"]["total"] == 1 and s["reports"]["success_rate"] == 1.0
    assert s["usage"]["cost"] is None

    # mock 제외 시 집계 대상 없음
    empty = client.get("/metrics/summary?include_mock=false").json()
    assert empty["jobs"]["total"] == 0 and empty["jobs"]["success_rate"] is None


def test_recorded_usage_is_summed(client, sample_video, db):
    job_id = _job(client, sample_video)
    logs = db.query(ExecutionLog).filter_by(analysis_job_id=job_id).all()
    logs[0].input_tokens, logs[0].output_tokens, logs[0].cost, logs[0].currency = 100, 20, 0.0015, "USD"
    logs[1].cost, logs[1].currency = 0.0005, "USD"
    db.commit()
    u = client.get(f"/analysis-jobs/{job_id}/metrics").json()["usage"]
    assert u == {"input_tokens": 100, "output_tokens": 20, "cost": 0.002, "currency": "USD", "logs_with_usage": 2}


def test_export_script_writes_csv(client, sample_video, tmp_path, monkeypatch, capsys):
    _job(client, sample_video)
    out = tmp_path / "jobs.csv"
    monkeypatch.setattr(sys, "argv", ["export_metrics", "--csv", str(out)])
    export_metrics.main()
    assert '"success_rate": 1.0' in capsys.readouterr().out
    with open(out, encoding="utf-8-sig") as f:
        [row] = list(csv.DictReader(f))
    assert row["status"] == "SUCCEEDED" and row["is_mock"] == "True"
    assert row["cost"] == "" and float(row["preprocessing_sec"]) >= 0
