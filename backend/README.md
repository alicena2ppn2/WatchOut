# WatchOut! Backend

FastAPI 기반 백엔드. 영상 업로드부터 사건 검토, 리포트 생성까지의 흐름과 데이터를 관리합니다.

> 현재 AI 모듈(전처리·VLM·검증·RAG·리포트)은 mock으로 동작합니다.
> mock 결과는 응답의 `is_mock: true`와 요약의 `[MOCK]` 표시로 구분됩니다.

## Flow

```
업로드 → 전처리 → VLM 분석 → 검증(반박 시 재분석) → 사건 검토 → 승인 → 문서 검색 → 리포트
```

## Quick Start

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

- API 문서: http://localhost:8000/docs
- 데모용 문서 추가(선택): `python -m app.scripts.seed_mock_documents`
- 평가 지표 내보내기: `python -m app.scripts.export_metrics --csv metrics.csv`

## Environment

| Key | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./watchout.db` | DB 주소 |
| `STORAGE_DIR` | `./storage` | 영상·이미지 저장 경로 |
| `MAX_UPLOAD_MB` | `500` | 업로드 최대 크기 |
| `AI_PROVIDER` | `mock` | AI 모듈 구성 |
| `VLM_TIME_BASIS` | `segment_seconds` | VLM 출력 시간 기준 |
| `MAX_REANALYSIS_ATTEMPTS` | `1` | 재분석 최대 횟수 |
| `MOCK_SEGMENT_COUNT` | `3` | mock 구간 수 |

## API

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/videos` | 영상 업로드 |
| `GET` | `/videos`, `/videos/{id}` | 영상 목록·정보 |
| `GET` | `/videos/{id}/file` | 원본 영상 |
| `DELETE` | `/videos/{id}` | 영상 및 관련 데이터 삭제 |
| `POST` | `/analysis-jobs` | 분석 작업 생성 |
| `GET` | `/analysis-jobs/{id}` | 작업 상태 |
| `GET` | `/analysis-jobs/{id}/events` | 사건 목록 (`?include_normal=true`) |
| `GET` | `/analysis-jobs/{id}/logs` | 실행 로그 |
| `GET` | `/events/{id}` | 사건 상세 |
| `GET` | `/events/{id}/frames/{frame_id}/image` | 근거 프레임 이미지 |
| `POST`, `GET` | `/events/{id}/decisions` | 승인·미승인 저장, 이력 (승인 시 리포트 생성 시작) |
| `GET` | `/events/{id}/report` | 승인된 사건의 최신 리포트 |
| `POST`, `GET` | `/decisions/{id}/reports` | 리포트 재생성, 목록 |
| `GET` | `/reports/{id}`, `/reports/{id}/logs` | 리포트 결과, 로그 |
| `GET` | `/analysis-jobs/{id}/metrics` | 작업별 처리 시간·단계별 시간·호출량 |
| `GET` | `/metrics/summary` | 성공률, 처리 시간 통계, 비용 합계 (`?include_mock=false`) |

> 토큰·비용은 실행 로그에 기록된 값만 합산합니다. mock이나 미기록 건은 `null`입니다.

**Status**

- Job: `QUEUED` → `RUNNING` → `SUCCEEDED` / `FAILED`
- Event type: `unpaid_exit` `vandalism` `long_stay` `smoking` `normal` `unclear`
- Verification: `PENDING` `SUPPORTED` `CONTRADICTED` `INSUFFICIENT`
- Report guidance: `AVAILABLE` `NOT_FOUND`

## Mock Scenarios

작업 생성 시 `config.mock`으로 예외 상황을 재현할 수 있습니다.

```json
{ "video_id": "...", "config": { "mock": { "vlm": "empty" } } }
```

| Key | Values |
|---|---|
| `vlm` | `default` `empty` `invalid_json` `bad_schema` `unknown_frame` `time_out_of_range` `error` |
| `verify` | `default` `contradict_then_support` `always_contradict` `insufficient` |
| `rag` | `default` `empty` `error` |

## Module Integration

`app/ai/interfaces.py`의 인터페이스를 구현한 뒤 `app/ai/registry.py`에 등록하면 됩니다. 라우터와 DB는 수정하지 않습니다.

| Module | Interface | Output |
|---|---|---|
| 전처리 | `Preprocessor.run` | 구간, 프레임(`frame_id`, 시점, 이미지 경로), 체류 시간 |
| VLM | `VlmAnalyzer.analyze` | 아래 규격의 JSON 텍스트 |
| 검증 | `Verifier.verify` | 주장별 `SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT` + 사유 |
| 검색 | `Retriever.search` | `document_chunks` ID 목록 (결과 없음은 빈 목록, 장애는 `RetrievalError`) |
| 리포트 | `ReportGenerator.generate` | 안내 문장 + 근거 chunk ID |

**VLM output**

```json
{
  "video_id": "...", "segment_id": "seg_01",
  "start_time": 14.0, "end_time": 31.5,
  "event_type": "unpaid_exit",
  "summary": "...",
  "claims": [{ "claim_id": "c1", "text": "...", "frame_ids": ["f_0312"] }],
  "people_count": 1,
  "confidence": "high",
  "uncertain_points": ["..."]
}
```

- `frame_ids`는 전처리에서 받은 ID만 허용합니다.
- 시간은 `VLM_TIME_BASIS`에 따라 원본 영상 기준 초로 변환해 저장합니다.

## Open Decisions

- VLM 출력 시간 표현과 기준
- 사건 유형 코드 확정 (`유기` 추가 여부)
- 우선순위(`priority`) 산정 기준
- `confidence`별 처리 기준
- 검증 결과 종합 규칙
- 문서 적재 및 검색 결과 형식

## Test

```bash
pytest
```

임시 DB와 저장소에서 실행되며 외부 API를 호출하지 않습니다.

## Structure

```
backend/
├── app/
│   ├── ai/          # AI 모듈 인터페이스, mock, registry
│   ├── routers/     # API 엔드포인트
│   ├── services/    # 파이프라인, 결과 처리, 검증, 저장소
│   ├── models.py    # DB 모델
│   └── schemas.py   # 요청·응답 스키마
├── migrations/      # Alembic
└── tests/
```
