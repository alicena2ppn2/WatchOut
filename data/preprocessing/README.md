# Video & Event Preprocessing

WatchOut! 프로젝트의 영상 프레임 추출과 XML 기반 이상행동 이벤트 구간 분석을 담당하는 모듈입니다.

## 1. 목적

원본 CCTV 영상을 VLM에서 활용하기 적합한 이미지 프레임으로 변환하고, XML 주석에서 이벤트 발생 시간 구간 후보를 추출합니다.

## 2. 주요 스크립트

### `video_preprocessing_300.py`

**이상행동 영상 전처리**

- 이상행동 영상 300개 대상
- 원본 MP4를 1 FPS로 샘플링
- 이미지 크기 960 × 540으로 변환
- JPEG 품질 85로 저장
- 영상 ID별 프레임 폴더 생성
- 영상별 프레임 메타데이터 저장

**주요 출력**
- `processed/frames/`
- `processed/frames_metadata_300.csv`

### `preprocess_normal_100.py`

**정상 구매행동 영상 전처리**

- 정상 구매행동 영상 100개 대상
- 이상행동 영상과 동일하게 1 FPS 프레임 추출
- 960 × 540 이미지 크기 적용
- JPEG 품질 85 적용
- 영상별 프레임 수 및 재생시간 기록

**주요 출력**
- `normal/processed/frames/`
- `normal/processed/frames_metadata_100.csv`

### `extract_event_times_300.py`

**XML 기반 이벤트 구간 추출**

- 이상행동 XML 300개 분석
- XML의 `track`, `box`, `frame`, `outside` 속성 활용
- 이벤트 시작 및 종료 프레임 탐색
- 프레임 번호를 영상 시작 기준 상대 시간으로 변환
- 이벤트 후보 구간 및 검토 필요 여부 기록

**주요 출력**
- `processed/event_times_300.csv`

**추출 결과**
- XML 분석: 300개
- 이벤트 후보 구간: 363개
- 추가 검토가 필요한 영상: 63개

### `create_segments_300.py`

**이벤트 구간 데이터 생성**

XML에서 추출한 이벤트 후보를 후속 VLM 및 평가 모듈에서 사용할 수 있도록 구조화합니다.

주요 필드:

| 필드 | 설명 |
|---|---|
| `segment_id` | 이벤트 후보 구간 식별자 |
| `video_id` | 원본 영상 식별자 |
| `source_class` | 원천 이상행동 유형 |
| `event_type_candidate` | 이벤트 유형 후보 |
| `start_frame` | 시작 프레임 |
| `end_frame` | 종료 프레임 |
| `start_sec` | 시작 상대 시간(초) |
| `end_sec` | 종료 상대 시간(초) |
| `needs_review` | 추가 검토 필요 여부 |

**주요 출력**
- `processed/segments_300.csv`
- 총 363개 이벤트 후보 구간

`event_type_candidate`는 원천 클래스에 기반한 매핑 후보이며, 실제 발생 사건이 확정되었다는 의미는 아닙니다.

## 3. 전처리 설정 요약

| 항목 | 설정 |
|---|---|
| 대상 영상 | 400개 |
| 프레임 추출 | 1 FPS |
| 이미지 해상도 | 960 × 540 |
| 이미지 형식 | JPEG |
| JPEG 품질 | 85 |
| 이벤트 분석 | 이상행동 300개 대상 |

## 4. 실행 순서

1. `video_preprocessing_300.py`
2. `preprocess_normal_100.py`
3. `extract_event_times_300.py`
4. `create_segments_300.py`

영상 프레임 추출과 XML 이벤트 분석은 서로 다른 처리 과정이며, 이벤트 구간 생성에는 XML 분석 결과가 필요합니다.

## 5. 주의사항

- XML 이벤트 시간은 영상 시작 기준 상대 시간입니다.
- XML 기반 이벤트 후보 구간은 수동 검증이 완료된 정답 구간이 아닙니다.
- 추출한 이미지 파일은 GitHub 공개 저장소에 포함하지 않습니다.
- 실제 VLM 입력 프레임 16개 선택은 `vlm/` 모듈에서 수행합니다.
