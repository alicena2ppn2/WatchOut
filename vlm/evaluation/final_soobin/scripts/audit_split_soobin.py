from pathlib import Path
import os

ROOT = Path.cwd()

SSD = Path(
    "/Volumes/SSB 010-3362-8464/생성형AI/"
    "WatchOut_dataset"
)

keywords = [
    "split",
    "manifest",
    "dev80",
    "dev_80",
    "test150",
    "test250",
    "test_250",
    "B0",
    "paired_B4",
    "paired_B5",
    "inference_ready",
    "selected",
    "reviewed",
]

excluded = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "frames",
    "videos",
    "labels",
    "models",
}

extensions = {".csv", ".json", ".jsonl"}

for base in [ROOT, SSD]:

    print(f"\n===== {base} =====")

    if not base.exists():
        print("경로 없음")
        continue

    count = 0

    for folder, dirs, files in os.walk(base):

        dirs[:] = [
            d for d in dirs
            if d not in excluded
        ]

        for name in files:

            path = Path(folder) / name

            if path.suffix.lower() not in extensions:
                continue

            if not any(
                k.lower() in name.lower()
                for k in keywords
            ):
                continue

            print(path)
            count += 1

    print(f"\n발견 파일: {count}개")

print("\n===== 검색 완료 =====")