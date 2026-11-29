
import os
from pathlib import Path


# ============================================================
# 1. 프로젝트 및 Worker 설정
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parent

WORKER_ID = os.environ.get(
    "WATCHOUT_WORKER_ID", "A"
).upper()

WORKERS = ("A", "B", "C", "D")

if WORKER_ID not in WORKERS:
    raise ValueError(
        f"잘못된 WORKER_ID: {WORKER_ID}. "
        f"A, B, C, D 중 하나여야 합니다."
    )


# ============================================================
# 2. 원본 데이터 경로
# ============================================================

# AI-Hub Training 이상행동 원본 MP4/XML
TRAIN_ROOT = Path(
    os.environ.get(
        "WATCHOUT_TRAIN_ROOT",
        str(PROJECT_ROOT / "raw_training"),
    )
).expanduser()

# AI-Hub Validation 정상행동 원본 MP4
NORMAL_ROOT = Path(
    os.environ.get(
        "WATCHOUT_NORMAL_ROOT",
        str(PROJECT_ROOT / "raw_normal"),
    )
).expanduser()

# 기존 400개 영상의 추출 프레임
EXISTING_FRAMES_ROOT = Path(
    os.environ.get(
        "WATCHOUT_EXISTING_FRAMES_ROOT",
        str(PROJECT_ROOT / "existing_400_frames"),
    )
).expanduser()


# ============================================================
# 3. 공통 CSV 경로
# ============================================================

# 기존 400개 영상 ID (별도 전달)
EXISTING_IDS_CSV = (
    PROJECT_ROOT / "existing_video_ids_400.csv"
)

# 기존 400개 영상 메타데이터 (C/D 작업용)
EXISTING_METADATA_CSV = (
    PROJECT_ROOT / "existing_400_metadata.csv"
)

# 신규 Training 이상행동 500개 배정표
TRAIN_ASSIGNMENTS_CSV = (
    PROJECT_ROOT / "assignments_training500.csv"
)

# 최종 1,000개 통합 배정표
MASTER_ASSIGNMENTS_CSV = (
    PROJECT_ROOT / "assignments_1000.csv"
)


# ============================================================
# 4. 이상행동 데이터 설정
# ============================================================

SOURCE_CATEGORIES = {
    "theft": "12.절도",
    "damage": "08.파손",
    "smoking": "10.흡연",
    "dumping": "11.유기",
}

# Training에서 유형별 125개
TRAIN_TARGET_PER_CLASS = 125

# 신규 이상행동 500개
TOTAL_NEW_ABNORMAL = (
    TRAIN_TARGET_PER_CLASS * len(SOURCE_CATEGORIES)
)


# ============================================================
# 5. 정상행동 유형별 배정
# ============================================================

# 각 Worker는 2개 행동 유형을 25개씩 담당
NORMAL_ASSIGNMENT = {
    "A": {
        "comparison": 25,
        "testing": 25,
    },
    "B": {
        "selection": 25,
        "return": 25,
    },
}

# 신규 정상행동 전체 100개
TOTAL_NEW_NORMAL = sum(
    sum(subtypes.values())
    for subtypes in NORMAL_ASSIGNMENT.values()
)


# ============================================================
# 6. Worker별 영상 수
# ============================================================

# 신규 Training 이상행동
NEW_ABNORMAL_TARGETS = {
    "A": 200,
    "B": 200,
    "C": 50,
    "D": 50,
}

# 최종 추론은 전원 250개씩
TARGET_VIDEOS_PER_WORKER = 250

TOTAL_DATASET_VIDEOS = 1000


# ============================================================
# 7. Worker별 데이터 저장 경로
# ============================================================

WORKER_ROOT = (
    PROJECT_ROOT / "workers_1000" / WORKER_ID
)

DATASET_DIR = WORKER_ROOT / "dataset"

VIDEO_DIR = DATASET_DIR / "videos"
LABEL_DIR = DATASET_DIR / "labels"

# VLM 입력 및 추론 결과
VLM_ROOT = WORKER_ROOT / "vlm"

FRAME_DIR = (
    VLM_ROOT / "data" / "frames"
)

SEGMENT_FRAME_DIR = (
    VLM_ROOT / "data" / "frames_segments"
)

MANIFEST_DIR = (
    VLM_ROOT / "data" / "manifests"
)

RESULT_DIR = VLM_ROOT / "results"


# ============================================================
# 8. 프레임 전처리 설정
# ============================================================

NUM_FRAMES = 16

# 현재 B2/B3: 전반부 / 후반부 2개 구간
SEGMENTS_PER_VIDEO = 2

OUTPUT_SIZE = (960, 540)

JPEG_QUALITY = 85


# ============================================================
# 9. VLM 모델 설정
# ============================================================

MODEL_ID = (
    "mlx-community/Qwen3-VL-8B-Instruct-4bit"
)

# A: 기본 프롬프트, B: 구조화 프롬프트
PROMPT_BY_EXPERIMENT = {
    "B0": "A",
    "B1": "B",
    "B2": "A",
    "B3": "B",
}


# ============================================================
# 10. 이벤트 유형
# ============================================================

# 모델 최종 출력에서 허용하는 이벤트
EVENT_TYPES = {
    "theft",
    "damage",
    "smoking",
    "abandonment",
}

# 정상행동은 별도 이벤트 유형이 아니라
# {"events": []} 형식으로 표현
