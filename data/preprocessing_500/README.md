# WatchOut! — CCTV 데이터 전처리 및 VLM 추론 가이드

**최종 1,000개 데이터 구축 및 4인 분산 추론**

## 1. 프로젝트 개요

WatchOut!은 CCTV 영상에서 절도·파손·흡연·유기 등의 이상행동을 이해하고 분석하는 Video VLM 기반 프로젝트입니다.

사전학습된 **Qwen3-VL-8B-Instruct-4bit** 모델을 사용하며, 별도의 Fine-tuning 없이 영상 프레임 선택 방식과 프롬프트에 따른 추론 성능을 비교합니다.

본 문서는 다음 과정을 안내합니다.

1. AI-Hub 원본 데이터 다운로드
2. 기존 400개와 중복되지 않는 신규 이상행동 500개 선별
3. 신규 정상행동 100개 확보
4. 팀원 4명에게 영상 250개씩 배정
5. 팀원별 영상 전처리
6. 외장 SSD에 추론 데이터 저장
7. Mac Studio에서 Qwen3-VL 추론
8. 추론 결과 통합 및 평가

**현재 Python 코드는 실제 전체 데이터 및 Mac Studio에서 실행 검증하기 전의 버전입니다. 각 단계별로 소량 데이터 테스트 후 진행합니다.**

---

## 2. 팀원 및 담당자 설정

### 2.1 Worker ID

| Worker ID | 담당자 | 최종 추론 영상 |
|---|---|---:|
| **A** | **서진** | 250개 |
| **B** | **솔은** | 250개 |
| **C** | **수빈** | 250개 |
| **D** | **윤경** | 250개 |
| **합계** | **4명** | **1,000개** |

Python 코드에서는 담당자를 이름이 아닌 `A`, `B`, `C`, `D`로 구분합니다.

예를 들어 서진은 `WATCHOUT_WORKER_ID=A`, 솔은은 `WATCHOUT_WORKER_ID=B`로 설정합니다.

### 2.2 최종 1,000개 데이터 구성

| 유형 | 기존 400개 | 신규 이상행동 | 신규 정상행동 | 최종 |
|---|---:|---:|---:|---:|
| 절도 | 75 | 125 | 0 | 200 |
| 파손 | 75 | 125 | 0 | 200 |
| 흡연 | 75 | 125 | 0 | 200 |
| 유기 | 75 | 125 | 0 | 200 |
| 정상행동 | 100 | 0 | 100 | 200 |
| **합계** | **400** | **500** | **100** | **1,000** |

신규 이상행동 500개는 AI-Hub Training 데이터에서 확보합니다.

신규 정상행동 100개는 별도의 AI-Hub 구매행동 데이터셋에서 확보합니다.

### 2.3 팀원별 최종 배정

| 담당자 | 신규 이상 | 기존 이상 | 신규 정상 | 기존 정상 | 합계 |
|---|---:|---:|---:|---:|---:|
| **서진 (A)** | 200 | 0 | 50 | 0 | **250** |
| **솔은 (B)** | 200 | 0 | 50 | 0 | **250** |
| **수빈 (C)** | 50 | 150 | 0 | 50 | **250** |
| **윤경 (D)** | 50 | 150 | 0 | 50 | **250** |
| **합계** | **500** | **300** | **100** | **100** | **1,000** |

최종적으로 4명 모두 다음 데이터를 담당합니다.

- 절도 50개
- 파손 50개
- 흡연 50개
- 유기 50개
- 정상행동 50개

따라서 **1인당 이상행동 200개 + 정상행동 50개 = 총 250개**입니다.

### 2.4 작업 순서

**먼저 작업하는 팀원**

- 서진(A): 신규 이상행동 200개 + 신규 정상행동 50개
- 솔은(B): 신규 이상행동 200개 + 신규 정상행동 50개

두 사람은 각자 전처리를 완료한 뒤 Mac Studio 2대에서 추론합니다.

**이후 작업하는 팀원**

- 수빈(C): 신규 이상행동 50개 + 기존 이상행동 150개 + 기존 정상행동 50개
- 윤경(D): 신규 이상행동 50개 + 기존 이상행동 150개 + 기존 정상행동 50개

수빈과 윤경은 기존 400개에서 생성한 프레임을 최대한 재사용합니다.

---

## 3. AI-Hub 원본 데이터 다운로드

## 3.1 신규 이상행동 500개

**데이터셋:** 실내(편의점, 매장) 사람 이상행동 데이터

**AI-Hub 데이터셋 ID:** 71550

**다운로드 페이지:**

https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=data&dataSetSn=71550

기존 400개 데이터는 주로 Validation 데이터를 사용했으므로, 이번 신규 이상행동 500개는 **Training 데이터에서 선별**합니다.

### 다운로드할 데이터

| 유형 | 원천데이터(MP4) | 라벨링데이터(XML) |
|---|---|---|
| 파손 | `TS_03.이상행동_08.파손` | `TL_03.이상행동_08.파손` |
| 흡연 | `TS_03.이상행동_10.흡연` | `TL_03.이상행동_10.흡연` |
| 유기 | `TS_03.이상행동_11.유기` | `TL_03.이상행동_11.유기` |
| 절도 | `TS_03.이상행동_12.절도` | `TL_03.이상행동_12.절도` |

위 명칭은 코드가 검색하는 폴더 이름 기준입니다. 실제 다운로드 페이지의 파일명과 압축 해제 후 폴더 구조를 확인합니다.

**이상행동은 MP4와 XML을 함께 확보해야 합니다.**

현재 선별 코드는 같은 `video_id`의 MP4와 XML이 모두 존재하는 영상만 사용합니다.

### 다운로드 절차

1. AI-Hub 데이터셋 페이지 접속
2. 로그인 및 데이터 이용 승인 상태 확인
3. 다운로드 화면에서 Training 데이터 선택
4. 절도·파손·흡연·유기 원천데이터 다운로드
5. 동일 유형의 라벨링데이터 다운로드
6. 분할 ZIP 파일이 있다면 모든 분할 파일 다운로드
7. 분할 파일 병합 및 압축 해제
8. MP4/XML 파일명 및 개수 확인

**Training 데이터 500개를 확보한다고 모델을 학습시키는 것은 아닙니다.**

이번 프로젝트는 해당 영상을 VLM 추론 및 평가에 사용합니다.

---

## 3.2 신규 정상행동 100개

**데이터셋:** 실내(편의점, 매장) 구매행동 데이터

**AI-Hub 데이터셋 ID:** 71549

**다운로드 페이지:**

https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&aihubDataSe=data&dataSetSn=71549

정상행동은 **Validation → 원천데이터(VS)**를 다운로드합니다.

현재 전처리 코드는 정상행동 XML 없이 MP4만으로 프레임을 생성합니다.

다만 정상행동 여부는 직접 확인해야 합니다.

### 다운로드 역할 분담

| 담당자 | 행동 유형 | 다운로드 파일 | 선별 수량 |
|---|---|---|---:|
| **수빈 (C)** | 비교 | `VS_02.구매행동_06.비교.zip` | 25개 |
| **수빈 (C)** | 선택 | `VS_02.구매행동_02.선택.zip` | 25개 |
| **서진 (A)** | 시험 | `VS_02.구매행동_03.시험.zip` | 25개 |
| **솔은 (B)** | 반품 | `VS_02.구매행동_05.반품.zip` | 25개 |
| **합계** | **4개 행동** | | **100개** |

수빈은 비교·선택 데이터를 다운로드하고, 서진과 솔은에게 각각 25개씩 전달합니다.

서진과 솔은은 본인 담당 유형을 직접 다운로드하고 선별합니다.

### 팀원별 정상행동 구성

**서진(A) — 정상행동 50개**

- 비교 25개: 수빈에게 전달받음
- 시험 25개: 직접 다운로드·선별

**솔은(B) — 정상행동 50개**

- 선택 25개: 수빈에게 전달받음
- 반품 25개: 직접 다운로드·선별

**수빈(C), 윤경(D)**

- 기존 정상행동 100개를 각각 50개씩 사용
- 기존 정상행동은 구매 중심으로 구성된 것으로 파악되지만, 세부 유형은 기존 메타데이터로 확인 필요

### 정상행동 선별 시 주의사항

- 기존 400개 영상과 중복되지 않을 것
- 신규 이상행동 500개와 `video_id`가 중복되지 않을 것
- 서진과 솔은이 선택한 정상행동끼리 중복되지 않을 것
- 실제 정상행동인지 확인할 것
- 원본 파일명은 가능한 한 변경하지 않을 것

특히 비교·선택·시험·반품 영상은 절도나 유기처럼 보일 수 있는 동작이 포함될 수 있으므로, 이러한 장면에서 발생하는 오탐을 평가하는 데 활용합니다.

---

## 4. 정상행동 MP4 전달 방법

대용량 원본 ZIP을 서로 전달할 필요는 없습니다.

각자 실제 사용할 MP4 25개만 선별하여 공유합니다.

### 수빈이 전달할 파일

```text
normal_share/
├── for_A_서진/
│   └── comparison/
│       └── 비교 MP4 25개
└── for_B_솔은/
    └── selection/
        └── 선택 MP4 25개
```

수빈은 위 두 폴더를 서진과 솔은에게 각각 전달합니다.

Google Drive 또는 외장 SSD 등 팀 내부에서 허용된 방식으로 공유하되, AI-Hub 데이터 이용 및 재배포 조건을 확인해야 합니다.

### 서진(A)의 최종 원본 폴더

```text
preprocessing_500/
└── raw_normal/
    ├── comparison/
    │   └── 비교 MP4 25개
    └── testing/
        └── 시험 MP4 25개
```

### 솔은(B)의 최종 원본 폴더

```text
preprocessing_500/
└── raw_normal/
    ├── selection/
    │   └── 선택 MP4 25개
    └── return/
        └── 반품 MP4 25개
```

**폴더명은 반드시 영어로 `comparison`, `testing`, `selection`, `return`을 사용합니다.**

`select_dataset.py`가 해당 폴더명을 검색하기 때문입니다.

각 폴더에는 선별 및 검수를 마친 MP4 25개만 넣는 것을 권장합니다.

현재 선별 코드는 폴더의 MP4를 파일명순으로 정렬해 앞의 25개를 선택합니다.

---

## 5. 프로젝트 파일 구성

팀 공유 GitHub 위치:

```text
WatchOut/
└── data/
    └── preprocessing_500/
```

작업 브랜치:

`feature/data-preprocessing-500`

### 최신 코드 구조

```text
preprocessing_500/
├── config.py
├── select_dataset.py
├── preprocess_worker.py
├── run_vlm.py
├── validate_vlm_output.py
├── README.md
├── prompts/
│   ├── promptA.txt
│   ├── promptB.txt
│   └── promptC.txt
├── existing_video_ids_400.csv
├── raw_training/
├── raw_normal/
└── workers_1000/
```

`existing_video_ids_400.csv`는 별도로 전달받아 프로젝트 루트에 배치합니다.

원본 MP4/XML과 전처리 이미지 파일은 GitHub에 업로드하지 않습니다.

### 주요 Python 파일

| 파일 | 기능 |
|---|---|
| `config.py` | 공통 경로·담당자·영상 수량 설정 |
| `select_dataset.py` | 신규 이상행동 배정, 정상행동 선별, 원본 파일 복사 |
| `preprocess_worker.py` | MP4 프레임 추출 및 B0~B3 입력 생성 |
| `run_vlm.py` | Qwen3-VL 추론 및 JSONL 결과 저장 |
| `validate_vlm_output.py` | 모델 출력 JSON 검증 |

기존에 작성했던 개별 전처리 스크립트는 이번 통합 방식에서 사용하지 않습니다.

- `video_preprocessing.py`
- `create_vlm_inputs.py`
- `add_duration.py`
- `extract_event_times.py`
- `create_segments.py`
- `make_segment_inputs.py`

기존 파일들은 삭제할 필요는 없지만, 이번 파이프라인과 섞어 실행하지 않습니다.

---

## 6. Python 환경 준비

### 6.1 전처리용 패키지 설치

프로젝트 폴더에서 터미널을 열고 실행합니다.

```bash
python -m pip install opencv-python numpy
```

### 6.2 원본 데이터 경로

기본 설정은 다음과 같습니다.

```text
preprocessing_500/
├── raw_training/
└── raw_normal/
```

다른 위치에 데이터를 저장했다면 환경변수로 경로를 지정합니다.

```bash
export WATCHOUT_TRAIN_ROOT="/실제/Training/폴더/경로"
export WATCHOUT_NORMAL_ROOT="/실제/정상행동/폴더/경로"
```

위 경로는 예시이며, 실제 저장된 폴더의 절대경로로 변경합니다.

Training 데이터는 `TS_`, `TL_`로 시작하는 폴더를 검색하도록 구성되어 있습니다.

---

## 7. STEP 1 — Training 이상행동 500개 배정

**실행 파일: `select_dataset.py`**

이 단계는 원본 Training 데이터를 확보한 담당자 **한 명만 실행**합니다.

### 필요한 파일

- `existing_video_ids_400.csv`
- Training 절도 MP4/XML
- Training 파손 MP4/XML
- Training 흡연 MP4/XML
- Training 유기 MP4/XML

이 단계에서는 정상행동 100개가 아직 없어도 됩니다.

### 실행 명령어

```bash
python select_dataset.py --prepare
```

### 수행 과정

1. 기존 400개 영상 ID 로딩
2. Training 원본 MP4와 XML 검색
3. 동일한 파일명 기반으로 영상·라벨 매칭
4. 기존 400개와 중복되는 ID 제외
5. 유형별 신규 영상 125개 선별
6. 서진(A), 솔은(B), 수빈(C), 윤경(D)에게 배정
7. CSV 배정표 생성

### 생성 파일

```text
assignments_training500.csv
```

### 배정 결과

| 담당자 | 절도 | 파손 | 흡연 | 유기 | 합계 |
|---|---:|---:|---:|---:|---:|
| **서진(A)** | 50 | 50 | 50 | 50 | **200** |
| **솔은(B)** | 50 | 50 | 50 | 50 | **200** |
| **수빈(C)** | 12 | 13 | 12 | 13 | **50** |
| **윤경(D)** | 13 | 12 | 13 | 12 | **50** |
| **합계** | **125** | **125** | **125** | **125** | **500** |

위 숫자는 현재 코드의 `SOURCE_CATEGORIES` 순서에 따른 배정 결과입니다.

### 배정표 공유

생성한 `assignments_training500.csv`를 네 명 모두에게 전달합니다.

**각자 `--prepare`를 실행하면 안 됩니다.**

한 명이 생성한 동일한 배정표를 사용해야 영상 중복을 방지할 수 있습니다.

---

## 8. STEP 2 — 서진(A), 솔은(B)의 원본 준비

두 사람은 동일한 `assignments_training500.csv`를 받습니다.

또한 다음 CSV가 필요합니다.

```text
existing_video_ids_400.csv
```

두 CSV는 모두 `preprocessing_500/` 프로젝트 루트에 저장합니다.

### 원본 데이터 준비

서진과 솔은은 본인에게 배정된 Training 이상행동 MP4/XML에 접근할 수 있어야 합니다.

이상행동 원본을 한 명이 전부 다운로드했다면, 담당자별로 배정된 MP4/XML을 나눠 전달할 수 있습니다.

다만 현재 코드는 `TS_`, `TL_` 원본 폴더에서 유형별 파일을 검색하므로, 각자 받은 파일도 **4개 유형의 TS/TL 폴더 구조를 유지**해야 합니다.

각자 준비할 영상:

**서진(A)**

- 절도 50개 + XML
- 파손 50개 + XML
- 흡연 50개 + XML
- 유기 50개 + XML
- 비교 25개
- 시험 25개

**솔은(B)**

- 절도 50개 + XML
- 파손 50개 + XML
- 흡연 50개 + XML
- 유기 50개 + XML
- 선택 25개
- 반품 25개

각자 이상행동 200개 + 정상행동 50개, **총 250개**입니다.

---

## 9. STEP 3 — 담당 영상 복사 및 정상행동 선별

**실행 파일: `select_dataset.py`**

### 서진(A)

터미널에서:

```bash
export WATCHOUT_WORKER_ID=A
python select_dataset.py --copy
```

### 솔은(B)

터미널에서:

```bash
export WATCHOUT_WORKER_ID=B
python select_dataset.py --copy
```

### 수행 내용

1. 공통 Training 배정표 읽기
2. 본인 담당 이상행동 200개 확인
3. 원본 MP4/XML 검색
4. 본인 담당 정상행동 2가지 유형에서 25개씩 선별
5. 정상행동 50개 추가
6. 총 250개 영상 복사
7. Worker별 `metadata.csv` 저장
8. 정상행동 선별 목록 CSV 생성

### 서진(A)의 출력

```text
preprocessing_500/
├── normal_selections_A.csv
└── workers_1000/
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

### 솔은(B)의 출력

```text
preprocessing_500/
├── normal_selections_B.csv
└── workers_1000/
    └── B/
        └── dataset/
            ├── metadata.csv
            ├── videos/
            └── labels/
```

### 정상행동 선별 CSV

서진:

`normal_selections_A.csv`

솔은:

`normal_selections_B.csv`

**두 사람은 생성된 정상행동 선별 CSV를 나중에 수빈에게 전달해야 합니다.**

수빈은 두 파일을 기존 400개와 통합할 때 사용합니다.

정상행동 CSV에는 `normal_subtype` 정보가 포함됩니다.

| 영문 유형 | 의미 |
|---|---|
| `comparison` | 비교 |
| `selection` | 선택 |
| `testing` | 시험 |
| `return` | 반품 |

---

## 10. STEP 4 — 전처리 및 VLM 입력 생성

**실행 파일: `preprocess_worker.py`**

### 서진(A)

```bash
export WATCHOUT_WORKER_ID=A
python preprocess_worker.py
```

### 솔은(B)

```bash
export WATCHOUT_WORKER_ID=B
python preprocess_worker.py
```

### 수행 내용

각자 담당하는 250개 영상에 대해 다음 작업을 수행합니다.

1. `metadata.csv` 불러오기
2. 원본 MP4 열기
3. 영상 FPS 및 길이 확인
4. 전체 영상에서 16개 프레임 추출
5. 영상 전반부에서 16개 프레임 추출
6. 영상 후반부에서 16개 프레임 추출
7. 960×540 JPG 저장
8. B0~B3 입력 JSON 생성

### 프레임 생성 방식

| 구분 | 프레임 |
|---|---|
| 전체 영상 | 16장 |
| 전반부 | 16장 |
| 후반부 | 16장 |
| **영상당 합계** | **48장** |

Worker 1명 기준:

250개 영상 × 48장 = **12,000장 JPG**

B0/B1은 전체 영상 JPG 16장을 공유하고, B2/B3는 전반부·후반부 JPG를 공유합니다.

### 출력 구조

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

솔은(B)은 동일한 구조가 `workers_1000/B/` 아래에 생성됩니다.

### 정상행동 처리

정상행동은 XML 없이 MP4만으로 프레임을 생성합니다.

정상행동의 정답은 이벤트 없음이므로, VLM에서 이상행동을 잘못 감지하는지 확인하는 데 사용합니다.

---

## 11. B0~B3 실험

현재 최신 코드의 실험 정의입니다.

| 실험 | 프레임 입력 | 프롬프트 |
|---|---|---|
| **B0** | 전체 영상 16프레임 | A — 기본 |
| **B1** | 전체 영상 16프레임 | B — 구조화 |
| **B2** | 영상 전반부·후반부 각각 16프레임 | A — 기본 |
| **B3** | 영상 전반부·후반부 각각 16프레임 | B — 구조화 |

실제 `promptA.txt`와 `promptB.txt`의 내용이 위 정의와 일치하는지 확인합니다.

### 중요한 실험 변경 사항

기존 발표 계획의 B2/B3는 XML에 기록된 이벤트 구간을 사용하는 방식이었습니다.

하지만 이번 통합 코드에서는 **XML 이벤트 구간을 사용하지 않고 영상을 전반부·후반부로 나눕니다.**

따라서 현재 B2/B3는 **시간 분할 기반 실험**이며, 자동으로 위험 후보 구간을 찾아내는 모델이라고 설명하면 안 됩니다.

### 실험별 입력 개수

서진(A)과 솔은(B) 각각:

| 실험 | 입력 개수 |
|---|---:|
| B0 | 250개 영상 |
| B1 | 250개 영상 |
| B2 | 500개 구간 |
| B3 | 500개 구간 |
| **합계** | **1,500회 추론** |

B2/B3의 500개는 서로 다른 영상 500개가 아니라 **250개 영상을 두 구간씩 분할한 결과**입니다.

---

## 12. 외장 SSD에 추론용 데이터 저장

### 12.1 전처리 완료 후 복사할 파일

Mac Studio에서 추론만 실행한다면 원본 MP4와 XML 전체를 가져갈 필요는 없습니다.

다음 파일을 준비합니다.

- `config.py`
- `run_vlm.py`
- `validate_vlm_output.py`
- `prompts/promptA.txt`
- `prompts/promptB.txt`
- `prompts/promptC.txt`
- 담당 Worker의 `vlm/data/frames/`
- 담당 Worker의 `vlm/data/frames_segments/`
- 담당 Worker의 `vlm/data/manifests/`

### 12.2 외장 SSD 최종 구조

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

`vlm/` 폴더의 상대경로 구조를 유지해야 합니다.

JPG와 입력 JSON을 따로 분리하여 복사하면 `frame_path`가 깨질 수 있습니다.

### 12.3 Mac Studio 2대 분배

| 컴퓨터 | 담당자 | 사용 데이터 |
|---|---|---|
| **Mac Studio 1** | **서진(A)** | `workers_1000/A/vlm/` |
| **Mac Studio 2** | **솔은(B)** | `workers_1000/B/vlm/` |

외장 SSD가 하나이므로 다음과 같이 진행합니다.

1. 외장 SSD를 Mac Studio 1에 연결합니다.
2. 서진(A)은 SSD에 있는 A 데이터로 추론합니다.
3. 솔은(B)의 코드 및 `workers_1000/B/vlm/` 폴더를 Mac Studio 2의 로컬 저장공간에 복사합니다.
4. 솔은(B)은 Mac Studio 2에서 B 데이터를 사용해 추론합니다.
5. 추론 후 B 결과 JSONL을 외장 SSD에 다시 복사합니다.

Mac Studio 2에서도 `preprocessing_500/` 아래의 코드·프롬프트·`workers_1000/B/vlm/` 경로를 유지해야 합니다.

---

## 13. Mac Studio 추론 환경 준비

사용 모델:

`mlx-community/Qwen3-VL-8B-Instruct-4bit`

### 13.1 MLX-VLM 설치

Mac Studio 터미널에서:

```bash
python -m pip install -U mlx-vlm
```

설치 후 확인:

```bash
python -c "import mlx_vlm; print('MLX-VLM import 성공')"
```

패키지 import 성공과 실제 모델 추론 성공은 다릅니다.

모델 입력 형식과 설치 버전의 호환성은 실제 추론 1개로 확인해야 합니다.

---

## 14. STEP 5 — Dry-run

Dry-run은 실제 VLM을 호출하지 않고 입력 파일의 프레임 경로를 확인합니다.

### 서진(A) — Mac Studio 1

```bash
export WATCHOUT_WORKER_ID=A
python run_vlm.py --experiment B0 --dry-run
```

### 솔은(B) — Mac Studio 2

```bash
export WATCHOUT_WORKER_ID=B
python run_vlm.py --experiment B0 --dry-run
```

B0 확인 후 나머지 실험도 검사합니다.

```bash
python run_vlm.py --experiment B1 --dry-run
python run_vlm.py --experiment B2 --dry-run
python run_vlm.py --experiment B3 --dry-run
```

정상 실행 시:

```text
Dry-run 성공
```

Dry-run에서 확인하는 내용:

- 입력 JSON 존재 여부
- 영상별 프레임 수
- JPG 파일 경로
- 파일 누락 여부

Dry-run 성공만으로 실제 Qwen3-VL 추론이 성공한 것은 아닙니다.

---

## 15. STEP 6 — 실제 영상 1개 추론 테스트

전체 추론 전 반드시 테스트합니다.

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

### 확인할 사항

- 모델 로딩 성공
- 이미지 16장 입력 성공
- 출력 JSON 생성
- 출력 JSON 파싱 성공
- 결과의 `status` 확인
- 실제 추론 소요 시간 확인

결과 파일에 `status: "success"`가 기록되는지 확인합니다.

이 단계에서 오류가 발생하면 전체 추론을 실행하지 않고 모델 호출 또는 입력 형식을 먼저 수정합니다.

---

## 16. STEP 7 — 전체 추론

실제 영상 1개 테스트가 성공하면 전체 추론을 진행합니다.

### 서진(A) — Mac Studio 1

```bash
export WATCHOUT_WORKER_ID=A

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

### 솔은(B) — Mac Studio 2

```bash
export WATCHOUT_WORKER_ID=B

python run_vlm.py --experiment B0
python run_vlm.py --experiment B1
python run_vlm.py --experiment B2
python run_vlm.py --experiment B3
```

`--prompt` 옵션을 생략하면 `config.py`에 지정된 프롬프트를 사용합니다.

```python
PROMPT_BY_EXPERIMENT = {
    "B0": "A",
    "B1": "B",
    "B2": "A",
    "B3": "B",
}
```

### 실행 시간 주의

서진과 솔은이 B0~B3를 모두 수행하면 각각 1,500회, 두 사람 합계 **3,000회 추론**이 필요합니다.

따라서 먼저 영상 1개당 실제 추론 시간을 측정해야 합니다.

Mac Studio 사용 시간이 부족하다면 다음 순서로 진행합니다.

1. B0/B1 실제 추론 성공 확인
2. B0/B1 가능한 범위에서 실행
3. 동일한 대표 영상에 대해 B2/B3 비교
4. 남은 추론은 GPU 사용 가능 시간에 맞춰 진행

실험 간 비교에는 동일한 영상 집합을 사용해야 합니다.

---

## 17. 추론 결과 저장 및 백업

각자 다음 폴더에 결과가 저장됩니다.

### 서진(A)

```text
workers_1000/
└── A/
    └── vlm/
        └── results/
            ├── B0_A_inference.jsonl
            ├── B1_B_inference.jsonl
            ├── B2_A_inference.jsonl
            └── B3_B_inference.jsonl
```

### 솔은(B)

```text
workers_1000/
└── B/
    └── vlm/
        └── results/
            ├── B0_A_inference.jsonl
            ├── B1_B_inference.jsonl
            ├── B2_A_inference.jsonl
            └── B3_B_inference.jsonl
```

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

### 중단 후 재실행

현재 `run_vlm.py`는 JSONL에 `status: "success"`로 저장된 항목을 확인한 뒤 완료된 항목을 건너뛰도록 작성되어 있습니다.

실패한 항목은 재실행할 수 있지만, 이전 실패 기록이 JSONL에 남아 중복 행이 생길 수 있으므로 결과 통합 시 구분해야 합니다.

**각자 추론이 끝나면 원본 JSONL 파일을 반드시 백업합니다.**

솔은(B)은 Mac Studio 2에서 생성한 결과를 외장 SSD의 B 결과 폴더로 옮겨야 합니다.

---

## 18. 정상행동 및 VLM 출력 형식

최종 VLM 출력에서 허용하는 이상행동 유형은 다음 네 가지입니다.

- `theft`
- `damage`
- `smoking`
- `abandonment`

원본 유기 데이터의 분류명은 `dumping`이지만 VLM 최종 출력은 `abandonment`를 사용합니다.

정상행동에서 이상행동이 감지되지 않은 경우 기대하는 출력은 다음과 같습니다.

```json
{
  "events": []
}
```

이는 정상행동의 정답 표현이며, 모델이 반드시 이렇게 출력한다는 의미는 아닙니다.

모델이 정상행동에서 이상행동을 출력하면 오탐 평가 대상으로 기록합니다.

`validate_vlm_output.py`는 JSON 구조와 이벤트 유형을 검사하지만, 영상에 실제로 해당 행동이 있는지까지 판정하는 것은 아닙니다.

---

## 19. 수빈(C), 윤경(D) — 기존 400개 통합

이 단계는 서진과 솔은의 신규 데이터 작업과 독립적으로 준비할 수 있습니다.

### 19.1 필요한 CSV

```text
existing_video_ids_400.csv
existing_400_metadata.csv
assignments_training500.csv
normal_selections_A.csv
normal_selections_B.csv
```

`existing_400_metadata.csv`는 기존 400개 영상의 목록이며 최소한 다음 두 열이 필요합니다.

```text
video_id,class
```

기존 영상의 유형별 수량:

- 절도 75개
- 파손 75개
- 흡연 75개
- 유기 75개
- 정상행동 100개

### 19.2 수빈에게 전달해야 할 파일

**서진(A)**

`normal_selections_A.csv`

**솔은(B)**

`normal_selections_B.csv`

수빈(C)은 두 CSV를 받아 프로젝트 루트에 저장합니다.

### 19.3 최종 배정표 생성

수빈 또는 통합 담당자 한 명이 실행합니다.

```bash
python select_dataset.py --attach-existing
```

이 명령어는 다음 데이터를 합칩니다.

- Training 이상행동 500개
- 신규 정상행동 100개
- 기존 이상행동 300개
- 기존 정상행동 100개

### 생성 파일

```text
assignments_1000.csv
```

최종적으로 네 명에게 250개씩 배정됩니다.

### 19.4 수빈(C) 데이터 준비

```bash
export WATCHOUT_WORKER_ID=C
python select_dataset.py --copy
```

### 19.5 윤경(D) 데이터 준비

```bash
export WATCHOUT_WORKER_ID=D
python select_dataset.py --copy
```

C/D의 `--copy`를 실행할 때도 자신에게 배정된 신규 Training MP4/XML에 접근할 수 있어야 합니다.

기존 400개는 MP4를 다시 복사하는 대신, 기존 JPG를 재사용하도록 구성되어 있습니다.

### 19.6 기존 JPG 경로 설정

기존 프레임 저장 위치가 기본 경로와 다르면 다음 환경변수를 설정합니다.

```bash
export WATCHOUT_EXISTING_FRAMES_ROOT="/기존/400개/JPG/폴더"
```

수빈과 윤경은 각자 기존 프레임 폴더에 접근할 수 있어야 합니다.

기존 JPG가 영상당 최종 16장만 남아 있다면 B0/B1은 구성할 수 있지만, 현재 코드에서는 B2/B3를 생성하지 못할 수 있습니다.

B2/B3까지 동일한 조건으로 비교하려면 기존 1FPS 프레임 또는 원본 MP4를 이용한 보완이 필요합니다.

---

## 20. CSV 파일 정리

| 파일명 | 생성 담당 | 용도 | 공유 시점 |
|---|---|---|---|
| `existing_video_ids_400.csv` | **수빈** | 기존 영상 중복 방지 | 작업 시작 전 |
| `assignments_training500.csv` | Training 원본 담당자 | 신규 이상행동 500개 배정 | `--prepare` 후 |
| `normal_selections_A.csv` | **서진** | 비교 25 + 시험 25 목록 | A의 `--copy` 후 |
| `normal_selections_B.csv` | **솔은** | 선택 25 + 반품 25 목록 | B의 `--copy` 후 |
| `existing_400_metadata.csv` | **수빈** | 기존 400개 유형 정보 | C/D 통합 전 |
| `assignments_1000.csv` | 통합 담당자 | 최종 1,000개 배정 | `--attach-existing` 후 |
| `metadata.csv` | 각 Worker | 본인 250개 전처리 입력 | 각자의 `--copy` 후 |

### 반드시 기억할 점

**`--prepare`는 Training 원본 담당자 한 명만 실행합니다.**

**서진(A)과 솔은(B)은 각각 `--copy`를 실행하면서 정상행동 50개를 추가합니다.**

**서진과 솔은은 생성된 `normal_selections_A/B.csv`를 수빈에게 공유합니다.**

**최종 1,000개 통합은 `--attach-existing`로 진행합니다.**

---

## 21. 결과 통합 및 성능 평가

최종적으로 A/B/C/D의 결과를 합쳐 평가합니다.

### 평가 지표

1. **Important Event Recall**
   - 실제 중요 사건을 얼마나 놓치지 않았는지

2. **False Alert Rate**
   - 정상행동을 이상행동으로 잘못 판단한 비율

3. **Evidence Accuracy**
   - 모델이 제시한 근거와 실제 영상이 얼마나 일치하는지

4. **Hallucination Rate**
   - 영상에 존재하지 않는 행동을 생성하는 비율

5. **Agent Task Success Rate**
   - 상황 분석 및 대응 안내가 요구사항을 충족하는 비율

### 평가 시 주의사항

- 같은 영상을 기준으로 B0~B3를 비교합니다.
- 정상행동을 포함하여 오탐 성능을 확인합니다.
- B2/B3는 구간 단위 결과를 영상 단위로 통합하는 평가가 별도로 필요합니다.
- 프롬프트 수정에 사용한 영상과 최종 평가 영상을 분리합니다.
- Training과 Validation 데이터 출처를 구분합니다.
- 동일한 촬영 세션의 연관 영상이 평가에 영향을 주는지 확인합니다.
- 현재 B2/B3는 XML 기반 이벤트 후보 탐지가 아니라 단순 시간 분할이라는 점을 명시합니다.

---

## 22. GitHub 관리

팀 공유 GitHub:

```text
WatchOut/data/preprocessing_500/
```

브랜치:

`feature/data-preprocessing-500`

### 최신 필수 파일

```text
preprocessing_500/
├── config.py
├── select_dataset.py
├── preprocess_worker.py
├── run_vlm.py
├── validate_vlm_output.py
├── README.md
└── prompts/
    ├── promptA.txt
    ├── promptB.txt
    └── promptC.txt
```

### GitHub에 업로드하지 않는 파일

- AI-Hub 원본 MP4
- AI-Hub 원본 XML
- 전처리 JPG
- 대용량 영상 데이터
- 모델 가중치
- 로컬 환경에 종속되는 불필요한 생성 파일

CSV는 파일별 공유 필요성과 AI-Hub 이용 조건을 확인한 뒤 팀 내부에서 전달합니다.

---

## 23. 서진(A) — 실행 체크리스트

### 데이터 준비

- [ ] Training 이상행동 200개 MP4/XML 확보
- [ ] 수빈에게 비교 MP4 25개 전달받기
- [ ] 시험 Validation 원천데이터 다운로드
- [ ] 시험 MP4 25개 선별
- [ ] `raw_normal/comparison/`에 비교 25개 저장
- [ ] `raw_normal/testing/`에 시험 25개 저장
- [ ] `existing_video_ids_400.csv` 준비
- [ ] `assignments_training500.csv` 준비

### 전처리

- [ ] `WATCHOUT_WORKER_ID=A` 설정
- [ ] `python select_dataset.py --copy` 실행
- [ ] `normal_selections_A.csv` 생성 확인
- [ ] `metadata.csv` 250개 확인
- [ ] `python preprocess_worker.py` 실행
- [ ] B0/B1 각각 250개 확인
- [ ] B2/B3 각각 500개 구간 확인

### 추론

- [ ] Mac Studio 1 준비
- [ ] Dry-run 성공
- [ ] 실제 영상 1개 추론 성공
- [ ] B0~B3 추론 진행
- [ ] JSONL 결과 백업
- [ ] `normal_selections_A.csv`를 수빈에게 전달

---

## 24. 솔은(B) — 실행 체크리스트

### 데이터 준비

- [ ] Training 이상행동 200개 MP4/XML 확보
- [ ] 수빈에게 선택 MP4 25개 전달받기
- [ ] 반품 Validation 원천데이터 다운로드
- [ ] 반품 MP4 25개 선별
- [ ] `raw_normal/selection/`에 선택 25개 저장
- [ ] `raw_normal/return/`에 반품 25개 저장
- [ ] `existing_video_ids_400.csv` 준비
- [ ] `assignments_training500.csv` 준비

### 전처리

- [ ] `WATCHOUT_WORKER_ID=B` 설정
- [ ] `python select_dataset.py --copy` 실행
- [ ] `normal_selections_B.csv` 생성 확인
- [ ] `metadata.csv` 250개 확인
- [ ] `python preprocess_worker.py` 실행
- [ ] B0/B1 각각 250개 확인
- [ ] B2/B3 각각 500개 구간 확인

### 추론

- [ ] Mac Studio 2 준비
- [ ] Dry-run 성공
- [ ] 실제 영상 1개 추론 성공
- [ ] B0~B3 추론 진행
- [ ] JSONL 결과 외장 SSD에 백업
- [ ] `normal_selections_B.csv`를 수빈에게 전달

---

## 25. 수빈(C) — 실행 체크리스트

- [ ] 비교 Validation 원천데이터 다운로드 및 압축 해제
- [ ] 선택 Validation 원천데이터 다운로드 및 압축 해제
- [ ] 비교 MP4 25개 선별 및 검수
- [ ] 선택 MP4 25개 선별 및 검수
- [ ] 비교 25개를 서진에게 전달
- [ ] 선택 25개를 솔은에게 전달
- [ ] 기존 400개 ID CSV 전달
- [ ] 기존 400개 메타데이터 준비
- [ ] 서진·솔은의 정상행동 선별 CSV 수령
- [ ] `--attach-existing`로 최종 배정표 생성
- [ ] 기존 프레임 재사용 가능 여부 확인
- [ ] 수빈 담당 250개 추론
- [ ] 최종 추론 결과 통합 및 성능 평가

---

## 26. 윤경(D) — 실행 체크리스트

- [ ] 기존 400개 프레임 자료 확인
- [ ] 최종 `assignments_1000.csv` 수령
- [ ] 윤경 담당 신규 Training 이상행동 50개 원본 준비
- [ ] 기존 영상 200개 프레임 접근 경로 준비
- [ ] `WATCHOUT_WORKER_ID=D` 설정
- [ ] `select_dataset.py --copy` 실행
- [ ] `preprocess_worker.py` 실행
- [ ] B0~B3 입력 확인
- [ ] 윤경 담당 250개 추론
- [ ] 추론 결과 수빈에게 전달
- [ ] 최종 분석 및 데모 작업 협업

---

## 27. 현재 코드의 검증 필요 사항

이 README는 현재 공유한 최신 Python 코드의 동작을 기준으로 작성했습니다.

다만 다음 사항은 실제 실행 전 확인이 필요합니다.

1. **Training 파일 구조:** 실제 AI-Hub TS/TL 폴더명과 MP4/XML 파일명 일치 여부
2. **정상행동 파일 구성:** 각자 25개씩 선별한 MP4가 실제로 정상행동인지
3. **중복 검사:** 서진·솔은이 따로 고른 정상행동이 최종 1,000개에서 중복되지 않는지
4. **기존 400개 프레임:** 현재 전처리 코드와 경로 및 파일 개수가 호환되는지
5. **프롬프트:** 기존 `promptA/B/C`의 JSON 출력 형식이 검증 코드와 일치하는지
6. **MLX-VLM:** Mac Studio에서 16프레임 입력 및 Qwen3-VL 모델 추론이 실제로 가능한지
7. **B2/B3:** 기존 이벤트 구간 실험과 달라진 단순 시간 분할 방식을 최종 실험 정의에 반영했는지
8. **실행 시간:** Mac Studio 사용 시간 안에 계획한 추론량을 처리할 수 있는지

오류가 발생한 경우 전체 데이터를 다시 처리하기 전에 문제가 발생한 단계의 입력 파일, 출력 파일 및 오류 메시지를 먼저 확인합니다.

---