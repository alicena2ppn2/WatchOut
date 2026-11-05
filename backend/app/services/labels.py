"""독립 정답 라벨·평가용 영상 메타데이터

정답 라벨은 사람이 영상을 보고 단 이상행동 구간이다. 분석 파이프라인(전처리·VLM·검증)은
이 테이블을 읽지 않으며, 평가(services/evaluation.py)에서만 사용한다.
XML 이벤트는 후보 구간(작업 config의 candidates)으로만 쓰고 여기에 넣지 않는다.
"""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GroundTruthLabel, Video
from app.schemas import LabelImport
from app.utils import dumps


class DuplicateDatasetId(ValueError):
    pass


class LabelImportError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def apply_video_meta(db: Session, video: Video, meta: dict[str, Any]) -> None:
    if meta.get("dataset_video_id") is not None:
        other = db.scalar(select(Video).where(Video.dataset_video_id == meta["dataset_video_id"]))
        if other is not None and other.id != video.id:
            raise DuplicateDatasetId(f"dataset_video_id '{meta['dataset_video_id']}'는 다른 영상에 이미 있습니다")
        video.dataset_video_id = meta["dataset_video_id"]
    for key in ("camera_name", "split", "source", "license_note"):
        if key in meta:
            setattr(video, key, meta[key])
    if meta.get("scenario_tags") is not None:
        video.scenario_tags_json = dumps(sorted(set(meta["scenario_tags"])))


def import_labels(db: Session, body: LabelImport) -> dict:
    """영상별 라벨을 통째로 교체한다 (같은 파일을 다시 올려도 결과가 같다). 하나라도 틀리면 저장하지 않는다."""
    errors: list[str] = []
    targets: list[tuple[Video, Any]] = []
    seen: set[str] = set()
    for i, item in enumerate(body.videos):
        if item.video_id is not None:
            video = db.get(Video, item.video_id)
            key = item.video_id
        else:
            video = db.scalar(select(Video).where(Video.dataset_video_id == item.dataset_video_id))
            key = item.dataset_video_id
        if video is None:
            errors.append(f"videos[{i}]: 영상 '{key}'를 찾을 수 없습니다")
            continue
        if video.id in seen:
            errors.append(f"videos[{i}]: 영상 '{key}'가 중복됩니다")
            continue
        seen.add(video.id)
        for j, ev in enumerate(item.events):
            if ev.end_sec > video.duration_sec + 1e-6:
                errors.append(
                    f"videos[{i}].events[{j}]: end_sec({ev.end_sec})가 영상 길이({video.duration_sec})를 넘습니다"
                )
        targets.append((video, item))
    if errors:
        raise LabelImportError(errors)

    labels = 0
    for video, item in targets:
        apply_video_meta(db, video, item.model_dump(include={"split", "scenario_tags", "source", "license_note"},
                                                     exclude_none=True))
        for old in list(video.labels):
            db.delete(old)
        db.flush()
        for ev in item.events:
            db.add(GroundTruthLabel(
                video_id=video.id, event_type=ev.event_type, start_sec=ev.start_sec, end_sec=ev.end_sec,
                annotator=body.annotator, guideline_version=body.guideline_version, note=ev.note,
            ))
            labels += 1
        video.label_status = "LABELED"
    db.flush()
    return {
        "videos": len(targets),
        "labels": labels,
        "normal_videos": sum(1 for _, item in targets if not item.events),
    }
