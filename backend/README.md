# WatchOut! Backend

무인 점포 CCTV 위험상황 분석 Agent의 백엔드(FastAPI) 초기 뼈대입니다.

> ⚠️ **초기 scaffold 단계입니다.** 영상 업로드와 분석 작업 상태 관리만 동작하며,
> 실제 AI 분석·사건 탐지·승인·리포트 기능은 아직 없습니다. 아래 [구현 범위](#구현-범위)를 확인하세요.

## 기술 스택

- Python 3.10+
- FastAPI, Uvicorn
- SQLAlchemy 2.x (기본 SQLite)
- pydantic-settings (`.env` 설정)

## 실행 방법

```bash
cd backend

# 1) 가상환경 생성
python -m venv .venv

# 2) 가상환경 활성화
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 3) 의존성 설치
pip install -r requirements.txt

# 4) 환경 변수 파일 생성 (값은 필요에 맞게 수정)
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env

# 5) 서버 실행
uvicorn app.main:app --reload
```

- API 문서(Swagger): http://localhost:8000/docs
- 헬스 체크: http://localhost:8000/health

첫 실행 시 SQLite DB 파일(`watchout.db`)과 영상 저장 폴더(`storage/`)가 자동 생성됩니다.
두 경로 모두 `.gitignore`에 포함되어 커밋되지 않습니다.

### 환경 변수 (`.env`)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./watchout.db` | SQLAlchemy DB URL |
| `STORAGE_DIR` | `./storage` | 업로드 영상 저장 위치 |
| `MAX_UPLOAD_MB` | `500` | 업로드 최대 크기(MB) |

`.env`는 커밋하지 마세요. 새 설정이 생기면 `.env.example`에 키만 추가합니다.

## API

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 확인 |
| POST | `/videos` | 영상 업로드 (`multipart/form-data`, 필드명 `file`; `.mp4` `.avi` `.mov` `.mkv`) |
| GET | `/videos/{video_id}` | 영상 메타데이터 조회 |
| DELETE | `/videos/{video_id}` | 영상 파일·메타데이터 삭제 (연결된 작업도 함께 삭제) |
| POST | `/jobs` | 분석 작업 생성 (`{"video_id": 1}`) → `202` |
| GET | `/jobs/{job_id}` | 분석 작업 상태·진행률 조회 |

작업 상태: `queued` → `preprocessing` → `analyzing` → `verifying` → `retrieving` → `completed` (실패 시 `failed`)

## 구현 범위

### ✅ 구현됨

- 영상 업로드 · 조회 · 삭제
- 분석 작업 생성 · 상태 조회
- DB 테이블 2개: `videos`, `analysis_jobs`
- 프론트엔드 개발 서버용 CORS 허용 (`localhost:5173`, `localhost:3000`)

### 🚧 Placeholder

- `app/services/pipeline.py`의 분석 파이프라인은 **상태값과 진행률만 순서대로 바꾸는 자리표시자**입니다.
  실제 영상 처리나 AI 호출은 하지 않으며, 작업 생성 직후 곧바로 `completed`가 됩니다.
- 작업 실행은 FastAPI `BackgroundTasks`를 쓰고 있어, 분석이 길어지면 별도 작업 큐·워커로 바꿔야 합니다.

### ❌ 아직 미구현

- ERD 초안의 **10개 테이블 전체** (현재는 `videos`, `analysis_jobs` 2개만 존재)
- **실제 AI 연동**: 구간 선정·Video VLM 분석(`vlm/`), 근거 검증·대응 문서 검색(`rag/`)
- **사건(사건 후보·근거 프레임)** 생성·조회
- **승인** 흐름과 승인 이력
- **리포트** 생성·조회
- 영상 목록 조회, 인증·권한, 마이그레이션(Alembic), 자동화 테스트

## 폴더 구조

```
backend/
├── app/
│   ├── main.py            # FastAPI 앱, CORS, 라우터 등록, /health
│   ├── config.py          # .env 설정 로드
│   ├── db.py              # SQLAlchemy 엔진·세션
│   ├── models.py          # Video, AnalysisJob
│   ├── schemas.py         # 요청·응답 스키마
│   ├── routers/
│   │   ├── videos.py      # /videos
│   │   └── jobs.py        # /jobs
│   └── services/
│       └── pipeline.py    # 분석 파이프라인 (placeholder)
├── requirements.txt
├── .env.example
└── .gitignore
```
