from pathlib import Path
import pandas as pd
import json
import re

ROOT = Path.cwd()

DATA = (
    ROOT / "data/manifests/selection_750"
    / "split_soobin_750_v2"
)

RESULTS = (
    ROOT / "VLM/evaluation/results"
    / "selection_750/split_soobin_750_v2"
)

DEV80 = RESULTS / "experiment_80_soobin"
B4B5 = RESULTS / "B4_B5_results_soobin"


def normalize_id(value):
    value = str(value).strip()
    return re.sub(r"\.mp4$", "", value, flags=re.I)


def event_group(video_id):
    return re.sub(
        r"_C[A-Z]_RGB_.*$",
        "",
        normalize_id(video_id)
    )


def load_csv_ids(path):
    df = pd.read_csv(path, dtype=str)

    if "video_id" not in df.columns:
        raise ValueError(
            f"video_id 열 없음: {path}"
        )

    return set(
        df["video_id"]
        .dropna()
        .map(normalize_id)
    )


def load_jsonl_ids(path):
    ids = set()
    invalid = 0

    with path.open(encoding="utf-8-sig") as f:
        for line in f:

            if not line.strip():
                continue

            try:
                row = json.loads(line)

                if row.get("video_id"):
                    ids.add(
                        normalize_id(row["video_id"])
                    )

            except json.JSONDecodeError:
                invalid += 1

    if invalid:
        print(f"JSON 오류 행: {invalid}개")

    return ids


def get_groups(ids):
    return {event_group(v) for v in ids}


# ==================================================
# 1. 최종 750개 데이터 분할 확인
# ==================================================

print("=" * 80)
print("1. 최종 데이터 분할 검증")
print("=" * 80)

split_path = DATA / "split_manifest_soobin_750.csv"

df = pd.read_csv(split_path, dtype=str)

print("전체 행:", len(df))
print("컬럼:", df.columns.tolist())

df["video_id"] = df["video_id"].map(normalize_id)

print("고유 영상 수:", df["video_id"].nunique())
print("중복 영상 ID:", df["video_id"].duplicated().sum())

df["split"] = (
    df["split"].str.strip().str.lower()
)

df["audit_event_group"] = (
    df["video_id"].map(event_group)
)

print("\nSplit 분포:")
print(df["split"].value_counts())

dev_ids = set(
    df.loc[
        df["split"].isin(["dev", "development"]),
        "video_id"
    ]
)

test_ids = set(
    df.loc[df["split"] == "test", "video_id"]
)

dev_groups = get_groups(dev_ids)
test_groups = get_groups(test_ids)

print("\nDev 영상:", len(dev_ids))
print("Test 영상:", len(test_ids))

print("전체 사건 그룹:",
      df["audit_event_group"].nunique())

print("Dev 사건 그룹:", len(dev_groups))
print("Test 사건 그룹:", len(test_groups))

print("Dev/Test 영상 ID 중복:",
      len(dev_ids & test_ids))

print("Dev/Test 사건 그룹 중복:",
      len(dev_groups & test_groups))

print("영상 ID 그룹 변환 실패:",
      sum(event_group(v) == v for v in df["video_id"]))

print("\n[분할 요약 파일]")

summary_path = (
    ROOT / "VLM/experiments/selection_750"
    / "split_soobin_750_v2"
    / "split_summary_soobin_750.json"
)

if summary_path.exists():
    print(summary_path.read_text(encoding="utf-8"))


# ==================================================
# 2. 실제 최종 추론 영상과 Test 분할 일치 여부
# ==================================================

print("\n" + "=" * 80)
print("2. 실제 Test250 추론 영상 검증")
print("=" * 80)

soobin_final = load_jsonl_ids(
    ROOT / "evaluation/soobin/inputs/final.jsonl"
)

seojin_final = load_jsonl_ids(
    ROOT / "evaluation/seojin/inputs/final.jsonl"
)

actual_test = soobin_final | seojin_final

print("soobin 추론:", len(soobin_final))
print("seojin 추론:", len(seojin_final))

print("팀원 간 중복:",
      len(soobin_final & seojin_final))

print("전체 실제 추론:", len(actual_test))

print("Test Manifest에 있지만 추론되지 않은 영상:",
      len(test_ids - actual_test))

print("추론했지만 Test Manifest에 없는 영상:",
      len(actual_test - test_ids))

print("실제 추론 영상과 Dev 영상 중복:",
      len(actual_test & dev_ids))

print("실제 추론 사건 그룹과 Dev 그룹 중복:",
      len(get_groups(actual_test) & dev_groups))


# ==================================================
# 3. 이전 개발 실험과 최종 Test 중복
# ==================================================

print("\n" + "=" * 80)
print("3. 이전 개발 실험과 최종 Test 중복 검증")
print("=" * 80)

experiments = {

    "Dev80 Manifest":
        DEV80 / "experiment_manifest_soobin_dev80.csv",

    "Dev80 B0 실제 추론":
        DEV80 / "B0_A_soobin_dev80.jsonl",

    "B4 개선 실험":
        B4B5 / "paired_B4_vs_B2_soobin.csv",

    "B5 개선 실험":
        B4B5 / "paired_B5_vs_B2_soobin.csv",

    "Dev80 Ensemble":
        B4B5 / "ensemble_dev80_comparison_soobin.csv",

    "초기 B0-A 450개":
        ROOT / "VLM/evaluation/results/macstudio"
        / "B0_A_soobin_450_merged.jsonl",

    "기존 데이터 선정 350개":
        ROOT / "data/manifests/selection_750"
        / "selected_subin_existing_350.csv",
}

audit_results = []

for name, path in experiments.items():

    print("\n" + "-" * 70)
    print(name)
    print("-" * 70)

    if not path.exists():
        print("파일 없음:", path)
        continue

    if path.suffix == ".csv":
        ids = load_csv_ids(path)
    else:
        ids = load_jsonl_ids(path)

    groups = get_groups(ids)

    overlap_test = ids & actual_test
    overlap_groups = groups & get_groups(actual_test)

    group_overlap_videos = {
        v for v in actual_test
        if event_group(v) in overlap_groups
    }

    result = {
        "experiment": name,
        "total_videos": len(ids),
        "in_final_dev": len(ids & dev_ids),
        "in_final_test": len(overlap_test),
        "test_group_overlap": len(overlap_groups),
        "test_videos_in_overlapping_groups":
            len(group_overlap_videos),
        "outside_final_750":
            len(ids - (dev_ids | test_ids)),
    }

    audit_results.append(result)

    for key, value in result.items():
        print(f"{key}: {value}")

    if overlap_test:
        print("\n중복 영상 ID 예시:")

        for vid in sorted(overlap_test)[:5]:
            print(" ", vid)

    if overlap_groups:
        print("\n중복 사건 그룹 예시:")

        for group in sorted(overlap_groups)[:5]:
            print(" ", group)


# ==================================================
# 4. 개발셋 Proxy GT 확인
# ==================================================

print("\n" + "=" * 80)
print("4. 개발셋 Proxy GT 확인")
print("=" * 80)

proxy_path = DEV80 / "gt_soobin_dev80_proxy.csv"

if proxy_path.exists():

    proxy = pd.read_csv(proxy_path)

    print("전체 행:", len(proxy))
    print("컬럼:", proxy.columns.tolist())

    print("\n처음 3개 행:")
    print(proxy.head(3).to_string(index=False))

    for col in proxy.columns:

        if proxy[col].nunique() <= 10:

            print(f"\n[{col}]")

            print(
                proxy[col]
                .value_counts(dropna=False)
                .to_string()
            )


# ==================================================
# 5. 최종 검증 결과 요약
# ==================================================

print("\n" + "=" * 80)
print("5. 전체 중복 검증 결과 요약")
print("=" * 80)

result_df = pd.DataFrame(audit_results)

print(result_df.to_string(index=False))

print("\n===== 검증 완료 =====")