"""파일 저장소 — 원본 영상·근거 이미지. DB에는 storage_key(저장소 기준 상대 경로)만 저장한다."""
from pathlib import Path, PurePosixPath

from app.config import settings


def root() -> Path:
    return Path(settings.storage_dir)


def resolve(storage_key: str) -> Path:
    key = PurePosixPath(storage_key)
    if key.is_absolute() or ".." in key.parts:
        raise ValueError(f"잘못된 storage_key: {storage_key}")
    return root().joinpath(*key.parts)


def delete(storage_key: str) -> None:
    try:
        resolve(storage_key).unlink(missing_ok=True)
    except ValueError:
        pass
