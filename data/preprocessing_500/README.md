# WatchOut! — 데이터 전처리 및 VLM 추론 가이드

**최종 1,000개 데이터 구축 및 팀원별 분산 추론**

## 1. 프로젝트 개요

WatchOut!은 CCTV 영상에서 절도·파손·흡연·유기 등의 이상행동을 이해하고 분석하는 Video VLM 기반 프로젝트입니다.

사전학습된 **Qwen3-VL-8B-Instruct-4bit** 모델을 사용하며, 별도의 Fine-tuning 없이 프레임 구성 방식과 프롬프트에 따른 추론 성능을 비교합니다.

본 문서는 다음 작업을 안내합니다.

1. AI-Hub 원본 데이터 다운로드
2. 신규 이상행동 500개 선별 및 배정
3. 신규 정상행동 100개 확보
4. CSV 기반 정상행동 영상 자동 추출
5. 팀원별 250개 데이터 구성
6. MP4 프레임 전처리
7. B0~B3 실험 입력 생성
8. Mac Studio에서 VLM 추론
9. 기존 400개 데이터 통합
10. 결과 검증 및 성능 평가

**주의:** 현재 Python 코드는 전체 원본 데이터 및 Mac Studio에서 최종 실행 검증을 완료하기 전의 버전입니다. 전체 실행 전 소량 데이터로 경로·입력·출력 형식을 확인해야 합니다.

---

## 2. 팀원 및 Worker 설정

### 2.1 담당자

| Worker ID | 담당자 | 최종 영상 수 |
|---|---|---:|
| A | 서진 | 250개 |
| B | 솔은 | 250개 |
| C | 수빈 | 250개 |
| D | 윤경 | 250개 |
| **합계** | **4명** | **1,000개** |

Python 코드에서는 이름 대신 `A`, `B`, `C`, `D`를 사용합니다.

### 2.2 전체 데이터 구성

| 유형 | 기존 데이터 | 신규 데이터 | 최종 |
|---|---:|---:|---:|
| 절도 | 75 | 125 | 200 |
| 파손 | 75 | 125 | 200 |
| 흡연 | 75 | 125 | 200 |
| 유기 | 75 | 125 | 200 |
| 정상행동 | 100 | 100 | 200 |
| **합계** | **400** | **600** | **1,000** |

신규 데이터 600개는 다음과 같이 구성합니다.

- 이상행동 500개: AI-Hub Training
- 정상행동 100개: AI-Hub 구매행동 Validation

### 2.3 팀원별 데이터 배정

| 담당자 | 신규 이상 | 기존 이상 | 신규 정상 | 기존 정상 | 합계 |
|---|---:|---:|---:|---:|---:|
| 서진(A) | 200 | 0 | 50 | 0 | 250 |
| 솔은(B) | 200 | 0 | 50 | 0 | 250 |
| 수빈(C) | 50 | 150 | 0 | 50 | 250 |
| 윤경(D) | 50 | 150 | 0 | 50 | 250 |
| **합계** | **500** | **300** | **100** | **100** | **1,000** |

최종적으로 네 명 모두 다음 수량을 담당합니다.

- 절도 50개
- 파손 50개
- 흡연 50개
- 유기 50개
- 정상행동 50개

**1인당 이상행동 200개 + 정상행동 50개 = 총 250개**

---

## 3. AI-Hub 데이터 다운로드

### 3.1 신규 이상행동 500개

**데이터셋:** 실내(편의점, 매장) 사람 이상행동 데이터

**사용 데이터:** Training 원천데이터(MP4) + 라벨링데이터(XML)

신규 이상행동은 기존 400개와 중복되지 않도록 Training 데이터에서 선별합니다.

#### 다운로드 대상

| 유형 | MP4 원천데이터 | XML 라벨링데이터 |
|---|---|---|
| 파손 | `TS_03.이상행동_08.파손` | `TL_03.이상행동_08.파손` |
| 흡연 | `TS_03.이상행동_10.흡연` | `TL_03.이상행동_10.흡연` |
| 유기 | `TS_03.이상행동_11.유기` | `TL_03.이상행동_11.유기` |
| 절도 | `TS_03.이상행동_12.절도` | `TL_03.이상행동_12.절도` |

위 명칭은 현재 코드에서 검색하는 폴더 이름 기준입니다. 실제 AI-Hub 다운로드 파일 및 압축 해제 후 폴더명을 확인해야 합니다.

이상행동은 같은 `video_id`의 MP4와 XML이 모두 존재해야 신규 데이터로 선별합니다.

### 3.2 신규 정상행동 100개

**데이터셋:** 실내(편의점, 매장) 구매행동 데이터

**AI-Hub 데이터셋 ID:** 71549

**사용 데이터:** Validation → 원천데이터(VS)

이번 파이프라인에서는 정상행동의 XML 라벨링데이터를 사용하지 않습니다.

정상행동은 MP4에서 프레임을 추출하여 VLM이 이상행동으로 잘못 판단하는지 평가하는 데 사용합니다.

#### 정상행동 유형별 구성

| 유형 | 수량 | 담당 |
|---|---:|---|
| 비교 | 25개 | 수빈 선별 → 서진(A) 사용 |
| 시험 | 25개 | 서진(A) 직접 선별 |
| 선택 | 25개 | 수빈 선별 → 솔은(B) 사용 |
| 반품 | 25개 | 솔은(B) 직접 선별 |
| **합계** | **100개** | |

기존 정상행동 100개는 별도로 보존하여 수빈(C)과 윤경(D)이 각각 50개씩 사용합니다.

---

## 4. 정상행동 데이터 전달 방식

### 4.1 변경된 방식

**기존 방식**

수빈이 비교·선택 MP4 25개씩을 직접 팀원에게 전달

**최종 방식**

수빈이 비교·선택 MP4 25개씩을 랜덤 선별하고, 해당 영상의 **파일명 목록 CSV**를 공유합니다.

서진과 솔은은 각자의 AI-Hub 계정으로 원본 데이터를 다운로드한 후, Python 코드를 실행해 CSV에 기록된 MP4만 자동으로 추출합니다.

### 4.2 전체 흐름

```text
수빈(C)
│
├── 비교 원본 영상 확보
│   └── 랜덤 25개 선별
│
├── 선택 원본 영상 확보
│   └── 랜덤 25개 선별
│
└── normal_selection_manifest.csv 생성
    │
    ├── 서진(A)
    │   ├── AI-Hub 비교 원본 직접 다운로드
    │   ├── ZIP 병합 및 압축 해제
    │   ├── CSV에서 비교 25개 확인
    │   └── MP4 25개 자동 추출
    │
    └── 솔은(B)
        ├── AI-Hub 선택 원본 직접 다운로드
        ├── ZIP 병합 및 압축 해제
        ├── CSV에서 선택 25개 확인
        └── MP4 25개 자동 추출
```

이 방식에서는 원본 MP4를 수빈이 직접 전달하지 않습니다.

각 팀원은 AI-Hub 데이터 이용 권한과 이용 조건을 준수하여 본인의 원본 데이터를 확보합니다.

---

## 5. GitHub 파일 구성

팀 공유 저장소:

`WatchOut`

작업 경로:

`data/preprocessing_500/`

작업 브랜치:

`feature/data-preprocessing-500`

### 5.1 최신 필수 파일

```text
preprocessing_500/
├── config.py
├── select_dataset.py
├── random_normal_50.py
├── extract_selected_normal.py
├── preprocess_worker.py
├── run_vlm.py
├── validate_vlm_output.py
├── normal_selection_manifest.csv
├── README.md
├── prompts/
│   ├── promptA.txt
│   ├── promptB.txt
│   └── promptC.txt
└── existing_video_ids_400.csv
```

**참고**

- `random_normal_50.py`: 수빈의 정상행동 선별용. 팀 공유 저장소에 올리거나 수빈 개인 작업 공간에서 관리할 수 있습니다.
- `normal_selection_manifest.csv`: `random_normal_50.py` 실행 후 생성되는 파일로, 생성·검증 후 공유합니다.
- `existing_video_ids_400.csv`: 기존 400개 영상과의 중복 검사용으로 별도 전달합니다.

### 5.2 Python 파일별 역할

| 파일 | 역할 |
|---|---|
| `config.py` | 경로, 담당자, 데이터 수량, 모델 설정 |
| `select_dataset.py` | 이상행동 500개 배정 및 담당자별 데이터 준비 |
| `random_normal_50.py` | 수빈이 비교·선택을 각각 랜덤 25개 선별 |
| `extract_selected_normal.py` | 팀원이 CSV 목록에 맞는 MP4 25개 자동 추출 |
| `preprocess_worker.py` | 영상 프레임 추출 및 B0~B3 입력 생성 |
| `run_vlm.py` | Qwen3-VL 추론 및 결과 저장 |
| `validate_vlm_output.py` | VLM 출력 JSON 구조 검증 |

### 5.3 기존 개별 전처리 파일

다음 파일들은 이번 통합 전처리 흐름에서 사용하지 않는 이전 버전입니다.

- `video_preprocessing.py`
- `create_vlm_inputs.py`
- `add_duration.py`
- `extract_event_times.py`
- `create_segments.py`
- `make_segment_inputs.py`

기존 파일을 보관할 수는 있지만, 최신 파이프라인과 섞어 실행하지 않습니다.

---

## 6. Python 환경 및 공통 경로 설정

### 6.1 전처리 패키지 설치

프로젝트 폴더에서 실행합니다.

```bash
python -m pip install opencv-python numpy
```

### 6.2 기본 데이터 폴더

```text
preprocessing_500/
├── raw_training/
├── raw_normal/
└── workers_1000/
```

원본 데이터가 외장 SSD에 있다면 환경변수로 경로를 지정합니다.

```bash
export WATCHOUT_TRAIN_ROOT="/실제/Training/원본폴더"
export WATCHOUT_NORMAL_ROOT="/실제/정상행동/원본폴더"
```

각자 실제 컴퓨터 경로로 변경해야 합니다.

### 6.3 Worker 설정

서진(A):

```bash
export WATCHOUT_WORKER_ID=A
```

솔은(B):

```bash
export WATCHOUT_WORKER_ID=B
```

수빈(C):

```bash
export WATCHOUT_WORKER_ID=C
```

윤경(D):

```bash
export WATCHOUT_WORKER_ID=D
```

환경변수는 설정한 터미널 세션에서 적용됩니다.

---

## 7. STEP 1 — 신규 Training 이상행동 500개 배정

실행 파일:

`select_dataset.py`

이 단계는 Training 원본 데이터와 기존 400개 ID 목록을 확보한 담당자 **한 명만 실행**합니다.

### 7.1 필요한 파일

- `existing_video_ids_400.csv`
- 절도 Training MP4/XML
- 파손 Training MP4/XML
- 흡연 Training MP4/XML
- 유기 Training MP4/XML

이 단계에서는 신규 정상행동 100개가 필요하지 않습니다.

### 7.2 실행

```bash
python select_dataset.py --prepare
```

### 7.3 수행 작업

1. 기존 400개 영상 ID 불러오기
2. Training의 MP4/XML 파일 검색
3. 같은 ID를 가진 MP4와 XML 매칭
4. 기존 400개와 중복되는 ID 제외
5. 네 가지 이상행동 유형별 125개씩 선별
6. A/B/C/D 배정
7. Training 배정표 CSV 생성

### 7.4 생성 파일

`assignments_training500.csv`

### 7.5 신규 이상행동 배정 결과

| 담당자 | 절도 | 파손 | 흡연 | 유기 | 합계 |
|---|---:|---:|---:|---:|---:|
| 서진(A) | 50 | 50 | 50 | 50 | 200 |
| 솔은(B) | 50 | 50 | 50 | 50 | 200 |
| 수빈(C) | 12 | 13 | 12 | 13 | 50 |
| 윤경(D) | 13 | 12 | 13 | 12 | 50 |
| **합계** | **125** | **125** | **125** | **125** | **500** |

생성된 배정표는 팀원 모두에게 동일하게 공유합니다.

각 팀원이 별도로 `--prepare`를 실행하지 않습니다.

---

## 8. STEP 2 — 수빈(C)의 정상행동 50개 랜덤 선별

### 8.1 담당 작업

수빈은 다음 두 유형을 담당합니다.

- 비교 25개 → 서진(A)
- 선택 25개 → 솔은(B)

총 50개입니다.

### 8.2 원본 데이터 경로

수빈의 로컬 외장 SSD 기준:

```text
/Volumes/SSB 010-3362-8464/생성형AI/DATA/
├── VS_02.구매행동_06.비교/
└── VS_02.구매행동_02.선택/
```

실제 macOS 파일 경로의 한글 자모 구성은 다를 수 있으므로, `random_normal_50.py`는 NFC 정규화를 사용하여 폴더명을 비교합니다.

위 경로는 수빈의 컴퓨터 전용 경로이며, 서진과 솔은의 컴퓨터에 그대로 적용되지 않습니다.

### 8.3 사용 파일

`random_normal_50.py`

### 8.4 실행

```bash
python random_normal_50.py
```

### 8.5 선별 조건

현재 코드의 기준은 다음과 같습니다.

- 비교에서 무작위로 25개
- 선택에서 무작위로 25개
- 랜덤 시드 `42`
- 기존 400개 `video_id`와 중복 제외
- 비교·선택 사이의 ID 중복 제외
- 동일 원본 폴더에 파일명이 중복되는 영상 제외
- MP4 첫 프레임을 읽지 못하는 영상 제외

기존 `existing_video_ids_400.csv`가 없는 경우 현재 코드는 중복 검사 없이 진행할 수 있으므로, 가능하면 해당 파일을 같은 폴더에 배치한 뒤 실행합니다.

**중요:** 랜덤 선별과 첫 프레임 확인은 실제 정상행동 여부를 보증하지 않습니다. 최종 평가에 사용하기 전에는 영상 내용을 검수해야 합니다.

### 8.6 생성 파일

`normal_selection_manifest.csv`

CSV에는 다음 열이 포함됩니다.

| 컬럼 | 설명 |
|---|---|
| `worker` | 담당자 A 또는 B |
| `subtype` | comparison 또는 selection |
| `filename` | 원본 MP4 파일명 |
| `size_bytes` | 원본 MP4 크기 |

### 8.7 생성 결과

| 담당자 | 유형 | CSV 행 수 |
|---|---|---:|
| 서진(A) | comparison | 25 |
| 솔은(B) | selection | 25 |
| **합계** | | **50** |

이 단계에서는 MP4를 복사하거나 이동하지 않습니다.

수빈은 생성한 `normal_selection_manifest.csv`를 팀원에게 공유합니다.

---

## 9. STEP 3 — 서진(A), 솔은(B)의 정상행동 MP4 자동 추출

### 9.1 팀원에게 필요한 파일

```text
preprocessing_500/
├── extract_selected_normal.py
└── normal_selection_manifest.csv
```

두 파일을 같은 폴더에 두면 기본 CSV 경로를 자동으로 인식합니다.

### 9.2 다운로드 및 준비

**서진(A)**

AI-Hub에서 비교 원천데이터를 다운로드합니다.

`VS_02.구매행동_06.비교.zip`

**솔은(B)**

AI-Hub에서 선택 원천데이터를 다운로드합니다.

`VS_02.구매행동_02.선택.zip`

두 사람 모두 필요한 경우 분할 ZIP을 병합하고 압축 해제해야 합니다.

ZIP 파일만 있는 상태에서는 `extract_selected_normal.py`로 MP4를 추출할 수 없습니다.

### 9.3 서진(A) 실행

```bash
python extract_selected_normal.py \
  --worker A \
  --source "/서진의/비교/압축해제폴더" \
  --dest "/서진의/preprocessing_500/raw_normal"
```

`--source`는 비교 원본 MP4가 저장된 폴더 또는 이를 포함하는 상위 폴더입니다.

`--dest`는 최종 정상행동 폴더인 `raw_normal`입니다.

### 9.4 솔은(B) 실행

```bash
python extract_selected_normal.py \
  --worker B \
  --source "/솔은의/선택/압축해제폴더" \
  --dest "/솔은의/preprocessing_500/raw_normal"
```

위 경로는 예시이므로 각자의 실제 경로를 사용합니다.

### 9.5 코드가 수행하는 작업

1. `normal_selection_manifest.csv` 읽기
2. 해당 Worker의 25개 목록만 선택
3. 원본 폴더에서 MP4 검색
4. 원본 파일명과 CSV 파일명 비교
5. 원본 파일 크기와 CSV 크기 비교
6. 25개 파일이 모두 일치하는지 확인
7. 해당 MP4만 지정된 폴더로 복사

원본 파일은 삭제하거나 이동하지 않습니다.

### 9.6 서진(A)의 추출 결과

```text
preprocessing_500/
└── raw_normal/
    └── comparison/
        └── 비교 MP4 25개
```

### 9.7 솔은(B)의 추출 결과

```text
preprocessing_500/
└── raw_normal/
    └── selection/
        └── 선택 MP4 25개
```

### 9.8 주의사항

- CSV에 명시된 파일명은 변경하지 않습니다.
- 해당 영상이 원본 폴더에 정확히 하나씩 있어야 합니다.
- 파일 크기가 다르면 오류가 발생합니다.
- 저장 공간이 부족하면 복사하지 않습니다.
- 파일 크기 비교는 전체 파일 내용의 해시 검증과 동일하지 않습니다.
- 원본을 다운로드한 버전이 다른 경우 파일 크기 불일치가 발생할 수 있습니다.

---

## 10. STEP 4 — 각자 나머지 정상행동 25개 준비

서진과 솔은은 수빈이 선별한 25개 외에 각자 정상행동 25개를 추가합니다.

### 10.1 서진(A) — 시험

원본 파일:

`VS_02.구매행동_03.시험.zip`

압축 해제 후 정상행동 MP4 25개를 선별하여 다음 폴더에 저장합니다.

```text
raw_normal/
└── testing/
    └── 시험 MP4 25개
```

### 10.2 솔은(B) — 반품

원본 파일:

`VS_02.구매행동_05.반품.zip`

압축 해제 후 정상행동 MP4 25개를 선별하여 다음 폴더에 저장합니다.

```text
raw_normal/
└── return/
    └── 반품 MP4 25개
```

### 10.3 최종 정상행동 폴더

**서진(A)**

```text
raw_normal/
├── comparison/   # 수빈이 지정한 25개
└── testing/      # 서진이 선별한 25개
```

**솔은(B)**

```text
raw_normal/
├── selection/    # 수빈이 지정한 25개
└── return/       # 솔은이 선별한 25개
```

각 폴더에는 사용 대상으로 확정한 MP4 25개만 넣는 것을 권장합니다.

이유는 현재 `select_dataset.py`가 폴더 안 MP4를 파일명순으로 정렬해 앞의 25개를 선택하기 때문입니다.

추가 영상이 섞여 있으면 의도한 데이터와 다른 영상이 선택될 수 있습니다.

---

## 11. STEP 5 — 서진(A), 솔은(B) 담당 데이터 250개 준비

사용 파일:

`select_dataset.py`

### 11.1 실행 전 필요한 자료

서진과 솔은 모두 다음 자료가 필요합니다.

- `existing_video_ids_400.csv`
- `assignments_training500.csv`
- 본인에게 배정된 이상행동 MP4 200개
- 해당 MP4와 같은 ID의 XML 200개
- 본인 정상행동 MP4 50개

이상행동 원본은 `TS_`, `TL_` 폴더 검색 구조를 유지해야 합니다.

### 11.2 서진(A) 실행

```bash
export WATCHOUT_WORKER_ID=A
python select_dataset.py --copy
```

### 11.3 솔은(B) 실행

```bash
export WATCHOUT_WORKER_ID=B
python select_dataset.py --copy
```

### 11.4 수행 과정

1. Training 배정표 불러오기
2. 본인 담당 이상행동 200개 확인
3. MP4/XML 원본 찾기
4. 본인 정상행동 폴더에서 25개씩 선별
5. 정상행동 50개 추가
6. 총 250개 MP4 준비
7. `metadata.csv` 생성
8. 정상행동 최종 선별 CSV 생성

### 11.5 생성 폴더

서진(A):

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

솔은(B):

```text
workers_1000/
└── B/
    └── dataset/
        ├── metadata.csv
        ├── videos/
        └── labels/
```

### 11.6 정상행동 선별 CSV 생성

서진(A):

`normal_selections_A.csv`

솔은(B):

`normal_selections_B.csv`

**이 두 CSV는 수빈이 만든 `normal_selection_manifest.csv`와 다른 파일입니다.**

- `normal_selection_manifest.csv`: 수빈이 비교·선택 25개씩 지정한 목록
- `normal_selections_A.csv`: 서진의 최종 정상행동 50개 목록
- `normal_selections_B.csv`: 솔은의 최종 정상행동 50개 목록

서진과 솔은은 `normal_selections_A/B.csv`를 수빈에게 전달해야 합니다.

수빈은 이를 최종 1,000개 통합에 사용합니다.

---

## 12. STEP 6 — 프레임 전처리

사용 파일:

`preprocess_worker.py`

### 12.1 서진(A)

```bash
export WATCHOUT_WORKER_ID=A
python preprocess_worker.py
```

### 12.2 솔은(B)

```bash
export WATCHOUT_WORKER_ID=B
python preprocess_worker.py
```

### 12.3 전처리 내용

각자 영상 250개에 대해 다음 작업을 수행합니다.

1. `dataset/metadata.csv` 로딩
2. MP4 열기
3. FPS 및 영상 길이 확인
4. 전체 영상 16프레임 균등 추출
5. 전반부 16프레임 추출
6. 후반부 16프레임 추출
7. JPG 파일 저장
8. VLM 입력 JSON 생성

### 12.4 프레임 설정

| 항목 | 설정 |
|---|---|
| 전체 영상 프레임 | 16장 |
| 전반부 프레임 | 16장 |
| 후반부 프레임 | 16장 |
| 영상당 JPG | 48장 |
| 이미지 크기 | 960×540 |
| JPEG 품질 | 85 |

### 12.5 예상 출력량

1인당 영상 250개 기준:

250 × 48 = **12,000장 JPG**

서진과 솔은 합계:

500 × 48 = **24,000장 JPG**

### 12.6 생성 구조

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

솔은은 `workers_1000/B/` 아래 동일한 구조가 생성됩니다.

---

## 13. B0~B3 실험 정의

현재 최신 전처리 코드 기준입니다.

| 실험 | 입력 프레임 | 프롬프트 |
|---|---|---|
| B0 | 전체 영상 16프레임 | A |
| B1 | 전체 영상 16프레임 | B |
| B2 | 전반부·후반부 각 16프레임 | A |
| B3 | 전반부·후반부 각 16프레임 | B |

`promptA.txt`와 `promptB.txt`의 실제 내용이 위 실험 목적에 맞는지 확인해야 합니다.

### 13.1 실험별 입력 수량

서진(A), 솔은(B) 각각:

| 실험 | 입력 수 |
|---|---:|
| B0 | 250개 |
| B1 | 250개 |
| B2 | 500개 구간 |
| B3 | 500개 구간 |
| **합계** | **1,500회** |

B2/B3의 500개는 500개 영상이 아니라 **250개 영상을 두 구간씩 분할한 결과**입니다.

### 13.2 기존 실험 계획과의 차이

초기 B2/B3는 XML에 기록된 정답 이벤트 구간을 활용하는 실험으로 계획했습니다.

현재 통합 `preprocess_worker.py`는 XML의 정답 이벤트 구간을 사용하지 않고, 영상을 전반부와 후반부로 나눕니다.

따라서 현재 B2/B3는 **단순 시간 분할 기반 실험**입니다.

자동 위험 구간 탐지 또는 이벤트 후보 구간 탐지 성능으로 설명해서는 안 됩니다.

---

## 14. STEP 7 — 외장 SSD에 추론용 데이터 준비

전처리가 끝나면 Mac Studio에서 사용할 파일을 정리합니다.

### 14.1 추론에 필요한 파일

- `config.py`
- `run_vlm.py`
- `validate_vlm_output.py`
- `prompts/`
- 각 Worker의 `vlm/data/frames/`
- 각 Worker의 `vlm/data/frames_segments/`
- 각 Worker의 `vlm/data/manifests/`

추론만 수행한다면 원본 MP4/XML은 Mac Studio에 다시 복사할 필요가 없습니다.

단, 원본 MP4/XML은 전처리 재실행을 위해 별도로 보관해야 합니다.

### 14.2 권장 외장 SSD 구조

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
                └── results/
```

### 14.3 Mac Studio 배정

| 컴퓨터 | 담당자 | 영상 |
|---|---|---:|
| Mac Studio 1 | 서진(A) | 250개 |
| Mac Studio 2 | 솔은(B) | 250개 |

Mac Studio 2에서 사용할 B 데이터는 해당 컴퓨터의 로컬 저장공간에 복사하여 독립적으로 실행할 수 있습니다.

입력 JSON의 프레임 경로가 올바르게 해석되도록 `vlm/` 폴더 내부 구조를 유지해야 합니다.

---

## 15. STEP 8 — Mac Studio 추론 환경 준비

### 15.1 모델

`mlx-community/Qwen3-VL-8B-Instruct-4bit`

### 15.2 MLX-VLM 설치

```bash
python -m pip install -U mlx-vlm
```

설치 확인:

```bash
python -c "import mlx_vlm; print('MLX-VLM import 성공')"
```

패키지 import 성공만으로 실제 모델 추론이 검증된 것은 아닙니다.

사용 중인 MLX-VLM 버전과 `run_vlm.py`의 모델 호출 방식이 호환되는지 실제 입력 1개로 확인해야 합니다.

---

## 16. STEP 9 — Dry-run

Dry-run은 모델 추론을 수행하지 않고 입력 파일이 정상적으로 준비되었는지 확인합니다.

### 16.1 서진(A)

```bash
export WATCHOUT_WORKER_ID=A
python run_vlm.py --experiment B0 --dry-run
```

### 16.2 솔은(B)

```bash
export WATCHOUT_WORKER_ID=B
python run_vlm.py --experiment B0 --dry-run
```

B0 확인 후 다른 실험도 검사합니다.

```bash
python run_vlm.py --experiment B1 --dry-run
python run_vlm.py --experiment B2 --dry-run
python run_vlm.py --experiment B3 --dry-run
```

### 16.3 확인 항목

- 입력 JSON 존재 여부
- 입력 영상 및 구간 수
- JPG 프레임 경로
- 프레임 파일 누락 여부
- 입력 프레임 개수

Dry-run이 성공하더라도 실제 VLM 모델 추론은 별도로 테스트해야 합니다.

---

## 17. STEP 10 — 실제 영상 1개 추론 테스트

전체 추론을 시작하기 전에 영상 1개로 테스트합니다.

### 서진(A)

```bash
export WATCHOUT_WORKER_ID=A
python run_vlm.py --experiment B0 --limit 1
```

### 솔은(B)

```bash
export WATCHOUT_WORKER_ID=B
python run_vlm.py --experiment B0 --limit 1
```

### 확인 항목

1. 모델 가중치 로딩 성공
2. 이미지 16장 입력 성공
3. VLM 추론 실행
4. JSON 출력 생성
5. JSON 파싱 성공
6. `status` 값 확인
7. 영상 1개 추론 시간 측정

최종적으로 `status: "success"`가 기록되는지 확인합니다.

오류가 발생한다면 전체 데이터 추론 전에 입력 형식이나 모델 호출 코드를 수정해야 합니다.

---

## 18. STEP 11 — B0~B3 전체 추론

실제 영상 1개 추론이 성공한 경우에만 전체 실행을 진행합니다.

### 18.1 서진(A)

```bash
export WATCHOUT_WORKER_ID=A

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

### 18.2 솔은(B)

```bash
export WATCHOUT_WORKER_ID=B

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

### 18.3 실험별 프롬프트

`config.py` 설정:

```python
PROMPT_BY_EXPERIMENT = {
    "B0": "A",
    "B1": "B",
    "B2": "A",
    "B3": "B",
}
```

`--prompt` 옵션을 생략하면 위 설정을 사용합니다.

### 18.4 추론 횟수

- 서진(A): 최대 1,500회
- 솔은(B): 최대 1,500회
- **A/B 합계: 최대 3,000회**

실제 추론 시간은 사용 장비, 프레임 크기, 출력 토큰 수 등에 따라 달라집니다.

따라서 모델을 1개 영상에서 먼저 테스트하여 소요 시간을 측정해야 합니다.

Mac Studio 사용 시간이 부족한 경우 동일한 영상 집합을 기준으로 B0/B1과 B2/B3를 단계적으로 비교합니다.

---

## 19. 추론 결과 저장 및 백업

각 Worker의 추론 결과는 해당 `vlm/results/` 폴더에 저장됩니다.

### 서진(A)

```text
workers_1000/
└── A/
    └── vlm/
        └── results/
            └── B0~B3 추론 결과 JSONL
```

### 솔은(B)

```text
workers_1000/
└── B/
    └── vlm/
        └── results/
            └── B0~B3 추론 결과 JSONL
```

현재 `run_vlm.py`는 `status: "success"`인 항목을 기록하고, 재실행 시 이미 성공한 항목을 건너뛰도록 작성되어 있습니다.

실패 기록은 재시도 후에도 JSONL에 남을 수 있으므로 결과 통합 단계에서는 성공·실패·재시도 행을 구분해야 합니다.

**추론이 완료되면 원본 JSONL 파일을 반드시 백업합니다.**

---

## 20. VLM 출력 형식

허용되는 이상행동 이벤트는 다음과 같습니다.

- `theft`
- `damage`
- `smoking`
- `abandonment`

데이터의 유기 유형은 `dumping`으로 관리하지만, VLM의 최종 이벤트 출력에서는 `abandonment`를 사용합니다.

### 정상행동의 기대 출력

```json
{
  "events": []
}
```

정상행동에서 모델이 이상행동을 출력하면 False Alert 평가 대상입니다.

`validate_vlm_output.py`는 출력 JSON의 구조와 허용 이벤트 유형을 확인합니다.

실제 영상에 사건이 존재하는지 판단하려면 별도의 정답 데이터 및 평가 과정이 필요합니다.

---

## 21. STEP 12 — 수빈(C), 윤경(D) 데이터 통합

수빈과 윤경은 기존 400개 영상에서 생성한 프레임을 재사용하고, 신규 Training 이상행동을 추가합니다.

### 21.1 필요한 CSV

```text
existing_video_ids_400.csv
existing_400_metadata.csv
assignments_training500.csv
normal_selections_A.csv
normal_selections_B.csv
```

### 21.2 기존 데이터 수량

| 유형 | 기존 영상 |
|---|---:|
| 절도 | 75 |
| 파손 | 75 |
| 흡연 | 75 |
| 유기 | 75 |
| 정상행동 | 100 |
| **합계** | **400** |

### 21.3 기존 메타데이터 형식

`existing_400_metadata.csv`에는 최소 다음 열이 필요합니다.

```text
video_id,class
```

`class` 값은 현재 코드에서 지원하는 행동 유형과 일치해야 합니다.

### 21.4 서진·솔은의 CSV 수령

서진은 다음 파일을 수빈에게 전달합니다.

`normal_selections_A.csv`

솔은은 다음 파일을 수빈에게 전달합니다.

`normal_selections_B.csv`

두 파일은 각자의 정상행동 50개를 확정한 목록입니다.

### 21.5 최종 통합 배정표 생성

```bash
python select_dataset.py --attach-existing
```

생성 파일:

`assignments_1000.csv`

### 21.6 수빈(C) 데이터 준비

```bash
export WATCHOUT_WORKER_ID=C
python select_dataset.py --copy
```

### 21.7 윤경(D) 데이터 준비

```bash
export WATCHOUT_WORKER_ID=D
python select_dataset.py --copy
```

수빈과 윤경도 각각 신규 Training 이상행동 50개에 해당하는 MP4/XML에 접근할 수 있어야 합니다.

### 21.8 기존 JPG 재사용

기존 400개 영상의 프레임은 아래 환경변수로 위치를 지정할 수 있습니다.

```bash
export WATCHOUT_EXISTING_FRAMES_ROOT="/기존/400개/JPG/폴더"
```

현재 `preprocess_worker.py`가 기존 프레임 폴더명과 구조를 올바르게 찾아낼 수 있는지 실제 실행 전 확인해야 합니다.

기존 JPG가 영상당 충분하지 않다면 B2/B3의 전·후반부 입력을 만들지 못할 수 있습니다.

---

## 22. CSV 파일 전체 정리

| CSV | 생성 담당 | 설명 | 전달 대상 |
|---|---|---|---|
| `existing_video_ids_400.csv` | 수빈 | 기존 영상 ID 목록 | 배정 담당자 및 필요 팀원 |
| `assignments_training500.csv` | Training 담당자 | 신규 이상행동 500개 배정 | 전원 |
| `normal_selection_manifest.csv` | 수빈 | 비교 25 + 선택 25 지정 목록 | 서진, 솔은 |
| `normal_selections_A.csv` | 서진 | A의 정상행동 최종 50개 | 수빈 |
| `normal_selections_B.csv` | 솔은 | B의 정상행동 최종 50개 | 수빈 |
| `existing_400_metadata.csv` | 수빈 | 기존 400개 ID·유형 정보 | C/D 통합 담당자 |
| `assignments_1000.csv` | 통합 담당자 | 전체 1,000개 최종 배정 | 필요 팀원 |
| `metadata.csv` | 각 Worker | 본인 250개 전처리 입력 | 해당 Worker |

### CSV 생성 흐름

```text
기존 400개 ID
    +
Training 원본
    ↓
assignments_training500.csv

수빈의 랜덤 선별
    ↓
normal_selection_manifest.csv
    ↓
서진(A) / 솔은(B)의 MP4 추출
    ↓
각자 select_dataset.py --copy
    ↓
normal_selections_A.csv
normal_selections_B.csv
    ↓
기존 400개 메타데이터와 통합
    ↓
assignments_1000.csv
```

---

## 23. 성능 평가

### 23.1 주요 지표

**Important Event Recall**

실제 중요 사건을 얼마나 놓치지 않았는지 평가합니다.

**False Alert Rate**

정상행동을 이상행동으로 잘못 판단한 비율을 측정합니다.

**Evidence Accuracy**

모델이 제시한 근거가 실제 영상의 사건과 일치하는지 평가합니다.

**Hallucination Rate**

영상에 존재하지 않는 행동이나 근거를 생성하는 비율을 측정합니다.

**Agent Task Success Rate**

상황 분석 이후 대응 안내가 요구사항을 얼마나 충족하는지 평가합니다.

### 23.2 실험 평가 시 주의사항

- B0~B3는 가능한 한 동일한 영상 집합으로 비교합니다.
- 정상행동을 포함하여 False Alert를 평가합니다.
- B2/B3의 구간별 예측을 영상 단위로 통합하는 기준이 필요합니다.
- 기존 400개와 신규 600개의 데이터 출처를 기록합니다.
- Training과 Validation 데이터 차이를 결과 해석에 반영합니다.
- 같은 촬영 세션에서 생성된 유사 영상이 평가 결과에 영향을 주는지 확인합니다.
- 프롬프트를 수정할 때 사용한 영상과 최종 평가 영상을 구분합니다.
- XML 기반 정답 이벤트 구간 실험과 현재 시간 분할 실험을 혼동하지 않습니다.

---

## 24. GitHub 관리

### 24.1 브랜치

`feature/data-preprocessing-500`

### 24.2 권장 작업 순서

1. 작업 브랜치 확인
2. Python 파일 수정 또는 추가
3. README 수정
4. 필요한 CSV만 팀 공유 저장소 또는 별도 팀 저장공간에 업로드
5. 변경 내용 커밋
6. 팀원에게 검토 요청
7. PR 생성
8. 검토 후 `main`에 병합

`main` 브랜치에서 직접 수정하지 않습니다.

### 24.3 업로드하지 않을 파일

- AI-Hub 원본 MP4
- AI-Hub 원본 XML
- 대용량 ZIP 및 분할 ZIP
- 전처리 JPG
- 모델 가중치
- 로컬 환경에 종속된 대용량 생성물

CSV에도 데이터 이용 조건상 공유가 제한된 정보가 포함되지 않았는지 확인합니다.

---

## 25. 팀원별 작업 체크리스트

### 25.1 서진(A)

**정상행동 준비**

- [ ] `normal_selection_manifest.csv` 수령
- [ ] `extract_selected_normal.py` 수령
- [ ] AI-Hub 비교 원본 직접 다운로드
- [ ] 비교 ZIP 병합 및 압축 해제
- [ ] CSV 기반 비교 MP4 25개 추출
- [ ] 시험 원본 다운로드 및 압축 해제
- [ ] 시험 MP4 25개 선별
- [ ] `raw_normal/comparison/`에 25개 확인
- [ ] `raw_normal/testing/`에 25개 확인

**이상행동 및 전처리**

- [ ] Training 이상행동 MP4/XML 200개 준비
- [ ] `existing_video_ids_400.csv` 준비
- [ ] `assignments_training500.csv` 준비
- [ ] `WATCHOUT_WORKER_ID=A` 설정
- [ ] `select_dataset.py --copy` 실행
- [ ] `metadata.csv` 250개 확인
- [ ] `normal_selections_A.csv` 생성
- [ ] `preprocess_worker.py` 실행
- [ ] B0~B3 입력 생성 확인

**추론**

- [ ] Mac Studio 1 준비
- [ ] Dry-run
- [ ] 실제 영상 1개 테스트
- [ ] B0~B3 추론
- [ ] 결과 JSONL 백업
- [ ] `normal_selections_A.csv` 수빈에게 전달

### 25.2 솔은(B)

**정상행동 준비**

- [ ] `normal_selection_manifest.csv` 수령
- [ ] `extract_selected_normal.py` 수령
- [ ] AI-Hub 선택 원본 직접 다운로드
- [ ] 선택 ZIP 병합 및 압축 해제
- [ ] CSV 기반 선택 MP4 25개 추출
- [ ] 반품 원본 다운로드 및 압축 해제
- [ ] 반품 MP4 25개 선별
- [ ] `raw_normal/selection/`에 25개 확인
- [ ] `raw_normal/return/`에 25개 확인

**이상행동 및 전처리**

- [ ] Training 이상행동 MP4/XML 200개 준비
- [ ] `existing_video_ids_400.csv` 준비
- [ ] `assignments_training500.csv` 준비
- [ ] `WATCHOUT_WORKER_ID=B` 설정
- [ ] `select_dataset.py --copy` 실행
- [ ] `metadata.csv` 250개 확인
- [ ] `normal_selections_B.csv` 생성
- [ ] `preprocess_worker.py` 실행
- [ ] B0~B3 입력 생성 확인

**추론**

- [ ] Mac Studio 2 준비
- [ ] Dry-run
- [ ] 실제 영상 1개 테스트
- [ ] B0~B3 추론
- [ ] 결과 JSONL 백업
- [ ] `normal_selections_B.csv` 수빈에게 전달

### 25.3 수빈(C)

**정상행동 데이터 담당**

- [ ] 비교 원본 다운로드 및 압축 해제
- [ ] 선택 원본 다운로드 및 압축 해제
- [ ] `random_normal_50.py` 실행
- [ ] 비교 25개 랜덤 선별 확인
- [ ] 선택 25개 랜덤 선별 확인
- [ ] `normal_selection_manifest.csv` 50행 확인
- [ ] 기존 400개 ID 중복 검사
- [ ] 정상행동 선별 결과 검수
- [ ] CSV 및 추출 코드를 서진·솔은에게 전달

**데이터 통합**

- [ ] 기존 400개 ID 목록 정리
- [ ] 기존 400개 메타데이터 준비
- [ ] 서진의 `normal_selections_A.csv` 수령
- [ ] 솔은의 `normal_selections_B.csv` 수령
- [ ] `--attach-existing` 실행
- [ ] 최종 1,000개 배정표 생성
- [ ] 본인 담당 250개 데이터 준비
- [ ] 기존 JPG 재사용 여부 확인
- [ ] VLM 추론 및 성능 평가
- [ ] 최종 결과 통합

### 25.4 윤경(D)

- [ ] 기존 400개 프레임 자료 확인
- [ ] 최종 `assignments_1000.csv` 수령
- [ ] 본인 담당 신규 이상행동 50개 MP4/XML 준비
- [ ] 기존 영상 200개 프레임 접근 경로 준비
- [ ] `WATCHOUT_WORKER_ID=D` 설정
- [ ] `select_dataset.py --copy` 실행
- [ ] `metadata.csv` 250개 확인
- [ ] `preprocess_worker.py` 실행
- [ ] B0~B3 입력 확인
- [ ] VLM 추론
- [ ] 결과 JSONL 수빈에게 전달
- [ ] 최종 분석 및 데모 작업 협업

---

## 26. 전체 실행 순서 요약

| 단계 | 담당 | 실행 파일 또는 작업 | 결과 |
|---|---|---|---|
| 1 | Training 원본 담당자 | `select_dataset.py --prepare` | 이상행동 500개 배정표 |
| 2 | 수빈 | `random_normal_50.py` | 정상행동 50개 목록 CSV |
| 3 | 서진 | `extract_selected_normal.py --worker A` | 비교 25개 MP4 |
| 4 | 솔은 | `extract_selected_normal.py --worker B` | 선택 25개 MP4 |
| 5 | 서진·솔은 | 시험·반품 25개씩 선별 | 각자 정상행동 50개 |
| 6 | 서진·솔은 | `select_dataset.py --copy` | 각자 250개 데이터 |
| 7 | 서진·솔은 | `preprocess_worker.py` | 프레임 및 B0~B3 입력 |
| 8 | 서진·솔은 | `run_vlm.py --dry-run` | 입력 검증 |
| 9 | 서진·솔은 | `run_vlm.py --limit 1` | 실제 모델 테스트 |
| 10 | 서진·솔은 | `run_vlm.py` | VLM 추론 결과 |
| 11 | 수빈 | `select_dataset.py --attach-existing` | 전체 1,000개 배정표 |
| 12 | 수빈·윤경 | `select_dataset.py --copy` | 각자 250개 데이터 |
| 13 | 수빈·윤경 | 전처리 및 추론 | 결과 JSONL |
| 14 | 전원 | 결과 통합 및 평가 | 최종 실험 결과 |

---

## 27. 실행 전 최종 확인 사항

다음 항목은 실제 환경에서 반드시 확인해야 합니다.

1. Training의 TS/TL 폴더와 MP4/XML 파일명 매칭 여부
2. 수빈이 선별한 비교·선택 CSV의 파일명 및 크기 일치 여부
3. 서진·솔은이 확보한 시험·반품 25개와 다른 영상의 중복 여부
4. 신규 이상행동 500개와 신규 정상행동 100개의 ID 중복 여부
5. 기존 400개 메타데이터 및 프레임 경로 호환 여부
6. `preprocess_worker.py`의 기존 JPG 재사용 동작
7. 각 Worker의 `metadata.csv`가 정확히 250개인지
8. 입력 JSON의 프레임 경로와 프레임 수
9. `promptA/B/C`의 출력 형식과 JSON 검증 코드 일치 여부
10. Mac Studio에서 MLX-VLM 실제 추론 성공 여부
11. 추론 시간과 사용 가능한 컴퓨팅 자원
12. B2/B3의 시간 분할 실험 정의와 평가 방식

**전체 1,000개를 한 번에 실행하기 전에, 각 Worker의 소량 영상으로 전체 파이프라인을 먼저 검증하는 것을 권장합니다.**

---

**WatchOut! — SEE · REMEMBER · REASON · VERIFY · ACT**
