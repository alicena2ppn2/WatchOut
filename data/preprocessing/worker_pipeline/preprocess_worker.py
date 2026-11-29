
import csv
import json
import shutil
from pathlib import Path

import cv2
import numpy as np

from config import (
    WORKER_ID,
    DATASET_DIR,
    EXISTING_FRAMES_ROOT,
    FRAME_DIR,
    SEGMENT_FRAME_DIR,
    MANIFEST_DIR,
    VLM_ROOT,
    NUM_FRAMES,
    OUTPUT_SIZE,
    JPEG_QUALITY,
    TARGET_VIDEOS_PER_WORKER,
)


def read_metadata():
    path = DATASET_DIR / "metadata.csv"

    if not path.is_file():
        raise FileNotFoundError(
            f"metadata.csv 없음: {path}"
        )

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        rows = list(csv.DictReader(f))

    if len(rows) != TARGET_VIDEOS_PER_WORKER:
        raise ValueError(
            f"{WORKER_ID}: 250개 필요, 현재 {len(rows)}개"
        )

    return rows


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2,
        )


def relative_frame(path):
    return path.relative_to(VLM_ROOT).as_posix()


def select_indices(start, stop, count=NUM_FRAMES):
    if stop < start:
        raise ValueError("프레임 구간이 올바르지 않습니다.")

    return [
        int(round(x))
        for x in np.linspace(start, stop, count)
    ]


def save_video_frames(
    cap,
    indices,
    output_dir,
):
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = []

    for idx, frame_index in enumerate(indices):
        target = output_dir / f"frame_{idx:04d}.jpg"

        if not target.exists():
            cap.set(
                cv2.CAP_PROP_POS_FRAMES,
                int(frame_index),
            )

            success, frame = cap.read()

            if not success:
                raise RuntimeError(
                    f"프레임 읽기 실패: {frame_index}"
                )

            frame = cv2.resize(
                frame,
                OUTPUT_SIZE,
                interpolation=cv2.INTER_AREA,
            )

            success, encoded = cv2.imencode(
                ".jpg",
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY],
            )

            if not success:
                raise RuntimeError("JPG 인코딩 실패")

            encoded.tofile(str(target))

        paths.append(relative_frame(target))

    return paths


def copy_existing_frames(files, output_dir):
    if len(files) < 1:
        raise ValueError("기존 프레임이 없습니다.")

    indices = select_indices(
        0, len(files) - 1
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    for idx, source_idx in enumerate(indices):
        source = files[source_idx]
        target = output_dir / f"frame_{idx:04d}.jpg"

        if not target.exists():
            shutil.copy2(source, target)

        paths.append(relative_frame(target))

    return paths


def find_existing_frame_dir(video_id, category):
    direct_candidates = [
        EXISTING_FRAMES_ROOT / video_id,
        EXISTING_FRAMES_ROOT / category / video_id,
    ]

    for path in direct_candidates:
        if path.is_dir():
            return path

    matches = [
        path
        for path in EXISTING_FRAMES_ROOT.rglob("*")
        if path.is_dir() and path.name == video_id
    ]

    if len(matches) != 1:
        raise FileNotFoundError(
            f"기존 영상 프레임 폴더 확인 필요: {video_id}\n"
            f"검색 결과: {matches}"
        )

    return matches[0]


def make_record(
    row,
    frames,
    duration_sec=None,
    segment_id=None,
    start_sec=None,
    end_sec=None,
):
    return {
        "worker_id": WORKER_ID,
        "video_id": row["video_id"],
        "class": row["class"],
        "source_group": row["source_group"],
        "source_split": row["source_split"],
        "segment_id": segment_id,
        "start_sec": start_sec,
        "end_sec": end_sec,
        "duration_sec": duration_sec,
        "frames": frames,
    }


def preprocess_video(row):
    video_id = row["video_id"]
    video_path = Path(row["video_path"])

    if not video_path.is_file():
        raise FileNotFoundError(
            f"MP4 없음: {video_path}"
        )

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        raise RuntimeError(
            f"MP4 열기 실패: {video_path}"
        )

    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(
            cap.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        if fps <= 0 or total_frames <= 0:
            raise ValueError(
                f"영상 FPS/프레임 수 오류: {video_id}"
            )

        duration = total_frames / fps

        full_indices = select_indices(
            0, total_frames - 1
        )

        full_frames = save_video_frames(
            cap,
            full_indices,
            FRAME_DIR / video_id,
        )

        full_record = make_record(
            row,
            full_frames,
            duration_sec=duration,
        )

        segments = []

        # 정답 XML을 사용하지 않고
        # 영상의 전반부/후반부로 동일하게 분할
        boundaries = [
            0,
            total_frames // 2,
            total_frames,
        ]

        for segment_idx in range(2):
            start = boundaries[segment_idx]
            stop = boundaries[segment_idx + 1] - 1

            if stop < start:
                stop = start

            seg_id = (
                f"{video_id}__seg{segment_idx:02d}"
            )

            indices = select_indices(start, stop)

            frames = save_video_frames(
                cap,
                indices,
                SEGMENT_FRAME_DIR / seg_id,
            )

            segments.append(
                make_record(
                    row,
                    frames,
                    duration_sec=duration,
                    segment_id=seg_id,
                    start_sec=start / fps,
                    end_sec=(stop + 1) / fps,
                )
            )

        return full_record, segments

    finally:
        cap.release()


def preprocess_existing(row):
    video_id = row["video_id"]
    category = row["class"]

    frame_dir = find_existing_frame_dir(
        video_id, category
    )

    frames = sorted(
        path
        for path in frame_dir.iterdir()
        if path.suffix.lower() in {
            ".jpg", ".jpeg", ".png"
        }
    )

    if not frames:
        raise ValueError(
            f"기존 JPG 없음: {frame_dir}"
        )

    full_frames = copy_existing_frames(
        frames,
        FRAME_DIR / video_id,
    )

    full_record = make_record(
        row,
        full_frames,
    )

    segments = []

    # 기존 1FPS 프레임 등 충분한 원본 프레임이 있을 때
    # 전반부/후반부 16프레임씩 구성
    if len(frames) >= 32:
        middle = len(frames) // 2

        for idx, subset in enumerate(
            [frames[:middle], frames[middle:]]
        ):
            seg_id = (
                f"{video_id}__seg{idx:02d}"
            )

            seg_frames = copy_existing_frames(
                subset,
                SEGMENT_FRAME_DIR / seg_id,
            )

            segments.append(
                make_record(
                    row,
                    seg_frames,
                    segment_id=seg_id,
                )
            )

    else:
        print(
            f"[주의] {video_id}: "
            "기존 프레임이 32장 미만이므로 "
            "B2/B3를 생성하지 않습니다."
        )

    return full_record, segments


def main():
    rows = read_metadata()

    b0 = []
    b1 = []
    b2 = []
    b3 = []

    for idx, row in enumerate(rows, start=1):
        video_id = row["video_id"]

        print(
            f"[{WORKER_ID}] "
            f"{idx}/{len(rows)} {video_id}",
            flush=True,
        )

        if row["source_group"] == "existing":
            full, segments = preprocess_existing(row)
        else:
            full, segments = preprocess_video(row)

        b0.append(full)
        b1.append(dict(full))

        for segment in segments:
            b2.append(segment)
            b3.append(dict(segment))

    save_json(
        MANIFEST_DIR / "inputs_B0.json",
        b0,
    )

    save_json(
        MANIFEST_DIR / "inputs_B1.json",
        b1,
    )

    save_json(
        MANIFEST_DIR / "inputs_B2.json",
        b2,
    )

    save_json(
        MANIFEST_DIR / "inputs_B3.json",
        b3,
    )

    print("\n===== 전처리 완료 =====")
    print("Worker:", WORKER_ID)
    print("B0 영상:", len(b0))
    print("B1 영상:", len(b1))
    print("B2 구간:", len(b2))
    print("B3 구간:", len(b3))
    print("저장 위치:", VLM_ROOT)


if __name__ == "__main__":
    main()
