# WatchOut! — 무인 점포 CCTV 이상상황 분석 AI Agent (Backend)

## 프로젝트 소개

<img width="560" alt="무인 매장 CCTV 화면에 의심 행동 구간이 표시된 예시" src="../frontend/src/assets/main.jpg" />

프로젝트 'WatchOut!'은 무인 점포 CCTV 영상에서 이상상황 의심 구간을 찾아 **근거 장면과 함께 설명**하고, 점주가 승인한 사건에 대해 공개 법령·경찰 신고 절차 문서를 근거로 **대응 리포트**를 만들어 주는 AI Agent입니다.

Backend는 FastAPI 기반 API 서버로, **영상 업로드 → 분석 작업 → 근거 검증 → 점주 검토 → 리포트 생성**까지의 흐름과 모든 상태·결과·실행 로그를 관리합니다. AI 모듈(전처리·VLM·검증·RAG)은 인터페이스로만 호출하므로, mock을 실제 모듈로 바꿔도 API와 DB는 그대로 유지됩니다.

> 시스템은 의심 구간과 근거만 제시하며, 신고 등 최종 판단은 점주가 합니다.

## 🛠️ Tech Stack

* Python 3.12
* FastAPI · Uvicorn
* SQLAlchemy 2.0 · SQLite
* Alembic (DB 마이그레이션)
* Pydantic Settings (환경 변수)
* OpenCV (프레임 추출·영상 길이 확인)
* pytest
* AI 연동: MLX-VLM (Mac Studio) · Ollama (Windows) · `rag/` 모듈 (BGE-M3, ChromaDB)

## 🏗️ System Architecture

```
점주 브라우저 ── React (Vite) ── REST API ── FastAPI Backend ── SQLite (11개 테이블)
                                                │        └── storage/ (원본 영상 · 근거 프레임)
                                                ↓
                                   AI 모듈 (app/ai/interfaces.py)
                         ┌──────────┬──────────┬──────────┬──────────┐
                       전처리      VLM 분석    근거 검증   문서 검색   리포트 생성
                                 Qwen3-VL    (블라인드)   (RAG)      (RAG)
                                                ↑
                       Mac Studio 일괄 추론 결과 → import 스크립트로 적재
```

## 🔄 처리 흐름

```
[분석] run_analysis
POST /videos → POST /analysis-jobs
  → PREPROCESSING  구간 선정 · 프레임 추출
  → ANALYZING      VLM 사건 JSON 파싱 · 정규화 · 저장 전 검증
  → VERIFYING      주장별 지지 · 반박 · 판단 불가 (반박 시 재분석, 기본 1회)
  → SUCCEEDED      사건 대기열 (의심 사건 0건이어도 성공)

[리포트] run_report — 점주 승인 후에만 실행
POST /events/{id}/decisions (APPROVED)
  → 최신 결정 확인 → RETRIEVAL 법령 · 절차 검색 → REPORT 안내 · 주의사항 작성
  → 완료 전 결정 재확인 → AVAILABLE / NOT_FOUND
```

## 📂 프로젝트 구조

```
backend/
├── app/
│   ├── main.py                    # FastAPI 앱, 라우터 등록
│   ├── config.py                  # 환경 변수 (.env)
│   ├── db.py                      # DB 세션
│   ├── models.py                  # DB 모델 (11개 테이블)
│   ├── schemas.py                 # 요청·응답 스키마, 사건 유형 표준화
│   ├── serializers.py             # 응답 직렬화
│   ├── ai/
│   │   ├── interfaces.py          # AI 모듈 인터페이스 (Preprocessor · VlmAnalyzer · Verifier · Retriever · ReportGenerator)
│   │   ├── registry.py            # provider 등록 (mock · mock+rag · mlx+rag · ollama+rag)
│   │   ├── mock.py                # mock 모듈 + 예외 시나리오
│   │   ├── local.py               # Mac Studio MLX 추론 (모델 1회 로딩, 추론 직렬화)
│   │   ├── ollama.py              # Windows Ollama 추론
│   │   └── rag_adapter.py         # rag/ 모듈 연결 (retrieve_for_segment)
│   ├── routers/
│   │   ├── videos.py              # 영상 업로드 · 조회 · 삭제
│   │   ├── jobs.py                # 분석 작업 · 사건 목록 · 로그
│   │   ├── events.py              # 사건 상세 · 근거 프레임 · 점주 결정
│   │   ├── reports.py             # 리포트 생성 · 조회
│   │   ├── metrics.py             # 처리 시간 · 호출량 · 비용
│   │   ├── labels.py              # 독립 정답 라벨
│   │   └── evaluation.py          # 성능 평가 · 실험 비교
│   ├── services/
│   │   ├── pipeline.py            # 분석 · 리포트 파이프라인
│   │   ├── vlm_output.py          # VLM 출력 파싱 · 정규화
│   │   ├── results.py             # 결과 저장 전 검증
│   │   ├── verification.py        # 주장별 판정 → 사건 판정 종합
│   │   ├── review.py              # 점주 결정 · 리포트 생성 조건
│   │   ├── vlm_import.py          # 맥 일괄 추론 결과 가져오기
│   │   ├── verification_import.py # 맥 검증 결과 가져오기
│   │   ├── evaluation.py          # 정답 라벨 기준 성능 계산
│   │   ├── metrics.py · logs.py   # 실행 로그 · 지표
│   │   └── storage.py · video_probe.py · time_basis.py
│   └── scripts/
│       ├── import_vlm_results.py  # VLM 결과 JSONL → DB
│       ├── import_verifications.py
│       ├── seed_rag_documents.py  # RAG 조각 → document_chunks
│       ├── export_evaluation.py · export_metrics.py
│       └── seed_mock_documents.py
├── migrations/                    # Alembic
├── docs/
│   ├── frontend_api.md            # 프론트 필드 연결표
│   ├── mac_web_pipeline.md        # Mac Studio 실제 AI 실행
│   ├── mac_runbook.md             # 맥 일괄 추론 당일 순서
│   └── windows_web_pipeline.md    # Windows 노트북 실행
└── tests/                         # pytest
```

## 📂 주요 기능

### 🎬 영상 · 분석 작업 관리
* 영상 업로드 (최대 500MB), 촬영 시작 시각 · 카메라 이름 저장
* 분석 작업 생성 후 백그라운드 실행, 상태 · 진행 단계 조회
* 작업 상태 `QUEUED` → `RUNNING` → `SUCCEEDED` / `FAILED`, 실패 시 단계 · 사유 · 모델 원문 일부 기록

### 🧩 AI 모듈 교체 구조
* AI 모듈은 `app/ai/interfaces.py` 인터페이스로만 호출
* 작업의 `provider` 설정으로 구성 선택 — 라우터 · DB 수정 없이 mock ↔ 실제 교체
* 모듈 중 하나라도 mock이면 결과에 `is_mock: true` 표시

| provider | 전처리 · VLM · 검증 | 문서 검색 · 리포트 | 용도 |
|---|---|---|---|
| `mock` (기본) | mock | mock | 데모 · 테스트 |
| `mock+rag` | mock | `rag/` 모듈 | RAG 연동 확인 |
| `mlx+rag` | MLX (Qwen3-VL-8B-Instruct-4bit) | `rag/` 모듈 | Mac Studio 실제 분석 |
| `ollama+rag` | Ollama (qwen3-vl:2b-instruct) | `rag/` 모듈 | Windows 노트북 실행 |

### 🔍 VLM 출력 검증 · 정규화
* JSON이 아니면 `PARSE_ERROR`, 규격과 다르면 `SCHEMA_ERROR`, 결과 없음은 `EMPTY`(사건 0건)
* 다른 영상 · 구간의 결과, 음수 시간, 변환할 수 없는 시간 거부
* 시간은 영상 시작 기준 초(`start_sec` / `end_sec`)로 통일
* `frame_ids`는 전처리가 만든 ID만, 시간은 영상 길이 안의 값만 허용
* 사건 유형 표준화: `theft` · `damage` · `smoking` · `abandonment`(`dumping` 호환) · `unclear`

### ✅ 근거 검증 · 재분석
* `normal`을 제외한 사건마다 주장별 `SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT` 판정
* 주장 판정을 사건 판정으로 종합 (반박 1개라도 → 반박, 판단 불가 있으면 → 판단 불가)
* 사건이 반박되면 반박 사유를 VLM에 넘겨 재분석 (`MAX_REANALYSIS_ATTEMPTS`, 기본 1회)

### 👤 점주 검토 · 리포트
* 점주 결정(`APPROVED` / `REJECTED`)을 이력으로 저장, 가장 나중 결정이 현재 상태
* 최신 결정이 승인일 때만 리포트 생성, 완료 전에 결정이 바뀌면 실패 처리
* 검색된 문서 조각을 순위 · 거리와 함께 `report_sources`에 저장, 인용된 조각은 `cited` 표시
* 안내가 있으면 `AVAILABLE`, 없으면 `NOT_FOUND`, 검색 장애는 `FAILED`로 구분

### 📥 Mac Studio 일괄 추론 결과 가져오기
* VLM 결과(JSON · JSONL)와 검증 결과를 DB로 적재
* 영상마다 따로 저장 — 한 영상이 실패해도 나머지는 적재
* 영상 길이: 입력 `duration_sec` → 길이 파일 → MP4 → 마지막 프레임 + 1초(추정, 경고) 순

### 📊 평가 · 지표
* 사람이 단 독립 정답 라벨로만 성능 계산 (XML 이벤트는 "어디를 볼지" 후보로만 사용)
* VLM 점수(검증 전)와 시스템 점수(검증 통과 `SUPPORTED`만)를 나눠 계산
* 유형별 Precision · Recall · F1, 정상 영상 오탐률, 판단 보류, 시나리오 태그별 결과
* 작업별 처리 시간 · 단계별 시간 · 토큰 · 비용 집계 (실행 로그에 기록된 값만)

### 🧪 mock 시나리오
* 작업 `config.mock`으로 예외 상황 재현 — 빈 응답, 잘못된 JSON, 없는 프레임 ID, 시간 범위 초과, 반박 후 재분석 등

## 📡 API

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/videos` | 영상 업로드 |
| `GET` | `/videos`, `/videos/{id}` | 영상 목록 · 정보 |
| `GET` | `/videos/{id}/file` | 원본 영상 |
| `PATCH` | `/videos/{id}` | 평가용 정보 (데이터셋 ID · 분할 · 시나리오 태그) |
| `DELETE` | `/videos/{id}` | 영상 및 관련 데이터 삭제 |
| `POST` | `/analysis-jobs` | 분석 작업 생성 |
| `GET` | `/analysis-jobs/{id}` | 작업 상태 |
| `GET` | `/analysis-jobs/{id}/events` | 사건 목록 (`?include_normal=true`) |
| `GET` | `/analysis-jobs/{id}/logs` | 실행 로그 |
| `GET` | `/events/{id}` | 사건 상세 |
| `GET` | `/events/{id}/frames/{frame_id}/image` | 근거 프레임 이미지 |
| `POST`, `GET` | `/events/{id}/decisions` | 승인 · 미승인 저장, 이력 (승인 시 리포트 생성 시작) |
| `GET` | `/events/{id}/report` | 승인된 사건의 최신 리포트 |
| `POST`, `GET` | `/decisions/{id}/reports` | 리포트 재생성, 목록 |
| `GET` | `/reports/{id}`, `/reports/{id}/logs` | 리포트 결과, 로그 |
| `GET` | `/analysis-jobs/{id}/metrics` | 작업별 처리 시간 · 호출량 |
| `GET` | `/metrics/summary` | 성공률, 처리 시간 통계, 비용 합계 |
| `POST` | `/labels/import` | 독립 정답 라벨 가져오기 |
| `GET` | `/videos/{id}/labels` | 영상의 정답 라벨 |
| `GET` | `/evaluation` | 정답 라벨 기준 성능 (`?experiment_id=B2&split=test`) |
| `GET` | `/evaluation/compare` | 실험별 비교 (`?experiments=B0,B1,B2`) |

자세한 요청 · 응답은 서버 실행 후 http://localhost:8000/docs, 프론트 필드 대응은 [docs/frontend_api.md](docs/frontend_api.md)를 참고하세요.

## 🗄️ 데이터 모델

| 테이블 | 내용 |
|---|---|
| `videos` | 원본 영상, 길이, 촬영 시각, 카메라 이름, 평가용 데이터셋 정보 |
| `analysis_jobs` | 분석 작업 상태 · 단계, 실험 설정, 전처리 결과 |
| `events` | 사건 유형 · 구간 · 요약 · claims · 확신도 · 불확실 사항 · 검증 상태 |
| `evidence_frames` | 사건별 근거 프레임과 이미지 |
| `event_decisions` | 점주의 승인 · 미승인 이력 |
| `reports` | 리포트 상태, 안내 상태, 본문 |
| `documents` · `document_chunks` | 법령 · 절차 문서와 검색 단위 조각 |
| `report_sources` | 리포트별 검색 결과와 인용 여부 |
| `ground_truth_labels` | 사람이 단 독립 정답 라벨 |
| `execution_logs` | 단계별 모델 · 프롬프트 버전, 처리 시간, 토큰 · 비용, 결과 · 오류 |

## 👨‍💻 담당 기능

### 이서진 (백엔드 · Agent)

**API 서버 · DB 설계**
* 노션 기능정의서 · ERD 기반 FastAPI 서버와 11개 테이블 설계 (Alembic 마이그레이션)
* 영상 · 분석 작업 · 사건 · 결정 · 리포트 · 평가 API 구현
* 팀원이 모듈을 붙일 수 있도록 mock 기반 기본 구조 구현

**AI 모듈 연동 구조**
* 전처리 · VLM · 검증 · 검색 · 리포트 인터페이스와 provider 등록소 설계
* 모듈 연결을 위한 백엔드 입출력 필드 정리 및 코드 수정
* `mock+rag` · `mlx+rag` · `ollama+rag` provider 연결

**분석 · 리포트 파이프라인**
* `run_analysis`: 전처리 → VLM 분석 → 근거 검증 → 반박 시 재분석
* VLM 출력 파싱 · 정규화 · 저장 전 검증 (프레임 ID · 시간 범위)
* `run_report`: 최신 승인 확인 → 문서 검색 → 리포트 생성 → 완료 전 재확인

**Mac Studio 일괄 추론 연동**
* 맥 배치 추론 스크립트 (`vlm/batch/run_batch.py`)
* VLM · 검증 결과 가져오기 스크립트 (`import_vlm_results`, `import_verifications`)
* 맥 실행 순서 문서 (`docs/mac_runbook.md`, `docs/mac_web_pipeline.md`)

**평가 · 지표**
* 독립 정답 라벨 기준 평가 API, 실험별 비교, 보고서용 내보내기 스크립트
* 실행 로그 기반 처리 시간 · 호출량 · 비용 집계

## 🚀 실행 방법

### 1. 기본 실행 (mock)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
# http://localhost:8000/docs
```

### 2. 실제 AI 분석

| 환경 | provider | 가이드 |
|---|---|---|
| Mac Studio | `mlx+rag` | [docs/mac_web_pipeline.md](docs/mac_web_pipeline.md) |
| Windows 노트북 | `ollama+rag` | [docs/windows_web_pipeline.md](docs/windows_web_pipeline.md) |

### 3. 맥 일괄 추론 결과 가져오기

```bash
python -m app.scripts.import_vlm_results \
  --inputs vlm_inputs.json --outputs final.jsonl \
  --experiment <실험 ID> --model-version qwen3-vl-8b
python -m app.scripts.import_verifications --experiment <실험 ID> --file verify.jsonl
```

데모용 옵션: `--copy-frames`(근거 이미지), `--copy-videos`(영상 재생)

### 4. 테스트

```bash
pytest
```

임시 DB와 저장소에서 실행되며 외부 API를 호출하지 않습니다.

## ⚙️ 환경 변수

`.env.example`을 `.env`로 복사해 사용합니다.

| Key | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./watchout.db` | DB 주소 |
| `STORAGE_DIR` | `./storage` | 영상 · 이미지 저장 경로 |
| `MAX_UPLOAD_MB` | `500` | 업로드 최대 크기 |
| `CORS_ORIGINS` | `localhost:5173`, `localhost:3000` | 프론트 주소 (다른 PC 접속 시 추가) |
| `AI_PROVIDER` | `mock` | AI 모듈 구성 |
| `VLM_MODEL` | | MLX 모델 이름 또는 경로 (`mlx+rag`) |
| `VLM_MAX_TOKENS` | `2048` | VLM 최대 출력 토큰 |
| `OLLAMA_URL` · `OLLAMA_MODEL` | `http://127.0.0.1:11434` · `qwen3-vl:2b-instruct` | Ollama 설정 (`ollama+rag`) |
| `VLM_TIME_BASIS` | `source_seconds` | VLM 출력 `start_time` 기준 |
| `MAX_REANALYSIS_ATTEMPTS` | `1` | 재분석 최대 횟수 |
| `MOCK_SEGMENT_COUNT` | `3` | mock 구간 수 |
| `RAG_DIR` | `../rag` | RAG 모듈 폴더 |

영상, 모델 가중치, `.env`, DB 파일은 Git에 올리지 않습니다.

## 📎 참고: VLM 출력 규격

```json
{
  "video_id": "...", "segment_id": "seg_01",
  "start_sec": 14.0, "end_sec": 31.5,
  "event_type": "theft",
  "summary": "...",
  "claims": [{ "claim_id": "c1", "text": "...", "frame_ids": ["f_0012"] }],
  "confidence": "high",
  "uncertain_points": ["..."]
}
```

* `frame_ids`는 전처리에서 받은 ID만 허용합니다.
* `start_time` / `end_time`으로 보내면 `VLM_TIME_BASIS` 기준으로 해석합니다.
* 새 AI 모듈은 `app/ai/interfaces.py`를 구현해 `app/ai/registry.py`에 등록하면 됩니다.
