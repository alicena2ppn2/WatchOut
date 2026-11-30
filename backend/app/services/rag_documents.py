"""RAG 지식 베이스 문서 ↔ documents / document_chunks

ID는 RAG가 정한 고정 chunk_id를 그대로 쓴다 (rag/src/chunking.py chunk_id).
    법령 조문 1개    : documents "doc:law:형법 제329조" ─ chunks "law:형법 제329조"
    경찰 수사 절차   : documents "doc:manual:police_procedure.md" ─ 섹션마다 chunks "manual:<섹션 이름>"
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk

MANUAL_TITLE = "경찰 수사 절차"
PUBLISHER_MANUAL = "rag 지식 베이스"


def _document(db: Session, doc_id: str, **fields) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        doc = Document(id=doc_id, **fields)
        db.add(doc)
        db.flush()
    else:
        for k, v in fields.items():
            setattr(doc, k, v)
    return doc


def _chunk(db: Session, chunk_id: str, doc: Document, content: str, locator: str | None,
           *, overwrite: bool) -> tuple[DocumentChunk, bool]:
    chunk = db.get(DocumentChunk, chunk_id)
    if chunk is not None:
        if overwrite:
            chunk.content, chunk.locator = content, locator
        return chunk, False
    last_index = db.scalar(select(func.max(DocumentChunk.chunk_index))
                           .where(DocumentChunk.document_id == doc.id))
    index = 0 if last_index is None else last_index + 1
    chunk = DocumentChunk(id=chunk_id, document_id=doc.id, chunk_index=index, content=content, locator=locator)
    db.add(chunk)
    db.flush()
    return chunk, True


def law_title(law_name: str, article_no: str, article_title: str | None) -> str:
    return f"{law_name} {article_no}" + (f"({article_title})" if article_title else "")


def upsert_law(db: Session, *, chunk_id: str, law_name: str, article_no: str, article_title: str | None,
               text: str, source_file: str | None, enforcement: str | None, overwrite: bool = True):
    doc = _document(
        db, f"doc:{chunk_id}", title=law_title(law_name, article_no, article_title), publisher=law_name,
        source_url=f"rag/data/laws/{source_file or ''}", version=enforcement or "-",
    )
    return _chunk(db, chunk_id, doc, text, None, overwrite=overwrite)


def upsert_manual(db: Session, *, chunk_id: str, section: str, text: str, source_file: str | None,
                  overwrite: bool = True):
    source = source_file or "police_procedure.md"
    doc = _document(db, f"doc:manual:{source}", title=MANUAL_TITLE, publisher=PUBLISHER_MANUAL,
                    source_url=f"rag/data/manuals/{source}", version="-")
    return _chunk(db, chunk_id, doc, text, section, overwrite=overwrite)


def seed_rows(db: Session, rows: list[dict]) -> dict:
    """rag/export_chunks.py가 만든 document_chunks.json 행들을 적재한다 (다시 실행하면 내용만 갱신)."""
    created = updated = 0
    for r in rows:
        if r["doc_type"] == "law":
            _, new = upsert_law(db, chunk_id=r["id"], law_name=r["law_name"], article_no=r["article_no"],
                                article_title=r.get("article_title"), text=r["text"],
                                source_file=r.get("source_file"), enforcement=r.get("enforcement"))
        elif r["doc_type"] == "manual":
            _, new = upsert_manual(db, chunk_id=r["id"], section=r.get("section") or r.get("title"),
                                   text=r["text"], source_file=r.get("source_file"))
        else:
            raise ValueError(f"알 수 없는 doc_type: {r.get('doc_type')} ({r.get('id')})")
        created += new
        updated += not new
    return {"created": created, "updated": updated}
