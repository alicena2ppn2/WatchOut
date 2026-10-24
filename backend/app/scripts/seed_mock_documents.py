"""로컬 데모용 mock 대응 문서 넣기 (공개 API 아님, 실제 법률 문서 아님)

    python -m app.scripts.seed_mock_documents

mock 검색(MockRetriever)이 찾을 수 있는 테스트 문서 1건을 documents·document_chunks에 넣는다.
제목·발행 기관·URL에 MOCK을 표시하며, 이미 있으면 다시 넣지 않는다.
실제 문서 적재는 RAG 담당 모듈에서 한다.
"""
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Document, DocumentChunk

MOCK_URL = "mock://watchout/docs/demo-response-guide"

CHUNKS = [
    "[MOCK] 미결제 반출(절도) 의심 시: 영상 원본을 보존하고, 근거 장면의 시각을 기록한 뒤 신고 여부를 점주가 판단한다.",
    "[MOCK] 기물 파손(손괴) 의심 시: 파손 부위 사진과 영상 구간을 함께 보관한다.",
    "[MOCK] 매장 내 흡연 의심 시: 안내문 게시 여부와 반복 여부를 기록한다.",
    "[MOCK] 장시간 체류 시: 구매 여부를 단정하지 말고 체류 시간과 행동만 기록한다.",
]


def main() -> None:
    db = SessionLocal()
    try:
        if db.scalars(select(Document).where(Document.source_url == MOCK_URL)).first():
            print("이미 mock 문서가 있습니다. 건너뜁니다.")
            return
        doc = Document(
            title="[MOCK] 무인 점포 이상상황 대응 안내 (테스트용)",
            publisher="MOCK — 실제 문서 아님",
            source_url=MOCK_URL,
            version="mock-1",
        )
        for i, text in enumerate(CHUNKS):
            doc.chunks.append(DocumentChunk(chunk_index=i, content=text, locator=f"mock §{i + 1}"))
        db.add(doc)
        db.commit()
        print(f"mock 문서 1건, 조각 {len(CHUNKS)}개를 넣었습니다.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
