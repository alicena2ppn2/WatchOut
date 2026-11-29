# 데이터 검증

원본 데이터, 전처리 입력, 데이터셋 구성의 구조적 무결성을 확인한 코드와 보존 리포트를 정리합니다. VLM JSON 출력 검증은 [`../../vlm/validation/README.md`](../../vlm/validation/README.md)로 분리했습니다.

## 코드

| 위치 | 파일 | 역할 |
|---|---|---|
| `data/validation/` | `check_source_data.py` | 원본 MP4/XML 구성·매칭 확인 |
| `data/validation/` | `validate_dataset_300.py` | 이상행동 300개 입력 검증 |
| `data/validation/` | `validate_combined_400.py` | 초기 이상행동·정상행동 400개 baseline 통합 검증 |

이 디렉터리에는 팀 저장소에 기존부터 있던 데이터 검토 보조 코드도 보존합니다.

| 파일 | 역할 |
|---|---|
| `final_dataset_check_300.py` | 300개 데이터셋 최종 검사 |
| `reset_review_status.py` | 데이터 검토 상태 초기화 |

이벤트 미리보기 생성과 이벤트 후보 수동 검토 코드는 VLM 평가 과정에 해당하므로 [`../../vlm/evaluation/README.md`](../../vlm/evaluation/README.md)로 이동했습니다.

동일한 이름의 검증기가 여러 위치에 있는 것은 실험 시점별 입력 스키마가 달랐기 때문입니다. 재현할 때는 실행 코드와 같은 계열의 검증기를 사용합니다.

## 보존된 리포트

- [`artifacts/300/`](artifacts/300/): 300개 전처리 리포트
- [`artifacts/400/`](artifacts/400/): 초기 400개 통합 데이터셋 리포트
- [`artifacts/inference_ready/`](artifacts/inference_ready/): inference-ready 300개 리포트
- [`artifacts/inference_ready_400/`](artifacts/inference_ready_400/): 400개 입력 요약·검증 리포트

검증 리포트는 외장 SSD에 생성되어 있던 결과를 그대로 보존하되, 파일 안의 외장 SSD 절대경로는 공개용 복사본에서 상대화했습니다.

## 현재 750개 실험 분할 검증

현재 VLM 실험용 분할은 `selection_750` v2 기준 전체 750개(Dev 500개, Test 250개)입니다. 이벤트 그룹은 317개이며 Dev/Test 간 그룹 누수는 0건입니다. 분할 요약은 [`../../vlm/experiments/selection_750/split_soobin_750_v2/split_summary_soobin_750.json`](../../vlm/experiments/selection_750/split_soobin_750_v2/split_summary_soobin_750.json)에 보존합니다.

## 검증 범위

1. 데이터 수량과 유형 구성
2. MP4/XML stem 대응
3. 프레임 수·시간 순서·중복 Frame ID
4. 입력 경로 존재성 및 상대경로 규칙

이 검증은 데이터와 입력 파일의 형식·무결성을 확인하는 단계입니다. VLM 출력의 필드·시간·근거 검증은 [`../../vlm/validation/README.md`](../../vlm/validation/README.md)에서, 프레임의 시각적 근거와 사건 판단의 성능 평가는 [`../../vlm/evaluation/README.md`](../../vlm/evaluation/README.md)에서 다룹니다.

## 실행 전제

원본 영상·XML·프레임은 저장소에 없으므로 로컬 데이터가 있어야 일부 검증을 다시 실행할 수 있습니다. 공개용 매니페스트의 `dataset/...` 경로는 로컬 데이터 루트에 맞춰 연결해야 합니다.
