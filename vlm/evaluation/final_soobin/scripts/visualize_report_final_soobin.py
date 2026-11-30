from pathlib import Path
import json

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch


# ==================================================
# 1. 경로 및 데이터 로드
# ==================================================

ROOT = Path(
    "/Users/soobin/Documents/GitHub/WatchOut_Data_VLM"
)

REPORT = ROOT / "evaluation/team250/report_submission"

RESULT = (
    ROOT / "evaluation/team250/results_revised"
    / "WatchOut_ensemble_20261130_162757_xqyni42f"
)

OUT = REPORT / "figures_final"
OUT.mkdir(parents=True, exist_ok=True)

stage = pd.read_csv(
    REPORT / "test250_stage_metrics_soobin.csv"
).set_index("stage")

classes = pd.read_csv(
    REPORT / "test250_class_metrics_soobin.csv"
)

videos = pd.read_csv(
    REPORT / "test250_video_scoring_soobin.csv"
)

with open(
    RESULT / "summary.json",
    encoding="utf-8",
) as f:
    summary = json.load(f)

queue = summary["owner_queue"]
group_eval = queue["evaluation"]

assert len(videos) == 250
assert videos["gt_class"].eq("normal").sum() == 95
assert summary["gt_excluded"] == 0
assert stage["evaluated"].eq(250).all()

NORMAL = 95
ABNORMAL = 155
TOTAL = 250


# ==================================================
# 2. 시각화 스타일
# ==================================================

fonts = {
    f.name
    for f in font_manager.fontManager.ttflist
}

for name in [
    "Apple SD Gothic Neo",
    "AppleGothic",
    "NanumGothic",
    "Noto Sans CJK KR",
    "Malgun Gothic",
]:
    if name in fonts:
        plt.rcParams["font.family"] = name
        print("[FONT]", name)
        break
else:
    print("[WARNING] Korean font not found")

plt.rcParams.update({
    "axes.unicode_minus": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "font.size": 12,
    "axes.titlesize": 17,
    "axes.titleweight": "bold",
    "axes.labelsize": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.spines.bottom": False,
    "axes.axisbelow": True,
    "grid.color": "#E2E8F0",
    "legend.frameon": False,
    "svg.fonttype": "path",
})

NAVY = "#183153"
BLUE = "#3678C8"
TEAL = "#159A9C"
GRAY = "#94A3B8"
DARK = "#475569"
LIGHT_BLUE = "#DCEAF8"
LIGHT_TEAL = "#DDF3F0"
LIGHT_GRAY = "#F1F5F9"
ORANGE = "#D97706"

ORDER = [
    "single_camera",
    "camera_plus_legacy",
    "plus_own_observe",
    "ensemble",
]

EVENTS = [
    "theft",
    "damage",
    "smoking",
    "abandonment",
]

EVENT_NAMES = [
    "절도",
    "기물 파손",
    "흡연",
    "유기·방치",
]


def save(fig, name, note=""):

    if note:
        fig.text(
            0.5, 0.025,
            note,
            ha="center",
            fontsize=9,
            color=DARK,
            linespacing=1.5,
        )

    for ext in ["png", "svg"]:
        path = OUT / f"{name}.{ext}"

        fig.savefig(
            path,
            dpi=300,
            bbox_inches="tight",
            pad_inches=0.25,
            facecolor="white",
        )

        print("[SAVE]", path.name)

    plt.close(fig)


def box(
    ax, x, y, w, h, text,
    color=LIGHT_BLUE,
    edge=BLUE,
):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.012",
        facecolor=color,
        edgecolor=edge,
        linewidth=1.4,
    )

    ax.add_patch(patch)

    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=12,
        linespacing=1.5,
    )


def arrow(ax, start, end, dashed=False):
    ax.annotate(
        "",
        xy=end,
        xytext=start,
        arrowprops={
            "arrowstyle": "-|>",
            "color": DARK,
            "linewidth": 1.4,
            "linestyle": "--" if dashed else "-",
        },
    )


def grouped_chart(
    title,
    labels,
    values1,
    values2,
    legend1,
    legend2,
    ylabel,
    filename,
    note,
    texts1=None,
    texts2=None,
    ymax=100,
):

    fig, ax = plt.subplots(figsize=(10, 6))

    x = np.arange(len(labels))
    width = 0.32

    b1 = ax.bar(
        x - width / 2,
        values1,
        width,
        color=GRAY,
        label=legend1,
    )

    b2 = ax.bar(
        x + width / 2,
        values2,
        width,
        color=BLUE,
        label=legend2,
    )

    for bars, texts in [
        (b1, texts1),
        (b2, texts2),
    ]:
        for i, bar in enumerate(bars):

            value = bar.get_height()

            text = (
                texts[i]
                if texts is not None
                else f"{value:.2f}%"
            )

            ax.annotate(
                text,
                (
                    bar.get_x()
                    + bar.get_width() / 2,
                    value,
                ),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=10,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, ymax)
    ax.set_title(title, pad=20)
    ax.grid(axis="y")

    ax.legend(
        loc="upper left",
        ncol=2,
        fontsize=10,
    )

    fig.subplots_adjust(bottom=0.23)

    save(fig, filename, note)


# ==================================================
# FIG 1. 데이터 분할
# ==================================================

fig, ax = plt.subplots(figsize=(10, 7))

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

ax.set_title(
    "사건 그룹 기반 데이터 분할 및 평가 구조",
    pad=20,
)

box(
    ax, 0.30, 0.81, 0.40, 0.12,
    "전체 데이터셋\n750개 영상 · 317개 사건 그룹",
    LIGHT_GRAY, NAVY,
)

box(
    ax, 0.05, 0.55, 0.40, 0.16,
    "Development Set\n500개 영상 · 206개 그룹\n"
    "이상행동 300 / 정상 200",
)

box(
    ax, 0.55, 0.55, 0.40, 0.16,
    "Test Set\n250개 영상 · 111개 그룹\n"
    "원천 분류: 이상행동 150 / 정상 100",
    LIGHT_TEAL, TEAL,
)

arrow(ax, (0.42, 0.81), (0.25, 0.71))
arrow(ax, (0.58, 0.81), (0.75, 0.71))

ax.text(
    0.5, 0.48,
    "최종 Dev/Test 간 영상 및 사건 그룹 중복 0건",
    ha="center",
    fontweight="bold",
    color=TEAL,
)

box(
    ax, 0.05, 0.26, 0.40, 0.13,
    "개발셋 개선 실험\nB0~B5 · Proxy GT",
)

box(
    ax, 0.55, 0.26, 0.40, 0.13,
    "영상 검토 기반 정답 평가\n"
    "soobin 150 / seojin 100",
    LIGHT_TEAL, TEAL,
)

arrow(ax, (0.25, 0.55), (0.25, 0.39))
arrow(ax, (0.75, 0.55), (0.75, 0.39))

box(
    ax, 0.55, 0.05, 0.40, 0.13,
    "최종 유효 평가 250개\n"
    "이상행동 155 / 정상 95\n"
    "평가 제외 0개",
    LIGHT_TEAL, TEAL,
)

arrow(ax, (0.75, 0.26), (0.75, 0.18))

save(
    fig,
    "fig01_dataset_split",
    "최종 분할 이전 초기 추론의 사전 노출 이력은 "
    "별도 한계로 보고함.",
)


# ==================================================
# FIG 2. 최종 VLM 추론 파이프라인
# ==================================================

fig, ax = plt.subplots(figsize=(11, 9))

ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

ax.set_title(
    "XML 활용 단계와 VLM 추론 파이프라인",
    pad=20,
)

box(
    ax, 0.05, 0.86, 0.40, 0.08,
    "원본 MP4 영상",
    LIGHT_GRAY, NAVY,
)

box(
    ax, 0.57, 0.86, 0.36, 0.08,
    "XML 어노테이션",
    LIGHT_GRAY, GRAY,
)

box(
    ax, 0.05, 0.70, 0.40, 0.10,
    "B2 Hybrid Sampling\n"
    "균등 8장 + 변화량 8장",
)

box(
    ax, 0.57, 0.70, 0.36, 0.10,
    "데이터 선별 및\n정답 라벨 구축 지원",
    LIGHT_GRAY, GRAY,
)

arrow(ax, (0.25, 0.86), (0.25, 0.80))
arrow(ax, (0.75, 0.86), (0.75, 0.80))

box(
    ax, 0.05, 0.55, 0.40, 0.08,
    "시간순 16프레임 입력",
)

arrow(ax, (0.25, 0.70), (0.25, 0.63))

box(
    ax, 0.05, 0.40, 0.40, 0.08,
    "B5 우선 추론\n"
    "Qwen3-VL-8B-Instruct · 4bit",
)

arrow(ax, (0.25, 0.55), (0.25, 0.48))

box(
    ax, 0.05, 0.25, 0.40, 0.08,
    "구체적인 사건 탐지 여부",
    "#FFF4DB", ORANGE,
)

arrow(ax, (0.25, 0.40), (0.25, 0.33))

box(
    ax, 0.57, 0.25, 0.36, 0.08,
    "B4 추가 추론\n동일 프레임 활용",
    "#FFF4DB", ORANGE,
)

arrow(ax, (0.45, 0.29), (0.57, 0.29))
ax.text(0.51, 0.31, "No", ha="center")

box(
    ax, 0.05, 0.08, 0.40, 0.08,
    "JSON 구조 검증\n영상별 최종 판정",
    LIGHT_TEAL, TEAL,
)

arrow(ax, (0.25, 0.25), (0.25, 0.16))
ax.text(0.27, 0.20, "Yes")

ax.plot(
    [0.75, 0.75, 0.25],
    [0.25, 0.19, 0.19],
    color=DARK,
    linewidth=1.4,
)

box(
    ax, 0.57, 0.08, 0.36, 0.08,
    "영상 검토 기반 GT와 비교\n"
    "영상 단위 성능 평가",
    LIGHT_TEAL, TEAL,
)

arrow(ax, (0.45, 0.12), (0.57, 0.12))

ax.plot(
    [0.93, 0.97, 0.97],
    [0.75, 0.75, 0.12],
    linestyle="--",
    color=GRAY,
)

arrow(
    ax,
    (0.97, 0.12),
    (0.93, 0.12),
    dashed=True,
)

save(
    fig,
    "fig02_vlm_pipeline",
    "방법론 개념도. 원본 영상 ID 노출, 일부 균등 샘플링 "
    "예외 및 Engine 동일성 미확인은 본문에 명시.",
)


# ==================================================
# FIG 3. B0~B3 Ablation Study
# ==================================================

grouped_chart(
    title="프레임 샘플링 및 프롬프트 변경 효과",
    labels=["Prompt A", "Prompt D v2"],
    values1=np.array([13, 2]) / 59 * 100,
    values2=np.array([14, 5]) / 59 * 100,
    legend1="Uniform Sampling",
    legend2="Hybrid Sampling",
    ylabel="Alert Recall (%)",
    filename="fig03_ablation_study",
    note=(
        "공통 유효 개발셋 79개 · Proxy GT.\n"
        "이상행동 59개, 정상 20개. "
        "모든 실험에서 정상 오탐 0/20."
    ),
    texts1=[
        "B0\n22.03%\n(13/59)",
        "B1\n3.39%\n(2/59)",
    ],
    texts2=[
        "B2\n23.73%\n(14/59)",
        "B3\n8.47%\n(5/59)",
    ],
    ymax=45,
)


# ==================================================
# FIG 4. 최종 테스트 단계별 성능
# ==================================================

s = stage.loc[ORDER]

grouped_chart(
    title="최종 테스트셋 단계별 이상행동 경보 성능",
    labels=[
        "Single Camera\n(기본 평가)",
        "Camera + Legacy\n(추가 분석)",
        "+ Own Observe\n(추가 분석)",
        "Final Ensemble\n(추가 분석)",
    ],
    values1=s["alert_recall"].values * 100,
    values2=s["alert_f1"].values * 100,
    legend1="Alert Recall",
    legend2="Alert F1",
    ylabel="Score (%)",
    filename="fig04_test250_stage_performance",
    note=(
        "평가 영상 250개 · 이상행동 155개 · 정상 95개.\n"
        "모든 단계에서 정상 오탐 0/95. "
        "다중 카메라 및 Observe 결합은 사후 추가 분석."
    ),
    texts1=[
        f"{r*100:.2f}%\n({tp}/155)"
        for r, tp in zip(
            s["alert_recall"],
            s["alert_TP"],
        )
    ],
    ymax=100,
)


# ==================================================
# FIG 5. 유형별 Recall 및 FPR 비교
# ==================================================

single = (
    classes[
        classes["stage"] == "single_camera"
    ]
    .set_index("event_type")
    .loc[EVENTS]
)

ensemble = (
    classes[
        classes["stage"] == "ensemble"
    ]
    .set_index("event_type")
    .loc[EVENTS]
)

grouped_chart(
    title="단일 카메라와 Ensemble 유형별 재현율 비교",
    labels=EVENT_NAMES,
    values1=single["recall"].values * 100,
    values2=ensemble["recall"].values * 100,
    legend1="Single Camera",
    legend2="Final Ensemble",
    ylabel="Event Type Recall (%)",
    filename="fig05a_event_type_recall",
    note=(
        "영상 단위 사건 유형 일치 기준.\n"
        "Final Ensemble은 테스트 결과 기반 추가 분석."
    ),
    texts1=[
        f"{r*100:.2f}%\n({n})"
        for r, n in zip(
            single["recall"],
            single["recall_count"],
        )
    ],
    texts2=[
        f"{r*100:.2f}%\n({n})"
        for r, n in zip(
            ensemble["recall"],
            ensemble["recall_count"],
        )
    ],
    ymax=100,
)

grouped_chart(
    title="단일 카메라와 Ensemble 유형별 오탐률 비교",
    labels=EVENT_NAMES,
    values1=single["fpr"].values * 100,
    values2=ensemble["fpr"].values * 100,
    legend1="Single Camera",
    legend2="Final Ensemble",
    ylabel="Event Type FPR (%)",
    filename="fig05b_event_type_fpr",
    note=(
        "유형별 FPR = FP / (FP + TN).\n"
        "정상 영상 경보 오탐률 0/95와 구분."
    ),
    texts1=[
        f"{r*100:.2f}%\n({n})"
        for r, n in zip(
            single["fpr"],
            single["fpr_count"],
        )
    ],
    texts2=[
        f"{r*100:.2f}%\n({n})"
        for r, n in zip(
            ensemble["fpr"],
            ensemble["fpr_count"],
        )
    ],
    ymax=10,
)


# ==================================================
# FIG 6. 행동 특화 프롬프트 개선
# ==================================================

grouped_chart(
    title="행동 특화 프롬프트 개선 효과",
    labels=[
        "유기·방치\nB2 → B4",
        "흡연\nB2 → B5",
    ],
    values1=[0, 20],
    values2=[30, 55],
    legend1="B2 Baseline",
    legend2="Improved Prompt",
    ylabel="Event Type Recall (%)",
    filename="fig06_specialized_prompt_improvement",
    note=(
        "B4 비교군 60개 / B5 비교군 40개.\n"
        "각 비교군 정상 오탐 0/20 유지. "
        "두 비교군 간 직접 비교는 아님."
    ),
    texts1=[
        "0%\n(0/20)",
        "20%\n(4/20)",
    ],
    texts2=[
        "30%\n(6/20)",
        "55%\n(11/20)",
    ],
    ymax=100,
)


# ==================================================
# FIG 7. 경보 통합 효과
# ==================================================

alerted = queue["alerted_videos"]
cards = queue["alert_groups"]

reduction = (alerted - cards) / alerted * 100

fig, ax = plt.subplots(figsize=(9, 5.5))

bars = ax.barh(
    [0, 1],
    [alerted, cards],
    color=[GRAY, TEAL],
    height=0.45,
)

ax.set_yticks([0, 1])

ax.set_yticklabels([
    "영상별 경보",
    "사건 그룹 통합 카드",
])

ax.invert_yaxis()
ax.set_xlim(0, alerted * 1.35)
ax.set_xlabel("Number of Alerts")
ax.grid(axis="x")

ax.set_title(
    "동일 사건 그룹 기반 경보 통합 효과",
    pad=20,
)

for bar, val in zip(bars, [alerted, cards]):
    ax.text(
        val + 2,
        bar.get_y() + bar.get_height() / 2,
        f"{val}개",
        va="center",
        fontsize=15,
        fontweight="bold",
    )

ax.text(
    0.97, 0.95,
    f"경보 카드 {reduction:.2f}% 감소",
    transform=ax.transAxes,
    ha="right",
    color=TEAL,
    fontsize=13,
    fontweight="bold",
)

fig.subplots_adjust(bottom=0.23)

save(
    fig,
    "fig07_alert_consolidation",
    "경보 카드 수 감소 효과이며 "
    "실제 업무 시간 또는 인력 감소율은 아님.",
)


# ==================================================
# FIG 8. 전체 사건 유형 분류 성능
# ==================================================

grouped_chart(
    title="단계별 사건 유형 분류 F1-score",
    labels=[
        "Single Camera\n(기본 평가)",
        "Camera + Legacy\n(추가 분석)",
        "+ Own Observe\n(추가 분석)",
        "Final Ensemble\n(추가 분석)",
    ],
    values1=s["type_micro_f1"].values * 100,
    values2=s["type_macro_f1"].values * 100,
    legend1="Event Type Micro-F1",
    legend2="Event Type Macro-F1",
    ylabel="F1-score (%)",
    filename="fig08_event_type_f1",
    note=(
        "영상 단위 4개 이상행동 유형 평가.\n"
        "경보 탐지 Alert F1과 구분하며, "
        "정상 유형은 Event Type Macro-F1에서 제외."
    ),
    ymax=100,
)


# ==================================================
# 9. 최종 결과 출력
# ==================================================

group_tp = group_eval["detected_groups"]
group_pos = group_eval["abnormal_groups"]
group_fp = group_eval["false_alert_groups"]
group_fn = group_pos - group_tp

group_recall = group_tp / group_pos

group_f1 = (
    2 * group_tp
    / (2 * group_tp + group_fp + group_fn)
)

print("\n" + "=" * 60)
print("[FINAL RESULTS]")
print("=" * 60)

print("Total videos:", TOTAL)
print("Abnormal:", ABNORMAL)
print("Normal:", NORMAL)
print("Excluded:", summary["gt_excluded"])

print("\n[GROUP EVALUATION]")

print("Total groups:", queue["groups"])
print("Abnormal groups:", group_pos)
print("Normal groups:", group_eval["normal_groups"])
print("Detected groups:", group_tp)
print(
    "Mixed class groups:",
    group_eval["mixed_class_groups"],
)

print(
    "Incomplete GT groups:",
    group_eval["incomplete_gt_groups"],
)

print(f"Group Recall: {group_recall:.2%}")
print(f"Group F1: {group_f1:.2%}")
print(f"Alert reduction: {reduction:.2f}%")

print("\n[OUTPUT]")
print("PNG:", len(list(OUT.glob("*.png"))))
print("SVG:", len(list(OUT.glob("*.svg"))))
print("Directory:", OUT)

print("\n[SUCCESS] 최종 시각화 생성 완료")