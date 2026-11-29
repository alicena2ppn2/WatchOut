# 데이터 전처리

AI-Hub CCTV MP4/XML을 선별하고, 프레임·이벤트 후보·VLM 입력 매니페스트로 변환한 코드와 생성 산출물을 정리합니다.

## 처리 흐름

```text
MP4/XML 선별 및 중복 제거
        ↓
원본 영상 무결성 확인
        ↓
프레임 추출·리사이징·시간 기록
        ↓
XML 이벤트 시간 후보 생성
        ↓
16-frame VLM 입력 생성
        ↓
검토 목록 및 데이터셋 리포트 생성
```

## 코드 위치

현재 VLM 실험은 750개 분할을 기준으로 하며, 기존 300/400 데이터 처리 코드는 초기 baseline 계열로 이 디렉터리에 보존합니다.

| 위치 | 역할 |
|---|---|
| `select_dataset_300.py`, `select_normal_100.py` | 기존 이상행동·정상행동 선별 |
| `video_preprocessing_300.py`, `preprocess_normal_100.py` | 프레임 전처리 |
| `extract_event_times_300.py`, `create_segments_300.py` | XML 이벤트 후보 생성 |
| `make_baseline_inputs.py`, `make_segment_inputs.py` | B0/B1 및 B2/B3 입력 구성 |
| `merge_vlm_inputs_400.py`, `finalize_dataset_400.py` | 초기 400개 입력 통합 |

외장 SSD의 통합 worker pipeline은 [`worker_pipeline/`](worker_pipeline/)에 원본 파일명 그대로 추가했습니다.

| 파일 | 역할 |
|---|---|
| `config.py` | worker·경로·수량 설정 |
| `select_dataset.py` | AI-Hub 유형별 MP4/XML 쌍 선별 |
| `preprocess_worker.py` | worker별 프레임 전처리 및 B0~B3 입력 생성 |
| `run_vlm.py` | 전처리 입력을 이용한 단일 worker 추론 |
| `validate_vlm_output.py` | VLM 결과 구조 검증 |

두 계열의 코드는 작성 시점과 데이터 구성(300/400, 신규 500/정상 100)이 다르므로 이름이 비슷하다고 자동으로 합치지 않았습니다.

## 현재 실험 분할

현재 VLM 실험용 데이터 분할은 `selection_750`의 v2 manifest를 기준으로 합니다.

| 항목 | 결과 |
|---|---:|
| 전체 영상 | 750 |
| Dev | 500 |
| Test | 250 |
| 이벤트 그룹 | 317 |
| 그룹 누수 | 0 |

상세 manifest는 [`../manifests/selection_750/split_soobin_750_v2/`](../manifests/selection_750/split_soobin_750_v2/)에 있습니다.

## 생성 산출물

공개용 경로가 정리된 실제 산출물은 [`../manifests/processed/`](../manifests/processed/)에 있습니다.

- `metadata_public.csv`, `video_info_public.csv`, `event_frames_public.csv`
- `frames_metadata.csv`, `frames_metadata_300.csv`
- `event_times.csv`, `event_times_300.csv`
- `segments_300.csv`, `segments_review_300.csv`, `segments_review_checked_300.csv`
- `vlm_inputs_16frames.json`, `vlm_inputs_300.json`
- `vlm_output_schema.json`, `vlm_request_example.json`

검증 리포트는 [`../validation/artifacts/`](../validation/artifacts/)에 있습니다.

## 확인된 데이터 구성

- 초기 baseline 입력 산출물: 이상행동 300개 + 정상행동 100개
- 영상별 VLM 참조: 16프레임
- XML에서 자동 추출한 이벤트 구간은 후보이며, 수동 검토 전에는 확정 정답이 아님
- 750개 선별·분할 기록은 [`../manifests/selection_750/`](../manifests/selection_750/)에 보존

## 실행 시 주의

원본 MP4/XML과 프레임은 로컬에 있어야 합니다. 공개 저장소의 매니페스트에는 상대화된 경로가 들어 있으므로, 실제 실행 전에 데이터 루트와 맞추세요. XML의 이벤트 시간은 모델 입력을 구성하는 후보 정보이며, 정답 라벨로 자동 승격하지 않습니다.
