"""RAG 지식 베이스 문서를 DB(documents, document_chunks)에 적재

    cd rag && python export_chunks.py -o document_chunks.json
    cd backend && python -m app.scripts.seed_rag_documents ../rag/document_chunks.json

rag/data/가 바뀌면 export_chunks.py와 함께 다시 실행한다. 같은 ID는 내용만 갱신하고, 리포트가 이미
인용한 조각도 지우지 않는다.
"""
import argparse
import json
from pathlib import Path

from app.db import SessionLocal
from app.services.rag_documents import seed_rows


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path, help="rag/export_chunks.py 출력 (document_chunks.json)")
    args = parser.parse_args(argv)
    rows = json.loads(args.file.read_text(encoding="utf-8"))
    db = SessionLocal()
    try:
        result = seed_rows(db, rows)
        db.commit()
    finally:
        db.close()
    print(f"RAG 문서 적재: 새로 {result['created']}개, 갱신 {result['updated']}개")
    return result


if __name__ == "__main__":
    main()
