from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

# ==========================================
# 1. 데이터 경로
# ==========================================

BASE_DIR = Path(
    "/Volumes/SSB 010-3362-8464/"
    "생성형AI/WatchOut_dataset"
)

LABEL_DIR = BASE_DIR / "labels"

CLASSES = [
    "damage",
    "smoking",
    "dumping",
    "theft"
]

# ==========================================
# 2. XML 행동 라벨 분석
# ==========================================

for class_name in CLASSES:

    print("\n" + "=" * 70)
    print(f"[{class_name}] 행동 라벨 분석")
    print("=" * 70)

    class_dir = LABEL_DIR / class_name

    xml_files = sorted(class_dir.rglob("*.xml"))

    label_counter = Counter()
    label_frames = defaultdict(list)

    # 유형별 XML 10개 전체 분석
    for xml_path in xml_files:

        tree = ET.parse(xml_path)
        root = tree.getroot()

        # 실제 주석 track만 확인
        for track in root.findall("track"):

            label = track.get("label", "unknown")

            label_counter[label] += 1

            # track 내부의 프레임 정보
            for element in track:

                if element.tag not in ("box", "points", "polygon"):
                    continue

                frame = element.get("frame")

                if frame is None:
                    continue

                # outside=1은 객체가 표시되지 않는 상태
                if element.get("outside", "0") == "1":
                    continue

                label_frames[label].append(int(frame))

    # ======================================
    # 3. 결과 출력
    # ======================================

    print(f"\nXML 파일 수: {len(xml_files)}개")

    print("\n[실제 사용된 라벨 목록]")

    for label, count in label_counter.most_common():

        frames = label_frames[label]

        if frames:
            min_frame = min(frames)
            max_frame = max(frames)

            print(
                f"{label:30s}"
                f" | Track: {count:5d}"
                f" | Frame: {min_frame:4d} ~ {max_frame:4d}"
            )

        else:
            print(
                f"{label:30s}"
                f" | Track: {count:5d}"
                f" | Frame 정보 없음"
            )

print("\n" + "=" * 70)
print("전체 행동 라벨 분석 완료!")
print("=" * 70)