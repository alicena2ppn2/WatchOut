from pathlib import Path
from collections import defaultdict
import unicodedata
import random
import shutil
import csv
import re

# ==========================================
# 1. 기본 설정
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "WatchOut_dataset"

CLASSES = {
    "08": "damage",
    "10": "smoking",
    "11": "dumping",
    "12": "theft"
}

SAMPLES_PER_CLASS = 10
SEED = 42

rng = random.Random(SEED)


def normalize(text):
    return unicodedata.normalize("NFC", text)


# ==========================================
# 2. 데이터 폴더 찾기
# ==========================================

def find_folder(prefix, code):

    candidates = []

    for folder in BASE_DIR.iterdir():

        if not folder.is_dir():
            continue

        name = normalize(folder.name)

        if re.match(
            rf"^{prefix}_03\..*_{code}\.",
            name
        ):
            candidates.append(folder)

    if len(candidates) != 1:
        raise RuntimeError(
            f"{prefix}, {code} 폴더 확인 필요: {candidates}"
        )

    return candidates[0]


# ==========================================
# 3. 영상과 XML 매칭
# ==========================================

def match_video_label(video_dir, label_dir):

    videos = sorted(
        [
            p for p in video_dir.rglob("*")
            if p.is_file() and p.suffix.lower() == ".mp4"
        ],
        key=lambda p: normalize(p.name)
    )

    labels = {}

    for p in label_dir.rglob("*"):

        if not p.is_file() or p.suffix.lower() != ".xml":
            continue

        key = normalize(p.stem)

        if key in labels:
            raise ValueError(f"중복 XML 파일명: {key}")

        labels[key] = p

    matched = []
    unmatched = []

    for video in videos:

        key = normalize(video.stem)

        if key in labels:
            matched.append((video, labels[key]))
        else:
            unmatched.append(video.name)

    return matched, unmatched


# ==========================================
# 4. 다양한 영상 선별
# ==========================================

def get_group(video_path):

    name = normalize(video_path.stem)

    # 파일명의 BU_ 뒤 코드를 기준으로 그룹화
    match = re.search(r"_BU_([^_]+)", name)

    return match.group(1) if match else "unknown"


def select_diverse_samples(matched, n=10):

    groups = defaultdict(list)

    for video, label in matched:
        groups[get_group(video)].append((video, label))

    for group in groups.values():
        rng.shuffle(group)

    selected = []

    # 그룹별로 번갈아 선택
    while len(selected) < n:

        added = False

        for group_name in sorted(groups):

            if groups[group_name]:
                selected.append(groups[group_name].pop())
                added = True

            if len(selected) == n:
                break

        if not added:
            break

    return selected


# ==========================================
# 5. 파일 복사
# ==========================================

def safe_copy(src, dst):

    dst.parent.mkdir(parents=True, exist_ok=True)

    if dst.exists():

        if dst.stat().st_size != src.stat().st_size:
            raise FileExistsError(
                f"기존 파일 크기 불일치: {dst}"
            )

        return

    shutil.copy2(src, dst)


# ==========================================
# 6. 전체 처리
# ==========================================

metadata = []
all_selected = []

for code, class_name in CLASSES.items():

    print(f"\n{'=' * 50}")
    print(f"[{class_name}] 데이터 처리")
    print("=" * 50)

    video_dir = find_folder("VS", code)
    label_dir = find_folder("VL", code)

    matched, unmatched = match_video_label(
        video_dir,
        label_dir
    )

    print("매칭 성공:", len(matched))
    print("매칭 실패:", len(unmatched))

    if unmatched:
        print("매칭 실패 예시:", unmatched[:5])

    if len(matched) < SAMPLES_PER_CLASS:
        raise ValueError(
            f"{class_name}: 매칭된 영상이 부족합니다."
        )

    selected = select_diverse_samples(
        matched,
        SAMPLES_PER_CLASS
    )

    for video, label in selected:
        all_selected.append((class_name, video, label))


# ==========================================
# 7. 저장 공간 확인
# ==========================================

required_bytes = sum(
    video.stat().st_size + label.stat().st_size
    for _, video, label in all_selected
)

free_bytes = shutil.disk_usage(BASE_DIR).free

print(f"\n필요한 저장 공간: {required_bytes / 1024**3:.2f} GB")
print(f"사용 가능한 공간: {free_bytes / 1024**3:.2f} GB")

if free_bytes < required_bytes + 1024**3:
    raise RuntimeError("저장 공간이 부족합니다.")


# ==========================================
# 8. 선택된 데이터 복사
# ==========================================

for class_name, video, label in all_selected:

    video_dst = (
        OUTPUT_DIR / "videos" / class_name / video.name
    )

    label_dst = (
        OUTPUT_DIR / "labels" / class_name / label.name
    )

    safe_copy(video, video_dst)
    safe_copy(label, label_dst)

    metadata.append({
        "video_id": normalize(video.stem),
        "class": class_name,
        "split": "validation",
        "group": get_group(video),
        "video_path": str(video_dst),
        "label_path": str(label_dst)
    })

    print(f"✅ [{class_name}] {video.name}")


# ==========================================
# 9. CSV 저장
# ==========================================

csv_path = OUTPUT_DIR / "metadata.csv"

with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=[
            "video_id",
            "class",
            "split",
            "group",
            "video_path",
            "label_path"
        ]
    )

    writer.writeheader()
    writer.writerows(metadata)

print("\n" + "=" * 50)
print("데이터 선별 완료!")
print("총 영상 수:", len(metadata))
print("저장 위치:", OUTPUT_DIR)
print("메타데이터:", csv_path)
print("=" * 50)