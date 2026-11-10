"""RAG 모듈(rag/) 연결 — 실제 rag 의존성 없이 retrieve_for_segment 결과 형식으로 검사"""
import pytest

from app.ai import registry
from app.ai.interfaces import RetrievalError
from app.ai.mock import build_mock_rag_providers
from app.ai.rag_adapter import load_retrieve_fn
from app.models import Document, DocumentChunk
from tests.conftest import upload

LAW = {
    "rank": 1, "chunk_id": "law:형법 제329조", "match": "rule", "paragraphs": [],
    "law_name": "형법", "article_no": "제329조", "article_title": "절도",
    "text": "타인의 재물을 절취한 자는 6년 이하의 징역 또는 1천만원 이하의 벌금에 처한다.",
    "source_file": "criminal_code_art329.pdf", "enforcement": "2026. 10. 2.", "distance": None,
}
SEARCHED = LAW | {"rank": 2, "chunk_id": "law:형법 제332조", "match": "search",
                  "article_no": "제332조", "article_title": "상습범",
                  "text": "상습으로 제329조 내지 제331조의2의 죄를 범한 자는…", "distance": 0.41}
SECTION = "1단계 접수 - 고소장 등 접수 및 담당 경찰관 배정"
PROC = {"rank": 1, "chunk_id": f"manual:{SECTION}", "section": SECTION,
        "text": "고소장, 고발장, 진정서를 작성한 후 경찰서 민원실에 접수한다.", "source_file": "police_procedure.md"}


def _rag(result_by_type, calls):
    def fn(segment):
        calls.append(segment)
        base = {"schema_version": "1.1", "segment_id": segment["segment_id"], "event_type": segment["event_type"],
                "status": "ok", "warnings": [], "legal_references": [], "procedure_references": []}
        r = result_by_type.get(segment["event_type"])
        if r == "error":
            raise RuntimeError("chroma_db 없음")
        return base | (r or {"status": "skipped", "warnings": ["법령 검색 대상이 아닙니다."]})
    return fn


@pytest.fixture
def rag(monkeypatch):
    calls = []
    results = {"unpaid_exit": {"legal_references": [LAW, SEARCHED], "procedure_references": [PROC],
                               "warnings": ["VLM 분석 확신도가 낮습니다."]}}
    monkeypatch.setitem(registry.PROVIDERS, "mock+rag", lambda: build_mock_rag_providers(_rag(results, calls)))
    return results, calls


def _approved_report(client, sample_video):
    video = upload(client, sample_video).json()
    job = client.post("/analysis-jobs", json={"video_id": video["id"], "config": {"provider": "mock+rag"}}).json()
    event = client.get(f"/analysis-jobs/{job['id']}/events").json()[0]
    d = client.post(f"/events/{event['id']}/decisions", json={"decision": "APPROVED"}).json()
    return event, client.get(f"/reports/{d['report_id']}").json()


def test_rag_result_becomes_cited_guidance(client, sample_video, rag, db):
    _, calls = rag
    event, rep = _approved_report(client, sample_video)
    assert rep["status"] == "SUCCEEDED", rep["error_message"]
    assert rep["guidance_status"] == "AVAILABLE"
    assert rep["is_mock"] is True  # 분석은 mock이므로 전체 결과도 mock 표시

    # RAG에 넘긴 값: 사건 유형·요약·확신도
    assert calls[0]["event_type"] == "unpaid_exit" and calls[0]["confidence"] == "high"

    assert [s["chunk_id"] for s in rep["sources"]] == [LAW["chunk_id"], SEARCHED["chunk_id"], PROC["chunk_id"]]
    titles = [s["document_title"] for s in rep["sources"]]
    assert titles == ["형법 제329조(절도)", "형법 제332조(상습범)", "경찰 수사 절차"]
    assert rep["sources"][1]["score"] == 0.41 and rep["sources"][0]["score"] is None
    texts = [g["text"] for g in rep["content"]["guidance"]]
    assert texts[0].startswith("해당 행위에 적용될 수 있는 조문: 형법 제329조(절도)")
    assert "사람 검토 필요" in texts[1]
    assert texts[2].startswith("경찰 수사 절차 — 1단계 접수")
    assert rep["content"]["warnings"] == ["VLM 분석 확신도가 낮습니다."]
    cited = {s["id"] for s in rep["sources"] if s["cited"]}
    assert all(set(g["citation_ids"]) <= cited for g in rep["content"]["guidance"])

    # 같은 조문을 다시 검색해도 문서·조각이 중복 저장되지 않음
    client.post(f"/decisions/{rep['decision_id']}/reports")
    assert db.query(Document).count() == 3 and db.query(DocumentChunk).count() == 3


def test_skipped_and_do_not_cite(client, sample_video, rag):
    results, _ = rag
    results["unpaid_exit"] = {"legal_references": [LAW],
                              "warnings": ["'절도'에 해당하는 법령이 지식 베이스에 없습니다. 근거로 인용하지 마세요."]}
    _, rep = _approved_report(client, sample_video)
    assert rep["content"]["guidance"] == [] and rep["guidance_status"] == "NOT_FOUND"
    assert "인용하지 마세요" in rep["content"]["warnings"][0]

    del results["unpaid_exit"]  # skipped
    _, rep = _approved_report(client, sample_video)
    assert rep["status"] == "SUCCEEDED" and rep["sources"] == []
    assert rep["content"]["warnings"] == ["법령 검색 대상이 아닙니다."]


def test_rag_failure_fails_report(client, sample_video, rag):
    results, _ = rag
    results["unpaid_exit"] = "error"
    _, rep = _approved_report(client, sample_video)
    assert rep["status"] == "FAILED" and "RAG 검색 실패" in rep["error_message"]


def test_missing_rag_module(tmp_path):
    with pytest.raises(RetrievalError):
        load_retrieve_fn(str(tmp_path))


def test_seed_rag_documents_then_search_uses_seeded_rows(client, sample_video, rag, db, tmp_path):
    import json

    from app.scripts import seed_rag_documents

    rows = [
        {"id": "law:형법 제329조", "doc_type": "law", "title": "형법 제329조", "text": "조문 전체 본문",
         "source_file": "criminal_code_art329.pdf", "law_name": "형법", "article_no": "제329조",
         "article_title": "절도", "enforcement": "2026. 10. 2.", "section": None},
        {"id": PROC["chunk_id"], "doc_type": "manual", "title": PROC["section"], "text": "절차 본문",
         "source_file": "police_procedure.md", "law_name": None, "article_no": None, "article_title": None,
         "enforcement": None, "section": PROC["section"]},
    ]
    f = tmp_path / "document_chunks.json"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    assert seed_rag_documents.main([str(f)]) == {"created": 2, "updated": 0}
    rows[0]["text"] = "개정된 본문"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    assert seed_rag_documents.main([str(f)]) == {"created": 0, "updated": 2}

    _, rep = _approved_report(client, sample_video)
    # 적재된 조문 전체 본문을 그대로 쓰고(검색 결과로 덮어쓰지 않음), 없던 조문만 새로 만든다
    db.expire_all()
    assert db.get(DocumentChunk, "law:형법 제329조").content == "개정된 본문"
    assert db.get(DocumentChunk, "law:형법 제332조").content == SEARCHED["text"]
    assert db.get(Document, "doc:law:형법 제329조").title == "형법 제329조(절도)"
    assert db.query(Document).count() == 3 and db.query(DocumentChunk).count() == 3
    assert rep["status"] == "SUCCEEDED"


def test_manual_sections_without_seed_get_distinct_indexes(db):
    """seed 없이 같은 매뉴얼의 섹션 2개 이상을 저장해도 chunk_index가 겹치지 않음 (0 or -1 버그 회귀)"""
    from app.services.rag_documents import upsert_manual
    a, _ = upsert_manual(db, chunk_id="manual:A", section="A", text="a", source_file="m.md")
    b, _ = upsert_manual(db, chunk_id="manual:B", section="B", text="b", source_file="m.md")
    c, _ = upsert_manual(db, chunk_id="manual:C", section="C", text="c", source_file="m.md")
    db.commit()
    assert [a.chunk_index, b.chunk_index, c.chunk_index] == [0, 1, 2]
