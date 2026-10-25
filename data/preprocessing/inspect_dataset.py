from pathlib import Path
import unicodedata
import re

# ==========================================
# 1. 데이터 경로
# ==========================================

# inspect_dataset.py와 데이터 폴더들이 같은 위치에 있음
BASE_DIR = Path(__file__).resolve().parent

CLASSES = {
    "08": "파손",
    "10": "흡연",
    "11": "유기",
    "12": "절도"
}

# ==========================================
# 2. 데이터 폴더 검색
# ==========================================

dataset = {}

for folder in BASE_DIR.iterdir():

    if not folder.is_dir():
        continue

    folder_name = unicodedata.normalize(
        "NFC", folder.name
    )

    match = re.match(
        r"^(VS|VL)_03\..*_(08|10|11|12)\.",
        folder_name
    )

    if not match:
        continue

    data_type = match.group(1)
    class_code = match.group(2)

    class_name = CLASSES[class_code]

    files = [
        p for p in folder.rglob("*")
        if p.is_file()
    ]

    if data_type == "VS":

        target_files = [
            p for p in files
            if p.suffix.lower() == ".mp4"
        ]

    else:

        target_files = [
            p for p in files
            if p.suffix.lower() in [".xml", ".json"]
        ]

    dataset[(class_name, data_type)] = target_files


# ==========================================
# 3. 데이터 현황 출력
# ==========================================

print("=" * 60)
print("AI-Hub 데이터셋 분석 결과")
print("=" * 60)

for class_name in CLASSES.values():

    videos = dataset.get(
        (class_name, "VS"), []
    )

    labels = dataset.get(
        (class_name, "VL"), []
    )

    print(f"\n[{class_name}]")

    print(f"영상 개수: {len(videos)}개")
    print(f"라벨 개수: {len(labels)}개")

    if videos:
        print("영상 예시:", videos[0].name)

    if labels:
        print("라벨 예시:", labels[0].name)


# ==========================================
# 4. 전체 데이터 요약
# ==========================================

total_videos = sum(
    len(dataset.get((name, "VS"), []))
    for name in CLASSES.values()
)

total_labels = sum(
    len(dataset.get((name, "VL"), []))
    for name in CLASSES.values()
)

print("\n" + "=" * 60)

print("전체 영상:", total_videos)
print("전체 라벨:", total_labels)

print("=" * 60)