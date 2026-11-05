"""맥 일괄 추론 결과 가져오기 → 채점"""
import json

import pytest

from app.ai.mock import MockVerifier
from app.models import AnalysisJob, Event, Video
from app.schemas import VlmOutputItem
from app.scripts import import_vlm_results
from app.services.vlm_import import (
    ImportOptions,
    VlmInputError,
    import_results,
    preprocessing_from_vlm_input,
)


def _input(vid, group="abnormal", cls="smoking", segments=None):
    item = {
        "video_id": vid, "source_class": cls, "dataset_group": group,
        "frames": [{"frame_id": f"f_{i:04d}", "timestamp_sec": i * 4,
                    "frame_path": f"/Volumes/SSD/WatchOut_dataset/frames/{vid}/frame_{i:04d}.jpg"}
                   for i in range(16)],
    }
    if segments:
        item["segments"] = segments
    return item


def _event(vid, etype="smoking", start=12.0, end=31.0, frames=("f_0003", "f_0005"), seg="vid_seg02"):
    return {
        "video_id": vid, "segment_id": seg, "start_sec": start, "end_sec": end, "event_type": etype,
        "summary": "남성 1명이 매장 안에서 담배를 피움",
        "claims": [{"claim_id": "c1", "text": "담배를 입에 묾", "frame_ids": list(frames)}],
        "people_count": 1, "confidence": "high", "uncertain_points": [],
    }


def test_preprocessing_from_vlm_input():
    pre, duration = preprocessing_from_vlm_input(_input("A1"), frames_root="/Volumes/SSD/WatchOut_dataset")
    assert duration == 61.0
    assert [(s.segment_id, s.start_sec, s.end_sec, s.source) for s in pre.segments] == [("A1_full", 0, 61, "uniform")]
    assert len(pre.frames) == 16 and pre.frames[3].timestamp_sec == 12
    assert pre.frames[0].storage_key == "dataset/frames/A1/frame_0000.jpg"

    # XML 후보 구간: 구간 밖 프레임은 제외
    pre, _ = preprocessing_from_vlm_input(_input("A1", segments=[{"segment_id": "s1", "start_sec": 10, "end_sec": 30}]))
    assert pre.segments[0].source == "xml"
    assert [f.timestamp_sec for f in pre.frames] == [12, 16, 20, 24, 28]

    with pytest.raises(VlmInputError):
        preprocessing_from_vlm_input({"video_id": "x", "frames": []})


def test_vlm_output_time_fields():
    base = _event("A1")
    assert VlmOutputItem.model_validate(base).start_sec == 12.0
    legacy = {k: v for k, v in base.items() if k not in ("start_sec", "end_sec")} | {"start_time": 1, "end_time": 2}
    assert VlmOutputItem.model_validate(legacy).start_time == 1
    for bad in (base | {"start_time": 1, "end_time": 2}, {k: v for k, v in base.items() if k != "end_sec"}):
        with pytest.raises(ValueError):
            VlmOutputItem.model_validate(bad)


def test_import_then_evaluate(client, db):
    inputs = [_input("A1"), _input("N1", group="normal", cls="normal"), _input("A2"), _input("X9")]
    outputs = [
        _event("A1"),                                                    # 객체 그대로 (정답)
        {"video_id": "N1", "raw_text": "[]", "usage": {"input_tokens": 900, "output_tokens": 10},
         "latency_sec": 4.2, "model_version": "qwen3-vl-8b"},           # 감싼 형식, 이상 없음
        {"video_id": "A2", "output": [_event("A2", etype="abandonment", start=40, end=55,
                                             frames=("f_0010",))]},     # 유형 틀림
        {"video_id": "Z0", "raw_text": "[]"},                            # 입력에 없는 영상
    ]
    s = import_results(db, inputs, outputs, ImportOptions(experiment_id="B0", prompt_version="basic",
                                                          source="AI-Hub 238"))
    assert (s["succeeded"], s["failed"], s["skipped_no_output"]) == (3, 0, 1)
    assert s["unknown_output_videos"] == ["Z0"]

    a1 = db.query(Video).filter_by(dataset_video_id="A1").one()
    assert a1.source == "AI-Hub 238" and a1.duration_sec == 61.0
    job = db.query(AnalysisJob).filter_by(video_id=a1.id).one()
    assert job.status == "SUCCEEDED" and job.experiment_id == "B0"
    [event] = db.query(Event).filter_by(analysis_job_id=job.id).all()
    assert (event.start_sec, event.end_sec, event.segment_id) == (12.0, 31.0, "A1_full")
    assert [f.frame_id for f in event.evidence_frames] == ["f_0003", "f_0005"]
    assert event.verification_status == "PENDING" and "검증 미실행" in event.verification_reason

    out = client.get(f"/analysis-jobs/{job.id}").json()
    assert out["is_mock"] is False
    n1_job = db.query(AnalysisJob).join(Video).filter(Video.dataset_video_id == "N1").one()
    m = client.get(f"/analysis-jobs/{n1_job.id}/metrics").json()
    assert m["usage"]["input_tokens"] == 900 and m["processing_sec"] == pytest.approx(4.2, abs=0.01)

    # 정답 라벨 → 채점
    client.post("/labels/import", json={"annotator": "subin", "guideline_version": "v1", "videos": [
        {"dataset_video_id": "A1", "split": "test",
         "events": [{"event_type": "smoking", "start_sec": 10, "end_sec": 30}]},
        {"dataset_video_id": "N1", "split": "test", "events": []},
        {"dataset_video_id": "A2", "split": "test",
         "events": [{"event_type": "dumping", "start_sec": 40, "end_sec": 55}]},
    ]})
    ev = client.get("/evaluation?experiment_id=B0").json()
    assert ev["is_mock"] is False and ev["runs"]["videos_evaluated"] == 3
    assert ev["runs"]["unverified_abnormal_events"] == 2
    assert ev["vlm"]["overall"]["recall"] == 1.0  # 유기 라벨(dumping → abandonment)도 맞음
    assert ev["vlm"]["per_type"]["abandonment"]["tp"] == 1
    assert ev["system"]["overall"]["tp"] == 0  # 검증 전이라 시스템 탐지 없음
    assert ev["vlm"]["overall"]["normal_video_false_positive_rate"] == 0.0


def test_import_failures_are_per_video(db):
    inputs = [_input("A1"), _input("A2"), _input("A3")]
    outputs = [
        {"video_id": "A1", "raw_text": "{broken"},
        _event("A2", frames=("f_0099",)),
        _event("A3"),
    ]
    s = import_results(db, inputs, outputs, ImportOptions(experiment_id="B1"))
    assert (s["succeeded"], s["failed"]) == (1, 2)
    reasons = {f["video_id"]: " ".join(f["errors"]) for f in s["failures"]}
    assert "PARSE_ERROR" in reasons["A1"] and "전처리에서 만든 프레임이 아닙니다" in reasons["A2"]
    failed = db.query(AnalysisJob).join(Video).filter(Video.dataset_video_id == "A1").one()
    assert failed.status == "FAILED" and db.query(Event).filter_by(analysis_job_id=failed.id).count() == 0


def test_candidate_segments_and_mock_verify(db):
    item = _input("A1", segments=[{"segment_id": "A1_seg01", "start_sec": 8, "end_sec": 36}])
    outputs = [_event("A1", seg="A1_seg01"), _event("A1", seg="unknown")]
    s = import_results(db, [item], outputs, ImportOptions(experiment_id="B2", frame_strategy="candidate"))
    assert s["failed"] == 1 and "입력 구간에 없습니다" in s["failures"][0]["errors"][0]

    s = import_results(db, [item], [_event("A1", seg="A1_seg01")],
                       ImportOptions(experiment_id="B2", frame_strategy="candidate", verifier=MockVerifier()))
    assert s["succeeded"] == 1
    event = db.query(Event).join(AnalysisJob).filter(AnalysisJob.status == "SUCCEEDED").one()
    assert event.candidate_source == "xml" and (event.candidate_start_sec, event.candidate_end_sec) == (8, 36)
    assert event.verification_status == "SUPPORTED"


def test_import_script(tmp_path, capsys):
    inp, out = tmp_path / "in.json", tmp_path / "out.jsonl"
    inp.write_text(json.dumps([_input("A1")]), encoding="utf-8")
    out.write_text(json.dumps(_event("A1"), ensure_ascii=False) + "\n", encoding="utf-8")
    s = import_vlm_results.main(["--inputs", str(inp), "--outputs", str(out), "--experiment", "B0"])
    assert s["succeeded"] == 1
    assert '"succeeded": 1' in capsys.readouterr().out
