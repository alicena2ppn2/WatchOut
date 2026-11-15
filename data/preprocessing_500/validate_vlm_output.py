
import json
import re

ALLOWED_EVENTS = {
    "theft",
    "damage",
    "smoking",
    "abandonment",
}


def parse_and_validate(raw_text):
    if not isinstance(raw_text, str):
        return None, "출력이 문자열이 아닙니다."

    text = raw_text.strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(r"\s*```$", "", text)

    try:
        data = json.loads(text)

    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")

        if start < 0 or end <= start:
            return None, "JSON 객체를 찾지 못했습니다."

        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            return None, f"JSON 파싱 실패: {exc}"

    if not isinstance(data, dict):
        return None, "최상위 출력은 JSON 객체여야 합니다."

    if "events" not in data:
        return None, "events 키가 없습니다."

    events = data["events"]

    if not isinstance(events, list):
        return None, "events는 리스트여야 합니다."

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            return None, (
                f"events[{index}]가 객체가 아닙니다."
            )

        event_type = event.get("event_type")

        if event_type not in ALLOWED_EVENTS:
            return None, (
                f"허용되지 않은 이벤트: {event_type}"
            )

    return data, None
