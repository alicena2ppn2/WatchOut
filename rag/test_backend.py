"""백엔드 연결 테스트: 백엔드의 실제 RagRetriever + 교체용 RagReportGenerator로 리포트 출력을 만든다.

- 임시 SQLite DB에 export_chunks.py 행을 백엔드 seed 함수(app/services/rag_documents.seed_rows)로 적재
- 백엔드 app/ai/rag_adapter.RagRetriever.search (실제 RAG 호출 + document_chunks 저장)
- examples/backend_report_generator.RagReportGenerator.generate (교체할 리포트 생성)
- services/pipeline.run_report와 같이 근거 없는 안내를 버리고 content(guidance, warnings)를 만든다
FastAPI·alembic 없이 돌아간다 (sqlalchemy, pydantic-settings 필요).

사용법:
    python test_backend.py --backend <WatchOut/backend 경로>     # origin/main 기준 백엔드
    python test_backend.py --backend ... -v                     # 리포트 출력 전체
"""
import argparse
import importlib.util
import dataclasses
import json
import os
import sys
import tempfile
from pathlib import Path

import config
from export_chunks import to_row
from src.loaders import load_all

CASES = [
    # (event_type, summary, confidence, 기대: 안내 있음?, 안내 제목·본문에 있어야 할 문자열, 경고에 있어야 할 문자열)
    ("unpaid_exit", "남성 1명이 냉장 진열대에서 음료 2개를 집은 뒤 키오스크를 거치지 않고 출입문으로 나감", "high",
     True, ["형법 제329조(절도)", "해당 행위에 적용될 수 있는 조문입니다", "1단계 접수"], ["유죄 여부를 단정하지 않는다"]),
    ("vandalism", "남성이 발로 차서 냉장고 문 유리를 깨뜨림", "high", True, ["형법 제366조(재물손괴등)"], []),
    ("long_stay", "한 사람이 2시간 동안 매장 테이블에 앉아 있음", "medium", True,
     ["사람이 검토한 뒤 적용하세요"], ["장시간 체류만으로는 범죄가 아닙니다"]),
    ("smoking", "매장 안에서 담배를 피움", "high", True,
     ["국민건강증진법 제9조(금연을 위한 조치) 제4항·제7항·제8항", "지정된 금연구역에서 흡연하여서는 아니 된다"],
     ["과태료 대상"]),
    ("unpaid_exit", "상품을 들고 나가는 것처럼 보임", "low", True, [], ["확신도가 낮습니다"]),
    # 법령 미보유·절차 없음 -> 안내 0건이지만 경고는 나가야 한다
    ("dumping", "남성이 매장 구석에 쓰레기 봉투를 두고 나감", "high", False, [], ["지식 베이스에 없습니다"]),
    ("normal", "특이사항 없음", "high", False, [], []),
    ("unclear", "화면이 어두워 판단 어려움", "low", False, [], []),
]


def find_backend(arg: str | None) -> Path:
    for c in [arg, os.environ.get("WATCHOUT_BACKEND"), config.ROOT.parent / "backend"]:
        if c and (Path(c) / "app" / "ai" / "rag_adapter.py").exists():
            return Path(c).resolve()
    sys.exit("app/ai/rag_adapter.py가 있는 백엔드 폴더를 --backend로 주세요 (WatchOut origin/main).")


CHUNK_INDEX_BUG = "or -1) + 1"  # max(chunk_index)가 0이면 다음 index도 0이 되는 버그


def _shim_chunk_index_bug(rag_documents) -> None:
    """백엔드 rag_documents._chunk의 chunk_index 계산 버그가 있으면 경고하고, 이 테스트 프로세스 안에서만 우회한다.

    버그: (max(chunk_index) or -1) + 1 — 첫 조각 index가 0이면 두 번째 조각도 0
    -> 같은 문서(경찰 수사 절차)에 섹션이 2개 이상이면 UNIQUE(document_id, chunk_index) 위반.
    백엔드 수정: `m = db.scalar(...)`; `index = 0 if m is None else m + 1`
    """
    import inspect

    if CHUNK_INDEX_BUG not in inspect.getsource(rag_documents._chunk):
        return
    print("⚠️  백엔드 버그: app/services/rag_documents._chunk의 chunk_index 계산 "
          "(max가 0이면 다음 index도 0 -> 절차 2개 이상 저장 시 UNIQUE 위반, 리포트 FAILED).")
    print("    이 테스트에서만 우회합니다. 백엔드 수정 필요: index = 0 if m is None else m + 1\n")
    from sqlalchemy import func, select

    from app.models import DocumentChunk

    def _chunk(db, chunk_id, doc, content, locator, *, overwrite):
        chunk = db.get(DocumentChunk, chunk_id)
        if chunk is not None:
            if overwrite:
                chunk.content, chunk.locator = content, locator
            return chunk, False
        m = db.scalar(select(func.max(DocumentChunk.chunk_index)).where(DocumentChunk.document_id == doc.id))
        chunk = DocumentChunk(id=chunk_id, document_id=doc.id, chunk_index=0 if m is None else m + 1,
                              content=content, locator=locator)
        db.add(chunk)
        db.flush()
        return chunk, True

    rag_documents._chunk = _chunk


def setup_backend(backend: Path):
    """임시 DB를 가리키게 한 뒤 백엔드 모듈을 불러오고 테이블을 만든다."""
    tmp = Path(tempfile.mkdtemp(prefix="rag-backend-test-"))
    os.environ["DATABASE_URL"] = f"sqlite:///{(tmp / 'test.db').as_posix()}"
    os.environ["RAG_DIR"] = str(config.ROOT)
    sys.path.insert(0, str(backend))
    from app import db as dbmod
    from app import models  # noqa: F401 — 테이블 등록
    from app.ai import interfaces as itf
    from app.ai import rag_adapter
    from app.services import rag_documents
    from app.services.rag_documents import seed_rows
    dbmod.Base.metadata.create_all(dbmod.engine)
    _shim_chunk_index_bug(rag_documents)

    path = config.ROOT / "examples" / "backend_report_generator.py"
    spec = importlib.util.spec_from_file_location("backend_report_generator", path)
    gen_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen_mod)

    rows = [to_row(d) for d in load_all()]  # export_chunks.py와 같은 값
    s = dbmod.SessionLocal()
    try:
        seeded = seed_rows(s, rows)
        s.commit()
    finally:
        s.close()
    return dbmod, itf, rag_adapter, gen_mod, seeded, {r["id"] for r in rows}


def run_case(ctx, i: int, case) -> tuple[dict, list[str]]:
    dbmod, itf, rag_adapter, gen_mod, _, export_ids = ctx
    event_type, summary, confidence, _, _, _ = case
    errors = []
    event_id = f"evt_{i}"
    claims = [{"claim_id": "c1", "text": summary, "frame_ids": ["f_01_1"]}]
    query = itf.RetrievalQuery(event_type=event_type, summary=summary, claims=[summary], uncertain_points=[],
                               event_id=event_id, segment_id=f"seg_{i:02d}", video_id="vid_test",
                               confidence=confidence)
    event = itf.EventForVerification(event_id=event_id, event_type=event_type, summary=summary, start_sec=0.0,
                                     end_sec=10.0, claims=claims, uncertain_points=[], frames=[])
    retriever = rag_adapter.RagRetriever()  # 실제 rag/ 호출 (RAG_DIR)
    generator = gen_mod.RagReportGenerator(retriever)

    hits = retriever.search(query, {})
    unknown = [h.chunk_id for h in hits if h.chunk_id not in export_ids]
    if unknown:
        errors.append(f"export_chunks.py에 없는 chunk_id (seed와 불일치): {unknown}")
    draft = generator.generate(event, hits, {})
    if event_id in retriever.context:
        errors.append("generate가 보관한 검색 결과를 쓰지 않음")
    try:
        generator.generate(event, hits, {})  # 보관 결과는 위에서 꺼냈으므로 이번에는 없음
        errors.append("보관한 검색 결과가 없는데 generate가 실패하지 않음")
    except RuntimeError:
        pass

    # pipeline.run_report와 같은 처리
    from app.models import DocumentChunk
    session = dbmod.SessionLocal()
    try:
        chunks = {h.chunk_id: session.get(DocumentChunk, h.chunk_id) for h in hits}
        sources = {cid: {"chunk_id": cid, "document_title": c.document.title, "locator": c.locator,
                         "publisher": c.document.publisher, "cited": False}
                   for cid, c in chunks.items() if c is not None}
    finally:
        session.close()
    if len(sources) != len(hits):
        errors.append("document_chunks에 저장되지 않은 hit이 있음")
    guidance = []
    for g in draft.guidance:
        cited = [cid for cid in g.chunk_ids if cid in sources]
        if not cited:
            errors.append(f"근거 없는 안내가 버려짐: {getattr(g, 'title', None) or g.text[:30]}")
            continue
        for cid in cited:
            sources[cid]["cited"] = True
        guidance.append({"kind": getattr(g, "kind", None), "title": getattr(g, "title", None),
                         "text": g.text, "citation_ids": cited})
    content = {"guidance": guidance, "warnings": draft.warnings,
               "sources": [s for s in sources.values() if s["cited"]]}
    return content, errors


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    backend = find_backend(args.backend)
    ctx = setup_backend(backend)
    itf = ctx[1]
    has_fields = {"kind", "title"} <= {f.name for f in dataclasses.fields(itf.GuidanceDraft)}
    print(f"백엔드: {backend}")
    print(f"document_chunks 적재: {ctx[4]}")
    print(f"GuidanceDraft kind/title: {'있음' if has_fields else '아직 없음 (백엔드 패치 전 — text·chunk_ids만 전달)'}\n")

    failed = 0
    for i, case in enumerate(CASES, 1):
        event_type, _, confidence, expect_guidance, contains, warn_contains = case
        content, errors = run_case(ctx, i, case)
        g = content["guidance"]
        if bool(g) != expect_guidance:
            errors.append(f"안내 {'있어야' if expect_guidance else '없어야'} 함 (현재 {len(g)}건)")
        full = "\n".join(f"{x['title'] or ''}\n{x['text']}" for x in g)
        errors += [f"안내에 '{s}' 없음" for s in contains if s not in full]
        warns = "\n".join(content["warnings"])
        errors += [f"경고에 '{s}' 없음" for s in warn_contains if s not in warns]
        if has_fields:
            kinds = [x["kind"] for x in g]
            if kinds != sorted(kinds, key=lambda k: k != "law") or not all(x["title"] for x in g):
                errors.append(f"안내 순서(법령 -> 절차) 또는 title 누락: {kinds}")
        status = "AVAILABLE" if g else "NOT_FOUND"
        print(f"{'✅' if not errors else '❌'} {event_type}({confidence}): 안내 {len(g)}건, 경고 "
              f"{len(content['warnings'])}건, 출처 {len(content['sources'])}건 -> {status}")
        for e in errors:
            print(f"   - {e}")
        if args.verbose:
            print("   " + json.dumps(content, ensure_ascii=False, indent=2).replace("\n", "\n   "))
        failed += bool(errors)
    print(f"\n통과 {len(CASES) - failed}/{len(CASES)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
