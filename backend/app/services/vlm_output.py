"""VLM 원문 응답 파싱·검사·정규화

결과 상태를 구분한다.
- OK           : 결과 1건 이상
- EMPTY        : 빈 목록 `[]` 또는 `{"events": []}` — 허용된 '결과 없음'
- PARSE_ERROR  : JSON으로 읽을 수 없음
- SCHEMA_ERROR : JSON이지만 규격(VlmOutputItem)과 다름

응답 묶음 형식(단일 객체 / 배열 / {"events": [...]})은 팀 합의 전이라 세 가지를 모두 받는다.
"""
import json
from dataclasses import dataclass, field
from typing import Literal

from pydantic import ValidationError

from app.schemas import PreprocessingSegment, VlmOutputItem, VlmSegmentResult
from app.services.time_basis import TimeConversionError, to_source_seconds

ParseStatus = Literal["OK", "EMPTY", "PARSE_ERROR", "SCHEMA_ERROR"]


@dataclass
class ParsedVlmOutput:
    status: ParseStatus
    items: list[VlmOutputItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def parse_vlm_output(raw_text: str) -> ParsedVlmOutput:
    text = raw_text.strip()
    # 모델이 ```json 코드블록으로 감싸는 경우만 벗긴다 (내용은 손대지 않음)
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return ParsedVlmOutput("PARSE_ERROR", errors=[f"JSON 파싱 실패: {e.msg} (위치 {e.pos})"])

    if isinstance(data, dict) and "events" in data and set(data) <= {"events"}:
        data = data["events"]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return ParsedVlmOutput("SCHEMA_ERROR", errors=["객체 또는 배열이어야 합니다"])
    if not data:
        return ParsedVlmOutput("EMPTY")

    items, errors = [], []
    for i, obj in enumerate(data):
        try:
            items.append(VlmOutputItem.model_validate(obj))
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(x) for x in err["loc"])
                errors.append(f"[{i}] {loc}: {err['msg']}")
    if errors:
        return ParsedVlmOutput("SCHEMA_ERROR", errors=errors)
    return ParsedVlmOutput("OK", items=items)


class NormalizationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def normalize_items(
    items: list[VlmOutputItem],
    *,
    video_id: str,
    segment: PreprocessingSegment,
    basis: str,
    recorded_at: str | None,
    frame_descriptions: dict[str, str] | None = None,
) -> list[VlmSegmentResult]:
    """규격 출력 → 내부 형식(원본 기준 초). 영상·구간 ID와 시간 변환을 검사한다."""
    errors: list[str] = []
    results: list[VlmSegmentResult] = []
    for i, it in enumerate(items):
        where = f"[{i}] (segment {it.segment_id})"
        if it.video_id != video_id:
            errors.append(f"{where}: video_id '{it.video_id}'가 분석 중인 영상과 다릅니다")
        if it.segment_id != segment.segment_id:
            errors.append(f"{where}: 요청한 구간({segment.segment_id})이 아닌 결과입니다")
        try:
            if it.start_sec is not None:  # 원본 기준 초는 변환하지 않는다
                start, end = round(it.start_sec, 3), round(it.end_sec, 3)
            else:
                start = to_source_seconds(it.start_time, basis=basis, segment=segment, recorded_at=recorded_at)
                end = to_source_seconds(it.end_time, basis=basis, segment=segment, recorded_at=recorded_at)
        except TimeConversionError as e:
            errors.append(f"{where}: 시간 변환 실패 — {e}")
            continue
        if start < 0 or end < 0:
            errors.append(f"{where}: 시간이 음수입니다 (start={start}, end={end})")
            continue
        results.append(
            VlmSegmentResult(
                segment_id=it.segment_id,
                start_sec=start,
                end_sec=end,
                event_type=it.event_type,
                summary=it.summary,
                claims=it.claims,
                confidence=it.confidence,
                people_count=it.people_count,
                uncertain_points=it.uncertain_points,
                frame_descriptions={
                    k: v
                    for k, v in {**(frame_descriptions or {}), **it.frame_descriptions}.items()
                    if any(k in c.frame_ids for c in it.claims)
                },
            )
        )
    if errors:
        raise NormalizationError(errors)
    return results
