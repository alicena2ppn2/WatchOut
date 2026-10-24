from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"]
JobStage = Literal["PREPROCESSING", "ANALYZING", "VERIFYING"]
EventType = Literal["unpaid_exit", "vandalism", "long_stay", "smoking", "normal", "unclear"]
Confidence = Literal["high", "medium", "low"]
VerificationStatus = Literal["PENDING", "SUPPORTED", "CONTRADICTED", "INSUFFICIENT"]
Decision = Literal["APPROVED", "REJECTED"]
GuidanceStatus = Literal["PENDING", "AVAILABLE", "NOT_FOUND"]
# 승인 이력이 없으면 검토 대기
ReviewStatus = Literal["PENDING_REVIEW", "APPROVED", "REJECTED"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── videos ────────────────────────────────────────────────
class VideoOut(ORM):
    id: str
    original_name: str
    duration_sec: float
    recorded_at: str | None
    created_at: str
    file_url: str  # 원본 영상 조회 경로


# ── analysis_jobs ─────────────────────────────────────────
class JobCreate(BaseModel):
    video_id: str
    config: dict[str, Any] | None = Field(
        default=None,
        description='분석 설정. 생략하면 서버 기본값. 예: {"provider": "mock", "mock": {"vlm": "default"}}',
    )


class JobOut(BaseModel):
    id: str
    video_id: str
    is_mock: bool  # true면 AI 대신 mock 모듈 결과
    status: RunStatus
    stage: JobStage | None
    config: dict[str, Any]
    preprocessing: dict[str, Any] | None
    error_message: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None


# ── events ────────────────────────────────────────────────
class Claim(BaseModel):
    claim_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    frame_ids: list[str] = Field(default_factory=list)


class EvidenceFrameOut(BaseModel):
    id: str
    frame_id: str
    storage_key: str
    timestamp_sec: float
    description: str | None
    image_url: str  # 근거 이미지 조회 경로 (파일이 없으면 404)


class DecisionCreate(BaseModel):
    decision: Decision
    note: str | None = None


class DecisionOut(ORM):
    id: int
    event_id: str
    decision: Decision
    note: str | None
    created_at: str
    report_id: str | None = None  # 승인 시 자동으로 생성 요청된 리포트


class EventOut(BaseModel):
    id: str
    analysis_job_id: str
    video_id: str
    is_mock: bool
    segment_id: str
    event_type: EventType
    start_sec: float
    end_sec: float
    summary: str
    confidence: Confidence
    people_count: int | None
    priority: int
    verification_status: VerificationStatus
    review_status: ReviewStatus
    created_at: str


class EventDetail(EventOut):
    claims: list[Claim]
    uncertain_points: list[str]
    verification_reason: str | None
    evidence_frames: list[EvidenceFrameOut]
    latest_decision: DecisionOut | None


# ── reports ───────────────────────────────────────────────
class ReportSourceOut(BaseModel):
    id: str
    chunk_id: str
    document_id: str
    document_title: str
    locator: str | None
    rank: int
    score: float | None
    cited: bool


class ReportOut(BaseModel):
    id: str
    decision_id: int
    event_id: str
    is_mock: bool
    status: RunStatus
    content: dict[str, Any] | None
    guidance_status: GuidanceStatus
    error_message: str | None
    created_at: str
    finished_at: str | None
    sources: list[ReportSourceOut]


# ── execution_logs ────────────────────────────────────────
class ExecutionLogOut(BaseModel):
    id: str
    analysis_job_id: str | None
    report_id: str | None
    event_id: str | None
    stage: str
    model_version: str | None
    prompt_version: str | None
    status: Literal["RUNNING", "SUCCEEDED", "FAILED"]
    started_at: str
    finished_at: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost: float | None
    currency: str | None
    result: Any | None


# ── AI 모듈 연결 규격 (vlm/ → backend) ────────────────────
class PreprocessingSegment(BaseModel):
    segment_id: str
    start_sec: float = Field(ge=0)  # 원본 영상 기준 초
    end_sec: float = Field(ge=0)


class PreprocessingFrame(BaseModel):
    frame_id: str
    segment_id: str
    timestamp_sec: float = Field(ge=0)  # 원본 영상 기준 초
    storage_key: str


class Preprocessing(BaseModel):
    """analysis_jobs.preprocessing_json 형식 (선정 구간·프레임·추적 ID별 체류 시간)"""

    generator: str | None = Field(default=None, description="결과를 만든 모듈 (mock이면 'mock-preprocessor')")
    segments: list[PreprocessingSegment] = Field(default_factory=list)
    frames: list[PreprocessingFrame] = Field(default_factory=list)
    dwell_sec_by_track: dict[str, float] = Field(default_factory=dict)


class VlmOutputItem(BaseModel):
    """VLM 출력 1건 — 팀 합의 규격(10/23 윤경님 페이지) 기준.

    start_time / end_time의 기준은 팀 합의 전이라 설정(VLM_TIME_BASIS)으로 해석하고,
    services/time_basis.py에서 원본 영상 기준 초로 변환한다.
    """

    video_id: str
    segment_id: str
    start_time: float | str
    end_time: float | str
    event_type: EventType
    summary: str = Field(min_length=1)
    claims: list[Claim] = Field(default_factory=list)
    people_count: int | None = Field(default=None, ge=0)
    confidence: Confidence
    uncertain_points: list[str] = Field(default_factory=list)


class VlmSegmentResult(BaseModel):
    """백엔드 내부 정규화 형식: 시간은 원본 영상 기준 초. events 1행에 대응."""

    segment_id: str
    start_sec: float = Field(ge=0)
    end_sec: float = Field(ge=0)
    event_type: EventType
    summary: str = Field(min_length=1)
    claims: list[Claim] = Field(default_factory=list)
    confidence: Confidence
    people_count: int | None = Field(default=None, ge=0)
    uncertain_points: list[str] = Field(default_factory=list)
    frame_descriptions: dict[str, str] = Field(
        default_factory=dict, description="frame_id → 근거 장면 설명 (선택)"
    )
