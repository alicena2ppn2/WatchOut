
import argparse
import csv
import os
import shutil
import unicodedata
from collections import Counter
from pathlib import Path

from config import (
    PROJECT_ROOT,
    TRAIN_ROOT,
    NORMAL_ROOT,
    WORKER_ID,
    EXISTING_IDS_CSV,
    EXISTING_METADATA_CSV,
    TRAIN_ASSIGNMENTS_CSV,
    MASTER_ASSIGNMENTS_CSV,
    SOURCE_CATEGORIES,
    NORMAL_ASSIGNMENT,
    TRAIN_TARGET_PER_CLASS,
    WORKER_ROOT,
    DATASET_DIR,
    VIDEO_DIR,
    LABEL_DIR,
)

# =========================================================
# 공통 설정
# =========================================================

WORKERS = ("A", "B", "C", "D")

ASSIGNMENT_FIELDS = [
    "video_id",
    "class",
    "source_group",
    "source_split",
    "assigned_to",
    "normal_subtype",
]

METADATA_FIELDS = ASSIGNMENT_FIELDS + [
    "video_path",
    "label_path",
    "frames_dir",
]


def norm(value):
    return unicodedata.normalize(
        "NFC", str(value).strip()
    )


def read_csv(path, required=None):
    if not path.is_file():
        raise FileNotFoundError(
            f"파일이 없습니다: {path}"
        )

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)

        if required:
            missing = set(required) - set(
                reader.fieldnames or []
            )

            if missing:
                raise ValueError(
                    f"{path.name} 필수 열 누락: {missing}"
                )

        return list(reader)


def write_csv(path, rows, fields):
    if path.exists():
        raise FileExistsError(
            f"기존 파일이 있습니다: {path}\n"
            "자동 덮어쓰기는 하지 않습니다."
        )

    path.parent.mkdir(
        parents=True, exist_ok=True
    )

    with path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=fields
        )
        writer.writeheader()
        writer.writerows(rows)


def existing_ids():
    rows = read_csv(
        EXISTING_IDS_CSV,
        required={"video_id"},
    )

    ids = [
        norm(row["video_id"])
        for row in rows
    ]

    if len(ids) != 400 or len(set(ids)) != 400:
        raise ValueError(
            "기존 영상 ID는 중복 없는 400개여야 합니다."
        )

    return set(ids)


# =========================================================
# Training 원본 MP4 / XML 검색
# =========================================================

def find_source_dirs(root, prefix, keyword):
    if not root.is_dir():
        raise FileNotFoundError(
            f"원본 폴더가 없습니다: {root}"
        )

    matches = []

    for current, dirs, _ in os.walk(root):
        folder = Path(current)
        name = norm(folder.name)

        if (
            name.startswith(prefix)
            and keyword in name
        ):
            matches.append(folder)

            # 해당 폴더 안은 파일 검색 단계에서 탐색
            dirs[:] = []

    return sorted(matches)


def collect_files(folders, extension):
    result = {}

    for folder in folders:
        for path in folder.rglob("*"):
            if not path.is_file():
                continue

            if path.suffix.lower() != extension:
                continue

            video_id = norm(path.stem)

            if video_id in result:
                raise ValueError(
                    f"중복 파일 ID: {video_id}\n"
                    f"{result[video_id]}\n"
                    f"{path}"
                )

            result[video_id] = path

    return result


def training_pairs(category):
    keyword = SOURCE_CATEGORIES[category]

    video_dirs = find_source_dirs(
        TRAIN_ROOT, "TS_", keyword
    )

    label_dirs = find_source_dirs(
        TRAIN_ROOT, "TL_", keyword
    )

    if not video_dirs or not label_dirs:
        raise FileNotFoundError(
            f"{category}의 TS/TL 폴더를 찾을 수 없습니다."
        )

    videos = collect_files(
        video_dirs, ".mp4"
    )

    labels = collect_files(
        label_dirs, ".xml"
    )

    ids = sorted(
        set(videos) & set(labels)
    )

    print(
        f"[{category}] MP4 {len(videos)}개 / "
        f"XML {len(labels)}개 / "
        f"매칭 {len(ids)}개"
    )

    return {
        vid: (videos[vid], labels[vid])
        for vid in ids
    }


# =========================================================
# STEP 1. 신규 Training 이상행동 500개 배정
# =========================================================

def prepare_training():
    used_ids = existing_ids()
    rows = []

    if TRAIN_TARGET_PER_CLASS != 125:
        raise ValueError(
            "현재 4인 배정은 유형별 125개를 기준으로 합니다."
        )

    for category_index, category in enumerate(
        SOURCE_CATEGORIES
    ):
        pairs = training_pairs(category)

        available = sorted(
            set(pairs) - used_ids
        )

        if len(available) < 125:
            raise RuntimeError(
                f"{category}: 신규 125개가 필요하지만 "
                f"{len(available)}개만 확보되었습니다."
            )

        chosen = available[:125]

        # 유형별 A 50 / B 50 / C,D 12~13
        c_count = (
            12 if category_index % 2 == 0 else 13
        )
        d_count = 25 - c_count

        workers = (
            ["A"] * 50
            + ["B"] * 50
            + ["C"] * c_count
            + ["D"] * d_count
        )

        for video_id, worker in zip(
            chosen, workers
        ):
            rows.append({
                "video_id": video_id,
                "class": category,
                "source_group": "new_training",
                "source_split": "training",
                "assigned_to": worker,
                "normal_subtype": "",
            })

        used_ids.update(chosen)

    counts = Counter(
        row["assigned_to"]
        for row in rows
    )

    expected = {
        "A": 200,
        "B": 200,
        "C": 50,
        "D": 50,
    }

    if dict(counts) != expected:
        raise ValueError(
            f"Training 배정 오류: {dict(counts)}"
        )

    write_csv(
        TRAIN_ASSIGNMENTS_CSV,
        rows,
        ASSIGNMENT_FIELDS,
    )

    print("\n===== Training 500개 배정 완료 =====")
    print("담당자별:", dict(counts))
    print("배정표:", TRAIN_ASSIGNMENTS_CSV)
    print("정상행동은 A/B가 각자 추가합니다.")


# =========================================================
# STEP 2. Worker별 정상행동 선별
# =========================================================

def normal_selection_path(worker):
    return (
        PROJECT_ROOT
        / f"normal_selections_{worker}.csv"
    )


def select_local_normal(worker, occupied_ids):
    """
    A: comparison 25 + testing 25
    B: selection 25 + return 25

    각자의 NORMAL_ROOT 아래 폴더에서 선별한다.
    """

    if worker not in NORMAL_ASSIGNMENT:
        return [], []

    rows = []
    files_to_copy = []
    used_ids = set(occupied_ids)

    for subtype, target_count in (
        NORMAL_ASSIGNMENT[worker].items()
    ):
        folder = NORMAL_ROOT / subtype

        if not folder.is_dir():
            raise FileNotFoundError(
                f"정상행동 폴더 없음: {folder}"
            )

        videos = collect_files(
            [folder], ".mp4"
        )

        candidates = sorted(
            set(videos) - used_ids
        )

        if len(candidates) < target_count:
            raise RuntimeError(
                f"{worker}/{subtype}: "
                f"{target_count}개 필요, "
                f"{len(candidates)}개 사용 가능"
            )

        selected = candidates[:target_count]

        for video_id in selected:
            rows.append({
                "video_id": video_id,
                "class": "normal",
                "source_group": "new_normal",
                "source_split": "validation",
                "assigned_to": worker,
                "normal_subtype": subtype,
            })

            files_to_copy.append(
                (video_id, videos[video_id])
            )

        used_ids.update(selected)

        print(
            f"[{worker}/{subtype}] "
            f"정상행동 {len(selected)}개 선별"
        )

    if len(rows) != 50:
        raise ValueError(
            f"Worker {worker}: 정상행동 "
            f"50개가 아닌 {len(rows)}개"
        )

    return rows, files_to_copy


# =========================================================
# STEP 3. 기존 400개 통합 (C/D용)
# =========================================================

def normalize_class(value):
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
        "정상": "normal",
        "정상행동": "normal",
    }

    key = norm(value).lower()

    if key not in aliases:
        raise ValueError(
            f"알 수 없는 행동 유형: {value}"
        )

    return aliases[key]


def attach_existing():
    training_rows = read_csv(
        TRAIN_ASSIGNMENTS_CSV,
        ASSIGNMENT_FIELDS,
    )

    if len(training_rows) != 500:
        raise ValueError(
            "Training 배정표는 500행이어야 합니다."
        )

    normal_rows = []

    for worker in ("A", "B"):
        path = normal_selection_path(worker)

        worker_rows = read_csv(
            path, ASSIGNMENT_FIELDS
        )

        if len(worker_rows) != 50:
            raise ValueError(
                f"{path.name}: 50개가 아닙니다."
            )

        if any(
            row["assigned_to"] != worker
            or row["class"] != "normal"
            for row in worker_rows
        ):
            raise ValueError(
                f"{path.name}: 담당자/유형 오류"
            )

        expected_subtypes = NORMAL_ASSIGNMENT[worker]

        subtype_counts = Counter(
            row["normal_subtype"]
            for row in worker_rows
        )

        if dict(subtype_counts) != expected_subtypes:
            raise ValueError(
                f"{worker} 정상행동 유형별 수량 오류: "
                f"{dict(subtype_counts)}"
            )

        normal_rows.extend(worker_rows)

    old_rows = read_csv(
        EXISTING_METADATA_CSV,
        required={"video_id", "class"},
    )

    if len(old_rows) != 400:
        raise ValueError(
            "기존 메타데이터는 400행이어야 합니다."
        )

    old_ids = existing_ids()

    normalized_old = [
        {
            "video_id": norm(row["video_id"]),
            "class": normalize_class(row["class"]),
        }
        for row in old_rows
    ]

    if {
        row["video_id"]
        for row in normalized_old
    } != old_ids:
        raise ValueError(
            "기존 400개 ID와 메타데이터가 다릅니다."
        )

    expected_old_counts = {
        "theft": 75,
        "damage": 75,
        "smoking": 75,
        "dumping": 75,
        "normal": 100,
    }

    old_counts = Counter(
        row["class"]
        for row in normalized_old
    )

    if dict(old_counts) != expected_old_counts:
        raise ValueError(
            f"기존 유형별 수량 오류: {dict(old_counts)}"
        )

    attached = []

    for category_index, category in enumerate(
        SOURCE_CATEGORIES
    ):
        ids = sorted(
            row["video_id"]
            for row in normalized_old
            if row["class"] == category
        )

        # 신규 Training C 12/13개와 합쳐
        # 각 유형별 C/D 50개가 되도록 조정
        c_count = (
            38 if category_index % 2 == 0 else 37
        )

        for index, video_id in enumerate(ids):
            attached.append({
                "video_id": video_id,
                "class": category,
                "source_group": "existing",
                "source_split": "existing_validation",
                "assigned_to": (
                    "C" if index < c_count else "D"
                ),
                "normal_subtype": "",
            })

    old_normal_ids = sorted(
        row["video_id"]
        for row in normalized_old
        if row["class"] == "normal"
    )

    for index, video_id in enumerate(
        old_normal_ids
    ):
        attached.append({
            "video_id": video_id,
            "class": "normal",
            "source_group": "existing",
            "source_split": "existing_validation",
            "assigned_to": (
                "C" if index < 50 else "D"
            ),
            "normal_subtype": "",
        })

    all_rows = (
        training_rows + normal_rows + attached
    )

    ids = [
        norm(row["video_id"])
        for row in all_rows
    ]

    if len(all_rows) != 1000:
        raise ValueError(
            f"전체 수량 오류: {len(all_rows)}"
        )

    if len(set(ids)) != 1000:
        raise ValueError(
            "전체 1,000개에 중복 video_id가 있습니다."
        )

    worker_counts = Counter(
        row["assigned_to"]
        for row in all_rows
    )

    for worker in WORKERS:
        if worker_counts[worker] != 250:
            raise ValueError(
                f"{worker}: "
                f"{worker_counts[worker]}개 배정됨"
            )

        class_counts = Counter(
            row["class"]
            for row in all_rows
            if row["assigned_to"] == worker
        )

        for category in [
            *SOURCE_CATEGORIES, "normal"
        ]:
            if class_counts[category] != 50:
                raise ValueError(
                    f"{worker}/{category}: "
                    f"{class_counts[category]}개"
                )

    write_csv(
        MASTER_ASSIGNMENTS_CSV,
        all_rows,
        ASSIGNMENT_FIELDS,
    )

    print("\n===== 1,000개 통합 완료 =====")
    print("Worker별:", dict(worker_counts))
    print("저장:", MASTER_ASSIGNMENTS_CSV)


# =========================================================
# STEP 4. Worker별 파일 복사
# =========================================================

def safe_copy(source, destination):
    if not source.is_file():
        raise FileNotFoundError(
            f"원본 파일 없음: {source}"
        )

    destination.parent.mkdir(
        parents=True, exist_ok=True
    )

    if destination.exists():
        if (
            destination.stat().st_size
            != source.stat().st_size
        ):
            raise RuntimeError(
                f"기존 파일 크기가 다릅니다: {destination}"
            )
        return

    shutil.copy2(source, destination)


def copy_worker():
    if WORKER_ID in ("A", "B"):
        assignment_file = TRAIN_ASSIGNMENTS_CSV
    else:
        assignment_file = MASTER_ASSIGNMENTS_CSV

    assignment_rows = read_csv(
        assignment_file,
        ASSIGNMENT_FIELDS,
    )

    worker_rows = [
        dict(row)
        for row in assignment_rows
        if row["assigned_to"] == WORKER_ID
    ]

    expected_training = (
        200 if WORKER_ID in ("A", "B") else 50
    )

    actual_training = sum(
        row["source_group"] == "new_training"
        for row in worker_rows
    )

    if actual_training != expected_training:
        raise ValueError(
            f"{WORKER_ID}의 신규 이상행동 배정 수 오류"
        )

    metadata_path = DATASET_DIR / "metadata.csv"

    if metadata_path.exists():
        raise FileExistsError(
            f"metadata.csv가 이미 있습니다: "
            f"{metadata_path}"
        )

    normal_file = normal_selection_path(
        WORKER_ID
    )

    if (
        WORKER_ID in ("A", "B")
        and normal_file.exists()
    ):
        raise FileExistsError(
            f"기존 정상행동 선별표가 있습니다: "
            f"{normal_file}"
        )

    normal_rows = []
    normal_files = []

    if WORKER_ID in ("A", "B"):
        occupied_ids = existing_ids()

        occupied_ids.update(
            norm(row["video_id"])
            for row in assignment_rows
        )

        normal_rows, normal_files = (
            select_local_normal(
                WORKER_ID, occupied_ids
            )
        )

        worker_rows.extend(normal_rows)

    if len(worker_rows) != 250:
        raise ValueError(
            f"{WORKER_ID}: 250개 필요, "
            f"현재 {len(worker_rows)}개"
        )

    # 원본 파일 인덱스를 유형별로 한 번만 생성
    training_cache = {}
    normal_lookup = {
        vid: path
        for vid, path in normal_files
    }

    copy_plan = []
    metadata_rows = []

    for row in worker_rows:
        video_id = norm(row["video_id"])
        category = row["class"]
        group = row["source_group"]

        video_source = None
        label_source = None
        video_dest = None
        label_dest = None

        if group == "new_training":
            if category not in training_cache:
                training_cache[category] = (
                    training_pairs(category)
                )

            pairs = training_cache[category]

            if video_id not in pairs:
                raise FileNotFoundError(
                    f"Training MP4/XML 없음: "
                    f"{category}/{video_id}"
                )

            video_source, label_source = (
                pairs[video_id]
            )

            video_dest = (
                VIDEO_DIR / category
                / f"{video_id}.mp4"
            )

            label_dest = (
                LABEL_DIR / category
                / f"{video_id}.xml"
            )

        elif group == "new_normal":
            if video_id not in normal_lookup:
                raise FileNotFoundError(
                    f"정상행동 MP4 없음: {video_id}"
                )

            video_source = normal_lookup[video_id]

            video_dest = (
                VIDEO_DIR / "normal"
                / f"{video_id}.mp4"
            )

        elif group == "existing":
            # 기존 400개는 JPG 재사용.
            # MP4 복사 없이 metadata에 등록한다.
            pass

        else:
            raise ValueError(
                f"알 수 없는 source_group: {group}"
            )

        copy_plan.append((
            video_source,
            video_dest,
            label_source,
            label_dest,
        ))

        metadata_rows.append({
            **{
                field: row.get(field, "")
                for field in ASSIGNMENT_FIELDS
            },
            "video_path": (
                str(video_dest.resolve())
                if video_dest else ""
            ),
            "label_path": (
                str(label_dest.resolve())
                if label_dest else ""
            ),
            "frames_dir": "",
        })

    # 원본 검색이 끝난 뒤 실제 복사
    for index, plan in enumerate(
        copy_plan, start=1
    ):
        video_src, video_dst, label_src, label_dst = plan

        if video_src is not None:
            safe_copy(video_src, video_dst)

        if label_src is not None:
            safe_copy(label_src, label_dst)

        if index % 25 == 0:
            print(
                f"[{WORKER_ID}] "
                f"{index}/{len(copy_plan)}개 준비 완료",
                flush=True,
            )

    # A/B는 정상행동 50개 목록을 별도 CSV로 저장
    if WORKER_ID in ("A", "B"):
        write_csv(
            normal_file,
            normal_rows,
            ASSIGNMENT_FIELDS,
        )

    write_csv(
        metadata_path,
        metadata_rows,
        METADATA_FIELDS,
    )

    print("\n===== 담당 데이터 준비 완료 =====")
    print("Worker:", WORKER_ID)
    print("총 영상:", len(metadata_rows))
    print(
        "유형별:",
        dict(
            Counter(
                row["class"]
                for row in metadata_rows
            )
        ),
    )
    print("metadata:", metadata_path)

    if WORKER_ID in ("A", "B"):
        print("정상행동 선별표:", normal_file)


# =========================================================
# 실행
# =========================================================

def main():
    parser = argparse.ArgumentParser(
        description="WatchOut! 4인 데이터 배정 및 복사"
    )

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "--prepare",
        action="store_true",
        help="Training 이상행동 500개 배정표 생성",
    )

    group.add_argument(
        "--copy",
        action="store_true",
        help="담당 MP4/XML 및 정상행동 준비",
    )

    group.add_argument(
        "--attach-existing",
        action="store_true",
        help="기존 400개와 통합하여 1000개 배정",
    )

    args = parser.parse_args()

    if args.prepare:
        prepare_training()
    elif args.copy:
        copy_worker()
    elif args.attach_existing:
        attach_existing()


if __name__ == "__main__":
    main()
