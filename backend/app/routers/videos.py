import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Video
from app.schemas import VideoOut

router = APIRouter(prefix="/videos", tags=["videos"])

ALLOWED_EXT = {".mp4", ".avi", ".mov", ".mkv"}


@router.post("", response_model=VideoOut, status_code=201)
def upload_video(file: UploadFile, db: Session = Depends(get_db)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"지원하지 않는 형식입니다: {ext or '확장자 없음'}")

    storage = Path(settings.storage_dir) / "videos"
    storage.mkdir(parents=True, exist_ok=True)
    dest = storage / f"{uuid.uuid4().hex}{ext}"

    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    size = dest.stat().st_size
    if size > settings.max_upload_mb * 1024 * 1024:
        dest.unlink(missing_ok=True)
        raise HTTPException(413, f"파일이 {settings.max_upload_mb}MB를 넘습니다")

    video = Video(original_name=file.filename, file_path=str(dest), size_bytes=size)
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    return video


@router.delete("/{video_id}", status_code=204)
def delete_video(video_id: int, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(404, "영상을 찾을 수 없습니다")
    Path(video.file_path).unlink(missing_ok=True)
    db.delete(video)
    db.commit()
