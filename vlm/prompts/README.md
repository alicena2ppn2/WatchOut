# 프롬프트 기록

이 디렉터리는 외장 SSD에서 실제 사용한 VLM 프롬프트를 실험 계열별로 보존합니다.

현재 프롬프트 실험의 기준 입력은 `selection_750` v2의 750개 분할(Dev 500개, Test 250개)입니다. B0~B6 프롬프트는 해당 실험 결과와 함께 해석하고, 초기 400개 입력 패키지용 프롬프트는 과거 baseline 계열로 구분합니다.

## 프롬프트 구성

| 위치 | 내용 |
|---|---|
| `promptA.txt`, `promptB.txt`, `promptC.txt` | 기존 VLM 추론 브랜치에서 사용한 기본·시간 추론·근거 검증 프롬프트 |
| `variants/promptB4.txt` | B4 실험 프롬프트 |
| `variants/promptB5.txt` | B5 실험 프롬프트 |
| `variants/promptB6.txt` | B6 실험 프롬프트 |
| `variants/promptB5_addon_backup_soobin.txt` | B5 보조 변형 |
| `variants/promptD_v2.txt` | B3 계열 비교에 사용한 D v2 변형 |
| `worker_pipeline/promptA.txt` 등 | 통합 worker pipeline에서 보존한 A/B/C 원본 |
| `legacy_root/prompt_A.txt` 등 | 프로젝트 루트에 있던 별도 초기 프롬프트 |

## 라벨 표기

프롬프트 파일을 비교하면 유기 행동이 `abandonment` 또는 `dumping`으로 표기된 계열이 모두 존재합니다. 결과 CSV의 `gt_type` 및 `gt_event_type`도 실험에 따라 `abandonment`를 사용합니다. 따라서 프롬프트와 결과 파일을 섞을 때 라벨 매핑을 먼저 확인해야 합니다.

이 저장소는 표기를 임의로 통일하지 않고 실행 당시 파일을 그대로 보존했습니다. 실험을 재현할 때는 결과 파일과 같은 프롬프트 변형을 사용하세요.

## 프롬프트의 공통 원칙

- 입력 프레임에서 직접 관찰되는 내용만 기술
- 결제 여부나 의도처럼 프레임으로 확인할 수 없는 사실을 단정하지 않음
- 사건이 없거나 불확실하면 빈 events 또는 unclear/검토 필요 상태 사용
- 출력은 추후 구조 검증 가능한 JSON 형식으로 저장
