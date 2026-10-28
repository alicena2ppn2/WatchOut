"""VLM 출력 시간 → 원본 영상 기준 초 변환 (변환 지점은 이 파일 하나)

외부 시간 표현은 팀 합의 전이다. 어떤 기준을 쓸지는 설정 VLM_TIME_BASIS로 고르고,
DB에는 항상 원본 영상 기준 초를 저장한다.
"""
from datetime import datetime, timezone

from app.schemas import PreprocessingSegment

TIME_BASES = ("segment_seconds", "source_seconds", "wall_clock")


class TimeConversionError(ValueError):
    pass


def to_source_seconds(
    value: float | str,
    *,
    basis: str,
    segment: PreprocessingSegment,
    recorded_at: str | None,
) -> float:
    if basis == "segment_seconds":
        # 입력 구간 시작 기준 초 → 구간 시작 초를 더한다. 예: 원본 60초에서 자른 구간의 14초 → 74초
        return round(segment.start_sec + _number(value), 3)

    if basis == "source_seconds":
        return round(_number(value), 3)

    if basis == "wall_clock":
        # 실제 시각은 촬영 시작 시각(타임존 포함)을 알 때만 계산한다.
        if not recorded_at:
            raise TimeConversionError("wall_clock 기준은 영상의 recorded_at(촬영 시작 시각)이 있어야 변환할 수 있습니다")
        if not isinstance(value, str):
            raise TimeConversionError("wall_clock 기준 시간은 ISO 8601 문자열이어야 합니다")
        at = _aware(value)
        start = _aware(recorded_at)
        return round((at - start).total_seconds(), 3)

    raise TimeConversionError(f"알 수 없는 시간 기준: {basis}")


def from_source_seconds(
    source_sec: float, *, basis: str, segment: PreprocessingSegment, recorded_at: str | None
) -> float | str:
    """원본 기준 초 → 해당 기준의 외부 표현 (mock 출력 생성용)."""
    if basis == "segment_seconds":
        return round(source_sec - segment.start_sec, 3)
    if basis == "source_seconds":
        return round(source_sec, 3)
    if basis == "wall_clock":
        if not recorded_at:
            raise TimeConversionError("wall_clock 기준은 영상의 recorded_at이 있어야 합니다")
        start = _aware(recorded_at)
        dt = datetime.fromtimestamp(start.timestamp() + source_sec, tz=timezone.utc)
        return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    raise TimeConversionError(f"알 수 없는 시간 기준: {basis}")


def _number(value: float | str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TimeConversionError(f"초 단위 숫자여야 합니다: {value!r}")
    return float(value)


def _aware(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as e:
        raise TimeConversionError(f"ISO 8601 시각이 아닙니다: {value!r}") from e
    if dt.tzinfo is None:
        raise TimeConversionError(f"타임존이 없는 시각은 변환하지 않습니다: {value!r}")
    return dt
