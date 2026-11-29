"""B2·B3 공통 프레임 추출: 균등 8장 + 변화량 기반 8장 = 영상당 16장.

- XML 사건 구간·행동 정답은 읽지 않는다. 원본 MP4 픽셀만 사용한다.
- B2와 B3는 같은 JPG를 쓴다. 추출은 한 번만 하고, 입력 JSON 하나를 두 실험에 같이 지정한다.
- 기존 데이터·결과는 건드리지 않는다. --out 은 새 폴더여야 한다 (--resume 으로만 이어서 실행).

출력(--out):
    <out>/inputs_B2_B3.json      B2·B3 공통 입력 (run_vlm_batch.py --input)
    <out>/frames/<video_id>/frame_<원본번호6자리>.jpg  16장 (960x540, JPEG 85)
    <out>/selection/<video_id>.json   원본 프레임 번호·시간·선택 이유(uniform/motion/gap_fill)·해시
    <out>/errors.csv, SUMMARY.json, READY.json(오류 0건일 때만)

사용 예 (맥):
    python3 select_frames_b2b3.py --ids-csv dev_ids.csv \
        --video-root <local-video-root> \
        --out "<dataset-root>/b2b3_test1" --limit 1
"""
import argparse
import csv
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

N_UNIFORM = 8
N_TOTAL = 16
SAMPLE_SEC = 0.5          # 변화량 분석 간격
MIN_GAP_SEC = 0.5         # 추가 프레임끼리/균등 프레임과의 최소 간격
DIFF_SIZE = (160, 90)     # 변화량 계산용 축소 크기
SAVE_SIZE = (960, 540)    # 저장 크기 (기존 비교 실험과 동일)
JPEG_QUALITY = 85
VERSION = "uniform8_motion8_v1"


# ── 선택 로직 (순수 함수: 테스트 가능) ─────────────────────────────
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


# ── 영상 처리 ────────────────────────────────────────────────────
def analyze(cap, fps: float):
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
        gray = cv2.cvtColor(cv2.resize(frame, DIFF_SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if prev is not None:
            scores.append((idx, float(cv2.absdiff(gray, prev).mean())))
        prev = gray
    return n, scores, stride


def save_frames(video: Path, indices: list[int], dest: Path) -> list[Path]:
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
                img = cv2.resize(img, SAVE_SIZE, interpolation=cv2.INTER_AREA)
                if not cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]):
                    raise RuntimeError(f"JPG 저장 실패: {p}")
                paths[want[n]] = p
            n += 1
    finally:
        cap.release()
    if any(p is None for p in paths):
        raise RuntimeError("일부 선택 프레임을 읽지 못했습니다")
    return paths


def process_video(video_id: str, video: Path, frames_dir: Path) -> dict:
    import cv2
    cap = cv2.VideoCapture(str(video))
    try:
        if not cap.isOpened():
            raise RuntimeError(f"MP4를 열지 못했습니다: {video}")
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError(f"FPS 오류: {fps}")
        header_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        count, scores, stride = analyze(cap, fps)
    finally:
        cap.release()
    if count < N_TOTAL:
        raise ValueError(f"원본 프레임 {count}장 (16장 미만)")
    chosen, reason, info = select_indices(count, fps, scores)
    tmp = frames_dir.with_name(frames_dir.name + ".tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    paths = save_frames(video, chosen, tmp)
    for p in paths:  # 저장 직후 다시 열어 크기 확인
        img = cv2.imread(str(p))
        if img is None or img.shape[:2] != (SAVE_SIZE[1], SAVE_SIZE[0]):
            raise RuntimeError(f"저장 JPG 검사 실패: {p}")
    tmp.rename(frames_dir)
    frames = []
    for slot, idx in enumerate(chosen):
        p = frames_dir / f"frame_{idx:06d}.jpg"
        frames.append({"frame_id": f"f_{idx:06d}", "slot": slot, "source_frame_index": idx,
                       "timestamp_sec": round(idx / fps, 6), "reason": reason[idx],
                       "file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    return {"video_id": video_id, "source_video": str(video), "fps": fps, "frame_count": count,
            "header_frame_count": header_count, "duration_sec": round(count / fps, 6),
            "analysis_stride_frames": stride, "frames": frames, "selection": info,
            "note": "gap_fill 사용" if info["gap_fill"] else ""}


# ── 입력 / 출력 ──────────────────────────────────────────────────
def read_ids(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or "video_id" not in rows[0]:
        raise ValueError(f"{path}: video_id 열이 필요합니다")
    seen, out = set(), []
    for r in rows:
        vid = (r.get("video_id") or "").strip()
        if vid and vid not in seen:
            seen.add(vid)
            out.append(r)
    return out


def index_videos(root: Path) -> dict[str, list[Path]]:
    found = {}
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.lower().endswith(".mp4") and not name.startswith("._"):
                found.setdefault(Path(name).stem, []).append(Path(dirpath) / name)
    return found


FRAMES_REL = "frames"


def frame_path_str(out: Path, video_id: str, file: str, mac_root: str | None) -> str:
    rel = f"{FRAMES_REL}/{video_id}/{file}"
    if mac_root:
        return mac_root.rstrip("/") + "/" + rel
    return (out / rel).resolve().as_posix()


def build_inputs(records, rows, out, mac_root, with_duration):
    """run_vlm_batch.py 입력: 최상위 리스트, 영상별 video_id·frames[{frame_id, timestamp_sec, frame_path}].
    frame_id = f_ + 원본 프레임 번호 6자리 (기존 균등 16장 입력과 같은 규칙). 시간순.
    duration_sec 는 기본으로 넣지 않는다: 넣으면 프롬프트에 영상 길이 줄이 추가되어 B0·B1과 조건이 달라진다."""
    items = []
    for r in records:
        item = {"video_id": r["video_id"], "class": rows.get(r["video_id"], {}).get("class", ""),
                "num_frames": len(r["frames"]),
                "frames": [{"frame_id": f["frame_id"], "timestamp_sec": f["timestamp_sec"],
                            "frame_path": frame_path_str(out, r["video_id"], f["file"], mac_root)}
                           for f in r["frames"]]}
        if with_duration:
            item["duration_sec"] = r["duration_sec"]
        items.append(item)
    return items


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids-csv", required=True, type=Path, help="video_id 열이 있는 CSV")
    ap.add_argument("--video-root", required=True, type=Path, help="원본 MP4가 들어 있는 폴더 (하위 폴더 포함 검색)")
    ap.add_argument("--out", required=True, type=Path, help="새 출력 폴더")
    ap.add_argument("--mac-root", help="JSON에 쓸 출력 폴더의 맥 절대경로 (다른 PC에서 추출할 때만)")
    ap.add_argument("--limit", type=int, default=0, help="앞에서부터 N개만 (시험용)")
    ap.add_argument("--resume", action="store_true", help="같은 출력 폴더에서 끝난 영상은 건너뛰고 이어서")
    ap.add_argument("--with-duration", action="store_true",
                    help="입력 JSON에 duration_sec 포함 (B0·B1 입력에 있었을 때만)")
    args = ap.parse_args(argv)

    out = args.out.expanduser()
    if out.exists() and not args.resume:
        sys.exit(f"출력 폴더가 이미 있습니다 (기존 결과 보존): {out}\n새 폴더를 지정하거나 --resume 을 붙이세요.")
    rows = read_ids(args.ids_csv)
    if args.limit:
        rows = rows[: args.limit]
    videos = index_videos(args.video_root.expanduser())
    (out / FRAMES_REL).mkdir(parents=True, exist_ok=True)
    trace_dir = out / "selection"
    trace_dir.mkdir(exist_ok=True)
    (out / "READY.json").unlink(missing_ok=True)

    records, errors = [], []
    t0 = time.time()
    for n, row in enumerate(rows, 1):
        vid = row["video_id"].strip()
        trace = trace_dir / f"{vid}.json"
        try:
            if trace.exists() and (out / FRAMES_REL / vid).is_dir():
                rec = json.loads(trace.read_text(encoding="utf-8"))
                status = "건너뜀(완료)"
            else:
                cands = videos.get(vid, [])
                if len(cands) != 1:
                    raise FileNotFoundError(f"MP4 {len(cands)}개 발견: {[str(c) for c in cands][:3]}")
                rec = process_video(vid, cands[0], out / FRAMES_REL / vid)
                trace.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
                status = "완료" + (" (빈 구간 채움 %d장)" % len(rec["selection"]["gap_fill"])
                                  if rec["selection"]["gap_fill"] else "")
            records.append(rec)
            print(f"[{n}/{len(rows)}] {vid} {status}", flush=True)
        except Exception as e:  # noqa: BLE001 — 영상 하나 실패해도 나머지 진행, 목록에 기록
            errors.append({"video_id": vid, "error": f"{type(e).__name__}: {e}"})
            print(f"[{n}/{len(rows)}] {vid} 오류: {e}", flush=True)

    by_id = {r["video_id"].strip(): r for r in rows}
    (out / "inputs_B2_B3.json").write_text(
        json.dumps(build_inputs(records, by_id, out, args.mac_root, args.with_duration),
                   ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "errors.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["video_id", "error"])
        w.writeheader()
        w.writerows(errors)
    gap_videos = [r["video_id"] for r in records if r["selection"]["gap_fill"]]
    summary = {"version": VERSION, "videos_ok": len(records), "videos_error": len(errors),
               "gap_fill_videos": gap_videos, "xml_or_labels_used": False,
               "save_size": SAVE_SIZE, "jpeg_quality": JPEG_QUALITY,
               "sample_sec": SAMPLE_SEC, "min_gap_sec": MIN_GAP_SEC, "diff_size": DIFF_SIZE,
               "ids_csv": str(args.ids_csv), "elapsed_sec": round(time.time() - t0, 1)}
    (out / "SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if not errors:
        (out / "READY.json").write_text(json.dumps({"status": "ready", "videos": len(records)}), encoding="utf-8")
    print(f"\n성공 {len(records)} / 오류 {len(errors)} / 빈 구간 채움 {len(gap_videos)}개 → {out}")
    print("B2·B3 공통 입력 JSON:", out / "inputs_B2_B3.json")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
