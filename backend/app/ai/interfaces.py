"""AI 모듈 연결 인터페이스

파이프라인(services/pipeline.py)은 이 인터페이스만 호출한다.
실제 모듈(전처리·VLM·검증·RAG·리포트 생성)은 같은 메서드를 구현해
app/ai/registry.py에 등록하면 라우터·DB 코드를 바꾸지 않고 교체된다.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from app.schemas import Preprocessing, PreprocessingFrame, PreprocessingSegment

ClaimVerdictValue = Literal["SUPPORTED", "CONTRADICTED", "INSUFFICIENT"]


@dataclass
class Usage:
    """호출량·비용. 모르면 None으로 둔다 (mock은 항상 None)."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None
    currency: str | None = None


@dataclass
class ModuleInfo:
    name: str
    model_version: str | None = None
    prompt_version: str | None = None
    is_mock: bool = False


@dataclass
class VideoContext:
    video_id: str
    path: Path
    duration_sec: float
    recorded_at: str | None
    job_id: str
    original_name: str | None = None


@dataclass
class VlmResponse:
    """VLM 원문 응답. 파싱·스키마 검사는 백엔드(services/vlm_output.py)가 한다."""

    raw_text: str
    usage: Usage = field(default_factory=Usage)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class EventForVerification:
    event_id: str
    event_type: str
    summary: str
    start_sec: float
    end_sec: float
    claims: list[dict[str, Any]]
    uncertain_points: list[str]
    frames: list[PreprocessingFrame]


@dataclass
class ClaimVerdict:
    claim_id: str
    verdict: ClaimVerdictValue
    reason: str


@dataclass
class VerificationResult:
    verdicts: list[ClaimVerdict]
    usage: Usage = field(default_factory=Usage)


@dataclass
class RetrievalQuery:
    event_type: str
    summary: str
    claims: list[str]
    uncertain_points: list[str]
    event_id: str | None = None
    segment_id: str | None = None
    video_id: str | None = None
    confidence: str | None = None


@dataclass
class RetrievalHit:
    chunk_id: str  # document_chunks.id
    rank: int
    score: float | None = None


class RetrievalError(RuntimeError):
    """검색 장애. '결과 없음'(빈 목록)과 구분한다."""


@dataclass
class GuidanceDraft:
    text: str
    chunk_ids: list[str]  # 근거로 인용한 document_chunks.id


@dataclass
class ReportDraft:
    guidance: list[GuidanceDraft]
    usage: Usage = field(default_factory=Usage)
    warnings: list[str] = field(default_factory=list)  # 리포트에 그대로 보여 줄 주의 문구 (근거 인용 아님)


# ── 모듈 인터페이스 ────────────────────────────────────────
class Preprocessor(Protocol):
    """BE-03 구간 선정·체류 계산 (수빈님)"""

    info: ModuleInfo

    def run(self, video: VideoContext, options: dict[str, Any]) -> Preprocessing: ...


class VlmAnalyzer(Protocol):
    """BE-04 VLM 상황 분석 (공동)"""

    info: ModuleInfo

    def analyze(
        self,
        video: VideoContext,
        segment: PreprocessingSegment,
        frames: list[PreprocessingFrame],
        options: dict[str, Any],
    ) -> VlmResponse: ...

    def reanalyze(
        self,
        video: VideoContext,
        segment: PreprocessingSegment,
        frames: list[PreprocessingFrame],
        previous: EventForVerification,
        verification: VerificationResult,
        options: dict[str, Any],
    ) -> VlmResponse: ...


class Verifier(Protocol):
    """BE-05 근거 검증 (솔은님)"""

    info: ModuleInfo

    def verify(self, event: EventForVerification, attempt: int, options: dict[str, Any]) -> VerificationResult: ...


class Retriever(Protocol):
    """BE-08 대응 문서 검색·재정렬 (솔은님). 장애는 RetrievalError, 결과 없음은 빈 목록."""

    info: ModuleInfo

    def search(self, query: RetrievalQuery, options: dict[str, Any]) -> list[RetrievalHit]: ...


class ReportGenerator(Protocol):
    """BE-09 리포트 대응 안내 생성 (솔은님). 검색 결과로 뒷받침되는 안내만 만든다."""

    info: ModuleInfo

    def generate(
        self, event: EventForVerification, hits: list[RetrievalHit], options: dict[str, Any]
    ) -> ReportDraft: ...


@dataclass
class Providers:
    name: str
    preprocessor: Preprocessor
    vlm: VlmAnalyzer
    verifier: Verifier
    retriever: Retriever
    report_generator: ReportGenerator

    @property
    def is_mock(self) -> bool:
        """모듈 중 하나라도 mock이면 결과 전체를 mock으로 표시한다."""
        return any(
            m.info.is_mock
            for m in (self.preprocessor, self.vlm, self.verifier, self.retriever, self.report_generator)
        )
