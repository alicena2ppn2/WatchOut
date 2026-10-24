from pathlib import Path

from sqlalchemy import inspect, text

from app.db import engine
from app.services import storage
from tests.conftest import upload
from tests.helpers import NORMAL, SUSPICIOUS, make_job, seed_results

ERD_TABLES = {
    "videos", "analysis_jobs", "events", "evidence_frames", "event_decisions",
    "reports", "documents", "document_chunks", "report_sources", "execution_logs",
}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_migration_creates_erd_tables_and_enables_fk():
    tables = set(inspect(engine).get_table_names())
    assert ERD_TABLES <= tables
    assert "alembic_version" in tables
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_upload_computes_duration_and_lists(client, sample_video):
    r = upload(client, sample_video, recorded_at="2026-10-24T01:00:00+09:00")
    assert r.status_code == 201, r.text
    v = r.json()
    assert abs(v["duration_sec"] - 3.0) < 0.2
    assert v["recorded_at"] == "2026-10-23T16:00:00.000Z"
    assert v["created_at"].endswith("Z")
    assert len(v["id"]) == 36  # UUID

    assert client.get(f"/videos/{v['id']}").json()["id"] == v["id"]
    assert [x["id"] for x in client.get("/videos").json()] == [v["id"]]


def test_upload_rejects_naive_recorded_at(client, sample_video):
    r = upload(client, sample_video, recorded_at="2026-10-24T01:00:00")
    assert r.status_code == 422


def test_upload_rejects_bad_extension(client, tmp_path):
    p = tmp_path / "note.txt"
    p.write_text("x")
    assert upload(client, p).status_code == 400


def test_upload_rejects_unreadable_video_and_cleans_file(client, tmp_path):
    p = tmp_path / "broken.mp4"
    p.write_bytes(b"not a video" * 100)
    videos_dir = storage.root() / "videos"
    before = set(videos_dir.glob("*")) if videos_dir.exists() else set()
    r = upload(client, p)
    assert r.status_code == 400
    assert set(videos_dir.glob("*")) == before


def test_get_missing_video_404(client):
    assert client.get("/videos/nope").status_code == 404


def test_job_for_missing_video_404(client):
    assert client.post("/analysis-jobs", json={"video_id": "nope"}).status_code == 404


def test_pipeline_failure_marks_job_failed(client, sample_video, monkeypatch):
    import app.services.pipeline as pipeline

    def boom(*_a, **_k):
        raise RuntimeError("VLM 호출 실패")

    monkeypatch.setattr(pipeline, "save_vlm_results", boom)
    job_id = make_job(client, sample_video)
    job = client.get(f"/analysis-jobs/{job_id}").json()
    assert job["status"] == "FAILED"
    assert job["stage"] == "ANALYZING"
    assert "VLM 호출 실패" in job["error_message"]
    logs = client.get(f"/analysis-jobs/{job_id}/logs").json()
    assert logs[-1]["stage"] == "ANALYZING" and logs[-1]["status"] == "FAILED"


def test_delete_video_cascades_rows_and_files(client, sample_video, db):
    job_id = make_job(client, sample_video)
    [event_id, _] = seed_results(db, job_id, [SUSPICIOUS, NORMAL])
    d = client.post(f"/events/{event_id}/decisions", json={"decision": "APPROVED"}).json()
    client.post(f"/decisions/{d['id']}/reports")

    frame = storage.resolve("frames/f-1.jpg")
    frame.parent.mkdir(parents=True, exist_ok=True)
    frame.write_bytes(b"jpg")

    video_id = client.get(f"/analysis-jobs/{job_id}").json()["video_id"]
    video_file = next((storage.root() / "videos").glob(f"{video_id}.*"))
    assert client.delete(f"/videos/{video_id}").status_code == 204

    with engine.connect() as conn:
        for table in ["videos", "analysis_jobs", "events", "evidence_frames",
                      "event_decisions", "reports", "execution_logs"]:
            assert conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() == 0, table
    assert not Path(video_file).exists()
    assert not frame.exists()
