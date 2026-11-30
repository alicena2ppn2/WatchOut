from pathlib import Path
import pandas as pd
import json
import re
import subprocess
import sys

ROOT = Path.cwd()

OUT = ROOT / "evaluation/team250/initial_B0_disjoint"

# 기존 초기 추론 결과
EARLY = (
    ROOT / "VLM/evaluation/results/macstudio"
    / "B0_A_soobin_450_merged.jsonl"
)

# 최종 추론 결과
FINAL_FILES = [
    ROOT / "evaluation/soobin/inputs/final.jsonl",
    ROOT / "evaluation/seojin/inputs/final.jsonl",
]

# 독립 정답 라벨
GT_FILES = [
    ROOT / "evaluation/soobin/inputs"
    / "GT_test150_soobin_final_with_status.csv",

    ROOT / "evaluation/seojin/inputs/test100_GT.csv",
]

# 기존 보조 추론 결과
OBSERVE = (
    ROOT / "evaluation/seojin/inputs/observe.jsonl"
)

EVALUATOR = ROOT / "evaluation/team250.py"


def normalize_id(value):
    return re.sub(
        r"\.mp4$",
        "",
        str(value).strip(),
        flags=re.I
    )


def event_group(video_id):
    return re.sub(
        r"_C[A-Z]_RGB_.*$",
        "",
        normalize_id(video_id)
    )


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as f:
        return [
            json.loads(line)
            for line in f
            if line.strip()
        ]


def write_jsonl(rows, path):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(
                json.dumps(row, ensure_ascii=False)
                + "\n"
            )


# ==================================================
# 1. 초기 추론 영상 확인
# ==================================================

early_rows = read_jsonl(EARLY)

early_ids = {
    normalize_id(row["video_id"])
    for row in early_rows
}

early_groups = {
    event_group(vid)
    for vid in early_ids
}

assert len(early_ids) == 450

print("=" * 70)
print("1. 초기 B0-A 추론 데이터")
print("=" * 70)

print("고유 영상 수:", len(early_ids))
print("사건 그룹 수:", len(early_groups))


# ==================================================
# 2. 최종 Test250 데이터 불러오기
# ==================================================

final_rows = []

for path in FINAL_FILES:
    final_rows.extend(read_jsonl(path))

final_ids = {
    normalize_id(row["video_id"])
    for row in final_rows
}

assert len(final_rows) == 250
assert len(final_ids) == 250

assert all(
    event_group(vid) != vid
    for vid in early_ids | final_ids
), "사건 그룹 변환 실패"


# ==================================================
# 3. 초기 추론과 사건 그룹이 겹치지 않는 영상 선택
# ==================================================

subset_rows = [
    row for row in final_rows
    if event_group(row["video_id"])
    not in early_groups
]

subset_ids = {
    normalize_id(row["video_id"])
    for row in subset_rows
}

subset_groups = {
    event_group(vid)
    for vid in subset_ids
}

assert len(subset_ids) == 89
assert not (subset_ids & early_ids)
assert not (subset_groups & early_groups)

print("\n" + "=" * 70)
print("2. 초기 B0-A 비중복 부분집합")
print("=" * 70)

print("전체 Test 영상:", len(final_ids))
print("제외된 영상:", len(final_ids - subset_ids))
print("선정된 영상:", len(subset_ids))
print("선정된 사건 그룹:", len(subset_groups))
print("초기 영상 ID 중복:", len(subset_ids & early_ids))
print(
    "초기 사건 그룹 중복:",
    len(subset_groups & early_groups)
)


# ==================================================
# 4. 별도 평가용 입력 파일 생성
# ==================================================

OUT.mkdir(parents=True, exist_ok=True)

INPUT_DIR = OUT / "inputs"
INPUT_DIR.mkdir(exist_ok=True)

final_path = INPUT_DIR / "final_subset89.jsonl"

write_jsonl(subset_rows, final_path)

print("\n[저장 완료]", final_path)


# ==================================================
# 5. 독립 GT 부분집합 생성
# ==================================================

filtered_gt_paths = []
all_gt_ids = set()

print("\n" + "=" * 70)
print("3. 독립 정답 라벨 필터링")
print("=" * 70)

for index, path in enumerate(GT_FILES):

    df = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False
    )

    ids = df["video_id"].map(normalize_id)

    filtered = df.loc[
        ids.isin(subset_ids)
    ].copy()

    owner = "soobin" if index == 0 else "seojin"

    output_path = (
        INPUT_DIR / f"GT_subset_{owner}.csv"
    )

    filtered.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig"
    )

    filtered_gt_paths.append(output_path)

    filtered_ids = set(
        filtered["video_id"].map(normalize_id)
    )

    assert len(filtered) == len(filtered_ids)
    assert not (all_gt_ids & filtered_ids)

    all_gt_ids.update(filtered_ids)

    print(f"\n[{owner}]")
    print("부분집합 영상 수:", len(filtered))
    print("컬럼:", filtered.columns.tolist())

    for column in [
        "gt_event_type",
        "reviewed_class",
        "gt_status",
        "review_status",
        "status",
    ]:
        if column in filtered.columns:
            print(f"\n{column}:")
            print(filtered[column].value_counts())

assert all_gt_ids == subset_ids, (
    "부분집합 추론 영상과 GT 영상 불일치"
)


# ==================================================
# 6. Observe 결과도 동일 부분집합으로 제한
# ==================================================

observe_rows = read_jsonl(OBSERVE)

filtered_observe = [
    row for row in observe_rows
    if normalize_id(row["video_id"]) in subset_ids
]

observe_path = INPUT_DIR / "observe_subset89.jsonl"

write_jsonl(filtered_observe, observe_path)

print("\n" + "=" * 70)
print("4. 보조 추론 적용 범위")
print("=" * 70)

print("기존 Observe 결과:", len(observe_rows))
print("부분집합 Observe 결과:", len(filtered_observe))


# ==================================================
# 7. 영상 목록 및 선정 기준 저장
# ==================================================

manifest = pd.DataFrame([
    {
        "video_id": vid,
        "event_group": event_group(vid),
        "initial_B0_video_overlap": False,
        "initial_B0_group_overlap": False,
    }
    for vid in sorted(subset_ids)
])

manifest.to_csv(
    OUT / "subset89_manifest.csv",
    index=False,
    encoding="utf-8-sig"
)

metadata = {
    "evaluation_name": "initial_B0_group_disjoint_subset",
    "original_test_count": 250,
    "initial_B0_count": 450,
    "subset_count": len(subset_ids),
    "subset_group_count": len(subset_groups),
    "excluded_count": len(final_ids - subset_ids),
    "video_overlap": 0,
    "event_group_overlap": 0,
    "observe_count": len(filtered_observe),
    "new_inference": False,
    "limitation": (
        "Disjoint from the recorded initial B0-A 450 "
        "videos only. Not a fully blind test."
    ),
}

(OUT / "subset_metadata.json").write_text(
    json.dumps(
        metadata,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)


# ==================================================
# 8. 기존 공통 평가 코드 실행
# ==================================================

print("\n" + "=" * 70)
print("5. 부분집합 성능 평가 실행")
print("=" * 70, flush=True)

command = [
    sys.executable,
    str(EVALUATOR),

    "--final",
    str(final_path),

    "--gt",
    *[str(path) for path in filtered_gt_paths],

    "--out",
    str(OUT / "results"),
]

if filtered_observe:
    command.extend([
        "--observe",
        str(observe_path)
    ])

subprocess.run(
    command,
    cwd=ROOT,
    check=True
)

print("\n" + "=" * 70)
print("초기 B0-A 비중복 부분집합 평가 완료")
print("=" * 70)

print("결과 저장 위치:", OUT)