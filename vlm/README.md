# VLM Pipeline

WatchOut! 프로젝트의 **Video Vision-Language Model(VLM) 입력 데이터 생성, 사건별 출력 구조 설계 및 추론 준비**를 담당하는 모듈입니다.

현재 VLM 실험은 이벤트 그룹 누수를 제거한 750개 영상 분할을 기준으로 합니다. 초기 300개 이상행동 + 100개 정상 구매행동 입력 패키징은 400개 baseline 산출물로 별도 보존합니다. 또한 팀 회의를 통해 사건 단위 JSON 출력 구조와 근거 기반 상황 설명 방식을 정의했습니다.

저장소에는 Qwen3-VL 추론 실행 코드와 실험별 결과, 출력 구조 검증 및 성능 평가 산출물이 함께 보존되어 있습니다. 각 단계의 실행 계열과 데이터 기준은 아래 하위 README에서 구분합니다.

---

## 1. 프로젝트 목적

WatchOut!은 CCTV 영상에서 발생하는 이상행동을 이해하고, 관찰 가능한 근거를 기반으로 상황을 설명하는 AI Agent 시스템입니다.

VLM 모듈의 주요 목표는 다음과 같습니다.

- CCTV 영상의 주요 프레임을 활용한 상황 이해
- 절도·파손·흡연·유기 등 이상행동 분석
- 사건 유형 분류 및 상황 요약
- 관찰된 사실과 근거 프레임 연결
- 판단 불확실성 명시
- 사건 단위 구조화 JSON 생성
- Evidence Verification, RAG, Backend 모듈 연계

---

## 2. 데이터셋 구성

AI-Hub의 실내 매장 행동 데이터에서 현재 VLM 실험용 750개 영상 분할을 구성했습니다.

| 분할·클래스 | 구성 | 영상 수 |
|---|---|---:|
| selection_750 v2 | 전체 | 750 |
| selection_750 v2 | Dev | 500 |
| selection_750 v2 | Test | 250 |
| selection_750 v2 | 이벤트 그룹 | 317 |
| **그룹 누수** | | **0** |

전체 클래스 구성은 정상 300개, 흡연 112개, 유기 후보 112개, 절도 113개, 파손 113개입니다. 초기 300개 이상행동 + 100개 정상 구매행동 구성은 `data/manifests/400/`에 보존합니다.

### 입력 데이터 전처리

| 항목 | 설정 |
|---|---|
| 현재 실험 대상 영상 | 750개 (Dev 500 / Test 250) |
| 프레임 추출 간격 | 1 FPS |
| 이미지 해상도 | 960 × 540 |
| 이미지 형식 | JPEG |
| 영상당 VLM 입력 프레임 | 16개 |
| 초기 400개 baseline 프레임 참조 | 6,400개 |

원본 영상에서 1초 간격으로 프레임을 추출한 뒤 전체 구간에서 16개 프레임을 균등하게 선택합니다.

정상 구매행동은 원천 데이터셋의 구매행동 분류이며, 모든 영상에 이상행동이 없다는 사실까지 수동 검증된 것은 아닙니다.

---

## 3. VLM 입력 JSON

### 3.1 입력 데이터 구조

```json
{
  "video_id": "sample_video_001",
  "source_class": "smoking",
  "dataset_group": "abnormal",
  "frames": [
    {
      "frame_id": "f_0000",
      "timestamp_sec": 0,
      "frame_path": "/path/to/frame_0000.jpg"
    },
    {
      "frame_id": "f_0004",
      "timestamp_sec": 4,
      "frame_path": "/path/to/frame_0004.jpg"
    }
  ]
}
```

위 JSON은 구조 설명을 위한 예시이며 실제 데이터셋 항목은 아닙니다.

### 3.2 입력 필드 설명

| 필드 | 설명 |
|---|---|
| `video_id` | 원본 영상 식별자 |
| `source_class` | 원천 데이터셋 행동 유형 |
| `dataset_group` | `abnormal` 또는 `normal` |
| `frame_id` | 전처리 단계에서 생성한 프레임 ID |
| `timestamp_sec` | 영상 시작 기준 상대 시간(초) |
| `frame_path` | 프레임 이미지 파일 경로 |

프레임 ID는 영상 내부에서 식별하며, 실제 촬영 시각이 아닌 영상 시작 기준 상대 시간을 사용합니다.

### 3.3 입력 생성 결과

- 현재 VLM 실험 분할: 750개
- Dev/Test: 500개 / 250개
- 이벤트 그룹: 317개
- 초기 400개 baseline 입력: 400개 영상, 6,400개 프레임 참조

초기 400개 통합 입력 파일은 `data/manifests/400/vlm_inputs_400.json`에 보존하고, 현재 750개 실험 입력과 분할 기록은 `vlm/experiments/selection_750/`에서 관리합니다.

---

## 4. VLM 출력 JSON 설계

### 4.1 출력 원칙

**이벤트 구간(사건) 하나당 하나의 JSON 객체를 생성**합니다.

각 결과에는 이벤트 유형, 사건 요약, 시각적 근거, 관찰 인원, 판단 신뢰도 및 불확실성을 포함합니다.

출력 결과는 사건 분류 평가, Evidence Verification, RAG 검색, Backend 이벤트 관리 및 리포트 생성에 활용하도록 설계했습니다.

### 4.2 출력 JSON 예시

```json
{
  "segment_id": "vid03_seg02",
  "video_id": "vid03",
  "start_time": "2026-10-12T21:13:40",
  "end_time": "2026-10-12T21:15:05",
  "event_type": "unpaid_exit",
  "summary": "남성 1명이 냉장 진열대에서 음료 2개를 집은 뒤 키오스크를 거치지 않고 출입문으로 나감",
  "claims": [
    {
      "claim_id": "c1",
      "text": "냉장 진열대에서 음료 2개를 집음",
      "frame_ids": ["f_0312", "f_0318"]
    },
    {
      "claim_id": "c2",
      "text": "키오스크 앞에 멈추지 않음",
      "frame_ids": ["f_0325"]
    },
    {
      "claim_id": "c3",
      "text": "출입문으로 나감",
      "frame_ids": ["f_0331"]
    }
  ],
  "people_count": 1,
  "confidence": "high",
  "uncertain_points": [
    "키오스크가 화면 일부를 가려 결제 동작이 완전히 보이지 않음"
  ]
}
```

위 JSON은 팀에서 정의한 목표 출력 구조를 설명하기 위한 예시이며, 실제 VLM 추론 결과가 아닙니다.

예시에 제시된 절대 시각과 프레임 ID는 임의의 설명용 값입니다.

### 4.3 출력 필드

| 필드 | 설명 | 활용 목적 |
|---|---|---|
| `segment_id` | 이벤트 구간 ID | 사건 단위 관리 |
| `video_id` | 원본 영상 ID | 사건과 영상 연결 |
| `start_time` | 사건 시작 시각 | 사건 리포트 |
| `end_time` | 사건 종료 시각 | 시간 구간 평가 |
| `event_type` | 정의된 이벤트 유형 | F1 및 RAG 검색 |
| `summary` | 사건 설명 | UI 및 리포트 |
| `claims` | 사실 주장과 근거 프레임 | Evidence Verification |
| `people_count` | 관찰 인원 | 상황 분석 |
| `confidence` | `high`, `medium`, `low` | 판단 신뢰도 및 후속 분기 |
| `uncertain_points` | 판단 불확실성 | 검토 및 판단 보류 |

`confidence`는 보정된 확률값이 아니라 정성적 신뢰도 표현입니다.

---

## 5. 이벤트 유형 정의

### 5.1 VLM 출력 이벤트 유형

VLM 출력의 `event_type`은 다음 **6개 값** 중 하나를 사용하도록 설계합니다.

| `event_type` | 의미 | 관련 원천 클래스 |
|---|---|---|
| `unpaid_exit` | 미결제 반출 | Theft |
| `vandalism` | 기물 파손 | Damage |
| `smoking` | 매장 내 흡연 | Smoking |
| `abandonment` | 물건 유기·방치 | Dumping |
| `normal` | 이상행동 없음 | Normal Purchase |
| `unclear` | 판단 어려움 | 모든 유형 |

`abandonment`는 현재 데이터셋에 포함된 유기(Dumping) 유형을 처리하기 위해 추가한 출력값입니다.

`normal`은 정상 상황을 판단하고 오탐률을 측정하기 위해 사용합니다.

`unclear`는 시각적 근거 부족, 가림, 저조도 등으로 사건 유형을 확정하기 어려운 경우 사용합니다.

### 5.2 원천 클래스와 예측 결과 구분

원천 데이터의 클래스는 정답 후보 또는 데이터셋 분류를 의미하며, VLM 출력은 실제 영상 근거를 바탕으로 판단해야 합니다.

특히 `theft`와 `unpaid_exit`은 완전히 같은 의미가 아닙니다.

결제 여부가 확인되지 않으면 미결제 반출을 단정하지 않으며, `uncertain_points`에 근거 부족을 기록하거나 `unclear`로 판단하도록 설계합니다.

마찬가지로 Dumping 데이터라는 이유만으로 모든 영상에서 유기 행위가 명확하게 확인되었다고 가정하지 않습니다.

---

## 6. 이벤트 구간 및 시간 정보

### 6.1 XML 기반 이벤트 후보 구간

이상행동 XML에서 이벤트 후보 구간을 추출했습니다.

| 항목 | 결과 |
|---|---:|
| 초기 이상행동 subset | 300개 |
| 이벤트 후보 구간 | 363개 |
| 수동 검토 대상 구간 | 126개 |

이벤트 구간 메타데이터에는 다음 필드가 포함됩니다.

- `segment_id`
- `video_id`
- `source_class`
- `event_type_candidate`
- `start_frame`
- `end_frame`
- `start_sec`
- `end_sec`
- `needs_review`

현재 전처리 데이터의 유기 유형 후보는 `abandonment`로 관리합니다.

이벤트 후보 구간은 XML 기반으로 생성되었으며 전체 수동 정답 검증이 완료된 것은 아닙니다.

### 6.2 상대 시간과 실제 시각

팀 회의의 출력 예시에서는 `start_time`, `end_time`을 사용하지만, 현재 AI-Hub 영상에는 검증된 촬영 시작 시각이 확보되어 있지 않습니다.

따라서 현재 구현에서는 다음 상대 시간 필드를 사용합니다.

- `start_sec`: 영상 시작 기준 사건 시작 시간(초)
- `end_sec`: 영상 시작 기준 사건 종료 시간(초)

실제 촬영 시작 시각이 확보되면 전처리 또는 백엔드 단계에서 절대 시각으로 변환할 수 있습니다.

**VLM이 임의로 실제 촬영 시각을 생성하지 않도록 합니다.**

---

## 7. Claims 및 근거 프레임 검증

### 7.1 프레임 ID 관리

프레임 ID는 VLM이 새로 생성하지 않고, 전처리 단계에서 부여한 값을 사용합니다.

예시:

- `f_0000`
- `f_0012`
- `f_0025`

프레임 ID는 원본 영상 시작 기준의 상대 시간에 대응하는 식별자입니다.

### 7.2 근거 연결 구조

```json
{
  "claim_id": "c1",
  "text": "진열대에서 물건을 집는 행동이 관찰됨",
  "frame_ids": ["f_0012", "f_0025"]
}
```

각 주장은 관찰 가능한 사실 단위로 분리하고, 실제 VLM에 입력된 프레임 ID를 참조하도록 설계합니다.

### 7.3 검증 원칙

1. 출력된 `frame_ids`가 실제 입력 프레임 목록에 존재하는지 확인
2. 프레임과 사건이 동일한 영상에 속하는지 확인
3. 주장과 시각적 근거가 실제로 일치하는지 검증
4. 근거가 불충분한 주장은 수정하거나 불확실성 표시
5. 검증 결과를 후속 Agent에 전달

현재 저장소에는 출력 구조·시간·Frame ID 검증기와 주장 단위 근거 검증 모듈이 구현되어 있습니다.

- `validate_vlm_output.py` 계열은 필수 필드, 시간 형식, 허용된 이벤트 유형, Claim 구조, 입력 프레임 ID 참조를 검사합니다.
- 실제 추론 JSONL에는 `completed` 및 `validation_failed` 상태가 기록되며, 평가 리포트의 `validation_success_rate`로 입력·출력 검증 결과를 확인할 수 있습니다.
- `verification/`에는 `verify_core.py`, `run_verify.py`, `summarize.py`, `test_verify.py`와 검증 프롬프트가 있어 Claim별 `SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT` 판정을 실행할 수 있습니다.
- 현재 저장소에 보존된 것은 검증 실행 코드와 오프라인·백엔드 호환 테스트입니다. 전체 750개에 대한 모델 기반 `verify_*.jsonl` 결과는 별도 산출물로 추가 보존해야 하므로, 이를 완료된 전체 성능 수치로 해석하지 않습니다.

---

## 8. 장시간 체류 처리 원칙

장시간 체류는 VLM이 정지 프레임만으로 시간을 추정하지 않도록, **시간 계산과 행동 설명을 분리**합니다.

### 전처리 또는 추적 모듈

- 사람 객체 탐지 및 추적
- 입장·퇴장 시점 확인
- 체류 시간 계산
- 계산 결과를 VLM 입력에 제공

### VLM

- 체류 중 관찰된 행동 설명
- 구매행동 여부에 대한 시각적 근거 제시
- 흡연, 파손 및 기타 이상행동 분석
- 불확실한 사항 기록

### Agent

- 체류 시간과 행동 설명 종합
- 위험 상황 판단
- 후속 대응 절차 결정

객체 추적과 체류 시간 계산은 초기 400개 영상 준비 파이프라인에는 포함되어 있지 않으며, 후속 구현 대상입니다.

---

## 9. 구현 코드

입력 생성뿐 아니라 VLM 추론, 출력 구조 검증, 평가 및 Claim 근거 검증 코드도 함께 보존합니다.

| 파일 | 역할 | 상태 |
|---|---|---|
| `create_vlm_inputs_300.py` | 이상행동 VLM 입력 생성 | 완료 |
| `create_normal_vlm_inputs.py` | 정상 구매행동 VLM 입력 생성 | 완료 |
| `merge_vlm_inputs_400.py` | 초기 400개 영상 입력 통합 | 완료 |
| `finalize_anomaly_300.py` | 이상행동 입력 메타데이터 정리 | 완료 |
| `finalize_dataset_400.py` | 초기 400개 추론용 입력 패키징 | 완료 |

| 위치 | 역할 | 상태 |
|---|---|---|
| [`run_vlm.py`](run_vlm.py), [`run_vlm_b2.py`](run_vlm_b2.py) | Qwen3-VL 단일·사건 구간 추론 | 실제 추론 결과 보존 |
| [`scripts/macstudio/run_vlm_batch.py`](scripts/macstudio/run_vlm_batch.py) 및 변형 | Mac Studio 배치 추론 | 실제 JSONL 결과 보존 |
| [`validate_vlm_output.py`](validate_vlm_output.py), [`validation/`](validation/) | 출력 JSON·시간·Claim·Frame ID 검증 | 구현 및 실행 계열 보존 |
| [`evaluation/`](evaluation/) | GT 비교, 지표 계산, 오류 분석 | Dev 실험 결과 보존 |
| [`verification/`](verification/) | Claim별 근거 프레임 판정 | 코드·프롬프트·테스트 보존 |

현재 실험 분할은 [`../data/manifests/selection_750/split_soobin_750_v2/`](../data/manifests/selection_750/split_soobin_750_v2/)와 [`experiments/selection_750/`](experiments/selection_750/)에 보존합니다.

### 최종 준비 결과

| 항목 | 결과 |
|---|---:|
| 현재 실험 전체 영상 | 750개 |
| Dev / Test | 500개 / 250개 |
| 이벤트 그룹 | 317개 |
| 그룹 누수 | 0 |
| 초기 baseline 영상 | 400개 |
| 이벤트 후보 구간 | 363개 |
| 추론 입력 패키징 | 완료 |

초기 400개 입력 데이터는 로컬 `WatchOut_dataset/inference_ready_400/` 폴더에 저장됩니다. 현재 750개 실험 입력은 `selection_750` 분할 산출물로 관리합니다.

원본 MP4와 추출 JPG는 해당 폴더에 복사하지 않으며, 기존 프레임 경로를 참조하는 메타데이터를 저장합니다.

### 실제 추론·검증·평가 산출물

- `evaluation/results/macstudio/`에 B0/B2 개발 추론 JSONL과 426·450개 단위의 이전 실행 결과가 보존되어 있습니다.
- `evaluation/results/selection_750/split_soobin_750_v2/`에 `B0`~`B6` 계열의 Dev subset 추론 JSONL, 검증 상태, 오류 사례 및 평가 CSV가 보존되어 있습니다.
- `experiment_80_soobin` 평가 리포트는 B0~B3을 각각 80개 Dev subset에서 비교하며, 검증 성공률·Precision·Recall·F1·클래스 정확도를 기록합니다.
- `B4_B5_results_soobin`에는 B2/B4/B5/B6 및 ensemble 비교 결과가 보존되어 있습니다. 이 결과는 750개 전체를 한 번에 평가한 수치가 아니라, `selection_750`에서 구성한 명시적 Dev subset 실험 결과입니다.
- Claim 근거 검증은 `verification/`의 실행기와 테스트로 구현되어 있습니다. 모델 기반 검증 결과 JSONL을 별도로 생성하지 않은 실행 계열은 “검증 코드 구현·호환 테스트 완료”와 “실제 모델 검증 결과 보존”을 구분합니다.

---

## 10. 후속 실행 및 확장 계획

### 완료된 단계

- Qwen3-VL 추론 실행 코드와 Mac Studio 배치 실행 코드 구성
- B0~B6 Dev subset 실제 추론 및 JSONL 결과 보존
- 사건별 JSON 파싱과 필수 필드·시간·Frame ID 검증
- B0~B3, B4/B5/B6 및 ensemble 평가 리포트 생성
- Claim 근거 검증 모듈, 프롬프트, 오프라인 테스트 및 백엔드 import 호환 테스트 구현

### 후속 실행 및 확장

- `selection_750` 전체 750개에 대한 추론·출력 검증 커버리지 확장
- 각 추론 실험에 대한 모델 기반 `verify_*.jsonl` 생성 및 Claim 검증률 집계
- 최종 Test GT와 Dev 실험 결과의 분리 유지
- 장시간 체류 추적 및 시간 계산 모듈 연계
- Backend import, RAG 검색, 사건 리포트 워크플로 연결

성능 평가는 수동 검토된 정답 데이터와 모델 예측 결과를 구분하여 수행합니다.

---

## 11. 현재 개발 상태

### 구현 완료

- 현재 750개 영상 분할 구성
- Dev 500개 / Test 250개 분리
- 이벤트 그룹 317개 및 그룹 누수 0건 확인
- 초기 400개 영상 입력 패키징 및 6,400개 프레임 참조 보존
- VLM 입력 JSON 통합
- XML 기반 이벤트 후보 구간 363개 추출
- 입력 데이터 검증 및 패키징
- Qwen3-VL/Mac Studio 실제 추론 JSONL 결과 보존
- 출력 필드·시간·Claim·Frame ID 검증기 구현 및 추론 파이프라인 연계
- B0~B3 Dev subset 및 B4/B5/B6 ensemble 평가 결과 보존
- Claim 근거 검증 코드·프롬프트·오프라인 및 백엔드 호환 테스트 완료

### 출력 구조 설계

- 사건당 JSON 객체 1개 생성
- 이상행동 4종 + `normal` + `unclear` 정의
- `abandonment` 이벤트 유형 추가
- Claims 기반 시각적 근거 연결
- `high`, `medium`, `low` 신뢰도
- `uncertain_points`를 통한 불확실성 기록
- 전처리 프레임 ID 사용
- 상대 시간과 절대 시각 구분

### 후속 실행 및 검토 필요

- 750개 전체 커버리지에 대한 추가 추론 및 출력 검증
- 모델 기반 Claim 검증 결과 JSONL 생성과 검증률 집계
- 장시간 체류 시간 계산
- 이벤트 후보 구간 수동 검토
- 정상 구매행동 데이터 검증
- 최종 Test 기준 모델 성능 평가

---

## 12. 데이터 이용 및 공개 범위

본 GitHub 저장소에는 VLM 입력 생성, 실제 추론 실행 코드, 출력 검증기, 평가 산출물 및 Claim 근거 검증 모듈을 관리합니다.

AI-Hub 원본 MP4, XML, 추출 JPG 및 데이터셋 압축파일은 저장소에 공개하지 않습니다.

현재 VLM 입력 JSON에 기록된 `frame_path`는 로컬 저장소의 절대경로이므로, 다른 환경에서 실행할 경우 경로 변환이 필요합니다.

데이터 공유 및 재사용 시 AI-Hub의 이용 조건을 확인해야 합니다.

---

**현재 VLM 모듈 상태: 750개 분할·입력 파이프라인 구축 / 실제 Dev subset 추론 및 평가 산출물 보존 / 출력 구조·시간·Frame ID 검증 구현 / Claim 근거 검증 모듈과 테스트 구현 / 전체 750개 및 모델 기반 Claim 검증 결과는 후속 실행 범위**

## 13. 실제 추론 코드와 실험 기록

외장 저장장치에서 실제 실행에 사용한 코드와 산출물은 다음 위치에 보존합니다.

| 위치 | 역할 |
|---|---|
| [`run_vlm.py`](run_vlm.py), [`run_vlm_b2.py`](run_vlm_b2.py) | 영상·이벤트 후보 구간 추론 |
| [`scripts/macstudio/`](scripts/macstudio/) | Mac Studio 실행 및 배치 변형 |
| [`preparation/`](preparation/) | VLM 입력 생성·통합·패키징 |
| [`prompts/`](prompts/) | 실험 계열별 실제 프롬프트 |
| [`experiments/`](experiments/) | 입력 JSON과 실험별 실행 기록 |
| [`evaluation/`](evaluation/) | 결과 JSONL, 평가 CSV, 오류 사례 |
| [`validation/`](validation/) | 출력 JSON·시간·근거 Frame ID의 구조 검증 |
| [`verification/`](verification/) | 주장과 근거 프레임의 시각적 검증 |

`validation/`은 출력 형식과 참조 무결성을 확인하고, `evaluation/`은 수동 검토된 GT와 예측을 비교합니다. `verification/`은 각 주장(claim)이 근거 프레임에 실제로 나타나는지를 판정하는 실행 모듈이며, 모델 기반 실행 결과 JSONL은 실험별로 별도 보존합니다.


## Final VLM Evaluation (2026-11-30)

최종 GT 검수 상태 정정을 반영한 Test250 평가 결과입니다.

| 평가 지표 | Single Camera | Final Ensemble |
|---|---:|---:|
| Alert Recall | 26.45% | 43.23% |
| Alert F1 | 41.84% | 60.36% |
| Event Type Micro-F1 | 35.71% | 50.67% |
| Event Type Macro-F1 | 33.48% | 48.82% |
| Strict Accuracy | 52.00% | 59.60% |
| 정상 영상 오탐률 | 0/95 | 0/95 |

- 최종 평가 영상: 250개
- 이상행동: 155개
- 정상: 95개
- 평가 제외: 0개
- 사건 그룹 Recall: 41.79%
- 경보 카드 감소율: 58.21% (67 → 28)

다중 카메라 및 Observe 결합은 사후 추가 분석이며,
전체 Agent가 아닌 오프라인 VLM 분석 성능입니다.

### 최종 평가 자료

- [평가 방법 및 결과](evaluation/final_soobin/README.md)
- [평가 및 검증 코드](evaluation/final_soobin/scripts/)
- [Test150 결과](evaluation/final_soobin/soobin/results_revised/)
- [Test250 결과](evaluation/final_soobin/team250/results_revised/)
- [Test89 보조 평가](evaluation/final_soobin/team250/initial_B0_disjoint/)
- [최종 성능표](evaluation/final_soobin/team250/report_submission/)
- [최종 시각화](evaluation/final_soobin/team250/report_submission/figures_final/)

최종 집계 수치는 위 평가 자료를 기준으로 합니다.
