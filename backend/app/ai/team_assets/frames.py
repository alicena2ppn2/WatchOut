"""B2 frame sampling from the WatchOut experiment selector."""
import math
from pathlib import Path

N_UNIFORM = 8

N_TOTAL = 16

SAMPLE_SEC = 0.5

MIN_GAP_SEC = 0.5

DIFF_SIZE = (160, 90)

SAVE_SIZE = (960, 540)

JPEG_QUALITY = 85

def uniform_indices(count: int, n: int) -> list[int]:
    """처음(0)과 끝(count-1)을 포함한 균등 n개."""
    if count < n:
        raise ValueError(f"원본 프레임 {count}장 < {n}장")
    return [round(i * (count - 1) / (n - 1)) for i in range(n)]

def select_indices(count: int, fps: float, scores: list[tuple[int, float]]):
    """균등 8 + 변화량 상위 8 (최소 간격 유지). 부족하면 가장 빈 구간 중앙으로 채움.

    scores: [(원본 프레임 번호, 직전 분석 화면과의 평균 절대 픽셀 차이), ...]
    반환: (시간순 16개 번호, {번호: 선택 이유}, 기록용 정보)
    """
    if count < N_TOTAL:
        raise ValueError(f"원본 프레임 {count}장 < {N_TOTAL}장")
    uniform = uniform_indices(count, N_UNIFORM)
    reason = {i: "uniform" for i in uniform}
    if len(reason) != N_UNIFORM:
        raise ValueError("균등 프레임이 중복되었습니다")
    gap = max(1, round(fps * MIN_GAP_SEC))
    score_of = {}
    for idx, s in sorted(scores, key=lambda x: (-x[1], x[0])):
        if not (0 <= idx < count) or not math.isfinite(s):
            raise ValueError(f"잘못된 변화량 후보: {idx}, {s}")
        if len(reason) == N_TOTAL:
            break
        if all(abs(idx - j) >= gap for j in reason):
            reason[idx] = "motion"
            score_of[idx] = s
    n_motion = len(reason) - N_UNIFORM
    filled = []
    while len(reason) < N_TOTAL:
        ordered = sorted(reason)
        # 가장 긴 빈 구간의 중앙
        a, b = max(zip(ordered, ordered[1:]), key=lambda p: (p[1] - p[0], -p[0]))
        if b - a < 2:
            raise ValueError("채울 수 있는 빈 구간이 없습니다")
        mid = (a + b) // 2
        reason[mid] = "gap_fill"
        filled.append(mid)
    chosen = sorted(reason)
    info = {"uniform8": uniform, "motion": sorted(i for i, r in reason.items() if r == "motion"),
            "gap_fill": sorted(filled), "motion_found": n_motion, "min_gap_frames": gap,
            "motion_scores": {str(k): round(v, 4) for k, v in score_of.items()}}
    return chosen, reason, info

def analyze(cap, fps: float, interpolation):
    """영상을 처음부터 순서대로 읽으며 약 0.5초마다 변화량 계산. (실제 프레임 수, 점수)"""
    import cv2
    stride = max(1, round(fps * SAMPLE_SEC))
    scores, prev, n = [], None, 0
    while cap.grab():
        idx = n
        n += 1
        if idx % stride:
            continue
        ok, frame = cap.retrieve()
        if not ok:
            raise RuntimeError(f"디코딩 실패 frame={idx}")
        gray = cv2.cvtColor(cv2.resize(frame, DIFF_SIZE, interpolation=interpolation), cv2.COLOR_BGR2GRAY)
        if prev is not None:
            scores.append((idx, float(cv2.absdiff(gray, prev).mean())))
        prev = gray
    return n, scores, stride

def save_frames(video: Path, indices: list[int], dest: Path, interpolation) -> list[Path]:
    """두 번째 순차 읽기로 선택 프레임만 저장 (탐색 오차 방지)."""
    import cv2
    want = {idx: slot for slot, idx in enumerate(indices)}
    paths = [None] * len(indices)
    cap = cv2.VideoCapture(str(video))
    try:
        n = 0
        last = max(indices)
        while n <= last and cap.grab():
            if n in want:
                ok, img = cap.retrieve()
                if not ok:
                    raise RuntimeError(f"선택 프레임 디코딩 실패 frame={n}")
                p = dest / f"frame_{n:06d}.jpg"
                img = cv2.resize(img, SAVE_SIZE, interpolation=interpolation)
                if not cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]):
                    raise RuntimeError(f"JPG 저장 실패: {p}")
                paths[want[n]] = p
            n += 1
    finally:
        cap.release()
    if any(p is None for p in paths):
        raise RuntimeError("일부 선택 프레임을 읽지 못했습니다")
    return paths
