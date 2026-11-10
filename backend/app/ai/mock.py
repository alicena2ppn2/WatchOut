"""mock AI 모듈 — 실제 AI·GPU·유료 API를 호출하지 않는다.

- 모든 결과에 mock 표시(요약 앞 [MOCK], is_mock=True, generator='mock-*')를 남긴다.
- 근거 이미지는 업로드된 영상에서 실제로 잘라낸 프레임 파일만 쓴다. 없는 파일을 근거로 내지 않는다.
- 동작은 결정적이다. 작업 생성 시 config.mock 으로 시나리오를 바꿀 수 있다 (테스트·화면 개발용).

    {"provider": "mock", "mock": {"vlm": "default", "verify": "default", "rag": "default"}}
"""
import json
from typing import Any

import cv2
from sqlalchemy import or_, select

from app import db as dbmod
from app.ai.interfaces import (
    ClaimVerdict,
    EventForVerification,
    GuidanceDraft,
    ModuleInfo,
    Providers,
    ReportDraft,
    RetrievalError,
    RetrievalHit,
    RetrievalQuery,
    VerificationResult,
    VideoContext,
    VlmResponse,
)
from app.config import settings
from app.models import Document, DocumentChunk
from app.schemas import Preprocessing, PreprocessingFrame, PreprocessingSegment
from app.services import storage
from app.services.time_basis import from_source_seconds

MOCK_SCENARIOS = {
    # VLM 출력: 정상 / 빈 결과 / JSON 깨짐 / 규격 위반 / 없는 프레임 ID / 시간 범위 초과 / 호출 실패
    "vlm": ("default", "empty", "invalid_json", "bad_schema", "unknown_frame", "time_out_of_range", "error"),
    # 검증: 기본 / 처음 반박 후 재분석하면 지지 / 계속 반박 / 판단 불가
    "verify": ("default", "contradict_then_support", "always_contradict", "insufficient"),
    # 검색: 기존 문서 조각에서 키워드 검색 / 결과 없음 / 검색 장애
    "rag": ("default", "empty", "error"),
}


def scenario(options: dict[str, Any], key: str) -> str:
    return (options.get("mock") or {}).get(key, "default")


class MockPreprocessor:
    """영상을 같은 길이 구간으로 나누고, 구간마다 실제 프레임 2장을 잘라 저장한다.

    사람 추적·체류 계산은 하지 않는다 (dwell_sec_by_track은 빈 값).
    """

    info = ModuleInfo(name="mock-preprocessor", model_version="mock", is_mock=True)
    max_frames = 8

    def run(self, video: VideoContext, options: dict[str, Any]) -> Preprocessing:
        windows = self._windows(video, options)
        per_segment = min(int(options.get("num_frames") or 2), self.max_frames)
        cap = cv2.VideoCapture(str(video.path))
        if not cap.isOpened():
            raise RuntimeError("mock 전처리: 영상을 열 수 없습니다")
        segments, frames = [], []
        try:
            for i, (start, end, source) in enumerate(windows):
                seg_id = f"seg_{i + 1:02d}"
                segments.append(PreprocessingSegment(segment_id=seg_id, start_sec=start, end_sec=end, source=source))
                for k in range(per_segment):
                    ratio = (k + 1) / (per_segment + 1)
                    ts = round(start + (end - start) * ratio, 3)
                    frame_id = f"f_{i + 1:02d}_{k + 1}"
                    key = f"frames/{video.job_id}/{frame_id}.jpg"
                    if self._save_frame(cap, ts, key):
                        frames.append(
                            PreprocessingFrame(frame_id=frame_id, segment_id=seg_id, timestamp_sec=ts, storage_key=key)
                        )
        finally:
            cap.release()
        return Preprocessing(generator=self.info.name, segments=segments, frames=frames, dwell_sec_by_track={})

    @staticmethod
    def _windows(video: VideoContext, options: dict[str, Any]) -> list[tuple[float, float, str]]:
        """frame_strategy=candidate면 주어진 후보 구간, 아니면 영상 전체를 같은 길이로 나눈다."""
        if options.get("frame_strategy") == "candidate":
            return [
                (round(float(c["start_sec"]), 3), round(min(float(c["end_sec"]), video.duration_sec), 3),
                 c.get("source", "xml"))
                for c in options["candidates"]
            ]
        n = max(1, int(options.get("segment_count") or settings.mock_segment_count))
        length = video.duration_sec / n
        return [(round(i * length, 3), round((i + 1) * length, 3), "uniform") for i in range(n)]

    @staticmethod
    def _save_frame(cap, ts: float, key: str) -> bool:
        cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000)
        ok, img = cap.read()
        if not ok or img is None:
            return False
        path = storage.resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(path), img))


class MockVlm:
    """구간 순서대로 고정된 결과를 낸다: 1번째 unpaid_exit, 2번째 normal, 3번째 unclear, 이후 normal."""

    info = ModuleInfo(name="mock-vlm", model_version="mock", prompt_version="mock", is_mock=True)

    def analyze(self, video, segment, frames, options) -> VlmResponse:
        mode = scenario(options, "vlm")
        if mode == "error":
            raise RuntimeError("mock VLM 호출 실패 (시나리오: error)")
        if mode == "empty":
            return VlmResponse("[]")
        if mode == "invalid_json":
            return VlmResponse('{"segment_id": "' + segment.segment_id + '", "event_type": ')

        index = int(segment.segment_id.split("_")[-1]) - 1
        item = self._item(video, segment, frames, index)
        if mode == "bad_schema":
            item["event_type"] = "theft"  # 합의 목록에 없는 값
            item.pop("summary")
        elif mode == "unknown_frame" and item["claims"]:
            item["claims"][0]["frame_ids"] = ["f_99_9"]
        elif mode == "time_out_of_range":
            item["end_time"] = self._t(video.duration_sec + 10, segment, video)
        return VlmResponse(json.dumps(item, ensure_ascii=False))

    def reanalyze(self, video, segment, frames, previous, verification, options) -> VlmResponse:
        index = int(segment.segment_id.split("_")[-1]) - 1
        item = self._item(video, segment, frames, index)
        item["summary"] = item["summary"].replace("[MOCK]", "[MOCK 재분석]", 1)
        contradicted = {v.claim_id for v in verification.verdicts if v.verdict == "CONTRADICTED"}
        for c in item["claims"]:
            if c["claim_id"] in contradicted:
                c["text"] = f"(재분석) {c['text']}"
        return VlmResponse(json.dumps(item, ensure_ascii=False))

    def _t(self, source_sec: float, segment: PreprocessingSegment, video: VideoContext):
        return from_source_seconds(
            source_sec, basis=settings.vlm_time_basis, segment=segment, recorded_at=video.recorded_at
        )

    def _item(self, video, segment, frames, index: int) -> dict[str, Any]:
        ids = [f.frame_id for f in frames]
        span = segment.end_sec - segment.start_sec
        start, end = segment.start_sec + span * 0.1, segment.start_sec + span * 0.9
        base = {
            "video_id": video.video_id,
            "segment_id": segment.segment_id,
            "start_time": self._t(start, segment, video),
            "end_time": self._t(end, segment, video),
        }
        if index == 0 and ids:
            return base | {
                "event_type": "unpaid_exit",
                "summary": "[MOCK] 진열대에서 상품을 집은 뒤 결제 단말을 거치지 않고 출입문 쪽으로 이동",
                "claims": [
                    {"claim_id": "c1", "text": "[MOCK] 진열대에서 상품을 집음", "frame_ids": ids[:1]},
                    {"claim_id": "c2", "text": "[MOCK] 출입문 쪽으로 이동함", "frame_ids": ids[-1:]},
                ],
                "people_count": 1,
                "confidence": "high",
                "uncertain_points": ["[MOCK] 결제 단말이 가려져 결제 여부 확인 불가"],
            }
        if index == 2 and ids:
            return base | {
                "event_type": "unclear",
                "summary": "[MOCK] 화면이 어두워 행동을 판단하기 어려움",
                "claims": [{"claim_id": "c1", "text": "[MOCK] 사람 1명이 화면 가장자리에 있음", "frame_ids": ids[:1]}],
                "people_count": None,
                "confidence": "low",
                "uncertain_points": ["[MOCK] 저조도로 손동작 확인 불가"],
            }
        return base | {
            "event_type": "normal",
            "summary": "[MOCK] 특이사항 없음",
            "claims": [],
            "people_count": 0,
            "confidence": "medium",
            "uncertain_points": [],
        }


class MockVerifier:
    info = ModuleInfo(name="mock-verifier", model_version="mock", is_mock=True)

    def verify(self, event: EventForVerification, attempt: int, options) -> VerificationResult:
        mode = scenario(options, "verify")
        verdicts = []
        for c in event.claims:
            cid = c["claim_id"]
            if mode == "insufficient" or event.event_type == "unclear":
                verdicts.append(ClaimVerdict(cid, "INSUFFICIENT", "[MOCK] 근거 프레임만으로 확인 불가"))
            elif mode == "always_contradict" or (mode == "contradict_then_support" and attempt == 1):
                verdict = "CONTRADICTED" if cid == event.claims[-1]["claim_id"] else "SUPPORTED"
                verdicts.append(ClaimVerdict(cid, verdict, f"[MOCK] 시도 {attempt}: 근거 프레임과 {'불일치' if verdict == 'CONTRADICTED' else '일치'}"))
            else:
                verdicts.append(ClaimVerdict(cid, "SUPPORTED", "[MOCK] 근거 프레임과 일치"))
        return VerificationResult(verdicts)


class MockRetriever:
    """이미 DB에 있는 document_chunks에서 사건 유형 키워드로 찾는다. 문서가 없으면 결과 없음."""

    info = ModuleInfo(name="mock-retriever", model_version="mock", is_mock=True)
    KEYWORDS = {
        "unpaid_exit": ["절도", "미결제", "도난"],
        "vandalism": ["손괴", "파손"],
        "smoking": ["흡연"],
        "long_stay": ["체류", "퇴거"],
        "abandonment": ["투기", "유기", "폐기물"],
        "unclear": [],
        "normal": [],
    }

    def search(self, query: RetrievalQuery, options) -> list[RetrievalHit]:
        mode = scenario(options, "rag")
        if mode == "error":
            raise RetrievalError("mock 검색 장애 (시나리오: rag=error)")
        if mode == "empty":
            return []
        words = self.KEYWORDS.get(query.event_type, [])
        if not words:
            return []
        db = dbmod.SessionLocal()
        try:
            stmt = (
                select(DocumentChunk.id)
                .join(Document)
                .where(or_(*[DocumentChunk.content.contains(w) for w in words]))
                .order_by(Document.collected_at, DocumentChunk.chunk_index)
                .limit(3)
            )
            ids = db.scalars(stmt).all()
        finally:
            db.close()
        # mock은 점수를 계산하지 않는다 (score=None)
        return [RetrievalHit(chunk_id=cid, rank=i + 1, score=None) for i, cid in enumerate(ids)]


class MockReportGenerator:
    """검색된 조각을 그대로 인용하는 안내만 만든다. 검색 결과가 없으면 안내를 만들지 않는다."""

    info = ModuleInfo(name="mock-report-generator", model_version="mock", prompt_version="mock", is_mock=True)

    def generate(self, event, hits, options) -> ReportDraft:
        if not hits:
            return ReportDraft(guidance=[])
        db = dbmod.SessionLocal()
        try:
            guidance = []
            for h in hits[:2]:
                chunk = db.get(DocumentChunk, h.chunk_id)
                if chunk is None:
                    continue
                excerpt = chunk.content[:80]
                guidance.append(
                    GuidanceDraft(text=f"[MOCK] '{chunk.document.title}' 참고: {excerpt}", chunk_ids=[chunk.id])
                )
        finally:
            db.close()
        return ReportDraft(guidance=guidance)


def build_mock_rag_providers(retrieve_fn=None) -> Providers:
    """분석은 mock, 법령 검색·안내는 실제 RAG 모듈(rag/)."""
    from app.ai.rag_adapter import RagReportGenerator, RagRetriever

    retriever = RagRetriever(retrieve_fn)
    return Providers(
        name="mock+rag",
        preprocessor=MockPreprocessor(),
        vlm=MockVlm(),
        verifier=MockVerifier(),
        retriever=retriever,
        report_generator=RagReportGenerator(retriever),
    )


def build_mock_providers() -> Providers:
    return Providers(
        name="mock",
        preprocessor=MockPreprocessor(),
        vlm=MockVlm(),
        verifier=MockVerifier(),
        retriever=MockRetriever(),
        report_generator=MockReportGenerator(),
    )
