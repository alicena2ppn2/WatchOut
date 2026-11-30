from pathlib import Path
import hashlib
import json
import re

ROOT = Path(
    "/Users/soobin/Documents/GitHub/WatchOut_Data_VLM"
)

SETTINGS = ROOT / "evaluation/soobin/inputs/settings.json"

settings = json.loads(
    SETTINGS.read_text(encoding="utf-8")
)

protocol = settings["protocol"]

targets = {
    **protocol["code"],
    **{
        f"prompt_{k}": v
        for k, v in protocol["prompt_sha256"].items()
    }
}

excluded = {
    ".git", ".venv", "venv",
    "__pycache__", "results_new"
}

matches = {key: [] for key in targets}

print("=" * 80)
print("1. 실제 추론에 사용된 코드 및 프롬프트 식별")
print("=" * 80)

for path in ROOT.rglob("*"):

    if not path.is_file():
        continue

    if any(part in excluded for part in path.parts):
        continue

    if path.suffix.lower() not in {".py", ".txt"}:
        continue

    sha = hashlib.sha256(path.read_bytes()).hexdigest()

    for role, expected in targets.items():

        if sha == expected:
            matches[role].append(path)

for role, paths in matches.items():

    print(f"\n[{role}]")
    print("기록된 SHA:", targets[role])

    if paths:
        for path in paths:
            print("SHA 일치:", path.relative_to(ROOT))
    else:
        print("SHA 일치 파일 없음")

print("\n" + "=" * 80)
print("2. XML 및 정답 정보 관련 코드 확인")
print("=" * 80)

pattern = re.compile(
    r"xml|ground_truth|gt_event|gt_class|"
    r"source_class|event_type|event_start|event_end|"
    r"start_frame|stop_frame|candidate|"
    r"video_id|video_path|frame_path|"
    r"prompt|generate\(|messages|"
    r"uniform|motion|change|timestamp|"
    r"abstain|unclear|blind|manifest",
    re.IGNORECASE
)

audit_files = []

# 실제 추론 코드 우선 확인
for paths in matches.values():
    if paths:
        audit_files.append(paths[0])

# 샘플링 및 기존 실험 코드도 확인
extra_files = [
    "VLM/scripts/macstudio/select_frames_b2b3.py",
    "VLM/scripts/macstudio/run_vlm_batch_soobin_B4B5.py",
    "VLM/scripts/macstudio/run_vlm_batch.py",
    "VLM/scripts/macstudio/run_vlm_b2.py",
    "data/preprocessing/make_dev_test_split.py",
]

for name in extra_files:
    path = ROOT / name

    if path.is_file() and path not in audit_files:
        audit_files.append(path)

for path in audit_files:

    print("\n" + "-" * 80)
    print("파일:", path.relative_to(ROOT))
    print("-" * 80)

    lines = path.read_text(
        encoding="utf-8",
        errors="replace"
    ).splitlines()

    selected = set()

    for i, line in enumerate(lines):

        if pattern.search(line):

            for j in range(
                max(0, i - 2),
                min(len(lines), i + 3)
            ):
                selected.add(j)

    for i in sorted(selected):
        print(f"{i + 1:04d}: {lines[i]}")

print("\n" + "=" * 80)
print("3. 최종 추론 설정")
print("=" * 80)

for key in [
    "name",
    "model",
    "frame_mode",
    "model_facing_video_id",
    "max_tokens",
    "other_generation_kwargs",
]:
    print(f"{key}: {protocol.get(key)}")

print("\n검증용 코드 출력 완료")