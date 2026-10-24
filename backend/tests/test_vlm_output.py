"""VLM 출력 파싱·정규화·시간 변환 단위 테스트"""
import json

import pytest

from app.schemas import PreprocessingSegment
from app.services.time_basis import TimeConversionError, from_source_seconds, to_source_seconds
from app.services.vlm_output import NormalizationError, normalize_items, parse_vlm_output

SEG = PreprocessingSegment(segment_id="seg_02", start_sec=60.0, end_sec=90.0)

ITEM = {
    "video_id": "vid-1",
    "segment_id": "seg_02",
    "start_time": 14.0,
    "end_time": 20.5,
    "event_type": "unpaid_exit",
    "summary": "상품을 들고 나감",
    "claims": [{"claim_id": "c1", "text": "상품을 집음", "frame_ids": ["f_1"]}],
    "people_count": 1,
    "confidence": "high",
    "uncertain_points": [],
}


@pytest.mark.parametrize(
    "raw, status, count",
    [
        (json.dumps(ITEM), "OK", 1),
        (json.dumps([ITEM, ITEM]), "OK", 2),
        (json.dumps({"events": [ITEM]}), "OK", 1),
        ("```json\n" + json.dumps(ITEM) + "\n```", "OK", 1),
        ("[]", "EMPTY", 0),
        ('{"events": []}', "EMPTY", 0),
        ('{"segment_id": ', "PARSE_ERROR", 0),
        ("분석 결과입니다", "PARSE_ERROR", 0),
        (json.dumps(ITEM | {"event_type": "theft"}), "SCHEMA_ERROR", 0),
        (json.dumps(ITEM | {"confidence": 0.9}), "SCHEMA_ERROR", 0),
        (json.dumps(ITEM | {"people_count": -1}), "SCHEMA_ERROR", 0),
        ('"text"', "SCHEMA_ERROR", 0),
    ],
)
def test_parse_statuses(raw, status, count):
    parsed = parse_vlm_output(raw)
    assert parsed.status == status
    assert len(parsed.items) == count
    if status in ("PARSE_ERROR", "SCHEMA_ERROR"):
        assert parsed.errors


def test_segment_seconds_converted_to_source():
    [item] = parse_vlm_output(json.dumps(ITEM)).items
    [r] = normalize_items([item], video_id="vid-1", segment=SEG, basis="segment_seconds", recorded_at=None)
    assert (r.start_sec, r.end_sec) == (74.0, 80.5)  # 60초 구간의 14초 → 원본 74초


def test_source_seconds_kept():
    [item] = parse_vlm_output(json.dumps(ITEM | {"start_time": 74.0, "end_time": 80.5})).items
    [r] = normalize_items([item], video_id="vid-1", segment=SEG, basis="source_seconds", recorded_at=None)
    assert (r.start_sec, r.end_sec) == (74.0, 80.5)


def test_video_and_segment_mismatch_rejected():
    [item] = parse_vlm_output(json.dumps(ITEM | {"video_id": "other", "segment_id": "seg_09"})).items
    with pytest.raises(NormalizationError) as e:
        normalize_items([item], video_id="vid-1", segment=SEG, basis="segment_seconds", recorded_at=None)
    assert any("video_id" in m for m in e.value.errors)
    assert any("요청한 구간" in m for m in e.value.errors)


def test_wall_clock_requires_aware_recorded_at():
    rec = "2026-10-12T21:12:00+09:00"
    assert to_source_seconds("2026-10-12T21:13:40+09:00", basis="wall_clock", segment=SEG, recorded_at=rec) == 100.0
    with pytest.raises(TimeConversionError):
        to_source_seconds("2026-10-12T21:13:40+09:00", basis="wall_clock", segment=SEG, recorded_at=None)
    with pytest.raises(TimeConversionError):  # 팀 예시처럼 타임존 없는 시각은 변환하지 않음
        to_source_seconds("2026-10-12T21:13:40", basis="wall_clock", segment=SEG, recorded_at=rec)
    assert from_source_seconds(100.0, basis="wall_clock", segment=SEG, recorded_at=rec) == "2026-10-12T12:13:40.000Z"


def test_numeric_basis_rejects_strings():
    with pytest.raises(TimeConversionError):
        to_source_seconds("14", basis="segment_seconds", segment=SEG, recorded_at=None)
