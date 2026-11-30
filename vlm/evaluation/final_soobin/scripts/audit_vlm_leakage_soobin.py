from pathlib import Path

ROOT = Path(
    "/Users/soobin/Documents/GitHub/WatchOut_Data_VLM"
)

keywords = [
    "run_vlm",
    "runner",
    "protocol",
    "engine",
    "select_frames",
    "prompt",
    "validator",
    "validate_vlm",
    "experiment",
    "manifest",
    "split",
]

extensions = {
    ".py",
    ".txt",
    ".md",
    ".yaml",
    ".yml",
}

excluded = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "results_new",
}

found = []

for path in sorted(ROOT.rglob("*")):

    if not path.is_file():
        continue

    if any(part in excluded for part in path.parts):
        continue

    if path.suffix.lower() not in extensions:
        continue

    if any(k in path.name.lower() for k in keywords):
        found.append(path)

print("=" * 80)
print("VLM 데이터 누수 검증 대상 파일")
print("=" * 80)

for i, path in enumerate(found, 1):
    print(f"{i:03d}. {path.relative_to(ROOT)}")

print(f"\n총 {len(found)}개 파일 발견")