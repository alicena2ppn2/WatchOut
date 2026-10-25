from pathlib import Path
import cv2
import csv

# ==========================================
# 1. 기본 경로 설정
# ==========================================

BASE_DIR = Path(
    "/Volumes/SSB 010-3362-8464/"
    "생성형AI/WatchOut_dataset"
)

METADATA_PATH = BASE_DIR / "metadata.csv"
EVENT_PATH = BASE_DIR / "event_frames.csv"

OUTPUT_DIR = BASE_DIR / "processed"
FRAMES_DIR = OUTPUT_DIR / "frames"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ==========================================
# 2. 전처리 설정
# ==========================================

TARGET_FPS = 1
MAX_WIDTH = 960
JPEG_QUALITY = 85

frame_records = []
video_info = {}

# ==========================================
# 3. 영상 전처리 함수
# ==========================================

def preprocess_video(video_path, class_name, video_id):

    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        raise RuntimeError(
            f"영상을 열 수 없습니다: {video_path}"
        )

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(
        cap.get(cv2.CAP_PROP_FRAME_COUNT)
    )

    if fps <= 0:
        cap.release()
        raise ValueError(f"FPS 오류: {video_path}")

    # 원본 프레임 간격
    frame_interval = max(
        1,
        round(fps / TARGET_FPS)
    )

    save_dir = FRAMES_DIR / class_name / video_id
    save_dir.mkdir(parents=True, exist_ok=True)

    records = []
    frame_idx = 0

    while True:

        ret, frame = cap.read()

        if not ret:
            break

        if frame_idx % frame_interval == 0:

            # 실제 프레임 타임스탬프
            timestamp = frame_idx / fps

            # 원본 비율 유지하면서 크기 축소
            height, width = frame.shape[:2]

            if width > MAX_WIDTH:

                scale = MAX_WIDTH / width

                new_width = MAX_WIDTH
                new_height = round(height * scale)

                frame = cv2.resize(
                    frame,
                    (new_width, new_height),
                    interpolation=cv2.INTER_AREA
                )

            # 프레임 저장
            filename = f"frame_{frame_idx:04d}.jpg"
            output_path = save_dir / filename

            success = cv2.imwrite(
                str(output_path),
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
            )

            if not success:
                cap.release()
                raise RuntimeError(
                    f"프레임 저장 실패: {output_path}"
                )

            records.append({
                "video_id": video_id,
                "class": class_name,
                "frame_index": frame_idx,
                "timestamp_sec": round(timestamp, 3),
                "frame_path": str(output_path)
            })

        frame_idx += 1

    cap.release()

    print(
        f"[{class_name}] {video_id} "
        f"| 원본 {total_frames}프레임 "
        f"| 추출 {len(records)}장"
    )

    return records, fps, total_frames


# ==========================================
# 4. 전체 영상 전처리
# ==========================================

with open(
    METADATA_PATH,
    "r",
    encoding="utf-8-sig"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        video_id = row["video_id"]
        class_name = row["class"]
        video_path = Path(row["video_path"])

        records, fps, total_frames = preprocess_video(
            video_path,
            class_name,
            video_id
        )

        frame_records.extend(records)

        video_info[video_id] = {
            "fps": fps,
            "total_frames": total_frames
        }


# ==========================================
# 5. 프레임 메타데이터 저장
# ==========================================

frames_csv = OUTPUT_DIR / "frames_metadata.csv"

with open(
    frames_csv,
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=[
            "video_id",
            "class",
            "frame_index",
            "timestamp_sec",
            "frame_path"
        ]
    )

    writer.writeheader()
    writer.writerows(frame_records)


# ==========================================
# 6. 이상행동 발생 시간 변환
# ==========================================

event_records = []

with open(
    EVENT_PATH,
    "r",
    encoding="utf-8-sig"
) as f:

    reader = csv.DictReader(f)

    for row in reader:

        video_id = row["video_id"]
        class_name = row["class"]

        fps = video_info[video_id]["fps"]

        starts = [
            int(x)
            for x in row["start_frames"].split(",")
            if x.strip()
        ]

        ends = [
            int(x)
            for x in row["end_frames"].split(",")
            if x.strip()
        ]

        # 시간순으로 정렬
        starts.sort()
        ends.sort()

        # 복수 이벤트의 대응 관계는 아직 검증되지 않음
        needs_review = (
            len(starts) != 1
            or len(ends) != 1
        )

        for i, (start, end) in enumerate(
            zip(starts, ends), 1
        ):

            event_records.append({
                "video_id": video_id,
                "class": class_name,
                "event_index": i,
                "start_frame": start,
                "end_frame": end,
                "start_sec": round(start / fps, 3),
                "end_sec": round(end / fps, 3),
                "needs_review": (
                    needs_review or start >= end
                )
            })

        if len(starts) != len(ends):
            print(
                f"주의: {video_id} "
                "시작·종료 라벨 개수 불일치"
            )


# ==========================================
# 7. 행동 시간 정보 저장
# ==========================================

events_csv = OUTPUT_DIR / "event_times.csv"

with open(
    events_csv,
    "w",
    newline="",
    encoding="utf-8-sig"
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=[
            "video_id",
            "class",
            "event_index",
            "start_frame",
            "end_frame",
            "start_sec",
            "end_sec",
            "needs_review"
        ]
    )

    writer.writeheader()
    writer.writerows(event_records)


# ==========================================
# 8. 결과 출력
# ==========================================

print("\n" + "=" * 60)
print("영상 전처리 완료!")
print("=" * 60)

print("처리 영상:", len(video_info))
print("추출 프레임:", len(frame_records))
print("행동 구간 후보:", len(event_records))

print("\n저장 위치:")
print("프레임:", FRAMES_DIR)
print("프레임 정보:", frames_csv)
print("행동 시간 정보:", events_csv)