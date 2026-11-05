import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Video
from app.schemas import LabelOut, VideoMetaUpdate, VideoOut
from app.serializers import video_out
from app.services import storage
from app.services.labels import DuplicateDatasetId, apply_video_meta
from app.services.results import load_preprocessing
from app.services.video_probe import VideoProbeError, probe_duration_sec
from app.utils import new_id, parse_aware_datetime

router = APIRouter(prefix="/videos", tags=["videos"])

ALLOWED_EXT = {".mp4", ".avi", ".mov", ".mkv"}
MEDIA_TYPES = {".mp4": "video/mp4", ".avi": "video/x-msvideo", ".mov": "video/quicktime", ".mkv": "video/x-matroska"}


@router.post("", response_model=VideoOut, status_code=201)
def upload_video(
    file: UploadFile,
    recorded_at: str | None = Form(default=None, description="타임존 포함 촬영 시작 시각. 모르면 비움"),
    camera_name: str | None = Form(default=None, max_length=100, description="화면 표시용 카메라 이름"),
    db: Session = Depends(get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"지원하지 않는 형식입니다: {ext or '확장자 없음'}")

    recorded_utc = None
    if recorded_at:
        try:
            recorded_utc = parse_aware_datetime(recorded_at)
        except ValueError as e:
            raise HTTPException(422, f"recorded_at 형식 오류: {e}") from e

    video_id = new_id()
    storage_key = f"videos/{video_id}{ext}"
    dest = storage.resolve(storage_key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    if dest.stat().st_size > settings.max_upload_mb * 1024 * 1024:
        dest.unlink(missing_ok=True)
        raise HTTPException(413, f"파일이 {settings.max_upload_mb}MB를 넘습니다")

    try:
        duration = probe_duration_sec(dest)
    except VideoProbeError as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(e)) from e

    video = Video(
        id=video_id,
        original_name=file.filename,
        storage_key=storage_key,
        duration_sec=duration,
        recorded_at=recorded_utc,
        camera_name=camera_name or None,
    )
    db.add(video)
    db.commit()
    return video_out(video)


@router.get("", response_model=list[VideoOut])
def list_videos(limit: int = 50, offset: int = 0, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    videos = db.scalars(
        select(Video).order_by(Video.created_at.desc()).limit(limit).offset(max(0, offset))
    ).all()
    return [video_out(v) for v in videos]


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    return video_out(video)


@router.patch("/{video_id}", response_model=VideoOut)
def update_video_meta(video_id: str, body: VideoMetaUpdate, db: Session = Depends(get_db)):
    """평가용 메타데이터(데이터셋 ID·분할·출처·이용 조건·시나리오 태그) 수정."""
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    try:
        apply_video_meta(db, video, body.model_dump(exclude_unset=True))
    except DuplicateDatasetId as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return video_out(video)


@router.get("/{video_id}/labels", response_model=list[LabelOut])
def list_video_labels(video_id: str, db: Session = Depends(get_db)):
    """독립 정답 라벨 목록 (평가 전용 — 분석 파이프라인은 읽지 않는다)."""
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    return video.labels


@router.get("/{video_id}/file", response_class=FileResponse)
def get_video_file(video_id: str, db: Session = Depends(get_db)):
    """원본 영상 파일 (브라우저 <video>에서 Range 요청으로 재생 가능)."""
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    path = storage.resolve(video.storage_key)
    if not path.is_file():
        raise HTTPException(404, "영상 파일이 저장소에 없습니다")
    return FileResponse(path, media_type=MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream"))


@router.delete("/{video_id}", status_code=204)
def delete_video(video_id: str, db: Session = Depends(get_db)):
    """영상과 그 분석·사건·근거·승인·리포트·로그를 모두 삭제한다."""
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")

    # 영상의 모든 분석 결과가 함께 삭제되므로 원본·전처리 프레임·근거 이미지 파일도 지운다.
    keys = [video.storage_key]
    for job in video.jobs:
        keys.extend(f.storage_key for f in load_preprocessing(job).frames)
        for event in job.events:
            keys.extend(f.storage_key for f in event.evidence_frames)

    db.delete(video)
    db.commit()
    for key in set(keys):
        storage.delete(key)
