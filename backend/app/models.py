"""DB 모델 — Notion ERD(10개 테이블) 기준

- ID는 TEXT UUID (event_decisions만 INTEGER 자동 증가)
- 시간은 UTC ISO 8601 문자열, 영상 구간은 원본 기준 초(REAL)
- JSON은 TEXT에 직렬화하고 빈 목록은 "[]"로 저장
- 허용값은 CHECK 제약으로 제한 (값 목록은 아래 상수와 함께 수정)
"""
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.utils import new_id, utc_now

# ── 허용값 ────────────────────────────────────────────────
RUN_STATUSES = ("QUEUED", "RUNNING", "SUCCEEDED", "FAILED")
JOB_STAGES = ("PREPROCESSING", "ANALYZING", "VERIFYING")
# 유형 코드는 데이터 담당이 최종 변경하면 이 목록·문서를 함께 수정한다.
EVENT_TYPES = ("unpaid_exit", "vandalism", "long_stay", "smoking", "normal", "unclear")
CONFIDENCES = ("high", "medium", "low")
VERIFICATION_STATUSES = ("PENDING", "SUPPORTED", "CONTRADICTED", "INSUFFICIENT")
DECISIONS = ("APPROVED", "REJECTED")
GUIDANCE_STATUSES = ("PENDING", "AVAILABLE", "NOT_FOUND")
LOG_STATUSES = ("RUNNING", "SUCCEEDED", "FAILED")


def _in(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


# ── 영상·분석 ─────────────────────────────────────────────
class Video(Base):
    __tablename__ = "videos"
    __table_args__ = (CheckConstraint("duration_sec >= 0", name="ck_videos_duration"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    original_name: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    duration_sec: Mapped[float] = mapped_column(Float)
    recorded_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, default=utc_now)

    jobs: Mapped[list["AnalysisJob"]] = relationship(
        back_populates="video", cascade="all, delete-orphan", passive_deletes=True
    )


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (
        CheckConstraint(_in("status", RUN_STATUSES), name="ck_analysis_jobs_status"),
        CheckConstraint(f"stage IS NULL OR {_in('stage', JOB_STAGES)}", name="ck_analysis_jobs_stage"),
        Index("ix_analysis_jobs_video_created", "video_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(Text, ForeignKey("videos.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(Text, default="QUEUED")
    stage: Mapped[str | None] = mapped_column(Text)
    preprocessing_json: Mapped[str | None] = mapped_column(Text)
    config_json: Mapped[str] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, default=utc_now)
    started_at: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[str | None] = mapped_column(Text)

    video: Mapped[Video] = relationship(back_populates="jobs")
    events: Mapped[list["Event"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", passive_deletes=True
    )
    logs: Mapped[list["ExecutionLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", passive_deletes=True
    )


class Event(Base):
    """구간별 VLM 분석 결과. 사건 후보뿐 아니라 normal·unclear 결과도 보존한다."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(_in("event_type", EVENT_TYPES), name="ck_events_event_type"),
        CheckConstraint(_in("confidence", CONFIDENCES), name="ck_events_confidence"),
        CheckConstraint("people_count IS NULL OR people_count >= 0", name="ck_events_people_count"),
        CheckConstraint(_in("verification_status", VERIFICATION_STATUSES), name="ck_events_verification"),
        CheckConstraint("start_sec >= 0 AND start_sec <= end_sec", name="ck_events_time_range"),
        Index("ix_events_job_start", "analysis_job_id", "start_sec"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    analysis_job_id: Mapped[str] = mapped_column(Text, ForeignKey("analysis_jobs.id", ondelete="CASCADE"))
    segment_id: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text)
    start_sec: Mapped[float] = mapped_column(Float)
    end_sec: Mapped[float] = mapped_column(Float)
    summary: Mapped[str] = mapped_column(Text)
    claims_json: Mapped[str] = mapped_column(Text, default="[]")
    confidence: Mapped[str] = mapped_column(Text)
    people_count: Mapped[int | None] = mapped_column(Integer)
    uncertain_points_json: Mapped[str] = mapped_column(Text, default="[]")
    # TODO: 세부 산정 기준은 팀 합의 후 반영 (현재 기본값 0)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    verification_status: Mapped[str] = mapped_column(Text, default="PENDING")
    verification_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, default=utc_now)

    job: Mapped[AnalysisJob] = relationship(back_populates="events")
    evidence_frames: Mapped[list["EvidenceFrame"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvidenceFrame.timestamp_sec",
    )
    decisions: Mapped[list["EventDecision"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EventDecision.id",
    )


class EvidenceFrame(Base):
    __tablename__ = "evidence_frames"
    __table_args__ = (
        UniqueConstraint("event_id", "frame_id", name="uq_evidence_frames_event_frame"),
        CheckConstraint("timestamp_sec >= 0", name="ck_evidence_frames_timestamp"),
        Index("ix_evidence_frames_event_ts", "event_id", "timestamp_sec"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.id", ondelete="CASCADE"))
    frame_id: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    timestamp_sec: Mapped[float] = mapped_column(Float)
    description: Mapped[str | None] = mapped_column(Text)

    event: Mapped[Event] = relationship(back_populates="evidence_frames")


# ── 점주 검토·리포트 ───────────────────────────────────────
class EventDecision(Base):
    """점주 승인 이력. 사건별 가장 큰 id가 최신 결정이다."""

    __tablename__ = "event_decisions"
    __table_args__ = (
        CheckConstraint(_in("decision", DECISIONS), name="ck_event_decisions_decision"),
        Index("ix_event_decisions_event_id", "event_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(Text, ForeignKey("events.id", ondelete="CASCADE"))
    decision: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, default=utc_now)

    event: Mapped[Event] = relationship(back_populates="decisions")
    reports: Mapped[list["Report"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan", passive_deletes=True
    )


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(_in("status", RUN_STATUSES), name="ck_reports_status"),
        CheckConstraint(_in("guidance_status", GUIDANCE_STATUSES), name="ck_reports_guidance"),
        Index("ix_reports_decision_created", "decision_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    decision_id: Mapped[int] = mapped_column(Integer, ForeignKey("event_decisions.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(Text, default="QUEUED")
    content_json: Mapped[str | None] = mapped_column(Text)
    guidance_status: Mapped[str] = mapped_column(Text, default="PENDING")
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, default=utc_now)
    finished_at: Mapped[str | None] = mapped_column(Text)

    decision: Mapped[EventDecision] = relationship(back_populates="reports")
    sources: Mapped[list["ReportSource"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ReportSource.rank",
    )
    logs: Mapped[list["ExecutionLog"]] = relationship(
        back_populates="report", cascade="all, delete-orphan", passive_deletes=True
    )


# ── RAG·출처 ──────────────────────────────────────────────
class Document(Base):
    """대응 문서. 개정 시 새 문서 버전 행을 추가한다."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    collected_at: Mapped[str] = mapped_column(Text, default=utc_now)

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentChunk.chunk_index",
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_doc_index"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(Text, ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    locator: Mapped[str | None] = mapped_column(Text)
    vector_id: Mapped[str | None] = mapped_column(Text, unique=True)  # Chroma 항목 ID

    document: Mapped[Document] = relationship(back_populates="chunks")


class ReportSource(Base):
    __tablename__ = "report_sources"
    __table_args__ = (
        UniqueConstraint("report_id", "chunk_id", name="uq_report_sources_report_chunk"),
        CheckConstraint("cited IN (0, 1)", name="ck_report_sources_cited"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(Text, ForeignKey("reports.id", ondelete="CASCADE"))
    chunk_id: Mapped[str] = mapped_column(Text, ForeignKey("document_chunks.id", ondelete="RESTRICT"))
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[float | None] = mapped_column(Float)
    cited: Mapped[int] = mapped_column(Integer, default=0)

    report: Mapped[Report] = relationship(back_populates="sources")
    chunk: Mapped[DocumentChunk] = relationship()


# ── 실행 기록 ─────────────────────────────────────────────
class ExecutionLog(Base):
    """단계별 실행 로그. 분석 작업 또는 리포트 중 정확히 하나에 연결한다."""

    __tablename__ = "execution_logs"
    __table_args__ = (
        CheckConstraint(_in("status", LOG_STATUSES), name="ck_execution_logs_status"),
        CheckConstraint(
            "(analysis_job_id IS NOT NULL) + (report_id IS NOT NULL) = 1",
            name="ck_execution_logs_one_parent",
        ),
        Index("ix_execution_logs_job", "analysis_job_id"),
        Index("ix_execution_logs_report", "report_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True, default=new_id)
    analysis_job_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("analysis_jobs.id", ondelete="CASCADE")
    )
    report_id: Mapped[str | None] = mapped_column(Text, ForeignKey("reports.id", ondelete="CASCADE"))
    event_id: Mapped[str | None] = mapped_column(Text, ForeignKey("events.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    started_at: Mapped[str] = mapped_column(Text, default=utc_now)
    finished_at: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(Text)
    result_json: Mapped[str | None] = mapped_column(Text)

    job: Mapped[AnalysisJob | None] = relationship(back_populates="logs")
    report: Mapped[Report | None] = relationship(back_populates="logs")
