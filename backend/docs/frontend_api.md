# 프론트 연결표 (`frontend/src/data/cases.js` → 백엔드 API)

관제 화면의 데모 데이터를 백엔드 응답으로 바꿀 때 쓰는 대응표입니다.
API 전체 형식은 서버 실행 후 `http://localhost:8000/docs`에서 볼 수 있습니다.

## 호출 순서

| 화면 동작 | API |
|---|---|
| 영상 업로드 | `POST /videos` (form: `file`, `recorded_at`(선택), `camera_name`(선택)) |
| 분석 시작 | `POST /analysis-jobs` `{"video_id": "..."}` → `id` |
| 진행 상태 | `GET /analysis-jobs/{id}` — `status`가 `SUCCEEDED`/`FAILED`가 될 때까지 2~3초 간격 조회 |
| 사건 목록 (좌측 대기열) | `GET /analysis-jobs/{id}/events` |
| 사건 상세 | `GET /events/{event_id}` |
| 원본 영상 | `<video src="{API}/videos/{video_id}/file">` |
| 근거 프레임 이미지 | `<img src="{API}{evidence_frames[].image_url}">` |
| 사건 승인 / 오탐 처리 | `POST /events/{event_id}/decisions` `{"decision": "APPROVED" \| "REJECTED"}` |
| 승인 후 대응 안내 | `GET /events/{event_id}/report` — `status`가 `SUCCEEDED`가 될 때까지 조회 |

## 사건 카드·상세 필드

| `cases.js` | 백엔드 | 비고 |
|---|---|---|
| `id` | `id` | |
| `status` (pending/approved/rejected) | `review_status` (`PENDING_REVIEW` / `APPROVED` / `REJECTED`) | |
| `time` | `start_at` | 촬영 시작 시각(`recorded_at`)을 넣고 업로드한 경우만 값이 있음, UTC → 화면에서 KST 변환 |
| `range` | `start_at` ~ `end_at` (없으면 `start_sec` ~ `end_sec`) | |
| `dur` | `end_sec - start_sec` | |
| `sus` | `start_sec`, `end_sec` | 영상 재생바에 의심 구간 표시 |
| `cam`, `camShort` | `camera_name` | 업로드 때 입력, 없으면 null |
| `desc` | `summary` | |
| `title` | — | **없음.** 임시로 `summary` 앞부분 또는 `event_type` 한글명 사용 |
| `prio` | `priority` | 산정 기준 팀 합의 전이라 현재 모두 0 |
| `key` (체류 107초 등) | — | 체류 시간 계산 모듈 미구현 |
| `obs` | `claims[].text` | |
| `unk` | `uncertain_points` | |
| `claims[].c` | `claims[].text` | |
| `claims[].v` (sup/ref/und) | `claims[].verdict` (`SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT`) | 검증 전이면 null |
| `claims[].e` | `claims[].verdict_reason` | |
| 검증 한 줄 결론 | `verification_status`, `verification_reason` | |
| `frames[].ts` | `evidence_frames[].timestamp_sec` | 영상 기준 초. `at`(재생 위치)도 이 값 |
| `frames[].img` | `evidence_frames[].image_url` | |
| `frames[].d` | `evidence_frames[].description` | VLM이 주면 값이 있음 |
| `frames[].st`, `frames[].t` | — | 단계 이름(체류·은닉·이탈)은 없음 |
| `img`, `flag` | — | 대표 이미지는 첫 근거 프레임 사용 |
| — | `is_mock` | true면 "데모 결과" 표시 권장 |
| — | `candidate_source` | `xml`이면 데이터셋 후보 구간으로 분석한 결과 |

`event_type` 한글명: `unpaid_exit` 미결제 반출, `vandalism` 기물 파손, `smoking` 흡연, `abandonment` 유기, `long_stay` 장시간 체류, `unclear` 판단 보류

## 승인 후 패널 (`AfterPanel`)

| `cases.js` | 백엔드 (`GET /events/{id}/report`) | 비고 |
|---|---|---|
| 출처 | `sources[]` (`document_title`, `locator`, `cited`) | `cited: true`인 것만 표시 |
| 다음 할 일 / 대응 안내 | `content.guidance[]` (`text`, `citation_ids` → `sources[].id`) | 근거 없는 안내는 내려오지 않음 |
| 주의 문구 | `content.warnings[]` | RAG 경고 (확신도 낮음, 해당 법령 없음 등) |
| 근거 부족 내용 | `content.uncertain_points` | |
| 법령 없음 | `guidance_status = NOT_FOUND` | "관련 안내를 찾지 못했습니다" 표시 |
| `report.store/when/who/item/body` (112 경위 요약) | — | **없음.** 리포트 문장 생성 담당 결정 후 추가 |
| 현장 안전 수칙 | — | **없음.** 고정 문구로 둘지 결정 필요 |

## 개발 서버

- 백엔드: `uvicorn app.main:app --reload` (기본 `http://localhost:8000`)
- CORS 허용: `http://localhost:5173`, `http://localhost:3000`
- 실제 AI 없이 화면을 확인할 때는 기본 mock 분석을 쓰면 됩니다 (결과에 `is_mock: true`).
