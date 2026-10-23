# WatchOut!

무인 점포 CCTV 영상을 올리면 이상상황 의심 구간을 찾아 근거 장면과 함께 설명하고, 공개 법률·신고 절차 문서를 근거로 대응 방법을 리포트로 정리해 주는 AI Agent입니다.

> 시스템은 "의심 + 근거"만 제시하며, 신고 등 최종 판단은 점주가 합니다.

## 파이프라인

```
영상 업로드
 → 의심 구간 선정 (Key Frame Selection)
 → 상황 분석 (Video VLM: 유형, 발생 구간, 관찰 내용)
 → 근거 검증 (Verification) ── 불일치·근거 부족 → 재분석 또는 "판단 유보"
 → 대응 문서 검색 (RAG + Reranker)
 → 점주 확인·승인
 → 리포트 생성 (상황 요약, 근거 프레임, 대응 안내, 출처)
```

대상 유형: 절도 · 파손 · 흡연 · 유기 · 장시간 체류

## 폴더 구조

| 폴더 | 내용 | 기술 |
|---|---|---|
| `frontend/` | 업로드·진행 상태·리포트 화면 | React |
| `backend/` | API 서버, 분석 작업 관리, DB | FastAPI, SQLite |
| `vlm/` | 구간 선정, Video VLM 추론 | Qwen3-VL |
| `rag/` | 대응 문서 지식베이스, 검색·재정렬, 근거 검증 | BGE-M3, Chroma, bge-reranker |

## 브랜치 규칙

```
main        ← 데모 가능한 상태만 (PR로만 합침)
├─ frontend
├─ backend
├─ vlm
└─ rag
```

- 각자 **자기 파트 브랜치**에서 작업하고, main으로 **PR**을 올려 합칩니다.
- 한 파트를 여럿이 작업할 때는 `backend/upload-api`처럼 기능 브랜치를 만듭니다.
- **주 1회 이상** main에 합치고, 작업 전 main 최신 내용을 자기 브랜치로 받아옵니다.
  ```bash
  git checkout backend
  git pull origin main
  ```
- 자기 파트 폴더 밖의 파일을 수정할 때는 PR에 이유를 적어 주세요.

## 커밋 메시지

```
feat: 영상 업로드 API 추가
fix: 작업 상태 조회 오류 수정
docs: README 실행 방법 추가
refactor / test / chore
```

## 실행 방법

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API 문서: http://localhost:8000/docs

### Frontend · VLM · RAG

각 파트 담당자가 추가 예정

## 데이터 · 모델 파일

영상, 모델 가중치, `.env`는 저장소에 올리지 않습니다 (`.gitignore` 처리). 공유가 필요하면 팀 드라이브를 사용하고 경로만 문서에 적어 주세요.
