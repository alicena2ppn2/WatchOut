"""Exercise real provider wiring with deterministic inference/retrieval substitutes."""
import json

import pytest

from app.ai import local, ollama, rag_adapter
from app.ai.interfaces import EventForVerification
from app.services import storage
from tests.conftest import upload


@pytest.mark.parametrize("provider", ["mlx+rag", "ollama+rag"])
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
                                                "config": {"provider": "mlx+rag"}})
    job = client.get(f"/analysis-jobs/{created.json()['id']}").json()
    assert job["status"] == "FAILED"
    assert "model unavailable" in job["error_message"]
    assert client.get(f"/analysis-jobs/{job['id']}/events").json() == []
