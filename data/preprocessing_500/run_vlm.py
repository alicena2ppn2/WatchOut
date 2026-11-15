
import argparse
import json
import time
from pathlib import Path

from config import (
    WORKER_ID,
    PROJECT_ROOT,
    VLM_ROOT,
    MANIFEST_DIR,
    RESULT_DIR,
    MODEL_ID,
    PROMPT_BY_EXPERIMENT,
)

from validate_vlm_output import parse_and_validate


def load_items(experiment):
    path = MANIFEST_DIR / f"inputs_{experiment}.json"

    if not path.is_file():
        raise FileNotFoundError(
            f"VLM 입력 JSON 없음: {path}"
        )

    with path.open("r", encoding="utf-8") as f:
        items = json.load(f)

    if not isinstance(items, list):
        raise ValueError(
            "VLM 입력 JSON은 리스트여야 합니다."
        )

    return items


def load_prompt(prompt_id):
    path = (
        PROJECT_ROOT
        / "prompts"
        / f"prompt{prompt_id}.txt"
    )

    if not path.is_file():
        raise FileNotFoundError(
            f"프롬프트 파일 없음: {path}"
        )

    return path.read_text(
        encoding="utf-8"
    ).strip()


def get_frame_paths(item):
    frames = item.get("frames", [])

    if len(frames) != 16:
        raise ValueError(
            f"{item.get('video_id')}: "
            f"프레임 수 {len(frames)}개"
        )

    paths = []

    for frame in frames:
        path = VLM_ROOT / frame

        if not path.is_file():
            raise FileNotFoundError(
                f"JPG 파일 없음: {path}"
            )

        paths.append(str(path.resolve()))

    return paths


def item_key(item):
    return (
        item["video_id"],
        item.get("segment_id"),
    )


def load_completed(path):
    completed = set()

    if not path.exists():
        return completed

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue

            if row.get("status") != "success":
                continue

            completed.add(
                (
                    row["video_id"],
                    row.get("segment_id"),
                )
            )

    return completed


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--experiment",
        choices=["B0", "B1", "B2", "B3"],
        required=True,
    )

    parser.add_argument(
        "--prompt",
        choices=["A", "B", "C"],
        default=None,
    )

    parser.add_argument(
        "--model",
        default=MODEL_ID,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--max-tokens",
        type=int,
        default=512,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    experiment = args.experiment

    prompt_id = (
        args.prompt
        or PROMPT_BY_EXPERIMENT[experiment]
    )

    prompt = load_prompt(prompt_id)
    items = load_items(experiment)

    if args.limit is not None:
        items = items[:args.limit]

    print("Worker:", WORKER_ID)
    print("Experiment:", experiment)
    print("Prompt:", prompt_id)
    print("입력 수:", len(items))

    # 모델 다운로드 전 입력 파일 확인 가능
    if args.dry_run:
        for idx, item in enumerate(items, start=1):
            get_frame_paths(item)

            if idx % 25 == 0:
                print(
                    f"경로 확인: {idx}/{len(items)}"
                )

        print("Dry-run 성공")
        return

    RESULT_DIR.mkdir(
        parents=True, exist_ok=True
    )

    output_path = (
        RESULT_DIR
        / f"{experiment}_{prompt_id}_inference.jsonl"
    )

    completed = load_completed(output_path)

    pending = [
        item for item in items
        if item_key(item) not in completed
    ]

    print("기존 완료:", len(completed))
    print("이번 실행 대상:", len(pending))

    if not pending:
        print("새로 추론할 항목이 없습니다.")
        return

    # Mac Studio에서만 실제 패키지 불러오기
    from mlx_vlm import load, generate
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config

    print("모델 로딩:", args.model)

    model, processor = load(args.model)
    model_config = load_config(args.model)

    print("모델 로딩 완료")

    with output_path.open(
        "a", encoding="utf-8"
    ) as output_file:

        for idx, item in enumerate(pending, start=1):
            video_id = item["video_id"]
            segment_id = item.get("segment_id")

            print(
                f"[{WORKER_ID}] "
                f"{idx}/{len(pending)} "
                f"{video_id} {segment_id or ''}",
                flush=True,
            )

            started = time.time()

            result = {
                "worker_id": WORKER_ID,
                "video_id": video_id,
                "class": item["class"],
                "source_group": item["source_group"],
                "source_split": item["source_split"],
                "segment_id": segment_id,
                "start_sec": item.get("start_sec"),
                "end_sec": item.get("end_sec"),
                "experiment": experiment,
                "prompt_id": prompt_id,
                "model": args.model,
            }

            try:
                images = get_frame_paths(item)

                formatted = apply_chat_template(
                    processor,
                    model_config,
                    prompt,
                    num_images=len(images),
                )

                output = generate(
                    model,
                    processor,
                    formatted,
                    images,
                    max_tokens=args.max_tokens,
                    temperature=0.0,
                    verbose=False,
                )

                raw_text = getattr(
                    output,
                    "text",
                    str(output),
                )

                parsed, validation_error = (
                    parse_and_validate(raw_text)
                )

                result.update({
                    "status": (
                        "success"
                        if validation_error is None
                        else "invalid_output"
                    ),
                    "raw_output": raw_text,
                    "parsed_output": parsed,
                    "validation_error": validation_error,
                })

            except Exception as exc:
                result.update({
                    "status": "error",
                    "raw_output": None,
                    "parsed_output": None,
                    "error": repr(exc),
                })

            result["elapsed_sec"] = round(
                time.time() - started, 2
            )

            output_file.write(
                json.dumps(
                    result,
                    ensure_ascii=False,
                ) + "\n"
            )

            output_file.flush()

            print(
                "상태:", result["status"],
                "시간:", result["elapsed_sec"],
            )

    print("\n===== 추론 실행 종료 =====")
    print("결과:", output_path)


if __name__ == "__main__":
    main()
