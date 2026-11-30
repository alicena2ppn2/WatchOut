"""Inference and output parsing from the team B5/B4 runner."""
import json

from .validate_vlm_output import validate_vlm_output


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
