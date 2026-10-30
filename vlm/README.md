# VLM Pipeline

WatchOut! 프로젝트의 Video Vision-Language Model 입력 데이터 구성 및 추론 인터페이스를 준비하는 모듈입니다.

현재까지 수행한 작업은 **VLM 입력 생성 및 데이터 통합 단계**이며, 실제 모델 추론과 성능 평가는 후속 작업입니다.

## 1. 목적

CCTV 영상에서 시간적 맥락과 시각적 근거를 활용하여 위험상황을 설명할 수 있는 VLM 파이프라인을 구축합니다.

주요 목표는 다음과 같습니다.

- CCTV 영상의 주요 프레임 입력
- 이상행동 유형 및 상황 설명 생성
- 관찰 가능한 시각적 근거 추출
- 근거 프레임 ID 연결
- 불확실한 판단을 명시하는 구조화된 JSON 출력

## 2. VLM 입력 데이터 구성

전체 영상을 직접 입력하는 대신, 각 영상의 전처리 프레임 중 최대 16개를 균등하게 선택합니다.

| 항목 | 구성 |
|---|---|
| 대상 영상 | 400개 |
| 이상행동 | 300개 |
| 정상 구매행동 | 100개 |
| 영상당 입력 | 최대 16프레임 |
| 총 프레임 참조 | 최대 6,400개 |
| 입력 메타데이터 | JSON |

프레임에는 다음 정보를 기록합니다.

- `video_id`: 영상 고유 ID
- `frame_id`: 영상 내 프레임 식별자
- `timestamp_sec`: 영상 시작 기준 상대 시간
- `frame_path`: 프레임 이미지 파일 경로

## 3. VLM 입력 JSON

입력 JSON은 다음과 같은 구조를 사용합니다.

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

위 예시는 JSON 구조 설명을 위한 것으로 실제 데이터셋 항목은 아닙니다.

프레임 ID는 영상 내부에서 식별하며, 여러 영상 사이에서 고유하다고 가정하지 않습니다.

## 4. 정상·이상행동 입력 통합

이상행동 300개와 정상 구매행동 100개의 VLM 입력 JSON을 통합했습니다.

통합 과정에서 다음 항목을 확인합니다.

- 전체 영상 수
- 정상·이상행동 그룹별 수량
- 중복 영상 ID
- 프레임 ID 중복
- 이미지 파일 존재 여부
- 입력 JSON 구조

그룹 구분을 위해 `dataset_group` 필드를 사용합니다.

- `abnormal`: 이상행동 데이터
- `normal`: 정상 구매행동 데이터 후보

`dataset_group`은 원천 데이터셋의 분류를 나타내며 모델 예측 결과가 아닙니다.

## 5. 이벤트 후보 구간 연결

이상행동 영상에는 XML에서 추출한 이벤트 후보 구간을 연결할 수 있습니다.

주요 필드는 다음과 같습니다.

- `segment_id`
- `video_id`
- `event_type_candidate`
- `start_frame`
- `end_frame`
- `start_sec`
- `end_sec`
- `needs_review`

이벤트 구간은 영상 시작 기준의 상대 시간으로 표현합니다.

원본 영상의 실제 촬영 날짜와 시각이 확인되지 않은 경우 절대 시각을 임의로 생성하지 않습니다.

## 6. VLM 출력 구조 (설계)

향후 VLM 추론 결과는 다음 정보를 포함하는 구조화된 JSON으로 생성할 계획입니다.

| 필드 | 설명 |
|---|---|
| `segment_id` | 분석 구간 ID |
| `video_id` | 영상 ID |
| `event_type` | 판단한 이벤트 유형 |
| `summary` | 사건 상황 요약 |
| `claims` | 관찰된 사실과 근거 프레임 |
| `people_count` | 관찰된 인원 수 |
| `confidence` | 판단 신뢰도 |
| `uncertain_points` | 불확실한 사항 |

각 `claim`은 해당 주장에 대한 근거 `frame_ids`를 연결하도록 설계합니다.

이 출력 스키마는 설계 단계이며 실제 모델 출력 검증은 아직 수행하지 않았습니다.

## 7. 주요 스크립트

| 스크립트 | 기능 |
|---|---|
| `create_vlm_inputs_300.py` | 이상행동 300개 VLM 입력 생성 |
| `create_normal_vlm_inputs.py` | 정상 구매행동 100개 VLM 입력 생성 |
| `merge_vlm_inputs_400.py` | 전체 400개 VLM 입력 통합 |
| `finalize_anomaly_300.py` | 이상행동 추론용 메타데이터 정리 |
| `finalize_dataset_400.py` | 통합 추론용 메타데이터 패키징 |

## 8. 향후 개발 계획

### VLM 추론

- Qwen3-VL 기반 추론 환경 구축
- 영상 프레임 입력 및 프롬프트 설계
- 이벤트 설명 및 구조화 JSON 생성
- 근거 프레임 인용 검증

### 성능 평가

- 이상행동 유형 분류 성능 (Precision, Recall, F1)
- 이벤트 구간 인식 성능
- Evidence Accuracy
- Hallucination Rate
- 정상행동 오탐률

### 후속 연계

- 시각적 근거 검증 모듈
- RAG 기반 대응 절차 조회
- 백엔드 이벤트 API 연동

이 저장소는 현재 VLM 추론을 시작하기 위한 데이터 입력 파이프라인을 제공합니다.
