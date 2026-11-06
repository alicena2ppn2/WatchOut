"""맥(학교 서버) VLM 일괄 추론

    python vlm/batch/run_batch.py \\
        --inputs vlm_inputs_400.json --prompt vlm/batch/prompts/basic.txt --prompt-version basic \\
        --experiment B0 --out results/vlm_B0.jsonl \\
        --backend mlx --model mlx-community/Qwen3-VL-8B-Instruct-4bit \\
        --path-map /Users/subin/WatchOut_dataset=/Volumes/SSD/WatchOut_dataset \\
        --durations durations.csv --limit 15

- 한 영상이 끝날 때마다 JSONL에 한 줄씩 바로 추가한다. 중단 후 같은 명령으로 다시 실행하면 끝난 영상은 건너뛴다.
- 출력은 백엔드 가져오기(import_vlm_results)와 같은 규칙으로 바로 검사하고, 실패하면 --max-retries만큼 다시 추론한다.
- 저장 형식: {"video_id", "raw_text", "latency_sec", "model_version", "prompt_version", "experiment_id",
              "attempts", "status": "ok" | "invalid" | "error", "errors"}
  raw_text(모델 원문)를 남기므로 파싱 규칙이 바뀌어도 다시 추론하지 않고 다시 가져올 수 있다.
- --backend dummy는 모델 없이 형식만 확인하는 리허설용이다 (결과가 가짜이므로 평가에 쓰지 않는다).
- mlx / transformers 백엔드는 맥에서 실제로 돌려 보기 전이다. 처음 실행할 때 --limit 1로 확인한다.
"""
import argparse
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.services.vlm_import import check_output, load_durations, load_records  # noqa: E402


# ── 프롬프트 ─────────────────────────────────────────────
def build_prompt(template: str, item: dict, duration: float | None) -> str:
    frames = "\n".join(f"- {f['frame_id']}: {float(f['timestamp_sec']):.1f}초" for f in item["frames"])
    segments = item.get("segments") or []
    seg_text = "\n".join(f"- {s['segment_id']}: {s['start_sec']}~{s['end_sec']}초" for s in segments) or "(없음)"
    return (template
            .replace("{video_id}", item["video_id"])
            .replace("{duration_sec}", f"{duration:.1f}" if duration else "알 수 없음")
            .replace("{frame_list}", frames)
            .replace("{frame_ids}", ", ".join(f["frame_id"] for f in item["frames"]))
            .replace("{segments}", seg_text))


def map_path(path: str, mapping: list[tuple[str, str]]) -> str:
    for old, new in mapping:
        if path.startswith(old):
            return new + path[len(old):]
    return path


# ── 모델 백엔드 ───────────────────────────────────────────
class DummyBackend:
    """모델 없이 규격에 맞는 가짜 출력을 만든다 (리허설·형식 확인용)."""

    model_version = "dummy"

    def __init__(self, *_args, **_kwargs):
        pass

    def generate(self, prompt: str, images: list[str], item: dict) -> str:
        seg_info = (item.get("segments") or [None])[0]
        frames = [fr for fr in item["frames"] if seg_info is None
                  or seg_info["start_sec"] <= float(fr["timestamp_sec"]) <= seg_info["end_sec"]] or item["frames"]
        group = item.get("dataset_group") or ("normal" if item.get("source_class") == "normal" else "abnormal")
        if group == "normal":
            return "[]"
        a, b = frames[len(frames) // 4], frames[len(frames) // 2]
        etype = {"theft": "unpaid_exit", "damage": "vandalism", "dumping": "abandonment"}.get(
            item.get("source_class"), item.get("source_class") or "unclear")
        seg = (item.get("segments") or [{"segment_id": f"{item['video_id']}_full"}])[0]["segment_id"]
        return json.dumps([{
            "video_id": item["video_id"], "segment_id": seg,
            "start_sec": float(a["timestamp_sec"]), "end_sec": float(b["timestamp_sec"]),
            "event_type": etype, "summary": "[DUMMY] 리허설용 가짜 결과",
            "claims": [{"claim_id": "c1", "text": "[DUMMY] 가짜 주장", "frame_ids": [a["frame_id"], b["frame_id"]]}],
            "people_count": 1, "confidence": "low", "uncertain_points": ["리허설용 가짜 결과"],
        }], ensure_ascii=False)


class MlxBackend:
    """mlx-vlm (Apple Silicon). pip install mlx-vlm"""

    def __init__(self, model: str, max_tokens: int):
        from mlx_vlm import load  # type: ignore[import-not-found]
        from mlx_vlm.utils import load_config  # type: ignore[import-not-found]

        self.model, self.processor = load(model)
        self.config = load_config(model)
        self.max_tokens = max_tokens
        self.model_version = model

    def generate(self, prompt: str, images: list[str], item: dict) -> str:
        from mlx_vlm import generate  # type: ignore[import-not-found]
        from mlx_vlm.prompt_utils import apply_chat_template  # type: ignore[import-not-found]

        formatted = apply_chat_template(self.processor, self.config, prompt, num_images=len(images))
        out = generate(self.model, self.processor, formatted, images, max_tokens=self.max_tokens,
                       temperature=0.0, verbose=False)
        return out if isinstance(out, str) else getattr(out, "text", str(out))


class TransformersBackend:
    """Hugging Face transformers + PyTorch MPS. pip install torch transformers pillow"""

    def __init__(self, model: str, max_tokens: int):
        import torch  # type: ignore[import-not-found]
        from transformers import AutoModelForImageTextToText, AutoProcessor  # type: ignore[import-not-found]

        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.processor = AutoProcessor.from_pretrained(model)
        self.model = AutoModelForImageTextToText.from_pretrained(model, torch_dtype=torch.float16).to(self.device)
        self.max_tokens = max_tokens
        self.model_version = model

    def generate(self, prompt: str, images: list[str], item: dict) -> str:
        from PIL import Image  # type: ignore[import-not-found]

        content = [{"type": "image"} for _ in images] + [{"type": "text", "text": prompt}]
        text = self.processor.apply_chat_template([{"role": "user", "content": content}],
                                                  add_generation_prompt=True)
        inputs = self.processor(text=[text], images=[Image.open(p).convert("RGB") for p in images],
                                return_tensors="pt").to(self.device)
        out = self.model.generate(**inputs, max_new_tokens=self.max_tokens, do_sample=False)
        return self.processor.batch_decode(out[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]


BACKENDS = {"dummy": DummyBackend, "mlx": MlxBackend, "transformers": TransformersBackend}


# ── 실행 ─────────────────────────────────────────────────
def done_videos(out: Path, retry_invalid: bool) -> set[str]:
    if not out.exists():
        return set()
    done = set()
    for line in out.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("status") == "ok" or (r.get("status") == "invalid" and not retry_invalid):
            done.add(r["video_id"])
    return done


def run(args) -> dict:
    inputs = load_records(args.inputs)
    if args.videos:
        wanted = set(Path(args.videos).read_text(encoding="utf-8").split())
        inputs = [i for i in inputs if i["video_id"] in wanted]
    durations = load_durations(args.durations) if args.durations else {}
    mapping = [tuple(m.split("=", 1)) for m in args.path_map]
    template = Path(args.prompt).read_text(encoding="utf-8")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    skip = done_videos(out, args.retry_invalid)
    todo = [i for i in inputs if i["video_id"] not in skip][: args.limit or None]
    print(f"대상 {len(todo)}건 (이미 끝난 {len(skip)}건 건너뜀) → {out}", flush=True)

    model = BACKENDS[args.backend](args.model, args.max_tokens)
    counts = {"ok": 0, "invalid": 0, "error": 0}
    with out.open("a", encoding="utf-8") as f:
        for n, item in enumerate(todo, 1):
            duration = item.get("duration_sec") or durations.get(item["video_id"])
            item = {**item, "frames": [{**fr, "frame_path": map_path(fr["frame_path"], mapping)}
                                       for fr in item["frames"]]}
            prompt = build_prompt(template, item, duration)
            images = [fr["frame_path"] for fr in item["frames"]]
            record = {"video_id": item["video_id"], "experiment_id": args.experiment,
                      "prompt_version": args.prompt_version, "model_version": model.model_version,
                      "latency_sec": 0.0, "attempts": 0}
            for attempt in range(1, args.max_retries + 2):
                record["attempts"] = attempt
                t0 = time.perf_counter()
                try:
                    raw = model.generate(prompt, images, item)
                except Exception as e:  # noqa: BLE001 — 모델 오류도 기록하고 다음 영상으로
                    record["latency_sec"] += time.perf_counter() - t0
                    record.update(status="error", raw_text="", errors=[f"{type(e).__name__}: {e}"])
                    continue
                record["latency_sec"] += time.perf_counter() - t0
                errors = check_output(item, [raw], duration_sec=duration)
                record.update(raw_text=raw, status="invalid" if errors else "ok", errors=errors[:10])
                if not errors:
                    break
            record["latency_sec"] = round(record["latency_sec"], 3)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            counts[record["status"]] += 1
            print(f"[{n}/{len(todo)}] {item['video_id']} {record['status']} "
                  f"{record['latency_sec']}s (시도 {record['attempts']})", flush=True)
    print(json.dumps(counts, ensure_ascii=False))
    return counts


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--inputs", required=True, help="VLM 입력 JSON (vlm_inputs_400.json)")
    p.add_argument("--prompt", required=True, help="프롬프트 템플릿 ({video_id} {duration_sec} {frame_list} 등)")
    p.add_argument("--prompt-version", required=True)
    p.add_argument("--experiment", required=True, help="실험 ID (예: B0)")
    p.add_argument("--out", required=True, help="결과 JSONL (있으면 이어서 추가)")
    p.add_argument("--backend", choices=list(BACKENDS), default="mlx")
    p.add_argument("--model", default="", help="모델 이름 또는 경로")
    p.add_argument("--max-tokens", type=int, default=1024)
    p.add_argument("--max-retries", type=int, default=1, help="형식 오류 시 다시 추론할 횟수")
    p.add_argument("--retry-invalid", action="store_true", help="이전 실행에서 invalid였던 영상도 다시 실행")
    p.add_argument("--durations", help="영상 길이 파일 (JSON 또는 CSV video_id,duration_sec)")
    p.add_argument("--path-map", action="append", default=[], help="프레임 경로 바꾸기 OLD=NEW (여러 번 가능)")
    p.add_argument("--videos", help="실행할 video_id 목록 파일 (줄마다 1개)")
    p.add_argument("--limit", type=int, default=0, help="앞에서부터 N건만 (0이면 전부)")
    return run(p.parse_args(argv))


if __name__ == "__main__":
    main()
