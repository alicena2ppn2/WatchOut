"""RAG 모듈(rag/, 솔은님) 연결

rag/src/rag_service.py의 retrieve_for_segment(segment) 결과(schema_version 1.1)를
백엔드 리포트 출처 형식(documents → document_chunks → report_sources)으로 바꿔 저장한다.

- 법령 조문 1개 = documents 1행 (제목: "형법 제329조(절도)", 버전: 시행일)
- 경찰 수사 절차 = documents 1행, 단계(section)마다 document_chunks 1행
- RAG가 검색하지 않은 경우(status=skipped)는 '결과 없음'(빈 목록), 호출 실패는 RetrievalError
- 리포트 안내 문장은 LLM 없이 RAG 결과를 그대로 옮긴다. 유죄 여부를 단정하지 않는다.
  (리포트 생성 담당이 정해지면 RagReportGenerator만 교체)
"""
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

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
from app.models import Document, DocumentChunk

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


def _get_or_create_document(db, *, title: str, publisher: str, source_url: str, version: str) -> Document:
    doc = db.scalar(select(Document).where(Document.title == title, Document.version == version))
    if doc is None:
        doc = Document(title=title, publisher=publisher, source_url=source_url, version=version)
        db.add(doc)
        db.flush()
    return doc


def _get_or_create_chunk(db, doc: Document, content: str, locator: str | None) -> DocumentChunk:
    chunk = db.scalar(select(DocumentChunk).where(
        DocumentChunk.document_id == doc.id, DocumentChunk.content == content, DocumentChunk.locator == locator,
    ))
    if chunk is None:
        index = (db.scalar(select(func.max(DocumentChunk.chunk_index)).where(
            DocumentChunk.document_id == doc.id)) or -1) + 1
        chunk = DocumentChunk(document_id=doc.id, chunk_index=index, content=content, locator=locator)
        db.add(chunk)
        db.flush()
    return chunk


def save_rag_result(result: dict) -> tuple[list[RetrievalHit], list[dict]]:
    """RAG 결과 → document_chunks. (검색 결과, 안내 작성용 메타데이터) 반환."""
    hits, meta = [], []
    db = dbmod.SessionLocal()
    try:
        for law in result.get("legal_references", []):
            title = f"{law['law_name']} {law['article_no']}({law.get('article_title') or ''})".replace("()", "")
            doc = _get_or_create_document(
                db, title=title, publisher=law["law_name"], version=law.get("enforcement") or "-",
                source_url=f"rag/data/laws/{law.get('source_file') or ''}",
            )
            paragraphs = law.get("paragraphs") or []
            chunk = _get_or_create_chunk(db, doc, law["text"], "".join(paragraphs) or None)
            meta.append({"chunk_id": chunk.id, "kind": "law", "match": law.get("match"), "title": title,
                         "paragraphs": paragraphs, "enforcement": law.get("enforcement")})
            hits.append(RetrievalHit(chunk_id=chunk.id, rank=len(hits) + 1, score=law.get("distance")))
        for proc in result.get("procedure_references", []):
            doc = _get_or_create_document(
                db, title="경찰 수사 절차", publisher="경찰청", version="-",
                source_url=f"rag/data/manuals/{proc.get('source_file') or ''}",
            )
            chunk = _get_or_create_chunk(db, doc, proc["text"], proc.get("section"))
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
