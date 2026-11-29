
# prepare_training_74.py

import argparse
import csv
import json
import os
import shutil
import unicodedata
from collections import Counter
from pathlib import Path

import cv2


TARGETS = {
    "theft": ("절도", 20),
    "damage": ("파손", 20),
    "smoking": ("흡연", 14),
    "dumping": ("유기", 20),
}

SIZE = (960, 540)
JPEG_QUALITY = 85
NUM_FRAMES = 16


def norm(value):
    return unicodedata.normalize("NFC", str(value))


def load_json(path):
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)


def save_json_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")

    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    os.replace(temp, path)


def load_excluded_ids(csv_path, id_column):
    with csv_path.open(
        encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)

        if id_column not in (reader.fieldnames or []):
            raise ValueError(
                f"CSV에 '{id_column}' 컬럼이 없습니다. "
                f"실제 컬럼: {reader.fieldnames}"
            )

        ids = set()

        for row in reader:
            value = (row.get(id_column) or "").strip()

            if value:
                ids.add(norm(Path(value).stem))

    if not ids:
        raise ValueError("서진님 CSV에 영상 ID가 없습니다.")

    return ids


def find_source_folder(root, prefix, keyword):
    matches = [
        p for p in root.rglob("*")
        if p.is_dir()
        and norm(p.name).startswith(prefix)
        and keyword in norm(p.name)
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"{prefix} / {keyword} 원본 폴더 확인 필요: "
            f"{[str(p) for p in matches]}"
        )

    return matches[0]


def collect_files(folder, extension):
    result = {}

    for path in folder.rglob("*"):
        if not path.is_file():
            continue

        if path.suffix.lower() != extension:
            continue

        video_id = norm(path.stem)

        if video_id in result:
            raise RuntimeError(
                f"원본 파일명 중복: {video_id}"
            )

        result[video_id] = path

    return result


def select_videos(source_root, excluded):
    selected = []

    for category, (keyword, target) in TARGETS.items():
        video_dir = find_source_folder(
            source_root, "VS_", keyword
        )
        label_dir = find_source_folder(
            source_root, "VL_", keyword
        )

        videos = collect_files(video_dir, ".mp4")
        labels = collect_files(label_dir, ".xml")

        candidates = sorted(
            (videos.keys() & labels.keys()) - excluded
        )

        print(
            f"[{category}] 중복 제외 후 후보: "
            f"{len(candidates)}개 / 필요: {target}개"
        )

        if len(candidates) < target:
            raise RuntimeError(
                f"{category}: {target - len(candidates)}개 부족"
            )

        for video_id in candidates[:target]:
            selected.append({
                "video_id": video_id,
                "class": category,
                "video_source": videos[video_id],
                "label_source": labels[video_id],
            })

    ids = [x["video_id"] for x in selected]

    if len(selected) != 74 or len(ids) != len(set(ids)):
        raise RuntimeError("74개 선정 검증 실패")

    return selected


def copy_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)

    if dst.exists():
        if dst.stat().st_size != src.stat().st_size:
            raise RuntimeError(
                f"기존 파일 크기 불일치: {dst}"
            )
        return

    temp = dst.with_name(dst.name + ".partial")
    shutil.copy2(src, temp)
    os.replace(temp, dst)


def extract_frames(video_path, frame_dir):
    frame_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        raise RuntimeError(
            f"영상 열기 실패: {video_path}"
        )

    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(
            cap.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        if fps <= 0 or total_frames <= 0:
            raise RuntimeError(
                f"FPS/총 프레임 오류: {video_path.name}"
            )

        duration = total_frames / fps
        records = []
        second = 0

        while True:
            source_frame = round(second * fps)

            if source_frame >= total_frames:
                break

            image_path = (
                frame_dir / f"frame_{second:04d}.jpg"
            )

            if (
                not image_path.is_file()
                or image_path.stat().st_size == 0
            ):
                cap.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    source_frame
                )

                success, frame = cap.read()

                if not success:
                    raise RuntimeError(
                        f"프레임 읽기 실패: "
                        f"{video_path.name}, {second}초"
                    )

                frame = cv2.resize(frame, SIZE)

                success = cv2.imwrite(
                    str(image_path),
                    frame,
                    [
                        cv2.IMWRITE_JPEG_QUALITY,
                        JPEG_QUALITY,
                    ],
                )

                if not success:
                    raise RuntimeError(
                        f"이미지 저장 실패: {image_path}"
                    )

            records.append({
                "frame_index": second,
                "timestamp_sec": round(
                    source_frame / fps, 3
                ),
                "frame_path": str(image_path),
            })

            second += 1

        return records, round(duration, 3)

    finally:
        cap.release()


def make_vlm_input(item, records, duration):
    if len(records) < NUM_FRAMES:
        raise RuntimeError(
            f"16프레임 부족: {item['video_id']}"
        )

    indices = [
        round(
            i * (len(records) - 1)
            / (NUM_FRAMES - 1)
        )
        for i in range(NUM_FRAMES)
    ]

    frames = []

    for idx in indices:
        record = records[idx]

        frames.append({
            "frame_id": (
                f"f_{record['frame_index']:04d}"
            ),
            "timestamp_sec": record["timestamp_sec"],
            "frame_path": record["frame_path"],
        })

    return {
        "video_id": item["video_id"],
        "class": item["class"],
        "dataset_group": "abnormal",
        "source_split": "training",
        "duration_sec": duration,
        "num_frames": NUM_FRAMES,
        "frames": frames,
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--source-root",
        type=Path,
        required=True,
        help="Mac에 복사한 Training 원본 폴더",
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--exclude-csv",
        type=Path,
        required=True,
        help="서진님 500개 영상 목록 CSV",
    )
    parser.add_argument(
        "--id-column",
        default="video_id",
    )
    parser.add_argument(
        "--existing-json",
        type=Path,
        required=True,
        help="기존 426개 VLM 입력 JSON",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    source_root = args.source_root.expanduser().resolve()
    dataset_root = args.dataset_root.expanduser().resolve()

    existing = load_json(args.existing_json)
    existing_ids = {
        norm(x["video_id"]) for x in existing
    }

    if len(existing) != 426:
        raise RuntimeError(
            f"기존 영상이 426개가 아닙니다: {len(existing)}"
        )

    seojin_ids = load_excluded_ids(
        args.exclude_csv, args.id_column
    )

    if len(seojin_ids) != 500:
        raise RuntimeError(
            "서진님 CSV의 고유 영상 ID가 "
            f"500개가 아닙니다: {len(seojin_ids)}"
        )

    overlap = existing_ids & seojin_ids

    if overlap:
        raise RuntimeError(
            f"수빈/서진 영상 중복 {len(overlap)}개: "
            f"{sorted(overlap)[:5]}"
        )

    excluded = existing_ids | seojin_ids

    selected = select_videos(
        source_root, excluded
    )

    print("\n=== 신규 Training 선정 ===")
    print("서진님 제외 ID:", len(seojin_ids))
    print("기존 수빈 ID:", len(existing_ids))
    print("신규 선정:", len(selected))
    print(
        "유형별:",
        dict(Counter(x["class"] for x in selected))
    )

    if args.dry_run:
        print(
            "\nDry-run 완료: "
            "파일 복사·전처리는 실행하지 않았습니다."
        )
        return

    output_dir = dataset_root / "training_74"
    output_json = output_dir / "vlm_inputs_74.json"

    # 재실행 시에도 기존에 선정한 74개와
    # 다른 영상이 섞이지 않도록 선정 목록 보존
    selection_path = output_dir / "selection_74.json"
    selected_ids = [x["video_id"] for x in selected]

    if selection_path.exists():
        saved_ids = load_json(selection_path)

        if saved_ids != selected_ids:
            raise RuntimeError(
                "기존 선정 목록과 다릅니다. "
                "원본/CSV를 확인하세요."
            )
    else:
        save_json_atomic(selection_path, selected_ids)

    previous = []

    if output_json.exists():
        previous = load_json(output_json)

    finished = {
        norm(x["video_id"]): x
        for x in previous
    }

    for index, item in enumerate(selected, 1):
        video_id = item["video_id"]
        category = item["class"]

        video_dst = (
            output_dir / "videos"
            / category / f"{video_id}.mp4"
        )
        label_dst = (
            output_dir / "labels"
            / category / f"{video_id}.xml"
        )
        frame_dir = (
            output_dir / "frames"
            / category / video_id
        )

        copy_file(item["video_source"], video_dst)
        copy_file(item["label_source"], label_dst)

        # 재실행 시 저장된 16프레임 확인
        cached = finished.get(norm(video_id))

        if cached:
            frames = cached.get("frames", [])

            if len(frames) == 16 and all(
                Path(f["frame_path"]).is_file()
                and Path(f["frame_path"]).stat().st_size > 0
                for f in frames
            ):
                print(
                    f"[{index}/74] 이미 완료: {video_id}"
                )
                continue

        records, duration = extract_frames(
            video_dst, frame_dir
        )

        result = make_vlm_input(
            item, records, duration
        )

        finished[norm(video_id)] = result

        # 영상 1개 완료 시마다 JSON 저장
        ordered = [
            finished[norm(x["video_id"])]
            for x in selected
            if norm(x["video_id"]) in finished
        ]

        save_json_atomic(output_json, ordered)

        print(
            f"[{index}/74] 완료 | {category} | "
            f"추출 {len(records)}프레임 → "
            f"선정 16프레임",
            flush=True,
        )

    final_data = load_json(output_json)

    counts = Counter(x["class"] for x in final_data)

    if len(final_data) != 74:
        raise RuntimeError("74개 처리 완료되지 않음")

    for category, (_, target) in TARGETS.items():
        if counts[category] != target:
            raise RuntimeError(
                f"{category} 수량 불일치"
            )

    print("\n✅ Training 74개 전처리 완료!")
    print("영상:", len(final_data))
    print("VLM 입력 프레임:", 74 * 16)
    print("결과:", output_json)


if __name__ == "__main__":
    main()
