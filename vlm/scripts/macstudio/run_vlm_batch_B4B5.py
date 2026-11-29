
import argparse
import json
import time
import hashlib
import unicodedata
from pathlib import Path

from validate_vlm_output import validate_vlm_output


DEFAULT_MODEL = "mlx-community/Qwen3-VL-8B-Instruct-4bit"

PROMPT_FILES = {
    "A": "promptA.txt",
    "B": "promptB.txt",
    "C": "promptC.txt",
    "D": "promptD.txt",
    "Dv2": "promptD_v2.txt",
    "B4": "promptB4.txt",
    "B5": "promptB5.txt"
}


def normalized(value):
    return unicodedata.normalize("NFC", str(value))


def load_inputs(path):
    with path.open(encoding="utf-8-sig") as f:
        items = json.load(f)

    if not isinstance(items, list):
        raise ValueError("입력 JSON은 리스트여야 합니다.")

    ids = [normalized(item["video_id"]) for item in items]

    if len(ids) != len(set(ids)):
        raise ValueError("중복 video_id가 있습니다.")

    return items


def resolve_frame_path(original, dataset_root):
    """
    기존 SSD의 절대경로 또는 상대경로를
    현재 Mac Studio 데이터셋 위치로 변환.
    """
    path = Path(original).expanduser()

    if path.is_file():
        return path

    # JSON에 기록된 기존 절대경로에서
    # WatchOut_dataset 이후의 상대경로를 사용
    parts = [normalized(part) for part in path.parts]

    if "WatchOut_dataset" in parts:
        idx = parts.index("WatchOut_dataset")
        relative_parts = parts[idx + 1:]
        candidate = dataset_root.joinpath(*relative_parts)

    elif not path.is_absolute():
        candidate = dataset_root / path

    else:
        raise FileNotFoundError(
            f"변환할 수 없는 이미지 경로: {original}"
        )

    if not candidate.is_file():
        raise FileNotFoundError(
            f"이미지 누락: {candidate}"
        )

    return candidate


def prepare_item(item, dataset_root):
    frames = item.get("frames")

    if not isinstance(frames, list) or not frames:
        raise ValueError(
            f"프레임 없음: {item.get('video_id')}"
        )

    prepared = []

    for frame in frames:
        image = resolve_frame_path(
            frame["frame_path"], dataset_root
        )

        if image.stat().st_size == 0:
            raise ValueError(f"빈 이미지: {image}")

        prepared.append({
            "frame_id": frame["frame_id"],
            "timestamp_sec": float(frame["timestamp_sec"]),
            "frame_path": str(image),
        })

    prepared.sort(key=lambda x: x["timestamp_sec"])

    frame_ids = [x["frame_id"] for x in prepared]

    if len(frame_ids) != len(set(frame_ids)):
        raise ValueError(
            f"중복 frame_id: {item['video_id']}"
        )

    if len(prepared) != 16 and len(prepared) != 32:
        raise ValueError(
            f"예상 밖 프레임 개수: "
            f"{item['video_id']} / {len(prepared)}"
        )

    result = {
        "video_id": item["video_id"],
        "segment_id": item.get(
            "segment_id", f"{item['video_id']}_full"
        ),
        "frames": prepared,
    }

    # 정확한 영상 길이가 입력에 있을 때만 사용
    if item.get("duration_sec") is not None:
        result["duration_sec"] = float(
            item["duration_sec"]
        )

    return result


def load_prompt(prompt_id, prompt_dir):
    path = prompt_dir / PROMPT_FILES[prompt_id]

    prompt = path.read_text(encoding="utf-8").strip()

    if not prompt:
        raise ValueError(f"프롬프트가 비었습니다: {path}")

    return prompt


def load_completed_ids(output_path):
    """중단 후 재개 시 기존 결과에 기록된 영상 건너뛰기."""
    completed = set()

    if not output_path.exists():
        return completed

    with output_path.open(encoding="utf-8") as f:
        for line_number, line in enumerate(f, 1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
                completed.add(normalized(record["video_id"]))
            except (json.JSONDecodeError, KeyError) as e:
                raise RuntimeError(
                    f"기존 결과 {line_number}번째 줄 오류: {e}. "
                    "파일을 확인한 뒤 다시 실행하세요."
                )

    return completed


def parse_output(raw, item):
    try:
        text = raw.strip()

        if text.startswith("```"):
            lines = text.splitlines()
            if lines[-1].strip() == "```":
                text = "\n".join(lines[1:-1]).strip()

        parsed = json.loads(text)

    except (ValueError, TypeError, AttributeError) as e:
        return None, [f"JSON 파싱 실패: {e}"]

    if isinstance(parsed, dict) and "events" in parsed:
        events = parsed["events"]
    elif isinstance(parsed, list):
        events = parsed
    elif isinstance(parsed, dict):
        events = [parsed]
    else:
        return parsed, ["출력 구조 오류"]

    if not isinstance(events, list):
        return parsed, ["events는 리스트여야 합니다."]

    errors = []

    for index, event in enumerate(events):
        try:
            issues = validate_vlm_output(event, item)
            errors.extend(
                f"events[{index}]: {issue}"
                for issue in issues
            )
        except Exception as e:
            errors.append(
                f"events[{index}] 검증 오류: {e}"
            )

    return {"events": events}, errors


def infer(item, prompt, model, processor, config, max_tokens):
    from mlx_vlm import generate
    from mlx_vlm.prompt_utils import apply_chat_template

    frames = item["frames"]

    image_paths = [
        f["frame_path"] for f in frames
    ]

    frame_info = "\n".join(
        f"{i + 1}. frame_id={f['frame_id']}, "
        f"timestamp_sec={f['timestamp_sec']}"
        for i, f in enumerate(frames)
    )

    duration_info = ""

    if "duration_sec" in item:
        duration_info = (
            f"duration_sec: {item['duration_sec']}\n"
        )

    full_prompt = (
        prompt
        + "\n\n[입력 영상 정보]\n"
        + f"video_id: {item['video_id']}\n"
        + duration_info
        + "모든 시간은 원본 영상 시작 기준 초 단위입니다.\n"
        + "아래 순서대로 Key Frame 이미지가 제공됩니다.\n"
        + frame_info
        + "\n\n[출력 지침]\n"
        + "입력된 이미지만 근거로 사건을 분석하세요.\n"
        + "사건 시간은 start_time, end_time으로 출력하세요.\n"
        + "시간 단위는 초이며 원본 영상 기준입니다.\n"
        + "서로 다른 사건은 events 배열에 기록하세요.\n"
        + "이상행동이 없으면 {\"events\": []}를 반환하세요.\n"
        + "반드시 지정된 JSON 구조만 출력하세요."
    )

    formatted_prompt = apply_chat_template(
        processor,
        config,
        full_prompt,
        num_images=len(image_paths),
    )

    output = generate(
        model,
        processor,
        formatted_prompt,
        image_paths,
        max_tokens=max_tokens,
    )

    if isinstance(output, str):
        return output

    if hasattr(output, "text"):
        return output.text

    raise TypeError(
        f"지원하지 않는 모델 출력: {type(output).__name__}"
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--dataset-root", type=Path, required=True
    )
    parser.add_argument(
        "--prompt-dir", type=Path, required=True
    )
    parser.add_argument(
        "--prompt", choices=["A", "B", "C"], required=True
    )
    parser.add_argument(
        "--experiment", default="B0"
    )
    parser.add_argument(
        "--split", default="test"
    )
    parser.add_argument(
        "--output", type=Path, required=True
    )
    parser.add_argument(
        "--model", default=DEFAULT_MODEL
    )
    parser.add_argument(
        "--max-tokens", type=int, default=1024
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--dry-run", action="store_true"
    )
    parser.add_argument(
        "--resume", action="store_true"
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit는 1 이상이어야 합니다.")

    args.dataset_root = args.dataset_root.expanduser().resolve()
    args.prompt_dir = args.prompt_dir.expanduser().resolve()
    args.output = args.output.expanduser()

    if args.output.exists() and not args.resume:
        parser.error(
            "출력 파일이 이미 있습니다. "
            "--resume을 사용하거나 새 경로를 지정하세요."
        )

    items = load_inputs(args.input)
    prompt = load_prompt(args.prompt, args.prompt_dir)

    prompt_hash = hashlib.sha256(
        prompt.encode("utf-8")
    ).hexdigest()[:12]

    print("=== WatchOut Batch Inference ===")
    print("입력 영상:", len(items))
    print("프롬프트:", args.prompt)
    print("프롬프트 SHA256:", prompt_hash)
    print("모델:", args.model)
    print("Dry-run:", args.dry_run)

    prepared_items = []

    # 모델 로딩 전에 전체 이미지 경로 검사
    for i, item in enumerate(items, 1):
        prepared = prepare_item(
            item, args.dataset_root
        )
        prepared_items.append(prepared)

        if i % 50 == 0 or i == len(items):
            print(f"입력 검사: {i}/{len(items)}", flush=True)

    print("✅ 전체 프레임 경로 검사 완료")

    if args.dry_run:
        print("✅ Dry-run 완료. 모델 추론은 실행하지 않았습니다.")
        return

    completed_ids = (
        load_completed_ids(args.output)
        if args.resume
        else set()
    )

    remaining = [
        item for item in prepared_items
        if normalized(item["video_id"]) not in completed_ids
    ]

    if args.limit is not None:
        remaining = remaining[:args.limit]

    print("기존 기록:", len(completed_ids))
    print("이번 실행 대상:", len(remaining))

    if not remaining:
        print("추가 실행할 영상이 없습니다.")
        return

    # 실제 추론 시에만 모델 로딩
    from mlx_vlm import load
    from mlx_vlm.utils import load_config

    print("모델 로딩 시작...", flush=True)

    model, processor = load(args.model)
    config = load_config(args.model)

    print("모델 로딩 완료", flush=True)

    args.output.parent.mkdir(
        parents=True, exist_ok=True
    )

    with args.output.open("a", encoding="utf-8") as out:
        for i, item in enumerate(remaining, 1):
            start = time.perf_counter()

            segment_result = {
                "segment_id": item["segment_id"],
                "status": None,
                "raw_output": None,
                "parsed_output": None,
                "validation_errors": [],
                "inference_time_sec": None,
                "error": None,
            }

            try:
                raw = infer(
                    item,
                    prompt,
                    model,
                    processor,
                    config,
                    args.max_tokens,
                )

                parsed, errors = parse_output(raw, item)

                segment_result["raw_output"] = raw
                segment_result["parsed_output"] = parsed
                segment_result["validation_errors"] = errors
                segment_result["status"] = (
                    "completed"
                    if not errors
                    else "validation_failed"
                )

            except Exception as e:
                segment_result["status"] = "error"
                segment_result["error"] = (
                    f"{type(e).__name__}: {e}"
                )

            elapsed = round(
                time.perf_counter() - start, 3
            )
            segment_result["inference_time_sec"] = elapsed

            record = {
                "video_id": item["video_id"],
                "experiment_id": args.experiment,
                "prompt_id": args.prompt,
                "split": args.split,
                "model_name": args.model,
                "prompt_sha256": prompt_hash,
                "status": segment_result["status"],
                "segment_count": 1,
                "segment_results": [segment_result],
                "inference_time_sec": elapsed,
            }

            out.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )
            out.flush()

            print(
                f"[{i}/{len(remaining)}] "
                f"{item['video_id']} | "
                f"{record['status']} | {elapsed}초",
                flush=True,
            )

    print("✅ 실행 종료")
    print("결과:", args.output)


if __name__ == "__main__":
    main()
