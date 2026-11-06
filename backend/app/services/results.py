"""VLM 출력 → DB 저장 (ERD 'VLM 출력 → DB 매핑' 규칙)

vlm/ 모듈이 준비되면 파이프라인의 ANALYZING 단계에서 save_vlm_results()를 호출한다.
"""
from sqlalchemy.orm import Session

from app.models import AnalysisJob, Event, EvidenceFrame
from app.schemas import Preprocessing, VlmSegmentResult
from app.utils import dumps, loads


class ResultValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def load_preprocessing(job: AnalysisJob) -> Preprocessing:
    return Preprocessing.model_validate(loads(job.preprocessing_json, {}))


def validate_vlm_results(job: AnalysisJob, results: list[VlmSegmentResult]) -> list[str]:
    return check_results(load_preprocessing(job), job.video.duration_sec, results)


def check_results(pre: Preprocessing, duration: float, results: list[VlmSegmentResult]) -> list[str]:
    """DB 없이 쓰는 검사 (맥 배치 스크립트도 같은 규칙을 쓴다)."""
    errors: list[str] = []
    segments = {s.segment_id: s for s in pre.segments}
    frames = {f.frame_id: f for f in pre.frames}

    for i, r in enumerate(results):
        where = f"results[{i}] (segment {r.segment_id})"

        if r.segment_id not in segments:
            errors.append(f"{where}: preprocessing_json에 등록되지 않은 구간입니다")
        if not (0 <= r.start_sec <= r.end_sec <= duration):
            errors.append(
                f"{where}: 0 ≤ start_sec({r.start_sec}) ≤ end_sec({r.end_sec}) ≤ 영상 길이({duration})를 만족해야 합니다"
            )

        seen_claims: set[str] = set()
        for c in r.claims:
            if c.claim_id in seen_claims:
                errors.append(f"{where}: claim_id '{c.claim_id}'가 중복됩니다")
            seen_claims.add(c.claim_id)
            for fid in c.frame_ids:
                frame = frames.get(fid)
                if frame is None:
                    errors.append(f"{where}: claim '{c.claim_id}'의 frame_id '{fid}'는 전처리에서 만든 프레임이 아닙니다")
                elif frame.segment_id != r.segment_id:
                    errors.append(f"{where}: frame_id '{fid}'는 이 구간에 전달한 프레임이 아닙니다")
                elif frame.timestamp_sec > duration:
                    errors.append(f"{where}: frame_id '{fid}'의 시점이 영상 범위를 벗어납니다")

        for fid in r.frame_descriptions:
            if fid not in {f for c in r.claims for f in c.frame_ids}:
                errors.append(f"{where}: frame_descriptions의 '{fid}'는 어떤 claim에서도 사용되지 않습니다")

    return errors


def validate_preprocessing(pre: Preprocessing, duration: float) -> list[str]:
    """전처리 결과 형식 검사: 구간·프레임 ID 중복, 프레임의 구간 참조, 시간 범위."""
    errors: list[str] = []
    seg_ids = [s.segment_id for s in pre.segments]
    if len(seg_ids) != len(set(seg_ids)):
        errors.append("segment_id가 중복됩니다")
    frame_ids = [f.frame_id for f in pre.frames]
    if len(frame_ids) != len(set(frame_ids)):
        errors.append("frame_id가 중복됩니다")
    for s in pre.segments:
        if not (0 <= s.start_sec <= s.end_sec <= duration):
            errors.append(f"구간 {s.segment_id}의 시간이 영상 범위를 벗어납니다")
    for f in pre.frames:
        if f.segment_id not in seg_ids:
            errors.append(f"프레임 {f.frame_id}의 segment_id '{f.segment_id}'가 없습니다")
        if f.timestamp_sec > duration:
            errors.append(f"프레임 {f.frame_id}의 시점이 영상 범위를 벗어납니다")
    return errors


def _apply_result(event: Event, r: VlmSegmentResult, frames: dict) -> None:
    event.segment_id = r.segment_id
    event.event_type = r.event_type
    event.start_sec = r.start_sec
    event.end_sec = r.end_sec
    event.summary = r.summary
    event.claims_json = dumps([c.model_dump() for c in r.claims])
    event.confidence = r.confidence
    event.people_count = r.people_count
    event.uncertain_points_json = dumps(r.uncertain_points)
    # 여러 주장이 같은 프레임을 써도 근거 행은 한 번만 만든다.
    used: list[str] = []
    for c in r.claims:
        for fid in c.frame_ids:
            if fid not in used:
                used.append(fid)
    for fid in used:
        f = frames[fid]
        event.evidence_frames.append(
            EvidenceFrame(
                frame_id=fid,
                storage_key=f.storage_key,
                timestamp_sec=f.timestamp_sec,
                description=r.frame_descriptions.get(fid),
            )
        )


def save_vlm_results(db: Session, job: AnalysisJob, results: list[VlmSegmentResult]) -> list[Event]:
    """검증 후 events·evidence_frames를 저장한다. 하나라도 어긋나면 아무것도 저장하지 않는다."""
    errors = validate_vlm_results(job, results)
    if errors:
        raise ResultValidationError(errors)

    pre = load_preprocessing(job)
    frames = {f.frame_id: f for f in pre.frames}
    segments = {s.segment_id: s for s in pre.segments}
    saved: list[Event] = []
    for r in results:
        seg = segments[r.segment_id]
        # confidence가 high여도 검증 전에는 PENDING. 자동으로 SUPPORTED로 바꾸지 않는다.
        # 후보 구간(입력)과 VLM 판정(출력)을 함께 남겨, XML 구간을 모델 판정으로 오인하지 않게 한다.
        event = Event(
            analysis_job_id=job.id, verification_status="PENDING",
            candidate_source=seg.source, candidate_start_sec=seg.start_sec, candidate_end_sec=seg.end_sec,
        )
        _apply_result(event, r, frames)
        db.add(event)
        saved.append(event)
    db.flush()
    return saved


def replace_event_result(db: Session, job: AnalysisJob, event: Event, result: VlmSegmentResult) -> None:
    """재분석 결과로 사건 내용·근거 프레임을 교체한다 (같은 구간만 허용)."""
    errors = validate_vlm_results(job, [result])
    if result.segment_id != event.segment_id:
        errors.append(f"재분석 결과의 구간({result.segment_id})이 원래 구간({event.segment_id})과 다릅니다")
    if errors:
        raise ResultValidationError(errors)
    frames = {f.frame_id: f for f in load_preprocessing(job).frames}
    event.evidence_frames.clear()
    db.flush()
    _apply_result(event, result, frames)
    db.flush()
