# VLM 출력 검증

VLM이 생성한 JSON 결과의 필드, 시간 구간, 이벤트 유형, 근거 프레임 구조를 확인하는 코드와 실행 계열별 검증기를 정리합니다.

현재 검증 대상의 최종 데이터 기준은 `selection_750` v2의 750개 영상(Dev 500개, Test 250개)입니다. 아래 검증기는 실행 계열별 입력 스키마를 검사하며, 초기 400개 입력 패키지는 과거 baseline으로 별도 보존합니다.

출력 검증은 추론 코드에 연결되어 실제 JSONL 결과에 `completed` 또는 `validation_failed` 상태로 기록됩니다. `vlm/evaluation/results/selection_750/`의 B0~B3 평가 리포트에는 `validation_success_rate`가 함께 보존되어 있어, 추론 결과 생성과 구조 검증을 별도로 확인할 수 있습니다.

## 코드

| 위치 | 역할 |
|---|---|
| `validate_vlm_output.py` | 기존 `validation/`에 있던 VLM 출력 필드·시간·근거 검증기 |
| `../validate_vlm_output.py` | VLM 실행 계열의 출력 검증기 |
| `../scripts/macstudio/validate_vlm_output.py` | Mac Studio 배치 결과 검증기 |
| `../../data/preprocessing/worker_pipeline/validate_vlm_output.py` | worker pipeline 결과 검증기 |

동일한 이름의 검증기가 여러 위치에 있는 것은 실험 시점과 입력 스키마가 달랐기 때문입니다. 재현할 때는 해당 추론 코드와 같은 계열의 검증기를 사용합니다.

## 검증과 평가의 구분

이 파트는 JSON 구조와 시간·근거 필드의 유효성을 확인합니다. 사건 유형·탐지 여부·시간 구간·근거가 실제 GT와 맞는지 평가하는 작업은 [`../evaluation/README.md`](../evaluation/README.md)에서 다룹니다.

데이터셋 수량, MP4/XML 매칭, 전처리 입력 검증은 [`../../data/validation/README.md`](../../data/validation/README.md)에 있습니다.

## 실행 전제

원본 영상·프레임과 추론 입력이 필요할 수 있습니다. 공개용 매니페스트의 경로는 로컬 데이터 루트에 맞춰 연결해야 합니다.
