"""Exercise real provider wiring with deterministic inference/retrieval substitutes."""
import json
from pathlib import Path

import pytest

from app.ai import local, ollama, rag_adapter, team_final
from app.ai.interfaces import EventForVerification
from app.services import storage
from tests.conftest import upload


@pytest.mark.parametrize("damage", [False, True])
def test_team_demo_flow(client, sample_video, monkeypatch, damage):
    branches, samples = [], []

    def infer(item, prompt, *backend):
        branch = "B5" if prompt == team_final._prompt("B5") else "B4"
        branches.append(branch)
        samples.append(item["frames"])
        assert len(item["frames"]) == 16
        assert all(Path(frame["frame_path"]).is_file() for frame in item["frames"])
        if branch == "B5" or not damage:
            return '{"events":[]}'
        return json.dumps({"events": [{
            "event_type": "damage", "start_time": 0.5, "end_time": 2.0,
            "summary": "진열대 물체를 가격하는 모습", "confidence": "high", "people_count": 1,
            "claims": [{"claim_id": "c1", "text": "물체를 가격함", "frame_ids": ["f_0004"]}],
            "uncertain_points": [],
        }]})

    monkeypatch.setattr(team_final.settings, "vlm_model", "test-model")
    monkeypatch.setattr(local, "_load_model", lambda _: (None, None, None))
    monkeypatch.setattr(team_final.runner, "infer", infer)
    monkeypatch.setattr(local, "generate", lambda *_: json.dumps([
        {"claim_id": "c1", "verdict": "SUPPORTED", "reason": "근거 프레임에 보임"}
    ]))
    monkeypatch.setattr(rag_adapter, "load_retrieve_fn", lambda: lambda _: {
        "status": "ok", "legal_references": [], "warnings": [],
        "procedure_references": [
            {"section": "초동 대응", "text": "현장 상황을 확인합니다."},
            {"section": "기록 보존", "text": "관련 기록을 보존합니다."},
        ],
    })
    video = upload(client, sample_video)
    assert video.status_code == 201, video.text
    created = client.post("/analysis-jobs", json={"video_id": video.json()["id"], "config": {"provider": "mlx+rag"}})
    assert created.status_code == 202, created.text
    job_id = created.json()["id"]
    job = client.get(f"/analysis-jobs/{job_id}").json()
    assert job["status"] == "SUCCEEDED", job
    assert branches == ["B5", "B4"]
    assert samples[0] == samples[1]
    assert len(job["preprocessing"]["frames"]) == 16
    assert job["preprocessing"]["frames"][4]["source_frame_index"] is not None
    events = client.get(f"/analysis-jobs/{job_id}/events").json()
    if not damage:
        assert events == []
        return
    assert [event["event_type"] for event in events] == ["vandalism"]
    detail = client.get(f"/events/{events[0]['id']}").json()
    assert detail["claims"][0]["verdict"] == "SUPPORTED"
    assert client.get(detail["evidence_frames"][0]["image_url"]).status_code == 200
    approved = client.post(f"/events/{detail['id']}/decisions", json={"decision": "APPROVED"})
    assert approved.status_code == 201, approved.text
    report = client.get(f"/events/{detail['id']}/report").json()
    assert report["status"] == "SUCCEEDED", report
    assert len(report["sources"]) == 2


@pytest.mark.parametrize("provider", ["mlx-web-v1+rag", "ollama+rag"])
def test_local_web_flow(client, sample_video, monkeypatch, provider):
    calls = []

    def infer(prompt, frames):
        assert frames and all(storage.resolve(f.storage_key).is_file() for f in frames)
        calls.append(prompt)
        if "독립적으로 검증" in prompt:
            return json.dumps([{"claim_id": "c1", "verdict": "SUPPORTED", "reason": "프레임에서 관찰됨"}])
        ctx = json.loads(prompt.split("입력:\n", 1)[1])
        return json.dumps([{
            "video_id": ctx["video_id"], "segment_id": ctx["segment_id"],
            "start_sec": ctx["start_sec"], "end_sec": ctx["end_sec"],
            "event_type": "smoking", "summary": "손에 든 물체를 입에 가져감",
            "claims": [{"claim_id": "c1", "text": "손을 입으로 가져감",
                        "frame_ids": [frames[0].frame_id]}],
            "people_count": 1, "confidence": "low", "uncertain_points": ["물체 식별 불가"],
        }])

    monkeypatch.setattr(local, "generate", infer)
    monkeypatch.setattr(ollama, "generate", infer)
    monkeypatch.setattr(rag_adapter, "load_retrieve_fn", lambda: lambda segment: {
        "status": "ok", "legal_references": [], "warnings": [],
        "procedure_references": [{"section": "접수", "text": "원본 영상을 보존하고 사실을 확인합니다."}],
    })
    video = upload(client, sample_video).json()
    created = client.post("/analysis-jobs", json={"video_id": video["id"], "config": {
        "provider": provider, "segment_count": 1, "num_frames": 3,
    }})
    assert created.status_code == 202, created.text
    job_id = created.json()["id"]
    job = client.get(f"/analysis-jobs/{job_id}").json()
    assert job["status"] == "SUCCEEDED", job
    assert job["is_mock"] is False
    assert len(job["preprocessing"]["frames"]) == 3
    assert client.get("/analysis-jobs?limit=1").json()[0]["id"] == job_id
    assert client.get("/analysis-jobs?limit=0").status_code == 422
    events = client.get(f"/analysis-jobs/{job_id}/events").json()
    detail = client.get(f"/events/{events[0]['id']}").json()
    assert detail["claims"][0]["verdict"] == "SUPPORTED"
    assert detail["review_status"] == "PENDING_REVIEW"
    assert client.get(detail["evidence_frames"][0]["image_url"]).status_code == 200
    approved = client.post(f"/events/{detail['id']}/decisions", json={"decision": "APPROVED"})
    assert approved.status_code == 201
    report = client.get(f"/events/{detail['id']}/report").json()
    assert report["status"] == "SUCCEEDED", report
    assert report["is_mock"] is False
    assert report["guidance_status"] == "AVAILABLE"
    assert report["sources"][0]["cited"] is True
    assert len(calls) == 2


@pytest.mark.parametrize("response", ["[]", "{}", "not JSON", '[{"claim_id":"wrong"}]',
                                      '[{"claim_id":"c1","verdict":"SUPPORTED","reason":""}]'])
def test_verifier_rejects_incomplete_response(monkeypatch, response):
    monkeypatch.setattr(local, "generate", lambda *_: response)
    event = EventForVerification("e", "smoking", "s", 0, 1,
                                 [{"claim_id": "c1", "text": "claim", "frame_ids": ["f"]}], [], [])
    with pytest.raises(ValueError):
        local.MlxVerifier().verify(event, 1, {})


def test_inference_error_is_visible(client, sample_video, monkeypatch):
    def fail(*_):
        raise RuntimeError("model unavailable")
    monkeypatch.setattr(local, "generate", fail)
    video = upload(client, sample_video).json()
    created = client.post("/analysis-jobs", json={"video_id": video["id"],
                                                "config": {"provider": "mlx-web-v1+rag"}})
    job = client.get(f"/analysis-jobs/{created.json()['id']}").json()
    assert job["status"] == "FAILED"
    assert "model unavailable" in job["error_message"]
    assert client.get(f"/analysis-jobs/{job['id']}/events").json() == []
