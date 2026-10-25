from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET
import cv2
import csv

# ==========================================
# 1. 경로 설정
# ==========================================

BASE_DIR = Path(
    "/Volumes/SSB 010-3362-8464/"
    "생성형AI/WatchOut_dataset"
)

METADATA_PATH = BASE_DIR / "metadata.csv"
OUTPUT_PATH = BASE_DIR / "video_info.csv"

results = []

# ==========================================
# 2. 영상 및 XML 정보 분석
# ==========================================

with open(METADATA_PATH, "r", encoding="utf-8-sig") as f:

    reader = csv.DictReader(f)

    for row in reader:

        video_path = Path(row["video_path"])
        xml_path = Path(row["label_path"])

        # MP4 정보
        cap = cv2.VideoCapture(str(video_path))

        if not cap.isOpened():
            print(f"영상 열기 실패: {video_path}")
            continue

        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(
            cap.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        cap.release()

        duration = total_frames / fps if fps > 0 else 0

        # XML 정보
        root = ET.parse(xml_path).getroot()

        xml_start = root.findtext(
            "./meta/task/start_frame"
        )

        xml_stop = root.findtext(
            "./meta/task/stop_frame"
        )

        # XML 프레임 번호가 원본 영상과 일치하는지 검사
        if xml_start is not None and xml_stop is not None:
            xml_frame_count = (
                int(xml_stop) - int(xml_start) + 1
            )
            frame_match = (
                abs(total_frames - xml_frame_count) <= 1
            )
        else:
            xml_frame_count = None
            frame_match = False

        results.append({
            "video_id": row["video_id"],
            "class": row["class"],
            "fps": round(fps, 3),
            "total_frames": total_frames,
            "duration_sec": round(duration, 3),
            "width": width,
            "height": height,
            "xml_frame_count": xml_frame_count,
            "frame_count_match": frame_match
        })

# ==========================================
# 3. CSV 저장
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
            "fps",
            "total_frames",
            "duration_sec",
            "width",
            "height",
            "xml_frame_count",
            "frame_count_match"
        ]
    )

    writer.writeheader()
    writer.writerows(results)

# ==========================================
# 4. 결과 출력
# ==========================================

print("\n" + "=" * 60)
print("영상 정보 분석 결과")
print("=" * 60)

print(f"분석한 영상: {len(results)}개")

print("\n[행동 유형별 영상 수]")
for class_name, count in Counter(
    r["class"] for r in results
).items():
    print(f"{class_name}: {count}개")

print("\n[FPS 분포]")
for fps, count in sorted(
    Counter(r["fps"] for r in results).items()
):
    print(f"{fps} FPS: {count}개")

print("\n[영상 정보 예시]")
for row in results[:5]:
    print(
        f"{row['class']} | "
        f"{row['fps']} FPS | "
        f"{row['duration_sec']}초 | "
        f"{row['total_frames']}프레임 | "
        f"{row['width']}x{row['height']}"
    )

print("\n[XML 프레임 수 비교]")

matched = sum(
    r["frame_count_match"] for r in results
)

print(f"대략 일치: {matched}개")
print(f"불일치: {len(results) - matched}개")

for row in results:
    if not row["frame_count_match"]:
        print(
            f"확인 필요: {row['video_id']} | "
            f"MP4={row['total_frames']} | "
            f"XML={row['xml_frame_count']}"
        )

print("\n분석 완료!")
print("저장 위치:", OUTPUT_PATH)