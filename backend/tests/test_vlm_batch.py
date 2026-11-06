"""맥 배치 추론 스크립트(vlm/batch/run_batch.py) — dummy 백엔드로 15건 리허설"""
import importlib.util
import json
from pathlib import Path

from app.scripts import import_vlm_results
from tests.test_vlm_import import _input

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_batch", ROOT / "vlm" / "batch" / "run_batch.py")
run_batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_batch)
PROMPT = str(ROOT / "vlm" / "batch" / "prompts" / "basic.txt")
CLASSES = ["theft", "damage", "smoking", "dumping", "normal"]


def _inputs(tmp_path, n=15):
    items = []
    for i in range(n):
        cls = CLASSES[i % 5]
        items.append(_input(f"V{i:02d}", group="normal" if cls == "normal" else "abnormal", cls=cls)
                     | {"duration_sec": 64})
    p = tmp_path / "inputs.json"
    p.write_text(json.dumps(items), encoding="utf-8")
    return p, items


def test_prompt_contains_frame_ids_and_duration(tmp_path):
    _, items = _inputs(tmp_path, 1)
    prompt = run_batch.build_prompt(Path(PROMPT).read_text(encoding="utf-8"), items[0], 64)
    assert "f_0000: 0.0초" in prompt and "64.0초" in prompt and '"segment_id": "V00_full"' in prompt
    mapped = run_batch.map_path("/Volumes/SSD/a/b.jpg", [("/Volumes/SSD", "/Users/mac/data")])
    assert mapped == "/Users/mac/data/a/b.jpg"


def test_rehearsal_15_batch_then_import_then_evaluate(client, tmp_path, capsys):
    inp, _ = _inputs(tmp_path)
    out = tmp_path / "vlm_B0.jsonl"
    args = ["--inputs", str(inp), "--prompt", PROMPT, "--prompt-version", "basic", "--experiment", "B0",
            "--out", str(out), "--backend", "dummy"]
    assert run_batch.main(args + ["--limit", "10"]) == {"ok": 10, "invalid": 0, "error": 0}
    # 중단 후 다시 실행 → 끝난 10건은 건너뛰고 나머지 5건만
    assert run_batch.main(args) == {"ok": 5, "invalid": 0, "error": 0}
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 15 and {r["video_id"] for r in lines} == {f"V{i:02d}" for i in range(15)}
    assert all(r["raw_text"] and r["model_version"] == "dummy" and r["latency_sec"] >= 0 for r in lines)

    s = import_vlm_results.main(["--inputs", str(inp), "--outputs", str(out), "--experiment", "B0",
                                 "--prompt-version", "basic"])
    assert s["succeeded"] == 15 and s["duration_sources"] == {"input": 15}

    labels = [{"dataset_video_id": f"V{i:02d}", "split": "dev",
               "events": [] if CLASSES[i % 5] == "normal" else
               [{"event_type": CLASSES[i % 5], "start_sec": 10, "end_sec": 35}]} for i in range(15)]
    r = client.post("/labels/import", json={"annotator": "a", "guideline_version": "v1", "videos": labels})
    assert r.status_code == 200, r.text
    ev = client.get("/evaluation?experiment_id=B0&split=dev").json()
    assert ev["runs"]["videos_evaluated"] == 15 and ev["vlm"]["overall"]["gt"] == 12
    assert ev["vlm"]["overall"]["normal_videos"] == 3
    m = client.get("/metrics/summary").json()
    assert m["jobs"]["total"] == 15 and m["jobs"]["success_rate"] == 1.0


def test_invalid_output_is_retried_and_recorded(tmp_path, monkeypatch):
    inp, _ = _inputs(tmp_path, 2)
    calls = {"n": 0}

    class Flaky(run_batch.DummyBackend):
        model_version = "flaky"

        def generate(self, prompt, images, item):
            calls["n"] += 1
            if item["video_id"] == "V00" and calls["n"] == 1:
                return "분석 결과입니다"  # 첫 시도 형식 오류 → 재시도
            if item["video_id"] == "V01":
                return '[{"video_id": "V01", "segment_id": "x", "start_sec": 1, "end_sec": 2, ' \
                       '"event_type": "vandalism", "summary": "s", "claims": [{"claim_id": "c1", "text": "t", ' \
                       '"frame_ids": ["f_9999"]}], "confidence": "low"}]'  # 없는 frame_id
            return super().generate(prompt, images, item)

    monkeypatch.setitem(run_batch.BACKENDS, "flaky", Flaky)
    out = tmp_path / "o.jsonl"
    counts = run_batch.main(["--inputs", str(inp), "--prompt", PROMPT, "--prompt-version", "p", "--experiment", "X",
                             "--out", str(out), "--backend", "flaky", "--max-retries", "1"])
    assert counts == {"ok": 1, "invalid": 1, "error": 0}
    r0, r1 = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert r0["attempts"] == 2 and r0["status"] == "ok"
    assert r1["attempts"] == 2 and r1["status"] == "invalid" and "f_9999" in r1["errors"][0]
    # invalid는 기본으로 다시 실행하지 않음, --retry-invalid면 다시 실행
    assert run_batch.done_videos(out, retry_invalid=False) == {"V00", "V01"}
    assert run_batch.done_videos(out, retry_invalid=True) == {"V00"}
