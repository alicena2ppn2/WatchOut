"""RAG 모듈(rag/, 솔은님) 연결

rag/src/rag_service.py의 retrieve_for_segment(segment) 결과(schema_version 1.1)를
백엔드 리포트 출처 형식(documents → document_chunks → report_sources)으로 바꿔 저장한다.

- 조각 ID는 RAG 고정 chunk_id ("law:형법 제329조", "manual:<섹션>") — app/services/rag_documents.py
- 문서는 rag/export_chunks.py 출력을 app/scripts/seed_rag_documents로 미리 적재한다
- 경고(warnings)와 고른 항(paragraphs)은 같은 호출 결과를 리포트 생성에 넘겨 쓴다 (다시 호출하지 않음)
- RAG가 검색하지 않은 경우(status=skipped)는 '결과 없음'(빈 목록), 호출 실패는 RetrievalError
- 리포트 안내 문장은 LLM 없이 RAG 결과를 그대로 옮긴다. 유죄 여부를 단정하지 않는다.
  (리포트 생성 담당이 정해지면 RagReportGenerator만 교체)
"""
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app import db as dbmod
from app.ai.interfaces import (
    GuidanceDraft,
    ModuleInfo,
    ReportDraft,
    RetrievalError,
    RetrievalHit,
    RetrievalQuery,
)
from app.config import settings
from app.services.rag_documents import law_title, upsert_law, upsert_manual

RetrieveFn = Callable[[dict], dict]
DO_NOT_CITE = "인용하지 마세요"  # RAG 경고: 지식 베이스에 해당 법령이 없을 때


def load_retrieve_fn(rag_dir: str | None = None) -> RetrieveFn:
    """rag/ 폴더의 retrieve_for_segment를 불러온다 (langchain·chroma·bge-m3 설치와 build_kb.py 실행 필요)."""
    path = Path(rag_dir or settings.rag_dir).resolve()
    if not (path / "src" / "rag_service.py").is_file():
        raise RetrievalError(f"RAG 모듈을 찾을 수 없습니다: {path} (RAG_DIR 설정 확인)")
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    try:
        from src.rag_service import retrieve_for_segment  # type: ignore[import-not-found]
    except Exception as e:  # noqa: BLE001 — 의존성 미설치 등
        raise RetrievalError(f"RAG 모듈을 불러오지 못했습니다: {e}") from e
    return retrieve_for_segment


def save_rag_result(result: dict) -> tuple[list[RetrievalHit], list[dict]]:
    """RAG 결과 → document_chunks. (검색 결과, 안내 작성용 메타데이터) 반환.

    조각 ID는 RAG의 chunk_id를 그대로 쓴다. seed_rag_documents로 미리 적재했으면 그 행을 쓰고,
    없으면 결과 내용으로 만든다 (나중에 적재하면 조문 전체로 갱신됨).
    """
    hits, meta = [], []
    db = dbmod.SessionLocal()
    try:
        for law in result.get("legal_references", []):
            chunk_id = law.get("chunk_id") or f"law:{law['law_name']} {law['article_no']}"
            chunk, _ = upsert_law(
                db, chunk_id=chunk_id, law_name=law["law_name"], article_no=law["article_no"],
                article_title=law.get("article_title"), text=law["text"], source_file=law.get("source_file"),
                enforcement=law.get("enforcement"), overwrite=False,
            )
            meta.append({"chunk_id": chunk.id, "kind": "law", "match": law.get("match"),
                         "title": law_title(law["law_name"], law["article_no"], law.get("article_title")),
                         "paragraphs": law.get("paragraphs") or [], "enforcement": law.get("enforcement")})
            hits.append(RetrievalHit(chunk_id=chunk.id, rank=len(hits) + 1, score=law.get("distance")))
        for proc in result.get("procedure_references", []):
            chunk_id = proc.get("chunk_id") or f"manual:{proc['section']}"
            chunk, _ = upsert_manual(db, chunk_id=chunk_id, section=proc["section"], text=proc["text"],
                                     source_file=proc.get("source_file"), overwrite=False)
            meta.append({"chunk_id": chunk.id, "kind": "procedure", "section": proc.get("section")})
            hits.append(RetrievalHit(chunk_id=chunk.id, rank=len(hits) + 1, score=None))
        db.commit()
    finally:
        db.close()
    return hits, meta


class RagRetriever:
    """BE-08 대응 문서 검색 — rag/ 모듈 호출. score에는 RAG의 거리(작을수록 비슷, 고정 조문은 None)를 넣는다."""

    info = ModuleInfo(name="rag-retriever", model_version="bge-m3", is_mock=False)

    def __init__(self, retrieve_fn: RetrieveFn | None = None):
        self._fn = retrieve_fn
        self.context: dict[str, dict] = {}  # event_id → RAG 결과 (리포트 생성에서 사용)

    def search(self, query: RetrievalQuery, options: dict[str, Any]) -> list[RetrievalHit]:
        fn = self._fn or load_retrieve_fn()
        segment = {
            "segment_id": query.segment_id or query.event_id or "segment",
            "video_id": query.video_id, "event_type": query.event_type, "summary": query.summary,
            "confidence": query.confidence, "claims": [{"text": c} for c in query.claims],
            "uncertain_points": query.uncertain_points,
        }
        try:
            result = fn(segment)
        except RetrievalError:
            raise
        except Exception as e:  # noqa: BLE001
            raise RetrievalError(f"RAG 검색 실패: {e}") from e
        hits, meta = ([], []) if result.get("status") != "ok" else save_rag_result(result)
        self.context[query.event_id or segment["segment_id"]] = {"result": result, "meta": meta}
        return hits


class RagReportGenerator:
    """BE-09 대응 안내 — RAG 결과를 근거 인용과 함께 옮긴다 (LLM 미사용)."""

    info = ModuleInfo(name="rag-template-report", model_version=None, prompt_version="template-v1", is_mock=False)

    def __init__(self, retriever: RagRetriever):
        self.retriever = retriever

    def generate(self, event, hits, options) -> ReportDraft:
        ctx = self.retriever.context.pop(event.event_id, None) or {"result": {}, "meta": []}
        warnings = list(ctx["result"].get("warnings", []))
        allowed = {h.chunk_id for h in hits}
        cite_laws = not any(DO_NOT_CITE in w for w in warnings)
        guidance = []
        for m in ctx["meta"]:
            if m["chunk_id"] not in allowed:
                continue
            if m["kind"] == "law" and cite_laws:
                para = f" {''.join(m['paragraphs'])}항" if m["paragraphs"] else ""
                note = "" if m["match"] == "rule" else " (검색으로 찾은 참고 조문 — 사람 검토 필요)"
                when = f", {m['enforcement']} 시행 기준" if m.get("enforcement") else ""
                guidance.append(GuidanceDraft(
                    text=f"해당 행위에 적용될 수 있는 조문: {m['title']}{para}{when}{note}", chunk_ids=[m["chunk_id"]],
                ))
            elif m["kind"] == "procedure":
                guidance.append(GuidanceDraft(text=f"경찰 수사 절차 — {m['section']}", chunk_ids=[m["chunk_id"]]))
        return ReportDraft(guidance=guidance, warnings=warnings)
