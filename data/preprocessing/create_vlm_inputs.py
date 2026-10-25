from pathlib import Path
from collections import defaultdict
import csv
import json

# ==========================================
# 1. 경로 설정
# ==========================================

BASE_DIR = Path(__file__).resolve().parent / "WatchOut_dataset"

METADATA_PATH = BASE_DIR / "metadata.csv"

FRAMES_CSV = (
    BASE_DIR / "processed" / "frames_metadata.csv"
)

OUTPUT_PATH = (
    BASE_DIR / "processed" / "vlm_inputs_16frames.json"
)

# ==========================================
# 2. 설정
# ==========================================

NUM_FRAMES = 16

# ==========================================
# 3. 전체 프레임 정보 읽기
# ==========================================

frames_by_video = defaultdict(list)

with open(FRAMES_CSV, "r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)

    for row in reader:
        frames_by_video[row["video_id"]].append(row)

# ==========================================
# 4. 프레임 균등 샘플링
# ==========================================

def sample_frames(frames, n=16):

    frames = sorted(
        frames,
        key=lambda x: int(x["frame_index"])
    )

    if len(frames) < n:
        raise ValueError("프레임 수가 부족합니다.")

    indices = [
        round(i * (len(frames) - 1) / (n - 1))
        for i in range(n)
    ]

    return [frames[i] for i in indices]

# ==========================================
# 5. VLM 입력 데이터 생성
# ==========================================

vlm_inputs = []

with open(
    METADATA_PATH,
    "r",
    encoding="utf-8-sig"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        video_id = row["video_id"]

        frames = frames_by_video[video_id]

        selected = sample_frames(
            frames,
            NUM_FRAMES
        )

        video_path = Path(row["video_path"])

        frame_paths = [
            Path(frame["frame_path"])
            for frame in selected
        ]

        # 실제 파일 존재 여부 확인
        if not video_path.is_file():
            raise FileNotFoundError(video_path)

        for path in frame_paths:
            if not path.is_file():
                raise FileNotFoundError(path)

        # 프로젝트 데이터셋 기준 상대 경로 저장
        # 다른 서버로 이동할 때 경로 수정 최소화
        item = {
            "video_id": video_id,
            "video_path": str(
                video_path.relative_to(BASE_DIR)
            ),
            "num_frames": len(selected),
            "frames": [
                {
                    "timestamp_sec": float(
                        frame["timestamp_sec"]
                    ),
                    "frame_path": str(
                        path.relative_to(BASE_DIR)
                    )
                }
                for frame, path in zip(
                    selected, frame_paths
                )
            ]
        }

        vlm_inputs.append(item)

        print(
            f"완료: {video_id} "
            f"| {len(selected)}프레임"
        )

# ==========================================
# 6. JSON 저장
# ==========================================

with open(
    OUTPUT_PATH,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        vlm_inputs,
        f,
        ensure_ascii=False,
        indent=2
    )

print("\n" + "=" * 60)
print("VLM 입력 데이터 생성 완료!")
print("=" * 60)

print("영상 수:", len(vlm_inputs))

print(
    "총 선택 프레임:",
    sum(x["num_frames"] for x in vlm_inputs)
)

print("저장 위치:", OUTPUT_PATH)