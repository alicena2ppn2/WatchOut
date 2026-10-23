from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import JobStatus


class VideoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size_bytes: int
    duration_sec: float | None
    uploaded_at: datetime


class JobCreate(BaseModel):
    video_id: int


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    video_id: int
    status: JobStatus
    progress: int
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None
