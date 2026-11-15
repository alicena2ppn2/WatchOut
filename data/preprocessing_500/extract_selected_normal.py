
from pathlib import Path
from collections import defaultdict
import argparse
import csv
import shutil
import unicodedata


# ============================================================
# 1. 공통 설정
# ============================================================

SCRIPT_DIR = Path(__file__).resolve().parent

DEFAULT_MANIFEST = (
    SCRIPT_DIR / "normal_selection_manifest.csv"
)

WORKER_CONFIG = {
    "A": {
        "person": "서진",
        "subtype": "comparison",
    },
    "B": {
        "person": "솔은",
        "subtype": "selection",
    },
}

TARGET_COUNT = 25


def normalize(value):
    return unicodedata.normalize("NFC", str(value))


# ============================================================
# 2. CSV에서 담당자 영상 25개 읽기
# ============================================================

def load_manifest(csv_path, worker):

    if not csv_path.is_file():
        raise FileNotFoundError(
            f"CSV 파일 없음: {csv_path}"
        )

    with csv_path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as f:
        reader = csv.DictReader(f)

        required = {
            "worker",
            "subtype",
            "filename",
            "size_bytes",
        }

        if not required.issubset(
            set(reader.fieldnames or [])
        ):
            raise ValueError(
                f"CSV 필수 열 누락: {required}"
            )

        rows = [
            row
            for row in reader
            if row["worker"].strip().upper() == worker
        ]

    if len(rows) != TARGET_COUNT:
        raise ValueError(
            f"Worker {worker}: "
            f"CSV에 {len(rows)}개 존재 "
            f"(25개 필요)"
        )

    expected_subtype = (
        WORKER_CONFIG[worker]["subtype"]
    )

    filenames = set()

    for row in rows:

        subtype = row["subtype"].strip()

        if subtype != expected_subtype:
            raise ValueError(
                f"유형 불일치: {subtype}"
            )

        filename = normalize(
            row["filename"].strip()
        )

        # 경로가 아닌 순수 MP4 파일명만 허용
        if (
            Path(filename).name != filename
            or "/" in filename
            or "\\" in filename
            or filename.startswith(".")
            or not filename.lower().endswith(".mp4")
        ):
            raise ValueError(
                f"잘못된 파일명: {filename}"
            )

        if filename in filenames:
            raise ValueError(
                f"CSV 중복 파일명: {filename}"
            )

        filenames.add(filename)

        try:
            size = int(row["size_bytes"])
        except (ValueError, TypeError):
            raise ValueError(
                f"잘못된 파일 크기: {filename}"
            )

        if size <= 0:
            raise ValueError(
                f"파일 크기가 0 이하: {filename}"
            )

        row["filename"] = filename
        row["size_bytes"] = size

    return rows


# ============================================================
# 3. 원본 폴더에서 MP4 검색
# ============================================================

def index_source_videos(source_dir):

    if not source_dir.is_dir():
        raise FileNotFoundError(
            f"원본 폴더 없음: {source_dir}"
        )

    video_index = defaultdict(list)

    for path in source_dir.rglob("*"):

        if not path.is_file():
            continue

        if path.suffix.lower() != ".mp4":
            continue

        filename = normalize(path.name)

        video_index[filename].append(path)

    print(
        f"원본 MP4 파일: "
        f"{sum(map(len, video_index.values()))}개"
    )

    return video_index


# ============================================================
# 4. CSV와 실제 MP4 대조
# ============================================================

def build_copy_plan(rows, video_index, dest_root):

    plan = []
    subtype = rows[0]["subtype"]

    output_dir = dest_root / subtype

    for row in rows:

        filename = row["filename"]
        expected_size = row["size_bytes"]

        matches = video_index.get(filename, [])

        if len(matches) == 0:
            raise FileNotFoundError(
                f"원본 MP4 없음: {filename}"
            )

        if len(matches) > 1:
            raise RuntimeError(
                f"동일 파일명 MP4가 여러 개 있음: "
                f"{filename}\n"
                + "\n".join(str(p) for p in matches)
            )

        src = matches[0]

        actual_size = src.stat().st_size

        if actual_size != expected_size:
            raise RuntimeError(
                f"파일 크기 불일치: {filename}\n"
                f"CSV: {expected_size} bytes\n"
                f"원본: {actual_size} bytes"
            )

        dst = output_dir / filename

        plan.append((src, dst))

    return plan, output_dir


# ============================================================
# 5. MP4 25개 복사
# ============================================================

def copy_videos(plan, output_dir):

    # 복사 전에 모든 파일 확인
    required_bytes = 0

    for src, dst in plan:

        if dst.exists():
            if (
                dst.stat().st_size
                != src.stat().st_size
            ):
                raise RuntimeError(
                    f"기존 파일 크기 불일치: {dst}"
                )
        else:
            required_bytes += src.stat().st_size

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    free_bytes = shutil.disk_usage(
        output_dir
    ).free

    print(
        f"추가 필요 공간: "
        f"{required_bytes / 1024**3:.2f} GB"
    )
    print(
        f"남은 저장 공간: "
        f"{free_bytes / 1024**3:.2f} GB"
    )

    if free_bytes < required_bytes + 512 * 1024**2:
        raise RuntimeError(
            "저장 공간 부족! "
            "필요 공간 외 512MB 여유가 필요합니다."
        )

    for index, (src, dst) in enumerate(
        plan, start=1
    ):

        if dst.exists():
            print(
                f"[{index}/25] 이미 존재: "
                f"{dst.name}"
            )
            continue

        shutil.copy2(src, dst)

        print(
            f"[{index}/25] 복사 완료: "
            f"{dst.name}",
            flush=True,
        )

    print("\n================================")
    print("정상행동 MP4 25개 준비 완료!")
    print("================================")
    print(f"저장 위치: {output_dir}")


# ============================================================
# 6. 메인 실행
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "CSV에 기록된 정상행동 MP4 25개 추출"
        )
    )

    parser.add_argument(
        "--worker",
        choices=["A", "B"],
        required=True,
        help="A=서진(비교), B=솔은(선택)",
    )

    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="압축 해제한 원본 MP4 폴더",
    )

    parser.add_argument(
        "--dest",
        type=Path,
        required=True,
        help="preprocessing_500/raw_normal 폴더",
    )

    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="선별 목록 CSV 경로",
    )

    args = parser.parse_args()

    worker = args.worker

    print("\nWatchOut! 정상행동 데이터 추출")
    print(
        f"담당자: "
        f"{WORKER_CONFIG[worker]['person']} "
        f"({worker})"
    )

    # 1. CSV 읽기
    rows = load_manifest(
        args.csv,
        worker
    )

    print(f"CSV 선별 목록: {len(rows)}개")

    # 2. 원본 MP4 검색
    video_index = index_source_videos(
        args.source
    )

    # 3. 25개 파일명 및 크기 검증
    plan, output_dir = build_copy_plan(
        rows,
        video_index,
        args.dest,
    )

    print("CSV와 원본 MP4 일치 확인 완료")

    # 4. 복사
    copy_videos(
        plan,
        output_dir,
    )


if __name__ == "__main__":
    main()
