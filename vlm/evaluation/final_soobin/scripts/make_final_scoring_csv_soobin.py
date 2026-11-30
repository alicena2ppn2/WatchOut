from pathlib import Path
import re

import pandas as pd


# ==================================================
# 1. 경로 설정
# ==================================================

ROOT = Path(
    "/Users/soobin/Documents/GitHub/WatchOut_Data_VLM"
)

SOOBIN_GT = (
    ROOT / "evaluation/soobin/inputs"
    / "GT_test150_soobin_final_with_status.csv"
)

SEOJIN_GT = (
    ROOT / "evaluation/seojin/inputs"
    / "test100_GT.csv"
)

RESULT_DIR = (
    ROOT / "evaluation/team250/results_revised"
    / "WatchOut_ensemble_20261130_162757_xqyni42f"
)

PRED_PATH = RESULT_DIR / "per_video.csv"

OUT = ROOT / "evaluation/team250/report_submission"

OUT.mkdir(parents=True, exist_ok=True)

CLASSES = [
    "theft",
    "damage",
    "smoking",
    "abandonment",
]

STAGES = [
    "single_camera",
    "camera_plus_legacy",
    "plus_own_observe",
    "ensemble",
]

ALIASES = {
    "theft": "theft",
    "절도": "theft",
    "damage": "damage",
    "파손": "damage",
    "smoking": "smoking",
    "흡연": "smoking",
    "dumping": "abandonment",
    "abandonment": "abandonment",
    "유기": "abandonment",
    "normal": "normal",
    "정상": "normal",
}

EMPTY = {
    "",
    "[]",
    "{}",
    "none",
    "null",
    "nan",
    "normal",
    "no_event",
    "no_events",
    "정상",
    "unclear",
    "uncertain",
}


# ==================================================
# 2. 공통 함수
# ==================================================

def read_csv(path):
    if not path.exists():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )

    df.columns = df.columns.str.strip()

    print(f"\n[LOAD] {path.name}")
    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    return df


def load_gt(path, owner, gt_col, expected_count):

    df = read_csv(path)

    assert len(df) == expected_count
    assert df["video_id"].nunique() == expected_count

    status = (
        df["review_status"]
        .str.strip()
        .str.lower()
    )

    assert status.isin(
        ["verified", "reviewed"]
    ).all(), "Unverified GT exists"

    raw = df[gt_col].str.strip().str.lower()

    unknown = set(raw) - set(ALIASES)

    if unknown:
        raise ValueError(
            f"Unknown GT labels: {unknown}"
        )

    result = pd.DataFrame({
        "video_id": df["video_id"].str.strip(),
        "owner": owner,
        "gt_class": raw.map(ALIASES),
        "review_status": status,
    })

    return result


def parse_prediction(value):

    raw = str(value).strip().lower()

    if raw in EMPTY:
        return set()

    tokens = re.split(
        r"[\s,\[\]\{\}\(\)\"'|;]+",
        raw,
    )

    result = set()

    for token in tokens:

        if token in EMPTY:
            continue

        if token not in ALIASES:
            raise ValueError(
                f"Unknown prediction: {value!r}"
            )

        label = ALIASES[token]

        if label in CLASSES:
            result.add(label)

    return result


def div(a, b):
    return a / b if b else 0.0


def f1(tp, fp, fn):
    return div(
        2 * tp,
        2 * tp + fp + fn,
    )


# ==================================================
# 3. GT 250개 통합
# ==================================================

soobin = load_gt(
    SOOBIN_GT,
    "soobin",
    "gt_event_type",
    150,
)

seojin = load_gt(
    SEOJIN_GT,
    "seojin",
    "reviewed_class",
    100,
)

gt = pd.concat(
    [soobin, seojin],
    ignore_index=True,
)

assert len(gt) == 250
assert gt["video_id"].nunique() == 250

expected_gt = {
    "theft": 42,
    "damage": 38,
    "smoking": 37,
    "abandonment": 38,
    "normal": 95,
}

actual_gt = (
    gt["gt_class"]
    .value_counts()
    .to_dict()
)

assert actual_gt == expected_gt, actual_gt

print("\n[FINAL GT DISTRIBUTION]")
print(gt["gt_class"].value_counts())

print("\n[OWNER DISTRIBUTION]")
print(
    pd.crosstab(
        gt["owner"],
        gt["gt_class"],
    )
)


# ==================================================
# 4. 공식 재평가 예측 결과 병합
# ==================================================

pred = read_csv(PRED_PATH)

pred["video_id"] = (
    pred["video_id"].str.strip()
)

assert len(pred) == 250
assert pred["video_id"].nunique() == 250

assert set(gt["video_id"]) == set(
    pred["video_id"]
)

df = gt.merge(
    pred,
    on="video_id",
    how="inner",
    validate="one_to_one",
)

assert len(df) == 250

df["evaluation_included"] = True
df["gt_alert"] = df["gt_class"].isin(CLASSES)

stage_rows = []
class_rows = []

submission_cols = [
    "video_id",
    "owner",
    "gt_class",
    "review_status",
    "evaluation_included",
    "gt_alert",
]

for col in [
    "primary_abstained",
    "context_video_ids",
    "has_observe",
]:
    if col in df.columns:
        submission_cols.append(col)


# ==================================================
# 5. 영상별 채점 및 성능 계산
# ==================================================

for stage in STAGES:

    if stage not in df.columns:
        raise ValueError(
            f"Missing prediction stage: {stage}"
        )

    parsed = df[stage].map(
        parse_prediction
    )

    alert = parsed.map(bool)

    gt_alert = df["gt_alert"]

    tp = int((gt_alert & alert).sum())
    fp = int((~gt_alert & alert).sum())
    fn = int((gt_alert & ~alert).sum())
    tn = int((~gt_alert & ~alert).sum())

    type_hit = pd.Series(
        [
            g in p
            for g, p in zip(
                df["gt_class"],
                parsed,
            )
        ],
        index=df.index,
    )

    strict_correct = pd.Series(
        [
            p == ({g} if g in CLASSES else set())
            for g, p in zip(
                df["gt_class"],
                parsed,
            )
        ],
        index=df.index,
    )

    df[f"{stage}_pred_types"] = parsed.map(
        lambda x: "|".join(sorted(x))
        if x else "normal"
    )

    df[f"{stage}_pred_alert"] = alert

    df[f"{stage}_alert_correct"] = (
        alert == gt_alert
    )

    df[f"{stage}_type_hit"] = (
        type_hit.where(gt_alert, pd.NA)
    )

    df[f"{stage}_strict_correct"] = (
        strict_correct
    )

    df[f"{stage}_outcome"] = [
        "TP" if g and p
        else "FN" if g and not p
        else "FP" if not g and p
        else "TN"
        for g, p in zip(gt_alert, alert)
    ]

    submission_cols.extend([
        f"{stage}_pred_types",
        f"{stage}_pred_alert",
        f"{stage}_alert_correct",
        f"{stage}_type_hit",
        f"{stage}_strict_correct",
        f"{stage}_outcome",
    ])

    total_type_tp = 0
    total_type_fp = 0
    total_type_fn = 0

    macro_f1 = []

    for label in CLASSES:

        actual = df["gt_class"].eq(label)

        predicted = parsed.map(
            lambda p: label in p
        )

        ctp = int(
            (actual & predicted).sum()
        )

        cfp = int(
            (~actual & predicted).sum()
        )

        cfn = int(
            (actual & ~predicted).sum()
        )

        ctn = int(
            (~actual & ~predicted).sum()
        )

        cf1 = f1(ctp, cfp, cfn)

        total_type_tp += ctp
        total_type_fp += cfp
        total_type_fn += cfn

        macro_f1.append(cf1)

        class_rows.append({
            "stage": stage,
            "event_type": label,
            "evaluated": 250,
            "support": ctp + cfn,
            "TP": ctp,
            "FP": cfp,
            "FN": cfn,
            "TN": ctn,
            "precision": div(
                ctp, ctp + cfp
            ),
            "recall": div(
                ctp, ctp + cfn
            ),
            "fpr": div(
                cfp, cfp + ctn
            ),
            "f1": cf1,
            "recall_count": (
                f"{ctp}/{ctp + cfn}"
            ),
            "fpr_count": (
                f"{cfp}/{cfp + ctn}"
            ),
        })

    stage_rows.append({
        "stage": stage,
        "evaluated": 250,
        "excluded": 0,
        "abnormal": 155,
        "normal": 95,
        "alert_TP": tp,
        "alert_FP": fp,
        "alert_FN": fn,
        "alert_TN": tn,
        "alert_precision": div(
            tp, tp + fp
        ),
        "alert_recall": div(
            tp, tp + fn
        ),
        "alert_f1": f1(tp, fp, fn),
        "normal_far": div(
            fp, fp + tn
        ),
        "normal_far_count": (
            f"{fp}/{fp + tn}"
        ),
        "type_TP": total_type_tp,
        "type_FP": total_type_fp,
        "type_FN": total_type_fn,
        "type_micro_precision": div(
            total_type_tp,
            total_type_tp + total_type_fp,
        ),
        "type_micro_recall": div(
            total_type_tp,
            total_type_tp + total_type_fn,
        ),
        "type_micro_f1": f1(
            total_type_tp,
            total_type_fp,
            total_type_fn,
        ),
        "type_macro_f1": (
            sum(macro_f1) / len(CLASSES)
        ),
        "strict_correct": int(
            strict_correct.sum()
        ),
        "strict_accuracy": (
            strict_correct.mean()
        ),
    })


stage_df = pd.DataFrame(stage_rows)
class_df = pd.DataFrame(class_rows)


# ==================================================
# 6. 공식 재평가 결과와 일치하는지 검증
# ==================================================

expected = {
    "single_camera": (
        41, 0, 114, 95,
        35, 6, 120, 130,
    ),
    "camera_plus_legacy": (
        61, 0, 94, 95,
        55, 9, 100, 147,
    ),
    "plus_own_observe": (
        63, 0, 92, 95,
        56, 10, 99, 148,
    ),
    "ensemble": (
        67, 0, 88, 95,
        57, 13, 98, 149,
    ),
}

check_cols = [
    "alert_TP",
    "alert_FP",
    "alert_FN",
    "alert_TN",
    "type_TP",
    "type_FP",
    "type_FN",
    "strict_correct",
]

for _, row in stage_df.iterrows():

    stage = row["stage"]

    actual = tuple(
        int(row[c]) for c in check_cols
    )

    assert actual == expected[stage], (
        f"\nMetric mismatch: {stage}"
        f"\nExpected: {expected[stage]}"
        f"\nActual: {actual}"
    )

    print(f"[PASS] {stage}")


expected_classes = {
    "theft": (2, 12, 40, 196),
    "damage": (24, 0, 14, 212),
    "smoking": (23, 0, 14, 213),
    "abandonment": (8, 1, 30, 211),
}

final_class = class_df[
    class_df["stage"] == "ensemble"
]

for _, row in final_class.iterrows():

    label = row["event_type"]

    actual = tuple(
        int(row[c])
        for c in ["TP", "FP", "FN", "TN"]
    )

    assert actual == expected_classes[label], (
        f"Class metric mismatch: {label}"
        f"\nExpected: {expected_classes[label]}"
        f"\nActual: {actual}"
    )

    print(f"[PASS] Ensemble class: {label}")


# ==================================================
# 7. 보고서 전달용 파일 저장
# ==================================================

video_output = (
    OUT / "test250_video_scoring_soobin.csv"
)

stage_output = (
    OUT / "test250_stage_metrics_soobin.csv"
)

class_output = (
    OUT / "test250_class_metrics_soobin.csv"
)

df[submission_cols].to_csv(
    video_output,
    index=False,
    encoding="utf-8-sig",
)

stage_df.to_csv(
    stage_output,
    index=False,
    encoding="utf-8-sig",
)

class_df.to_csv(
    class_output,
    index=False,
    encoding="utf-8-sig",
)

print("\n[FINAL STAGE METRICS]")

print(
    stage_df[
        [
            "stage",
            "alert_TP",
            "alert_FP",
            "alert_FN",
            "alert_TN",
            "alert_recall",
            "alert_f1",
            "type_micro_f1",
            "type_macro_f1",
            "strict_accuracy",
            "normal_far_count",
        ]
    ].to_string(index=False)
)

print("\n[FINAL ENSEMBLE CLASS METRICS]")

print(
    final_class[
        [
            "event_type",
            "TP",
            "FP",
            "FN",
            "TN",
            "recall_count",
            "recall",
            "fpr_count",
            "fpr",
            "f1",
        ]
    ].to_string(index=False)
)

print("\n" + "=" * 60)
print("[SUCCESS] 보고서용 CSV 생성 완료")
print("=" * 60)

print("전체 평가 영상: 250")
print("이상행동: 155")
print("정상: 95")
print("평가 제외: 0")

for path in [
    video_output,
    stage_output,
    class_output,
]:
    print("[SAVE]", path)