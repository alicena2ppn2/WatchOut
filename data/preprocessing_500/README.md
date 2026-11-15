# WatchOut! — CCTV Data Preprocessing & VLM Inference

**최종 1,000개 영상 구축 및 4인 분산 추론 가이드**

## 1. 프로젝트 개요

WatchOut!은 CCTV 영상에서 이상행동을 분석하는 Video VLM 기반 프로젝트입니다.

사전학습된 **Qwen3-VL-8B-Instruct** 모델을 활용하며, 별도의 Fine-tuning 없이 프레임 선택 방식과 프롬프트에 따른 추론 결과를 비교합니다.

본 README는 총 1,000개 영상의 데이터 구성, 전처리, 팀원별 분배, Mac Studio 추론까지의 작업 방법을 설명합니다.

### 전체 작업 흐름

```text
AI-Hub 원본 데이터 및 정상행동 영상 확보
                 ↓
기존 400개 영상과 중복 검사
                 ↓
신규 600개 영상 선별
  - Training 이상행동 500개
  - 정상행동 100개
                 ↓
assignments_new600.csv 생성
                 ↓
A/B/C/D 담당 영상 배정
                 ↓
Worker별 MP4/XML 복사
                 ↓
preprocess_worker.py
                 ↓
전체 영상 및 구간별 JPG 생성
                 ↓
B0/B1/B2/B3 입력 JSON 생성
                 ↓
Mac Studio에서 Qwen3-VL 추론
                 ↓
JSONL 결과 저장 및 통합 평가
```


모델 가중치는 변경하지 않고, 입력 영상과 프롬프트를 이용해 추론합니다.

---

## 2. 최종 데이터셋 구성

### 2.1 목표 데이터 수량

| 유형 | 기존 400개 | 신규 Training | 신규 정상행동 | 최종 |
|---|---:|---:|---:|---:|
| 절도 | 75 | 125 | 0 | 200 |
| 파손 | 75 | 125 | 0 | 200 |
| 흡연 | 75 | 125 | 0 | 200 |
| 유기 | 75 | 125 | 0 | 200 |
| 정상행동 | 100 | 0 | 100 | 200 |
| **합계** | **400** | **500** | **100** | **1,000** |

신규 이상행동 500개는 AI-Hub **Training 데이터**에서 확보합니다.

신규 정상행동 100개는 기존 정상행동 100개 및 기존 400개 전체와 중복되지 않는 영상으로 구성합니다.

정상행동 데이터는 다운로드 후 실제로 이상행동이 없는지 검수해야 합니다.

### 2.2 4인 최종 배정

| 담당 | 신규 Training 이상 | 기존 이상 | 신규 정상 | 기존 정상 | 합계 |
|---|---:|---:|---:|---:|---:|
| Worker A | 200 | 0 | 50 | 0 | **250** |
| Worker B | 200 | 0 | 50 | 0 | **250** |
| Worker C | 50 | 150 | 0 | 50 | **250** |
| Worker D | 50 | 150 | 0 | 50 | **250** |
| **합계** | **500** | **300** | **100** | **100** | **1,000** |

최신 배정 코드는 각 Worker가 최종적으로 다음 데이터를 담당하도록 구성되어 있습니다.

| 유형 | A | B | C | D |
|---|---:|---:|---:|---:|
| 절도 | 50 | 50 | 50 | 50 |
| 파손 | 50 | 50 | 50 | 50 |
| 흡연 | 50 | 50 | 50 | 50 |
| 유기 | 50 | 50 | 50 | 50 |
| 정상 | 50 | 50 | 50 | 50 |
| **합계** | **250** | **250** | **250** | **250** |

따라서 **4명 모두 이상행동 200개 + 정상행동 50개**를 추론합니다.

### 2.3 작업 순서

**먼저 진행하는 작업**

- Worker A: 신규 Training 이상행동 200개 + 신규 정상행동 50개
- Worker B: 신규 Training 이상행동 200개 + 신규 정상행동 50개

A/B는 기존 400개 데이터를 기다릴 필요 없이 신규 데이터로 전처리와 추론을 진행할 수 있습니다.

**이후 진행하는 작업**

- Worker C: 신규 Training 이상행동 50개 + 기존 이상행동 150개 + 기존 정상행동 50개
- Worker D: 신규 Training 이상행동 50개 + 기존 이상행동 150개 + 기존 정상행동 50개

기존 400개에 대해서는 가능한 한 기존에 생성한 JPG를 재사용합니다.

---

## 3. AI-Hub 원본 데이터 다운로드

### 3.1 데이터셋 정보

- **데이터셋명:** 실내(편의점, 매장) 사람 이상행동 데이터
- **제공 플랫폼:** AI-Hub
- **데이터셋 ID:** 71550
- **주소:** https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=data&dataSetSn=71550

기존 프로젝트에서는 Validation 데이터를 사용했습니다.

**이번에 새로 추가하는 이상행동 500개는 Training 데이터에서만 선별합니다.**

### 3.2 다운로드 순서

1. AI-Hub 데이터셋 페이지 접속
2. 로그인 및 데이터 이용 신청·승인 상태 확인
3. 다운로드 화면에서 Training 데이터 확인
4. 아래 네 가지 이상행동 유형 선택
5. 유형별 **원천데이터(MP4)** 다운로드
6. 동일 유형의 **라벨링데이터(XML)** 다운로드
7. 분할 압축 파일이 있다면 전체 파일 다운로드 및 병합
8. ZIP 압축 해제
9. MP4/XML 파일 존재 및 매칭 여부 확인

### 3.3 다운로드 대상 — Training

| 유형 | 원천 영상 | XML 라벨 |
|---|---|---|
| 파손 | `TS_03.이상행동_08.파손` | `TL_03.이상행동_08.파손` |
| 흡연 | `TS_03.이상행동_10.흡연` | `TL_03.이상행동_10.흡연` |
| 유기 | `TS_03.이상행동_11.유기` | `TL_03.이상행동_11.유기` |
| 절도 | `TS_03.이상행동_12.절도` | `TL_03.이상행동_12.절도` |

위 표는 코드에서 검색하는 폴더 명명 규칙입니다. **실제 AI-Hub 다운로드 화면의 파일명과 압축 해제된 폴더명을 반드시 확인해야 합니다.**

접두어 의미:

- `TS_`: Training 원천데이터
- `TL_`: Training 라벨링데이터
- `VS_`: Validation 원천데이터
- `VL_`: Validation 라벨링데이터

이번 신규 이상행동 500개 선별에는 `TS_`, `TL_`를 사용합니다.

### 3.4 분할 ZIP 처리

AI-Hub 파일은 다운로드 방식에 따라 여러 개의 분할 파일로 제공될 수 있습니다.

1. 같은 ZIP의 모든 분할 파일 확보
2. 분할 파일 번호 및 누락 여부 확인
3. 번호순 병합
4. ZIP 정상 여부 확인
5. 압축 해제
6. MP4와 XML 파일 개수 확인

분할 파일을 하나만 받은 상태에서는 압축을 해제하지 마세요.

### 3.5 정상행동 100개 확보

정상행동은 신규 Training 이상행동 500개와 별도로 준비합니다.

필요 조건:

- MP4 영상 100개 이상
- 기존 400개와 중복되지 않는 영상
- 실제 정상행동 여부 확인
- 이상행동 영상과 파일명이 중복되지 않을 것
- 프로젝트에서 사용할 수 있는 데이터 이용 권한 확보

**이번 전처리 코드에서는 정상행동 XML이 필수가 아닙니다.**

다만 XML이 없다고 해서 정상행동임을 자동으로 보장하는 것은 아닙니다. 별도의 검수를 통해 정상행동 라벨을 확정해야 합니다.

### 3.6 다운로드 후 권장 폴더 구성

```text
preprocessing_500/
├── raw_training/
│   ├── TS_03.이상행동_08.파손/
│   ├── TL_03.이상행동_08.파손/
│   ├── TS_03.이상행동_10.흡연/
│   ├── TL_03.이상행동_10.흡연/
│   ├── TS_03.이상행동_11.유기/
│   ├── TL_03.이상행동_11.유기/
│   ├── TS_03.이상행동_12.절도/
│   └── TL_03.이상행동_12.절도/
├── raw_normal/
│   ├── normal_001.mp4
│   ├── normal_002.mp4
│   └── ...
└── existing_video_ids_400.csv
```

`raw_training/`과 `raw_normal/`은 기본 설정 경로의 예시입니다.

다른 위치에 데이터를 저장했다면 `config.py`의 경로를 변경하거나 환경변수로 지정할 수 있습니다.

**주의:** `--prepare`를 실행하는 한 명의 컴퓨터에서는 신규 이상행동 500개와 신규 정상행동 100개를 모두 검색할 수 있어야 합니다.

정상행동 100개가 아직 준비되지 않았다면 현재 코드의 `--prepare`는 완료되지 않습니다.

---

## 4. 프로젝트 파일 구성

이번 버전은 기존의 여러 전처리 스크립트를 하나로 통합한 구조입니다.

```text
preprocessing_500/
├── config.py
├── select_dataset.py
├── preprocess_worker.py
├── run_vlm.py
├── validate_vlm_output.py
├── prompts/
│   ├── promptA.txt
│   ├── promptB.txt
│   └── promptC.txt
├── existing_video_ids_400.csv
├── existing_400_metadata.csv
├── raw_training/
├── raw_normal/
├── workers_1000/
└── README.md
```

`existing_video_ids_400.csv`는 별도 전달받아 프로젝트 폴더에 배치합니다.

`existing_400_metadata.csv`는 C/D 데이터 배정 단계에서 사용하므로 A/B가 먼저 작업할 때는 없어도 됩니다.

### 주요 Python 파일 역할

| 파일 | 역할 |
|---|---|
| `config.py` | 공통 경로·영상 수량·담당자 설정 |
| `select_dataset.py` | 신규 데이터 선별, 4인 배정, 원본 파일 복사 |
| `preprocess_worker.py` | 영상 전처리 및 B0~B3 입력 생성 |
| `run_vlm.py` | Mac Studio에서 Qwen3-VL 추론 |
| `validate_vlm_output.py` | 모델 출력 JSON 형식과 이벤트 유형 검사 |

이전에 작성한 다음 파일들은 이번 실행에서 사용하지 않습니다.

- `video_preprocessing.py`
- `create_vlm_inputs.py`
- `add_duration.py`
- `extract_event_times.py`
- `create_segments.py`
- `make_segment_inputs.py`

이 파일들이 저장소에 남아 있어도 되지만, **이번 버전과 혼합하여 실행하지 마세요.**

---

## 5. 공통 환경 설정

### 5.1 전처리 패키지 설치

각자의 Python 환경에서 실행합니다.

```bash
python -m pip install opencv-python numpy
```

### 5.2 `config.py` 설정

이번 버전의 기본 구조:

```python
from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parent

WORKER_ID = os.environ.get(
    "WATCHOUT_WORKER_ID", "A"
).upper()

TRAIN_ROOT = PROJECT_ROOT / "raw_training"
NORMAL_ROOT = PROJECT_ROOT / "raw_normal"
```

실제 전달한 최신 `config.py`에는 환경변수 경로 설정도 포함되어 있습니다.

본인 컴퓨터에서 원본 데이터가 다른 위치에 있다면 `WATCHOUT_TRAIN_ROOT`, `WATCHOUT_NORMAL_ROOT`를 지정할 수 있습니다.

### 5.3 Worker 설정

Worker A:

```bash
export WATCHOUT_WORKER_ID=A
```

Worker B:

```bash
export WATCHOUT_WORKER_ID=B
```

Worker C:

```bash
export WATCHOUT_WORKER_ID=C
```

Worker D:

```bash
export WATCHOUT_WORKER_ID=D
```

위 명령은 현재 터미널 세션에 담당자를 설정합니다.

설정한 뒤 동일한 터미널에서 전처리 및 추론 명령을 실행합니다.

### 5.4 최종 영상 수량 설정

`config.py` 기준:

```python
TRAIN_TARGET_PER_CLASS = 125
NEW_NORMAL_TARGET = 100
TARGET_VIDEOS_PER_WORKER = 250
NUM_FRAMES = 16
```

Worker별 배정량:

| Worker | 신규 이상 | 신규 정상 | 기존 이상 | 기존 정상 |
|---|---:|---:|---:|---:|
| A | 200 | 50 | 0 | 0 |
| B | 200 | 50 | 0 | 0 |
| C | 50 | 0 | 150 | 50 |
| D | 50 | 0 | 150 | 50 |

---

## 6. STEP 1 — 신규 600개 선별 및 배정표 생성

실행 파일:

`select_dataset.py`

### 6.1 기존 400개 영상 ID 준비

프로젝트 루트에 다음 파일을 저장합니다.

```text
existing_video_ids_400.csv
```

이 파일에는 기존 400개의 고유 `video_id`가 있어야 합니다.

코드는 이 목록을 이용해 신규 Training 및 정상행동 영상과의 중복을 검사합니다.

### 6.2 원본 데이터 담당자 한 명만 실행

```bash
python select_dataset.py --prepare
```

이 명령을 실행하면 다음 작업을 수행합니다.

1. 기존 400개 영상 ID 로딩
2. Training의 절도·파손·흡연·유기 MP4/XML 검색
3. 유형별 MP4와 XML 파일명 매칭
4. 기존 ID와 중복되는 영상 제외
5. 각 이상행동 유형에서 125개씩 선별
6. 신규 정상행동 100개 선별
7. 총 600개를 A/B/C/D에 배정
8. `assignments_new600.csv` 생성

### 6.3 배정표 결과

```text
assignments_new600.csv
```

| Worker | 신규 이상 | 신규 정상 | 합계 |
|---|---:|---:|---:|
| A | 200 | 50 | 250 |
| B | 200 | 50 | 250 |
| C | 50 | 0 | 50 |
| D | 50 | 0 | 50 |
| **전체** | **500** | **100** | **600** |

배정표 필드:

- `video_id`
- `class`
- `source_group`
- `source_split`
- `assigned_to`

신규 이상행동의 `source_group`은 `new_training`, 신규 정상행동의 `source_group`은 `new_normal`입니다.

### 6.4 배정표 공유

**`--prepare`는 한 명만 실행해야 합니다.**

생성한 `assignments_new600.csv`를 팀원 모두에게 동일하게 전달합니다.

각자 별도로 `--prepare`를 실행하면 서로 다른 영상이 선택되어 배정 결과가 일치하지 않을 수 있습니다.

현재 코드는 기존 배정표 파일이 있으면 자동으로 덮어쓰지 않도록 구성되어 있습니다.

**원본 영상 확보 담당자가 다른 경우에도 배정표는 반드시 하나만 사용합니다.**

---

## 7. STEP 2 — Worker A/B 담당 영상 복사

A/B는 신규 600개 배정표만으로 작업을 시작할 수 있습니다.

### Worker A

```bash
export WATCHOUT_WORKER_ID=A
python select_dataset.py --copy
```

### Worker B

```bash
export WATCHOUT_WORKER_ID=B
python select_dataset.py --copy
```

각자 다음 영상을 복사합니다.

- 절도 50개
- 파손 50개
- 흡연 50개
- 유기 50개
- 정상행동 50개

**합계 250개**

`select_dataset.py`는 배정표의 `video_id`와 유형을 기준으로 현재 컴퓨터에서 파일을 다시 검색합니다.

따라서 각 팀원은 다음을 준비해야 합니다.

- 동일한 `assignments_new600.csv`
- `existing_video_ids_400.csv`
- 본인에게 배정된 Training MP4/XML
- 본인에게 배정된 정상행동 MP4

정상행동에는 XML이 없어도 됩니다.

### 복사 완료 후 구조

Worker A 예시:

```text
workers_1000/
└── A/
    └── dataset/
        ├── metadata.csv
        ├── videos/
        │   ├── theft/
        │   ├── damage/
        │   ├── smoking/
        │   ├── dumping/
        │   └── normal/
        └── labels/
            ├── theft/
            ├── damage/
            ├── smoking/
            └── dumping/
```

`metadata.csv`에는 250개 영상의 유형, 원본 출처, 로컬 MP4/XML 경로가 기록됩니다.

원본 MP4/XML의 복사는 이 단계에서 수행합니다.

---

## 8. STEP 3 — 전체 영상 전처리

실행 파일:

`preprocess_worker.py`

### Worker A

```bash
export WATCHOUT_WORKER_ID=A
python preprocess_worker.py
```

### Worker B

```bash
export WATCHOUT_WORKER_ID=B
python preprocess_worker.py
```

이 스크립트는 각자 담당하는 250개 영상의 전처리를 한 번에 수행합니다.

### 수행 작업

1. `metadata.csv` 로딩
2. 원본 MP4 열기
3. FPS 및 전체 프레임 수 확인
4. 전체 영상에서 16개 프레임 균등 선택
5. 영상 전반부에서 16개 프레임 추출
6. 영상 후반부에서 16개 프레임 추출
7. JPG 저장
8. B0~B3 입력 JSON 저장

기본 이미지 설정:

- 출력 크기: 960 × 540
- JPEG 품질: 85
- 전체 영상 프레임: 16장
- 구간별 프레임: 각 16장

**이번 통합 스크립트는 기존의 1FPS 전체 추출 단계를 거치지 않고 MP4에서 필요한 프레임을 직접 추출합니다.**

### 생성 결과

```text
workers_1000/
└── A/
    └── vlm/
        └── data/
            ├── frames/
            ├── frames_segments/
            └── manifests/
                ├── inputs_B0.json
                ├── inputs_B1.json
                ├── inputs_B2.json
                └── inputs_B3.json
```

### 예상 프레임 수

한 영상당:

- 전체 영상: 16장
- 전반부: 16장
- 후반부: 16장

총 **48장**의 JPG가 생성됩니다.

Worker A/B 각각 250개 영상 기준:

**250 × 48 = 12,000장**

B0/B1은 전체 영상의 16장을 공유하고, B2/B3는 구간별 프레임을 공유합니다.

---

## 9. B0~B3 실험 구조

이번 버전의 실험 방식은 다음과 같습니다.

| 실험 | 입력 | 프롬프트 |
|---|---|---|
| B0 | 전체 영상 16프레임 | A — 기본 |
| B1 | 전체 영상 16프레임 | B — 구조화 |
| B2 | 전반부·후반부 각각 16프레임 | A — 기본 |
| B3 | 전반부·후반부 각각 16프레임 | B — 구조화 |

프롬프트 A와 B의 실제 내용이 위 역할에 맞는지 확인해야 합니다.

### 중요한 실험 변경 사항

**기존 계획의 B2/B3는 XML 정답 이벤트 구간을 활용하는 방식이었습니다.**

하지만 이번 통합 전처리 코드는 XML 이벤트 구간을 읽지 않고, 영상을 전반부와 후반부로 자동 분할합니다.

변경 이유는 다음과 같습니다.

- 정상행동 영상에는 이벤트 XML이 없을 수 있음
- 실제 새로운 영상 업로드 시 정답 XML이 없음
- 이상행동과 정상행동에 동일한 구간 분할 규칙 적용 가능

따라서 이번 B2/B3는 **XML 기반 이벤트 후보 구간 실험이 아니라 단순 시간 분할 실험**입니다.

기존 실험 결과와 동일한 조건으로 비교하거나 자동 이벤트 탐지 성능이라고 설명하면 안 됩니다.

향후 자동 후보 구간 탐지 기능을 추가하면 B2/B3를 해당 방식으로 개선할 수 있습니다.

### B2/B3 입력 수량

Worker A/B 각각:

- B0: 영상 250개
- B1: 영상 250개
- B2: 구간 500개
- B3: 구간 500개

**B2/B3의 500개는 서로 다른 영상 500개가 아니라, 250개 영상을 2개씩 분할한 구간 500개입니다.**

---

## 10. 정상행동 처리 방식

정상행동은 이상행동과 동일하게 MP4에서 프레임을 추출합니다.

다만 정상행동은 이벤트 시작·종료 XML이 필요하지 않습니다.

### 전처리

- 전체 영상 16프레임 생성
- 전반부 16프레임 생성
- 후반부 16프레임 생성
- B0~B3 입력에 포함

### VLM 출력

정상행동 영상에서 이상행동이 발견되지 않았을 경우 기대하는 JSON 형태:

```json
{
  "events": []
}
```

정상행동 영상이더라도 모델이 이상행동을 출력할 수 있으므로, 이를 오탐(False Alert) 평가에 활용합니다.

### 이벤트 유형

최종 출력에서 허용하는 이벤트 유형:

- `theft`
- `damage`
- `smoking`
- `abandonment`

원본 데이터 분류명 `dumping`은 유기 영상의 폴더 및 메타데이터에서 사용합니다.

최종 VLM 이벤트 출력에는 `abandonment`를 사용합니다.

---

## 11. Mac Studio 추론 준비

### 11.1 외장 SSD 준비

두 팀원이 각자 전처리를 완료하면, 추론용 결과를 하나의 외장 SSD에 모읍니다.

권장 구조:

```text
외장SSD/
└── preprocessing_500/
    ├── config.py
    ├── run_vlm.py
    ├── validate_vlm_output.py
    ├── prompts/
    │   ├── promptA.txt
    │   ├── promptB.txt
    │   └── promptC.txt
    └── workers_1000/
        ├── A/
        │   └── vlm/
        │       ├── data/
        │       │   ├── frames/
        │       │   ├── frames_segments/
        │       │   └── manifests/
        │       └── results/
        └── B/
            └── vlm/
                ├── data/
                │   ├── frames/
                │   ├── frames_segments/
                │   └── manifests/
                └── results/
```

### 11.2 Mac Studio에 꼭 필요한 파일

- `config.py`
- `run_vlm.py`
- `validate_vlm_output.py`
- 프롬프트 TXT 파일
- 해당 Worker의 `vlm/data/frames/`
- 해당 Worker의 `vlm/data/frames_segments/`
- 해당 Worker의 `vlm/data/manifests/`

추론만 실행할 경우 원본 MP4와 XML 전체를 Mac Studio에 옮길 필요는 없습니다.

단, 추론용 JPG 및 JSON은 빠짐없이 복사해야 합니다.

### 11.3 Mac Studio 2대 사용

**Mac Studio 1**

- Worker A 담당
- 외장 SSD 연결
- A 데이터로 추론

**Mac Studio 2**

- Worker B 담당
- B 데이터와 공통 코드를 로컬 저장공간으로 복사
- B 데이터로 추론

하나의 외장 SSD를 두 컴퓨터에 동시에 직접 연결하지 않는 구조를 기준으로 합니다.

Mac Studio 2에서도 `config.py`, `prompts/`, `workers_1000/B/vlm/`의 상대적 위치를 유지해야 합니다.

---

## 12. Mac Studio 환경 설정

모델:

`mlx-community/Qwen3-VL-8B-Instruct-4bit`

Mac Studio에서 Python 환경을 준비한 뒤 다음 패키지를 확인합니다.

```bash
python -m pip install -U mlx-vlm
```

해당 명령은 인터넷 연결 및 설치 권한이 있는 환경을 전제로 합니다.

실제 설치 버전과 모델 호환성은 Mac Studio에서 확인해야 합니다.

### 설치 확인

```bash
python -c "import mlx_vlm; print('MLX-VLM import 성공')"
```

Import 성공만으로 실제 모델 추론이 성공했다고 판단할 수는 없습니다.

---

## 13. STEP 4 — Dry-run

Dry-run은 실제 모델을 호출하지 않고 모든 프레임 경로를 검사합니다.

### Mac Studio 1 — Worker A

```bash
export WATCHOUT_WORKER_ID=A
python run_vlm.py --experiment B0 --dry-run
```

### Mac Studio 2 — Worker B

```bash
export WATCHOUT_WORKER_ID=B
python run_vlm.py --experiment B0 --dry-run
```

B0가 성공하면 나머지 실험도 검사합니다.

```bash
python run_vlm.py --experiment B1 --dry-run
python run_vlm.py --experiment B2 --dry-run
python run_vlm.py --experiment B3 --dry-run
```

오류가 없다면 `Dry-run 성공`이 출력됩니다.

Dry-run에서 확인하는 내용:

- 입력 JSON 존재 여부
- 각 입력 항목의 프레임 수
- 실제 JPG 경로 존재 여부

**Dry-run은 모델 추론 성공 여부를 검증하지 않습니다.**

---

## 14. STEP 5 — 실제 영상 1개 추론 테스트

전체 추론을 실행하기 전에 반드시 실제 영상 1개로 테스트합니다.

### Worker A

```bash
export WATCHOUT_WORKER_ID=A
python run_vlm.py --experiment B0 --limit 1
```

### Worker B

```bash
export WATCHOUT_WORKER_ID=B
python run_vlm.py --experiment B0 --limit 1
```

### 확인 사항

- [ ] Qwen3-VL 모델 다운로드 및 로딩 성공
- [ ] 이미지 16장 입력 성공
- [ ] 추론 결과 생성
- [ ] JSON 파싱 성공
- [ ] 이벤트 유형 검증 성공
- [ ] 결과 JSONL 파일 생성
- [ ] 추론 소요 시간 확인

실제 `mlx-vlm` 버전에 따라 모델 호출 함수의 사용 방식이 달라질 수 있습니다.

**현재 제공된 코드는 실제 Mac Studio 전체 실행 검증 전이므로, 1개 영상 테스트를 통과한 뒤 전체 추론을 시작해야 합니다.**

---

## 15. STEP 6 — 전체 추론 실행

실제 모델 1개 영상 테스트까지 성공하면 전체 추론을 실행합니다.

### Worker A

```bash
export WATCHOUT_WORKER_ID=A

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

### Worker B

```bash
export WATCHOUT_WORKER_ID=B

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

`--prompt` 옵션을 생략하면 `config.py`의 실험별 기본 프롬프트를 사용합니다.

설정값:

```python
PROMPT_BY_EXPERIMENT = {
    "B0": "A",
    "B1": "B",
    "B2": "A",
    "B3": "B",
}
```

### 추론량 주의

Worker 1명 기준:

| 실험 | 추론 입력 수 |
|---|---:|
| B0 | 250 |
| B1 | 250 |
| B2 | 500 |
| B3 | 500 |
| **합계** | **1,500회** |

즉, **A/B 두 명이 B0~B3를 모두 실행하면 총 3,000회 추론**하게 됩니다.

최종 1,000개 영상 전체에 같은 방식으로 B0~B3를 실행하고, 모든 영상에서 2개 구간이 생성된다면 최대 6,000회에 해당합니다.

따라서 실제 영상 1개 추론 시간을 측정한 뒤 실행 범위를 결정해야 합니다.

사용 시간이 부족할 경우 B0/B1을 우선 수행하고, B2/B3는 대표 영상 일부에서 동일한 조건으로 비교하는 것을 권장합니다.

---

## 16. 추론 결과 저장

결과는 각 Worker의 폴더에 저장됩니다.

```text
workers_1000/
├── A/
│   └── vlm/
│       └── results/
│           ├── B0_A_inference.jsonl
│           ├── B1_B_inference.jsonl
│           ├── B2_A_inference.jsonl
│           └── B3_B_inference.jsonl
└── B/
    └── vlm/
        └── results/
            ├── B0_A_inference.jsonl
            ├── B1_B_inference.jsonl
            ├── B2_A_inference.jsonl
            └── B3_B_inference.jsonl
```

파일명은 같더라도 Worker별 폴더가 다르므로 결과를 구분할 수 있습니다.

### 주요 결과 필드

- `worker_id`
- `video_id`
- `class`
- `source_group`
- `source_split`
- `segment_id`
- `experiment`
- `prompt_id`
- `status`
- `raw_output`
- `parsed_output`
- `elapsed_sec`

### 이어서 실행

최신 `run_vlm.py`는 기존 JSONL에 `status: "success"`로 기록된 항목을 확인한 뒤 해당 항목을 건너뜁니다.

따라서 `--limit 1`로 성공적으로 추론한 영상은 전체 실행 시 다시 추론하지 않습니다.

단, 실패하거나 출력 형식이 잘못된 항목은 재실행 대상에 포함될 수 있습니다.

### 결과 검증 주의

`validate_vlm_output.py`는 기본적으로 JSON 구조와 허용 이벤트 유형을 검사합니다.

이 검사는 출력 형식 검증이며, 실제로 영상에 해당 사건이 있었는지를 확인하는 성능 평가와는 다릅니다.

---

## 17. Worker C/D — 기존 400개 포함하기

이 단계는 A/B가 신규 데이터 전처리 및 추론을 진행한 후 수행할 수 있습니다.

### 17.1 필요한 파일

```text
existing_video_ids_400.csv
existing_400_metadata.csv
```

`existing_400_metadata.csv`는 기존 400개 영상의 목록으로, 최소한 다음 두 열이 필요합니다.

```text
video_id,class
```

기존 영상 유형별 수량은 다음과 같아야 합니다.

- 절도 75개
- 파손 75개
- 흡연 75개
- 유기 75개
- 정상행동 100개

### 17.2 최종 배정표 생성

```bash
python select_dataset.py --attach-existing
```

이 명령으로 기존 400개를 신규 600개 배정표에 추가합니다.

생성 파일:

```text
assignments_1000.csv
```

최종 1,000개가 A/B/C/D에 각각 250개씩 배정됩니다.

### 17.3 C/D 전처리 준비

Worker C:

```bash
export WATCHOUT_WORKER_ID=C
python select_dataset.py --copy
```

Worker D:

```bash
export WATCHOUT_WORKER_ID=D
python select_dataset.py --copy
```

C/D는 기존 400개 중 배정된 영상의 JPG가 필요합니다.

`config.py`의 `EXISTING_FRAMES_ROOT`를 기존 JPG 저장 경로에 맞게 설정해야 합니다.

### 17.4 기존 JPG 재사용

기존 프레임이 충분하면 `preprocess_worker.py`가 전체 영상 입력 및 전반부·후반부 입력을 생성합니다.

단, **기존 영상에서 최종 16프레임만 보존한 경우에는 B0/B1은 생성할 수 있지만 현재 코드에서는 B2/B3 생성을 건너뛸 수 있습니다.**

B2/B3까지 동일하게 구성하려면 1FPS 프레임 또는 원본 MP4를 이용한 추가 처리가 필요합니다.

따라서 C/D의 B2/B3 입력 수가 A/B와 동일한지 별도로 확인해야 합니다.

---

## 18. 결과 통합 및 평가

최종적으로 A/B/C/D의 결과를 통합합니다.

### 주요 평가 항목

1. **Important Event Recall** — 실제 중요 사건을 얼마나 놓치지 않았는가
2. **False Alert Rate** — 정상행동을 이상행동으로 잘못 판단한 비율
3. **Evidence Accuracy** — 제시한 근거가 실제 영상과 일치하는가
4. **Hallucination Rate** — 영상에 없는 행동을 만들어 내는가
5. **Agent Task Success Rate** — 상황 분석 및 대응 안내가 요구사항을 충족하는가

### B0~B3 비교 시 주의사항

- 동일한 영상 집합을 기준으로 비교
- 정상행동 포함 여부를 일치시킬 것
- B2/B3는 구간 단위 출력이므로 영상 단위로 통합한 결과도 별도 평가
- 구간 시작 시간과 모델이 출력한 사건 시간을 혼동하지 않을 것
- 프롬프트를 조정하는 데이터와 최종 평가 데이터를 구분할 것
- XML 정답 구간 기반 실험과 이번 시간 분할 실험을 동일한 실험으로 취급하지 않을 것

Training에서 가져온 데이터도 모델 가중치를 학습하지 않고 추론에만 사용하지만, **데이터 출처가 Training이라는 사실은 결과 보고서에 명시**해야 합니다.

### 최종 서비스와의 차이

현재 코드는 미리 구성한 JSON과 JPG를 이용한 **배치 추론용 코드**입니다.

사용자가 새 MP4를 업로드하면 자동 전처리 및 추론을 실행하는 웹 서비스 기능은 아직 포함되어 있지 않습니다.

실제 서비스 구현 시에는 영상 업로드 API와 전처리·추론 함수를 연결하는 작업이 추가로 필요합니다.

---

## 19. 팀 공유 GitHub 관리

팀 공유 저장소의 작업 위치:

```text
WatchOut/
└── data/
    └── preprocessing_500/
```

브랜치:

`feature/data-preprocessing-500`

최신 버전에서는 다음 파일을 함께 사용해야 합니다.

- `config.py`
- `select_dataset.py`
- `preprocess_worker.py`
- `run_vlm.py`
- `validate_vlm_output.py`
- `prompts/promptA.txt`
- `prompts/promptB.txt`
- `prompts/promptC.txt`
- `README.md`

기존 전처리 Python 파일들은 이번 통합 파이프라인에서 실행하지 않습니다.

### GitHub 업로드 주의

다음 파일은 기본적으로 GitHub에 올리지 않습니다.

- AI-Hub MP4 원본
- AI-Hub XML 원본
- 전처리 JPG
- 모델 가중치
- 외장 SSD에 저장한 대용량 데이터
- 개인정보 또는 이용 조건상 공유가 제한된 데이터

`existing_video_ids_400.csv`, `assignments_new600.csv`, `assignments_1000.csv` 등 영상 식별자가 포함된 파일은 공유 범위와 데이터 이용 조건을 확인한 후, 필요한 팀원에게만 전달합니다.

---

## 20. 내일 Mac Studio 방문 전 체크리스트

### 원본 데이터 담당자

- [ ] Training 이상행동 4유형 MP4 확보
- [ ] 각 유형 XML 확보
- [ ] 압축 해제 완료
- [ ] 신규 정상행동 MP4 100개 확보
- [ ] `existing_video_ids_400.csv` 준비
- [ ] `config.py` 원본 경로 설정
- [ ] `python select_dataset.py --prepare` 성공
- [ ] `assignments_new600.csv` 생성
- [ ] 동일 배정표를 A/B에게 전달

### Worker A

- [ ] 이상행동 200개 원본 확보
- [ ] 정상행동 50개 원본 확보
- [ ] `WATCHOUT_WORKER_ID=A` 설정
- [ ] `select_dataset.py --copy` 성공
- [ ] `preprocess_worker.py` 성공
- [ ] B0/B1 각각 250개 확인
- [ ] B2/B3 각각 500개 확인
- [ ] 외장 SSD에 A의 `vlm/` 폴더 복사

### Worker B

- [ ] 이상행동 200개 원본 확보
- [ ] 정상행동 50개 원본 확보
- [ ] `WATCHOUT_WORKER_ID=B` 설정
- [ ] `select_dataset.py --copy` 성공
- [ ] `preprocess_worker.py` 성공
- [ ] B0/B1 각각 250개 확인
- [ ] B2/B3 각각 500개 확인
- [ ] 외장 SSD에 B의 `vlm/` 폴더 복사

### Mac Studio 1 / 2

- [ ] MLX-VLM 설치 확인
- [ ] Qwen3-VL 모델 로딩 성공
- [ ] 각 Worker의 프롬프트 및 데이터 경로 확인
- [ ] B0~B3 Dry-run 성공
- [ ] 실제 영상 1개 추론 성공
- [ ] JSON 출력 검증 성공
- [ ] 추론 소요 시간 측정
- [ ] 가능한 범위에서 본 추론 진행
- [ ] JSONL 결과 외장 SSD 백업

---

## 21. 현재 코드의 검증 필요 사항

이번 버전은 전체 작업 구조를 통합한 코드이며, 실제 신규 1,000개 전체 데이터를 이용한 실행 검증은 완료되지 않았습니다.

특히 아래 사항은 실사용 전 확인이 필요합니다.

1. **Training 데이터 폴더 및 파일명:** 실제 TS/TL 구성과 코드의 검색 규칙 일치 여부
2. **MP4/XML 매칭:** `video_id`가 파일명 기준으로 정확히 대응하는지
3. **신규 정상행동 100개:** 실제 확보 여부와 정상행동 라벨 검수
4. **기존 400개 재사용:** 기존 JPG 폴더 구조 및 C/D 입력 호환성
5. **프롬프트:** `promptA/B/C`의 내용과 JSON 출력 형식 일치 여부
6. **Mac Studio:** MLX-VLM 버전 및 실제 16프레임 입력 가능 여부
7. **B2/B3:** 단순 시간 분할 방식의 실험 타당성 및 영상 단위 결과 통합 방식

오류 발생 시 전체 작업을 반복하지 말고, 해당 단계의 입력·출력 파일과 오류 메시지를 먼저 확인합니다.

---
