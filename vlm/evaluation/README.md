# 평가

VLM JSONL 결과를 영상별·실험별 CSV로 정리하고, 수동 검토가 필요한 오류 사례를 분리한 코드와 산출물입니다.

최종 평가 기준 데이터는 `selection_750` v2의 750개 영상(Dev 500개, Test 250개)입니다. `macstudio/`의 450개 결과와 파일명에 300이 포함된 이벤트 검토 코드는 이전 실행 계열로 보존한 것이며, 최종 750개 전체 수를 의미하지 않습니다.

실제 평가 산출물은 `selection_750/split_soobin_750_v2/`에 보존되어 있습니다. B0~B3은 `experiment_80_soobin` Dev subset에서 추론·출력 검증·지표 계산을 완료했고, B4/B5/B6 및 ensemble 비교 결과도 같은 selection_750 계열에 보존합니다. 따라서 이 문서의 “완료”는 750개 전체 일괄 평가가 아니라, 파일명과 manifest에 명시된 Dev subset 실험을 의미합니다.

`evaluation_B0_B3_soobin/metrics_soobin_B0_B3.csv`에는 B0~B3의 검증 성공률과 분류 지표가 기록되어 있으며, `B4_B5_results_soobin/ensemble_dev80_metrics_soobin.csv`에는 B2/B4/B5 및 ensemble 지표가 기록되어 있습니다.

## 코드

기존 평가 코드는 이 디렉터리에 있습니다.

| 파일 | 역할 |
|---|---|
| `evaluate_vlm.py` | 예측과 GT를 비교해 이벤트 지표 계산 |
| `create_review_list_300.py` | 검토 대상 후보 목록 생성 |
| `review_events_300.py` | 이벤트 후보 수동 검토 지원 |
| `create_event_previews_300.py` | 이벤트 확인용 미리보기 생성 |

## 실제 보존 결과

외장 SSD에서 가져온 결과는 [`results/`](results/)에 있습니다.

- `macstudio/`: B0/B2 개발 추론, 450개 영상 JSONL, 영상별 평가 CSV
- `selection_750/experiment_80_soobin/`: B0~B3 비교 지표·per-video 결과·오류 분석
- `selection_750/B4_B5_results_soobin/`: B2/B4/B5/B6 비교, ensemble 지표, 실패·수동 검토 CSV
- `selection_750/final_test_soobin/`: 최종 test GT 상태, 프레임 전략 및 누락 파일 기록

대표 파일은 다음과 같습니다.

- `macstudio/B0_A_soobin_450_eval_per_video.csv`
- `macstudio/B0_A_soobin_450_merged.jsonl`
- `selection_750/.../ensemble_dev80_metrics_soobin.csv`
- `selection_750/.../ensemble_dev80_comparison_soobin.csv`
- `selection_750/.../dev_failure_cases_for_review_soobin.csv`

## 평가와 검증의 구분

검증은 JSON 구조·시간·Frame ID가 유효한지 확인합니다. 평가는 사건 유형·탐지 여부·시간 구간·근거가 실제 GT와 맞는지 확인합니다. 따라서 구조 검증 통과를 모델 성능으로 해석하지 않습니다.

## GT와 데이터 분할

XML에서 자동 추출된 이벤트 후보는 수동 검토 전까지 확정 GT가 아닙니다. dev 샘플로 프롬프트를 조정한 결과는 최종 test 성능으로 보고하지 않습니다. 최종 GT 파일은 `selection_750/.../final_test_soobin/`에 보존했으며, 작업 상태가 `provisional`, `verified_only`, `final_with_status`로 나뉘는 점을 문서에서 구분합니다.

## 라벨 주의

원본 분류의 `dumping`과 VLM/평가 기록의 `abandonment`가 함께 존재합니다. 평가를 다시 실행할 때는 GT와 예측의 라벨 집합이 같은 실험 계열인지 확인해야 합니다. 이 저장소는 서로 다른 실험의 수치를 하나의 새 점수로 합치지 않았습니다.

## 경로와 입력 형식

기존 `evaluate_vlm.py`는 이벤트 단위 예측 형식을 기대할 수 있고, 최신 배치 결과는 영상당 한 줄 JSONL 형식일 수 있습니다. 실행 전에 실제 JSONL 스키마와 평가 코드의 입력 컬럼을 확인하고 필요한 변환을 별도 단계로 둡니다. 저장소의 결과 CSV는 외장 SSD 원본 경로를 제거한 공개용 복사본입니다.
