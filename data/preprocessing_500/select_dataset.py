
import argparse
import csv
import os
import shutil
import unicodedata
from collections import Counter
from pathlib import Path

from config import (
    TRAIN_ROOT,
    NORMAL_ROOT,
    EXISTING_IDS_CSV,
    EXISTING_METADATA_CSV,
    NEW_ASSIGNMENTS_CSV,
    MASTER_ASSIGNMENTS_CSV,
    SOURCE_CATEGORIES,
    TRAIN_TARGET_PER_CLASS,
    NEW_NORMAL_TARGET,
    WORKER_ID,
    TARGET_VIDEOS_PER_WORKER,
    EXISTING_FRAMES_ROOT,
    DATASET_DIR,
    VIDEO_DIR,
    LABEL_DIR,
)


FIELDS = [
    "video_id",
    "class",
    "source_group",
    "source_split",
    "assigned_to",
]

METADATA_FIELDS = FIELDS + [
    "video_path",
    "label_path",
    "frames_dir",
]


def norm(value):
    return unicodedata.normalize("NFC", str(value).strip())


def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f"파일 없음: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    if path.exists():
        raise FileExistsError(
            f"기존 파일을 덮어쓰지 않습니다: {path}"
        )

    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_existing_ids():
    rows = read_csv(EXISTING_IDS_CSV)

    ids = [norm(r["video_id"]) for r in rows]

    if len(ids) != 400 or len(set(ids)) != 400:
        raise ValueError(
            "existing_video_ids_400.csv는 "
            "고유 video_id 400개여야 합니다."
        )

    return set(ids)


def find_source_folders(root, prefix, keyword):
    if not root.is_dir():
        raise FileNotFoundError(f"원본 폴더 없음: {root}")

    matches = []

    for current, dirs, _ in os.walk(root):
        path = Path(current)
        name = norm(path.name)

        if name.startswith(prefix) and keyword in name:
            matches.append(path)
            dirs[:] = []

    return sorted(matches)


def collect_files(folders, extension):
    found = {}

    for folder in folders:
        for path in folder.rglob("*"):
            if not path.is_file():
                continue

            if path.suffix.lower() != extension:
                continue

            vid = norm(path.stem)

            if vid in found:
                raise ValueError(
                    f"중복 파일 ID: {vid}\n"
                    f"{found[vid]}\n{path}"
                )

            found[vid] = path

    return found


def get_training_pairs(category):
    keyword = SOURCE_CATEGORIES[category]

    video_folders = find_source_folders(
        TRAIN_ROOT, "TS_", keyword
    )

    label_folders = find_source_folders(
        TRAIN_ROOT, "TL_", keyword
    )

    if not video_folders or not label_folders:
        raise FileNotFoundError(
            f"{category} Training TS/TL 폴더를 찾지 못했습니다."
        )

    videos = collect_files(video_folders, ".mp4")
    labels = collect_files(label_folders, ".xml")

    common_ids = sorted(set(videos) & set(labels))

    return {
        vid: (videos[vid], labels[vid])
        for vid in common_ids
    }


def get_normal_videos():
    if not NORMAL_ROOT.is_dir():
        raise FileNotFoundError(
            f"정상행동 폴더 없음: {NORMAL_ROOT}"
        )

    paths = list(NORMAL_ROOT.rglob("*"))

    return collect_files(
        [NORMAL_ROOT], ".mp4"
    )


def distribute_training(category, video_ids, category_index):
    # 유형별 125개:
    # A 50개, B 50개, C/D 12~13개씩
    small_c = 12 if category_index % 2 == 0 else 13
    small_d = 13 if category_index % 2 == 0 else 12

    worker_sequence = (
        ["A"] * 50
        + ["B"] * 50
        + ["C"] * small_c
        + ["D"] * small_d
    )

    if len(video_ids) != len(worker_sequence):
        raise ValueError(
            f"{category} 배정 수 오류: {len(video_ids)}"
        )

    return [
        {
            "video_id": vid,
            "class": category,
            "source_group": "new_training",
            "source_split": "training",
            "assigned_to": worker,
        }
        for vid, worker in zip(video_ids, worker_sequence)
    ]


def prepare_new():
    existing_ids = read_existing_ids()
    selected_ids = set()
    rows = []

    for idx, category in enumerate(SOURCE_CATEGORIES):
        pairs = get_training_pairs(category)

        available = sorted(
            set(pairs) - existing_ids - selected_ids
        )

        print(
            f"[{category}] 신규 Training 후보: "
            f"{len(available)}개"
        )

        if len(available) < TRAIN_TARGET_PER_CLASS:
            raise RuntimeError(
                f"{category}: "
                f"{TRAIN_TARGET_PER_CLASS}개를 확보하지 못했습니다."
            )

        chosen = available[:TRAIN_TARGET_PER_CLASS]
        selected_ids.update(chosen)

        rows.extend(
            distribute_training(category, chosen, idx)
        )

    normal_videos = get_normal_videos()

    normal_ids = sorted(
        set(normal_videos) - existing_ids - selected_ids
    )

    print(f"[normal] 신규 후보: {len(normal_ids)}개")

    if len(normal_ids) < NEW_NORMAL_TARGET:
        raise RuntimeError(
            f"신규 정상행동 {NEW_NORMAL_TARGET}개를 "
            "확보하지 못했습니다."
        )

    normal_ids = normal_ids[:NEW_NORMAL_TARGET]
    selected_ids.update(normal_ids)

    for idx, vid in enumerate(normal_ids):
        rows.append({
            "video_id": vid,
            "class": "normal",
            "source_group": "new_normal",
            "source_split": "validation_or_custom",
            "assigned_to": "A" if idx < 50 else "B",
        })

    if len(rows) != 600:
        raise ValueError(f"신규 데이터 수 오류: {len(rows)}")

    counts = Counter(r["assigned_to"] for r in rows)

    expected = {"A": 250, "B": 250, "C": 50, "D": 50}

    if dict(counts) != expected:
        raise ValueError(
            f"Worker 배정 오류: {dict(counts)}"
        )

    write_csv(NEW_ASSIGNMENTS_CSV, rows, FIELDS)

    print("\n===== 신규 600개 배정 완료 =====")
    print("총 영상:", len(rows))
    print("Worker별:", dict(counts))
    print("배정표:", NEW_ASSIGNMENTS_CSV)


def normalize_class(value):
    value = norm(value).lower()

    aliases = {
        "theft": "theft",
        "절도": "theft",
        "damage": "damage",
        "파손": "damage",
        "smoking": "smoking",
        "흡연": "smoking",
        "dumping": "dumping",
        "abandonment": "dumping",
        "유기": "dumping",
        "normal": "normal",
        "normal_behavior": "normal",
        "정상": "normal",
        "정상행동": "normal",
    }

    if value not in aliases:
        raise ValueError(f"알 수 없는 기존 데이터 유형: {value}")

    return aliases[value]


def attach_existing():
    new_rows = read_csv(NEW_ASSIGNMENTS_CSV)
    existing_rows = read_csv(EXISTING_METADATA_CSV)
    expected_ids = read_existing_ids()

    if len(new_rows) != 600:
        raise ValueError("신규 배정표가 600행이 아닙니다.")

    normalized = []

    for row in existing_rows:
        vid = norm(row.get("video_id", ""))
        category = normalize_class(
            row.get("class") or row.get("category") or ""
        )

        normalized.append({
            "video_id": vid,
            "class": category,
        })

    if len(normalized) != 400:
        raise ValueError(
            "기존 데이터 메타데이터는 400행이어야 합니다."
        )

    ids = [r["video_id"] for r in normalized]

    if len(set(ids)) != 400 or set(ids) != expected_ids:
        raise ValueError(
            "기존 metadata의 ID와 "
            "existing_video_ids_400.csv가 다릅니다."
        )

    counts = Counter(r["class"] for r in normalized)

    expected = {
        "theft": 75,
        "damage": 75,
        "smoking": 75,
        "dumping": 75,
        "normal": 100,
    }

    if dict(counts) != expected:
        raise ValueError(
            f"기존 400개 유형별 수량 확인 필요: {dict(counts)}"
        )

    attached = []

    for cat_idx, category in enumerate(SOURCE_CATEGORIES):
        vids = sorted(
            r["video_id"] for r in normalized
            if r["class"] == category
        )

        c_count = 38 if cat_idx % 2 == 0 else 37

        for idx, vid in enumerate(vids):
            attached.append({
                "video_id": vid,
                "class": category,
                "source_group": "existing",
                "source_split": "existing_validation",
                "assigned_to": "C" if idx < c_count else "D",
            })

    normal_ids = sorted(
        r["video_id"] for r in normalized
        if r["class"] == "normal"
    )

    for idx, vid in enumerate(normal_ids):
        attached.append({
            "video_id": vid,
            "class": "normal",
            "source_group": "existing",
            "source_split": "existing_validation",
            "assigned_to": "C" if idx < 50 else "D",
        })

    all_rows = new_rows + attached

    if len(all_rows) != 1000:
        raise ValueError("통합 영상 수가 1,000개가 아닙니다.")

    ids = [norm(r["video_id"]) for r in all_rows]

    if len(set(ids)) != 1000:
        raise ValueError("통합 배정표에 중복 ID가 있습니다.")

    counts = Counter(r["assigned_to"] for r in all_rows)

    if any(counts[w] != 250 for w in "ABCD"):
        raise ValueError(
            f"4인 균등 배정 실패: {dict(counts)}"
        )

    write_csv(MASTER_ASSIGNMENTS_CSV, all_rows, FIELDS)

    print("\n===== 1,000개 통합 배정 완료 =====")
    print("Worker별:", dict(counts))
    print("배정표:", MASTER_ASSIGNMENTS_CSV)


def copy_worker():
    assignment_path = (
        MASTER_ASSIGNMENTS_CSV
        if MASTER_ASSIGNMENTS_CSV.exists()
        else NEW_ASSIGNMENTS_CSV
    )

    rows = read_csv(assignment_path)

    worker_rows = [
        r for r in rows
        if r["assigned_to"] == WORKER_ID
    ]

    if len(worker_rows) != TARGET_VIDEOS_PER_WORKER:
        raise ValueError(
            f"Worker {WORKER_ID}: "
            f"{len(worker_rows)}개 배정됨. "
            "250개가 필요합니다. "
            "C/D는 --attach-existing 실행 후 복사하세요."
        )

    metadata_path = DATASET_DIR / "metadata.csv"

    if metadata_path.exists():
        raise FileExistsError(
            f"기존 metadata.csv가 있습니다: {metadata_path}"
        )

    training_cache = {}
    normal_videos = None
    copy_plan = []

    for row in worker_rows:
        vid = norm(row["video_id"])
        category = row["class"]
        source_group = row["source_group"]

        item = dict(row)

        item.update({
            "video_path": "",
            "label_path": "",
            "frames_dir": "",
        })

        if source_group == "existing":
            # 기존 JPG는 전처리 단계에서 읽음
            copy_plan.append(item)
            continue

        if source_group == "new_training":
            if category not in training_cache:
                training_cache[category] = (
                    get_training_pairs(category)
                )

            pairs = training_cache[category]

            if vid not in pairs:
                raise FileNotFoundError(
                    f"Training MP4/XML 없음: {vid}"
                )

            video_src, label_src = pairs[vid]

            video_dst = VIDEO_DIR / category / f"{vid}.mp4"
            label_dst = LABEL_DIR / category / f"{vid}.xml"

            item["video_path"] = str(video_dst)
            item["label_path"] = str(label_dst)

        elif source_group == "new_normal":
            if normal_videos is None:
                normal_videos = get_normal_videos()

            if vid not in normal_videos:
                raise FileNotFoundError(
                    f"정상행동 MP4 없음: {vid}"
                )

            video_src = normal_videos[vid]
            label_src = None

            video_dst = VIDEO_DIR / "normal" / f"{vid}.mp4"
            label_dst = None

            item["video_path"] = str(video_dst)

        else:
            raise ValueError(
                f"알 수 없는 source_group: {source_group}"
            )

        item["_video_src"] = video_src
        item["_video_dst"] = video_dst
        item["_label_src"] = label_src
        item["_label_dst"] = label_dst

        copy_plan.append(item)

    # 필요한 원본이 모두 있는지 확인한 뒤 복사
    metadata_rows = []

    for idx, item in enumerate(copy_plan, start=1):
        if item["source_group"] != "existing":
            dst = item["_video_dst"]
            dst.parent.mkdir(parents=True, exist_ok=True)

            if not dst.exists():
                shutil.copy2(item["_video_src"], dst)

            if item["_label_src"] is not None:
                label_dst = item["_label_dst"]
                label_dst.parent.mkdir(
                    parents=True, exist_ok=True
                )

                if not label_dst.exists():
                    shutil.copy2(
                        item["_label_src"], label_dst
                    )

        metadata_rows.append({
            key: item.get(key, "")
            for key in METADATA_FIELDS
        })

        if idx % 25 == 0:
            print(
                f"[{WORKER_ID}] "
                f"{idx}/{len(copy_plan)}개 준비"
            )

    write_csv(
        metadata_path,
        metadata_rows,
        METADATA_FIELDS,
    )

    counts = Counter(r["class"] for r in metadata_rows)

    print("\n===== Worker 데이터 준비 완료 =====")
    print("담당자:", WORKER_ID)
    print("총 영상:", len(metadata_rows))
    print("유형별:", dict(counts))
    print("metadata:", metadata_path)


def main():
    parser = argparse.ArgumentParser()

    group = parser.add_mutually_exclusive_group(required=True)

    group.add_argument("--prepare", action="store_true")
    group.add_argument("--attach-existing", action="store_true")
    group.add_argument("--copy", action="store_true")

    args = parser.parse_args()

    if args.prepare:
        prepare_new()
    elif args.attach_existing:
        attach_existing()
    else:
        copy_worker()


if __name__ == "__main__":
    main()
