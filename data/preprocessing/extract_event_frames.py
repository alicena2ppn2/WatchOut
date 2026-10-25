from pathlib import Path
import xml.etree.ElementTree as ET
import csv
from collections import Counter

# ==========================================
# 1. 경로 설정
# ==========================================

BASE_DIR = Path(
    "/Volumes/SSB 010-3362-8464/"
    "생성형AI/WatchOut_dataset"
)

METADATA_PATH = BASE_DIR / "metadata.csv"
OUTPUT_PATH = BASE_DIR / "event_frames.csv"

# ==========================================
# 2. 행동별 시작·종료 라벨
# ==========================================

EVENT_LABELS = {
    "damage": {
        "start": "broken_start",
        "end": "broken_end"
    },
    "smoking": {
        "start": "smoke_start",
        "end": "smoke_end"
    },
    "dumping": {
        "start": "abandon_start",
        "end": "abandon_end"
    },
    "theft": {
        "start": "theft_start",
        "end": "theft_end"
    }
}

# ==========================================
# 3. Track에서 프레임 추출
# ==========================================

def get_track_frames(track):

    frames = []

    for element in track:

        if element.tag not in (
            "box", "points", "polygon"
        ):
            continue

        if element.get("outside", "0") == "1":
            continue

        frame = element.get("frame")

        if frame is not None:
            frames.append(int(frame))

    return sorted(set(frames))


# ==========================================
# 4. XML별 행동 프레임 분석
# ==========================================

def extract_event_frames(xml_path, class_name):

    tree = ET.parse(xml_path)
    root = tree.getroot()

    labels = EVENT_LABELS[class_name]

    start_frames = []
    end_frames = []

    for track in root.findall("track"):

        label = track.get("label")
        frames = get_track_frames(track)

        if not frames:
            continue

        # 각 이벤트 Track의 최초 표시 프레임
        event_frame = frames[0]

        if label == labels["start"]:
            start_frames.append(event_frame)

        elif label == labels["end"]:
            end_frames.append(event_frame)

    return (
        sorted(start_frames),
        sorted(end_frames)
    )


# ==========================================
# 5. 전체 40개 XML 분석
# ==========================================

results = []

with open(
    METADATA_PATH,
    "r",
    encoding="utf-8-sig"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        video_id = row["video_id"]
        class_name = row["class"]
        xml_path = Path(row["label_path"])

        starts, ends = extract_event_frames(
            xml_path,
            class_name
        )

        # 시작·종료 후보가 복수이거나 누락된 경우
        # 추가 확인이 필요함
        needs_review = (
            len(starts) != 1
            or len(ends) != 1
            or (
                len(starts) == 1
                and len(ends) == 1
                and starts[0] >= ends[0]
            )
        )

        results.append({
            "video_id": video_id,
            "class": class_name,
            "start_frames": ",".join(map(str, starts)),
            "end_frames": ",".join(map(str, ends)),
            "start_count": len(starts),
            "end_count": len(ends),
            "needs_review": needs_review
        })

        print(f"\n[{class_name}] {video_id}")
        print("Start 후보:", starts)
        print("End 후보:", ends)
        print("검토 필요:", needs_review)


# ==========================================
# 6. CSV 저장
# ==========================================

with open(
    OUTPUT_PATH,
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=[
            "video_id",
            "class",
            "start_frames",
            "end_frames",
            "start_count",
            "end_count",
            "needs_review"
        ]
    )

    writer.writeheader()
    writer.writerows(results)


# ==========================================
# 7. 결과 요약
# ==========================================

print("\n" + "=" * 60)
print("행동 프레임 분석 완료")
print("=" * 60)

print("전체 영상:", len(results))

review_count = sum(
    row["needs_review"] for row in results
)

print("추가 검토 필요:", review_count)

class_counts = Counter(
    row["class"] for row in results
)

for class_name, count in class_counts.items():
    print(f"{class_name}: {count}개")

print("\n저장 위치:", OUTPUT_PATH)