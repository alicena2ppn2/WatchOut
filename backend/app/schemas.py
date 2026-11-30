from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

RunStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"]
JobStage = Literal["PREPROCESSING", "ANALYZING", "VERIFYING"]
EventType = Literal["unpaid_exit", "vandalism", "long_stay", "smoking", "abandonment", "normal", "unclear"]
AbnormalType = Literal["unpaid_exit", "vandalism", "long_stay", "smoking", "abandonment"]
CandidateSource = Literal["uniform", "xml", "manual"]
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
    camera_name: str | None = None
    dataset_video_id: str | None = None
    split: Literal["dev", "test"] | None = None
    source: str | None = None
    license_note: str | None = None
    scenario_tags: list[str] = Field(default_factory=list)
    label_status: Literal["UNLABELED", "LABELED"] = "UNLABELED"


ScenarioTag = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]


class VideoMetaUpdate(BaseModel):
    """평가용 메타데이터 수정. 보낸 항목만 바꾼다."""

    dataset_video_id: str | None = Field(default=None, min_length=1, max_length=200)
    camera_name: str | None = Field(default=None, max_length=100)
    split: Literal["dev", "test"] | None = None
    source: str | None = Field(default=None, max_length=500)
    license_note: str | None = Field(default=None, max_length=1000)
    scenario_tags: list[ScenarioTag] | None = Field(
        default=None, description="예: normal_business, occlusion, low_light, overlapping"
    )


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


class ClaimOut(Claim):
    # 최근 근거 검증 결과 (검증 전이면 null)
    verdict: Literal["SUPPORTED", "CONTRADICTED", "INSUFFICIENT"] | None = None
    verdict_reason: str | None = None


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
    camera_name: str | None = None
    is_mock: bool
    segment_id: str
    # 입력: 모델에게 보여 준 후보 구간과 그 출처 (xml이면 데이터셋 주석에서 온 조건부 구간)
    candidate_source: CandidateSource
    candidate_start_sec: float | None
    candidate_end_sec: float | None
    # 출력: VLM이 프레임을 보고 판정한 유형·구간
    event_type: EventType
    start_sec: float
    end_sec: float
    # 영상 촬영 시작 시각(recorded_at)을 알면 실제 시각 (UTC ISO 8601), 모르면 null
    start_at: str | None = None
    end_at: str | None = None
    summary: str
    confidence: Confidence
    people_count: int | None
    priority: int
    verification_status: VerificationStatus
    review_status: ReviewStatus
    created_at: str


class EventDetail(EventOut):
    claims: list[ClaimOut]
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


# ── ground_truth_labels ───────────────────────────────────
# 데이터셋 클래스명도 받는다 (수빈님 전처리 폴더명 기준)
LABEL_ALIASES = {
    "theft": "unpaid_exit", "damage": "vandalism", "broken": "vandalism",
    "smoke": "smoking", "abandon": "abandonment", "dumping": "abandonment",
}


class LabelIn(BaseModel):
    event_type: str
    start_sec: float = Field(ge=0)
    end_sec: float = Field(ge=0)
    note: str | None = None

    @model_validator(mode="after")
    def _check(self):
        self.event_type = LABEL_ALIASES.get(self.event_type, self.event_type)
        if self.event_type not in get_args(AbnormalType):
            allowed = ", ".join(get_args(AbnormalType))
            raise ValueError(f"event_type '{self.event_type}'는 정답 라벨 유형이 아닙니다 (가능: {allowed})")
        if self.start_sec > self.end_sec:
            raise ValueError("start_sec는 end_sec보다 클 수 없습니다")
        return self


class VideoLabelsIn(BaseModel):
    """영상 1개의 라벨 전체. 이상행동이 없는 정상 영상은 events를 빈 목록으로 보낸다."""

    video_id: str | None = None
    dataset_video_id: str | None = None
    split: Literal["dev", "test"] | None = None
    scenario_tags: list[ScenarioTag] | None = None
    source: str | None = None
    license_note: str | None = None
    events: list[LabelIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_id(self):
        if (self.video_id is None) == (self.dataset_video_id is None):
            raise ValueError("video_id와 dataset_video_id 중 하나만 지정하세요")
        return self


class LabelImport(BaseModel):
    annotator: str = Field(min_length=1, max_length=100)
    guideline_version: str = Field(min_length=1, max_length=50, description="라벨링 기준 문서 버전")
    videos: list[VideoLabelsIn] = Field(min_length=1, max_length=2000)


class LabelOut(ORM):
    id: str
    video_id: str
    event_type: AbnormalType
    start_sec: float
    end_sec: float
    annotator: str
    guideline_version: str
    note: str | None
    created_at: str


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
    # 구간을 만든 방법: uniform(영상 전체를 나눔) / xml(데이터셋 주석 구간) / manual
    source: CandidateSource = "uniform"


class PreprocessingFrame(BaseModel):
    frame_id: str
    segment_id: str
    timestamp_sec: float = Field(ge=0)  # 원본 영상 기준 초
    storage_key: str
    source_frame_index: int | None = Field(default=None, ge=0)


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
    # 시간은 둘 중 한 쌍만 쓴다.
    #   start_sec / end_sec   : 원본 영상 시작 기준 초 (vlm/README.md 6.2 — 현재 VLM 담당 기준)
    #   start_time / end_time : VLM_TIME_BASIS 설정에 따라 해석
    start_sec: float | None = Field(default=None, ge=0)
    end_sec: float | None = Field(default=None, ge=0)
    start_time: float | str | None = None
    end_time: float | str | None = None
    event_type: EventType
    summary: str = Field(min_length=1)
    claims: list[Claim] = Field(default_factory=list)
    people_count: int | None = Field(default=None, ge=0)
    confidence: Confidence
    uncertain_points: list[str] = Field(default_factory=list)
    # 선택: 근거 프레임별 설명 {frame_id: 설명}. 프론트 근거 프레임 뷰어(frames[].d)에 표시
    frame_descriptions: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_time_pair(self):
        has_sec = self.start_sec is not None or self.end_sec is not None
        has_time = self.start_time is not None or self.end_time is not None
        if has_sec == has_time:
            raise ValueError("start_sec/end_sec 또는 start_time/end_time 중 한 쌍만 보내야 합니다")
        if has_sec and (self.start_sec is None or self.end_sec is None):
            raise ValueError("start_sec와 end_sec를 함께 보내야 합니다")
        if has_time and (self.start_time is None or self.end_time is None):
            raise ValueError("start_time과 end_time을 함께 보내야 합니다")
        return self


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
