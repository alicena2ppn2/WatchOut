import json
import uuid
from datetime import datetime, timezone
from typing import Any


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> str:
    """ERD: 시간은 UTC ISO 8601 문자열로 저장한다."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(value: str | None, default: Any = None) -> Any:
    if value is None:
        return default
    return json.loads(value)


def parse_aware_datetime(value: str) -> str:
    """타임존이 포함된 ISO 8601 시각만 허용하고 UTC 문자열로 정규화한다."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("타임존이 포함된 시각이어야 합니다 (예: 2026-10-24T01:00:00+09:00)")
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
