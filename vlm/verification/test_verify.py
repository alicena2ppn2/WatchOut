"""근거 검증 오프라인 테스트 (모델·GPU 없이).

    python vlm/verification/test_verify.py                      # 로직 + dummy 일괄 실행 + 백엔드 import 호환
    python vlm/verification/test_verify.py --backend <backend 폴더>

백엔드 호환 테스트는 백엔드의 import_results(VLM 결과) -> import_verifications(검증 결과)를 그대로 돌려
run_verify.py 출력이 맥 -> 백엔드 경로에서 버려지지 않는지 본다. 백엔드를 못 찾으면 건너뛴다.
"""
import argparse
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import perturb_claims  # noqa: E402
import run_verify  # noqa: E402
import summarize  # noqa: E402
from verify_core import (  # noqa: E402
    REASON_MISSING,
    REASON_NO_FRAMES,
    REASON_UNKNOWN_FRAMES,
    VERDICTS,
    aggregate_majority,
    aggregate_strict,
    build_prompt,
    extract_events,
    parse_verdicts,
    perturb_claim,
    precheck,
    select_frames,
)

TEMPLATE = (HERE / "prompts" / "verify_v1.txt").read_text(encoding="utf-8")
SUMMARY = "남성이 음료를 집은 뒤 출입문으로 나감"  # 검증 프롬프트에 들어가면 안 되는 값


def make_fixture(tmp: Path, unknown_frame: bool = True) -> tuple[Path, Path, list[dict]]:
    """unknown_frame=False: 백엔드가 받는 데이터만 (백엔드는 모르는 frame_id를 인용한 VLM 결과를 영상째 거부한다)."""
    frames = []
    for i in range(8):
        p = tmp / "frames" / f"f_{i * 5:04d}.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
        frames.append({"frame_id": f"f_{i * 5:04d}", "timestamp_sec": i * 5, "frame_path": str(p)})
    inputs = [{"video_id": "vidA", "source_class": "theft", "dataset_group": "abnormal", "duration_sec": 40.0,
               "frames": frames},
              {"video_id": "vidB", "source_class": "normal", "dataset_group": "normal", "duration_sec": 40.0,
               "frames": frames}]
    event = {"video_id": "vidA", "segment_id": "vidA_full", "start_sec": 10.0, "end_sec": 25.0,
             "event_type": "unpaid_exit", "summary": SUMMARY,
             "claims": [{"claim_id": "c1", "text": "냉장 진열대에서 음료 2개를 집음", "frame_ids": ["f_0010", "f_0015"]},
                        {"claim_id": "c2", "text": "출입문으로 나감", "frame_ids": ["f_0025"]},
                        {"claim_id": "c3", "text": "키오스크 앞에 멈추지 않음", "frame_ids": []},
                        {"claim_id": "c4", "text": "가방에 넣음", "frame_ids": ["f_9999"]}][:4 if unknown_frame else 3],
             "people_count": 1, "confidence": "high", "uncertain_points": ["키오스크가 가려짐"]}
    normal = {**event, "segment_id": "vidA_full", "event_type": "normal", "start_sec": 30.0, "end_sec": 35.0,
              "claims": []}
    records = [
        {"video_id": "vidA", "status": "ok", "raw_text": "```json\n" + json.dumps([event, normal], ensure_ascii=False)
         + "\n```"},
        {"video_id": "vidB", "status": "ok", "raw_text": "[]"},
        {"video_id": "vidC", "status": "invalid", "raw_text": "{"},
    ]
    (tmp / "inputs.json").write_text(json.dumps(inputs, ensure_ascii=False), encoding="utf-8")
    (tmp / "vlm.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records), encoding="utf-8")
    return tmp / "inputs.json", tmp / "vlm.jsonl", frames


class ScriptedModel:
    model_version = "scripted"

    def __init__(self, outputs):
        self.outputs, self.prompts = list(outputs), []

    def generate(self, prompt, images, item):
        self.prompts.append((prompt, images))
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_logic(tmp: Path) -> None:
    _, vlm, frames = make_fixture(tmp)
    recs = run_verify.load_records(vlm)
    events = [e for r in recs for e in extract_events(r)]
    assert len(events) == 1 and events[0]["event_type"] == "unpaid_exit", "normal·[]·invalid 레코드는 제외"
    ev = events[0]
    assert ev["start_sec"] == 10.0 and [c["claim_id"] for c in ev["claims"]] == ["c1", "c2", "c3", "c4"]

    ruled, to_model = precheck(ev["claims"], {f["frame_id"]: f for f in frames})
    assert ruled["c3"]["reason"] == REASON_NO_FRAMES and ruled["c4"]["reason"] == REASON_UNKNOWN_FRAMES
    assert [c["claim_id"] for c in to_model] == ["c1", "c2"]

    shown = select_frames(to_model, frames, context=0)
    assert [f["frame_id"] for f in shown] == ["f_0010", "f_0015", "f_0025"]
    ctx = select_frames(to_model, frames, context=1)
    assert [f["frame_id"] for f in ctx] == ["f_0005", "f_0010", "f_0015", "f_0020", "f_0025", "f_0030"]
    assert [f["role"] for f in ctx] == ["맥락", "근거", "근거", "맥락", "근거", "맥락"]

    prompt = build_prompt(TEMPLATE, to_model, shown)
    assert "1. f_0010: 10.0초 (근거)" in prompt and "3. f_0025: 25.0초 (근거)" in prompt
    assert "- c1: 냉장 진열대에서 음료 2개를 집음 (근거: f_0010, f_0015)" in prompt
    assert SUMMARY not in prompt and "unpaid_exit" not in prompt and "키오스크가 가려짐" not in prompt, "블라인드"
    assert "{frame_list}" not in prompt and "{claims}" not in prompt

    got, errors = parse_verdicts('{"verdicts": [{"claim_id": "c1", "reason": "r", "verdict": "supported"},'
                                 '{"claim_id": "c9", "verdict": "SUPPORTED"}, {"claim_id": "c1", "verdict": "X"}]}',
                                 ["c1", "c2"])
    assert got["c1"]["verdict"] == "SUPPORTED" and "c2" not in got
    assert any("c9" in e for e in errors) and any("판정 없는 주장: c2" in e for e in errors)
    assert parse_verdicts("not json", ["c1"])[1][0].startswith("JSON 파싱 실패")

    v = lambda *xs: [{"verdict": x} for x in xs]  # noqa: E731
    assert aggregate_strict(v("SUPPORTED", "INSUFFICIENT")) == "INSUFFICIENT"
    assert aggregate_majority(v("SUPPORTED", "SUPPORTED", "INSUFFICIENT")) == "SUPPORTED"
    assert aggregate_majority(v("SUPPORTED", "INSUFFICIENT")) == "INSUFFICIENT"  # 과반이어야 함 (절반은 아님)
    assert aggregate_majority(v("SUPPORTED", "SUPPORTED", "CONTRADICTED")) == "CONTRADICTED"
    assert aggregate_strict([]) == aggregate_majority([]) == "INSUFFICIENT"

    # 규칙 결정용 요약: 사건 유형별 strict/majority, majority로 바꾸면 새로 SUPPORTED가 되는 사건 수
    recs = [{"status": "ok", "event_type": "unpaid_exit", "verdicts": [], "preview_strict": "INSUFFICIENT",
             "preview_majority": "SUPPORTED"},
            {"status": "ok", "event_type": "vandalism", "verdicts": [], "preview_strict": "SUPPORTED",
             "preview_majority": "SUPPORTED"}]
    s = summarize.summarize(recs)
    assert s["majority_only_supported"] == 1 and s["context_frames"] == [0]
    assert s["events_by_event_type"]["unpaid_exit"]["strict"]["INSUFFICIENT"]["n"] == 1

    changed, kind = perturb_claim(ev["claims"][0], frames, 10, 25)
    assert kind == "count" and "5개" in changed["text"]
    changed, kind = perturb_claim(ev["claims"][1], frames, 10, 25)
    assert kind == "far_frame" and changed["frame_ids"] == ["f_0000"]  # 구간(10~25초) 밖에서 가장 먼 프레임


def test_verify_event(tmp: Path) -> None:
    _, vlm, frames = make_fixture(tmp)
    ev = extract_events(run_verify.load_records(vlm)[0])[0]

    # 1회차: 형식 오류, 2회차: c1만 판정 -> c2는 INSUFFICIENT로 채움
    model = ScriptedModel(["설명: 잘 모르겠습니다", '{"verdicts": [{"claim_id": "c1", "reason": "f_0010에 음료 2개",'
                                                       ' "verdict": "SUPPORTED"}]}'])
    r = run_verify.verify_event(ev, frames, model, TEMPLATE, context=0, max_retries=1)
    assert r["status"] == "filled" and r["model_calls"] == 2
    assert [(x["claim_id"], x["verdict"], x["source"]) for x in r["verdicts"]] == [
        ("c1", "SUPPORTED", "model"), ("c2", "INSUFFICIENT", "filled"),
        ("c3", "INSUFFICIENT", "rule"), ("c4", "INSUFFICIENT", "rule")]
    assert r["verdicts"][1]["reason"] == REASON_MISSING
    assert r["preview_strict"] == "INSUFFICIENT" and r["preview_majority"] == "INSUFFICIENT"
    assert len(model.prompts[0][1]) == 3, "근거 프레임 3장만 이미지로 넘김"

    # 모델 호출이 계속 실패하면 error (판정을 지어내지 않음)
    r = run_verify.verify_event(ev, frames, ScriptedModel([RuntimeError("OOM"), RuntimeError("OOM")]),
                                TEMPLATE, 0, 1)
    assert r["status"] == "error" and r["verdicts"] == [] and "OOM" in r["errors"][0]

    # 프레임 파일이 없으면 모델을 부르지 않고 error
    missing = [{**f, "frame_path": str(tmp / "nope" / f"{f['frame_id']}.jpg")} for f in frames]
    model = ScriptedModel([])
    r = run_verify.verify_event(ev, missing, model, TEMPLATE, 0, 1)
    assert r["status"] == "error" and not model.prompts and "프레임 파일 없음" in r["errors"][0]


def test_batch(tmp: Path) -> Path:
    inputs, vlm, _ = make_fixture(tmp)
    out = tmp / "verify.jsonl"
    args = ["--inputs", str(inputs), "--vlm-results", str(vlm), "--experiment", "T", "--out", str(out),
            "--backend", "dummy"]
    assert run_verify.main(args) == {"ok": 1, "filled": 0, "error": 0}
    assert run_verify.main(args) == {"ok": 0, "filled": 0, "error": 0}, "다시 실행하면 끝난 사건은 건너뜀"
    rec = run_verify.load_records(out)[0]
    # 백엔드 import_verifications가 요구하는 것
    assert rec["video_id"] == "vidA" and rec["start_sec"] == 10.0 and rec["end_sec"] == 25.0
    assert [v["claim_id"] for v in rec["verdicts"]] == ["c1", "c2", "c3", "c4"]
    assert all(v["verdict"] in VERDICTS for v in rec["verdicts"])
    assert rec["prompt_version"] == "verify_v1" and rec["model_version"] == "dummy"
    assert rec["context_frames"] == 0, "추천: B0는 근거 프레임만"

    perturbed = tmp / "vlm_perturbed.jsonl"
    assert perturb_claims.main(["--inputs", str(inputs), "--vlm-results", str(vlm), "--out", str(perturbed)]) == {
        "records": 1, "perturbed_claims": {"count": 1, "far_frame": 3}}
    pout = tmp / "verify_perturbed.jsonl"
    run_verify.main(["--inputs", str(inputs), "--vlm-results", str(perturbed), "--experiment", "T",
                     "--out", str(pout), "--backend", "dummy"])
    s = summarize.summarize(run_verify.load_records(pout))
    assert s["hallucination_check"]["caught_rate"] == 1.0  # dummy는 모두 INSUFFICIENT
    assert summarize.summarize(run_verify.load_records(out))["claims_by_source"] == {"model": 2, "rule": 2}
    return out


def test_analysis_model(_tmp: Path) -> None:
    """--model을 비우면 VLM 결과의 분석 모델을 쓴다. 여러 개이거나 없으면 직접 지정하게 멈춘다."""
    recs = [{"status": "ok", "model_version": "qwen3-vl-8b"}, {"status": "invalid", "model_version": "other"},
            {"status": "ok", "model_version": "qwen3-vl-8b"}]
    assert run_verify.analysis_model(recs) == "qwen3-vl-8b"
    for bad in ([], [{"status": "ok", "model_version": "a"}, {"status": "ok", "model_version": "b"}],
                [{"status": "ok", "model_version": "dummy"}]):
        try:
            run_verify.analysis_model(bad)
            raise AssertionError(f"멈춰야 함: {bad}")
        except SystemExit:
            pass


def test_backend_import(tmp: Path, backend: Path) -> None:
    """백엔드 import_results(VLM 결과) -> import_verifications(검증 결과)."""
    inputs, vlm, _ = make_fixture(tmp, unknown_frame=False)
    out = tmp / "verify.jsonl"
    run_verify.main(["--inputs", str(inputs), "--vlm-results", str(vlm), "--experiment", "T", "--out", str(out),
                     "--backend", "dummy"])
    os.environ["DATABASE_URL"] = f"sqlite:///{(tmp / 'be.db').as_posix()}"
    os.environ["STORAGE_DIR"] = str(tmp / "storage")
    try:
        import cv2  # noqa: F401
    except ImportError:  # 영상 길이를 파일에서 읽을 때만 쓰임 (여기서는 durations를 줌)
        sys.modules["cv2"] = types.ModuleType("cv2")
    sys.path.insert(0, str(backend))
    from app import db as dbmod
    from app import models  # noqa: F401
    from app.services.verification_import import import_verifications
    from app.services.vlm_import import ImportOptions, import_results
    dbmod.Base.metadata.create_all(dbmod.engine)

    session = dbmod.SessionLocal()
    try:
        vlm_summary = import_results(session, run_verify.load_records(inputs), run_verify.load_records(vlm),
                                     ImportOptions(experiment_id="T", durations={"vidA": 40.0, "vidB": 40.0}))
        assert vlm_summary["succeeded"] == 2, vlm_summary
        result = import_verifications(session, run_verify.load_records(out), "T")
        assert result["applied"] == 1 and result["invalid"] == 0 and result["not_found"] == 0, result
        assert result["by_status"] == {"INSUFFICIENT": 1}, result
    finally:
        session.close()
        dbmod.engine.dispose()  # Windows에서 임시 폴더를 지울 수 있게


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", help="backend 폴더 (기본: 저장소의 backend/)")
    args = ap.parse_args()
    tests = [("로직", test_logic), ("사건 검증·재시도·채움", test_verify_event), ("일괄 실행·이어 실행·검출률", test_batch),
             ("분석 모델 기본값", test_analysis_model)]
    backend = next((Path(c) for c in [args.backend, HERE.parents[1] / "backend"]
                    if c and (Path(c) / "app" / "services" / "verification_import.py").is_file()), None)
    failed = 0
    for name, fn in tests + ([("백엔드 import 호환", lambda t: test_backend_import(t, backend))] if backend else []):
        with tempfile.TemporaryDirectory() as d:
            try:
                fn(Path(d))
                print(f"✅ {name}")
            except Exception as e:  # noqa: BLE001
                failed += 1
                print(f"❌ {name}: {type(e).__name__}: {e}")
    if not backend:
        print("- 백엔드 import 호환: 백엔드 폴더를 찾지 못해 건너뜀 (--backend)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
