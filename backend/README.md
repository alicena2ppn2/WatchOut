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
- 프론트 연결표: [docs/frontend_api.md](docs/frontend_api.md)

## Environment

| Key | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./watchout.db` | DB 주소 |
| `STORAGE_DIR` | `./storage` | 영상·이미지 저장 경로 |
| `MAX_UPLOAD_MB` | `500` | 업로드 최대 크기 |
| `AI_PROVIDER` | `mock` | AI 모듈 구성 |
| `VLM_TIME_BASIS` | `source_seconds` | VLM 출력 `start_time` 기준 (`start_sec`로 보내면 무시) |
| `MAX_REANALYSIS_ATTEMPTS` | `1` | 재분석 최대 횟수 |
| `MOCK_SEGMENT_COUNT` | `3` | mock 구간 수 |
| `RAG_DIR` | `../rag` | RAG 모듈 폴더 (provider `mock+rag`) |

## API

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/videos` | 영상 업로드 |
| `GET` | `/videos`, `/videos/{id}` | 영상 목록·정보 |
| `GET` | `/videos/{id}/file` | 원본 영상 |
| `PATCH` | `/videos/{id}` | 평가용 정보 (데이터셋 ID·분할·출처·이용 조건·시나리오 태그) |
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
| `POST` | `/labels/import` | 독립 정답 라벨 가져오기 |
| `GET` | `/videos/{id}/labels` | 영상의 정답 라벨 |
| `GET` | `/evaluation` | 정답 라벨 기준 성능 (`?experiment_id=B0&split=test&iou=0.3`) |
| `GET` | `/evaluation/compare` | 실험별 비교 (`?experiments=B0,B1,B2,B3`) |

> 토큰·비용은 실행 로그에 기록된 값만 합산합니다. mock이나 미기록 건은 `null`입니다.

**Status**

- Job: `QUEUED` → `RUNNING` → `SUCCEEDED` / `FAILED`
- Event type: `unpaid_exit` `vandalism` `long_stay` `smoking` `abandonment` `normal` `unclear`
- Verification: `PENDING` `SUPPORTED` `CONTRADICTED` `INSUFFICIENT`
- Report guidance: `AVAILABLE` `NOT_FOUND`

## Evaluation

모델 성능은 **사람이 단 독립 정답 라벨**로만 계산합니다. XML 이벤트는 정답이 아니라 "어느 구간을 볼지" 정하는 후보로만 씁니다.

**입력과 판정 구분**

| 구분 | 필드 | 의미 |
|---|---|---|
| 후보 구간 (입력) | `candidate_source` `candidate_start_sec` `candidate_end_sec` | 모델에게 보여 준 구간. `uniform`(영상 전체 분할) / `xml`(데이터셋 주석) |
| 모델 판정 (출력) | `event_type` `start_sec` `end_sec` `claims` | VLM이 프레임을 보고 낸 결과 |

**실험 설정** (작업 생성 `config`)

```json
{
  "experiment_id": "B2",
  "frame_strategy": "candidate",
  "candidates": [{ "start_sec": 12.0, "end_sec": 31.0, "source": "xml" }],
  "num_frames": 16,
  "prompt_version": "basic"
}
```

| 실험 | `frame_strategy` | `prompt_version` |
|---|---|---|
| B0 | `uniform` | `basic` |
| B1 | `uniform` | `structured` |
| B2 | `candidate` (XML) | `basic` |
| B3 | `candidate` (XML) | `structured` |

B2·B3는 XML 후보를 준 조건부 실험이라 결과에 `uses_xml_candidates: true`로 표시됩니다.

**정답 라벨** (`POST /labels/import`)

```json
{
  "annotator": "subin",
  "guideline_version": "v1",
  "videos": [
    { "dataset_video_id": "C_3_12_1", "split": "test", "scenario_tags": ["occlusion"],
      "source": "AI-Hub 실내 이상행동", "events": [{ "event_type": "theft", "start_sec": 14, "end_sec": 31 }] },
    { "dataset_video_id": "N_0_01", "split": "test", "scenario_tags": ["normal_business"], "events": [] }
  ]
}
```

- `events: []`는 이상행동 없는 정상 영상입니다 (오탐 계산에 사용).
- 분할은 영상 단위(`dev` / `test`)입니다. 영상은 `PATCH /videos/{id}`로 `dataset_video_id`를 먼저 지정합니다.
- 데이터셋 클래스명(`theft` `damage` `smoking` `dumping`)도 받습니다. `dumping`은 `abandonment`로 저장됩니다.
- 권장 시나리오 태그: `normal_business` `occlusion` `low_light` `overlapping`

**평가 결과** (`GET /evaluation`)

| 항목 | 내용 |
|---|---|
| `vlm` | VLM 모듈 점수 (검증 전 이상행동 판정 전부) |
| `system` | 전체 시스템 성능 (검증 통과 `SUPPORTED`만 탐지로 인정) |
| `per_type` | 유형별 재현율·정밀도·F1·오탐률·근거 정확도 |
| `abstention` | 판단 보류(`unclear`, `INSUFFICIENT`)가 실제 사건/정상 중 어디서 났는지 |
| `scenarios` | 시나리오 태그별 재현율·정상 영상 오탐률 |
| `citations` | 리포트 법령·절차 인용이 검색 결과와 맞는지 |
| `errors` | 누락·오탐 목록 |

보고서용 파일: `python -m app.scripts.export_evaluation --experiments B0,B1,B2,B3 --out eval`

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

**Provider** (작업 config의 `provider`)

| 이름 | 전처리·VLM·검증 | 법령 검색·안내 |
|---|---|---|
| `mock` (기본) | mock | mock |
| `mock+rag` | mock | `rag/` 모듈 (`retrieve_for_segment`) |

`mock+rag` 준비 (rag/README 참고)

```bash
pip install -r ../rag/requirements.txt          # langchain, chromadb, bge-m3
cd ../rag && python build_kb.py && python export_chunks.py -o document_chunks.json && cd ../backend
python -m app.scripts.seed_rag_documents ../rag/document_chunks.json
```

- 조각 ID는 RAG 고정 ID(`law:형법 제329조`, `manual:<절차 섹션>`)를 그대로 씁니다.
- RAG 경고(`warnings`)와 고른 항(`paragraphs`)은 리포트 `content.warnings`와 안내 문장에 반영됩니다.
- 모듈 중 하나라도 mock이면 결과는 `is_mock: true`입니다.

**맥 일괄 추론 결과 가져오기**

```bash
python -m app.scripts.import_vlm_results \
  --inputs vlm_inputs_400.json --outputs vlm_outputs_B0.jsonl \
  --experiment B0 --prompt-version basic --model-version qwen3-vl-8b
```

- 입력은 `vlm/` 담당의 `vlm_inputs_400.json` 그대로. `segments`가 있으면 후보 구간 실험(`--frame-strategy candidate`)으로 저장
- 출력은 JSON 배열 또는 JSONL. 한 줄에 VLM 출력 객체 1개, 또는 `{"video_id", "raw_text" | "output", "usage", "latency_sec"}`
- 영상 전체를 한 번에 분석한 경우 출력의 `segment_id`는 그대로 기록만 하고, 사건은 그 영상에 저장
- 영상마다 따로 저장해서 한 영상이 실패해도 나머지는 들어갑니다. 근거 검증은 `--verify`로 지정할 때만 실행
- 영상 길이: 입력의 `duration_sec` > `--durations` 파일 > `--videos-root`의 MP4 > 마지막 프레임 + 1초(추정, 경고)
- VLM 출력의 `frame_descriptions`는 근거 프레임 설명으로, 입력의 `dwell_sec_by_track`는 전처리 정보로 저장
- 데모: `--copy-frames`(근거 이미지), `--copy-videos`(영상 재생)
- 맥에서 돌린 검증 결과: `python -m app.scripts.import_verifications --experiment B0 --file verify_B0.jsonl`
- 맥 배치 추론: `vlm/batch/run_batch.py`, 당일 순서: [docs/mac_runbook.md](docs/mac_runbook.md)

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
  "start_sec": 14.0, "end_sec": 31.5,
  "event_type": "unpaid_exit",
  "summary": "...",
  "claims": [{ "claim_id": "c1", "text": "...", "frame_ids": ["f_0312"] }],
  "people_count": 1,
  "confidence": "high",
  "uncertain_points": ["..."]
}
```

- `frame_ids`는 전처리에서 받은 ID만 허용합니다.
- 시간은 영상 시작 기준 초(`start_sec`/`end_sec`)로 보냅니다. `start_time`/`end_time`을 쓰면 `VLM_TIME_BASIS`로 해석합니다.

## Open Decisions

- VLM 출력 시간 표현과 기준
- 유기 유형 `abandonment` — RAG 법령 설정에 추가 필요
- 사건 일치 기준 시간 IoU (현재 0.3), 근거 프레임 허용 오차 (현재 1초)
- 라벨링 기준 문서와 라벨러 (독립 라벨 작성자)
- 우선순위(`priority`) 산정 기준
- `confidence`별 처리 기준
- 검증 결과 종합 규칙
- 리포트 문장 생성(112 경위 요약) 담당과 방식
- 근거 검증 모듈 담당과 연결 시점

## Test

```bash
pytest
```

임시 DB와 저장소에서 실행되며 외부 API를 호출하지 않습니다.

## Structure

```
backend/
├── app/
│   ├── ai/          # AI 모듈 인터페이스, mock, RAG 연결, registry
│   ├── routers/     # API 엔드포인트
│   ├── services/    # 파이프라인, 결과 처리, 검증, 평가, 저장소
│   ├── models.py    # DB 모델
│   └── schemas.py   # 요청·응답 스키마
├── docs/            # 프론트 연결표
├── migrations/      # Alembic
└── tests/
```
### Mac Studio 시연

`backend/.env`에서 `AI_PROVIDER=mlx+rag`와
`VLM_MODEL=mlx-community/Qwen3-VL-8B-Instruct-4bit`를 설정합니다.
오프라인 시연에서는 `VLM_MODEL`에 Mac에 이미 내려받은 모델 스냅샷의 절대 경로를 지정합니다.
이 모드는 업로드한 영상 전체에서 균등 8장과 변화량 기반 8장을 뽑아 B5를 실행합니다.
B5가 유효한 결과를 반환했지만 구체적인 이상행동이 없으면 같은 프레임으로 B4를 실행합니다.

RAG 리포트에 필요한 `rag/chroma_db`가 없다면 `rag/`에서 `python build_kb.py`를 먼저 실행합니다.
촬영 전에 정상 MP4 한 건에서 위험 알림이 없는지, 파손 MP4 한 건에서 사건 시각과 근거 이미지가 표시되는지 확인합니다.
파손 사건에서 점주 승인을 누른 뒤 리포트가 완료되고 출처가 표시되는지도 확인합니다.
