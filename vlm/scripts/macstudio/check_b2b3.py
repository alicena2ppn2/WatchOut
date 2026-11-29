"""B2·B3 입력 검사: 16장이 모두 열리는지, 시간순·중복 없는지, 선택 기록·해시와 맞는지.

    python3 check_b2b3.py --out <select_frames_b2b3.py 의 --out 폴더> [--dataset-root <run_vlm_batch.py 에 줄 폴더>]

--dataset-root 를 주면 run_vlm_batch.py 와 같은 규칙으로 경로를 바꿔서 연다
(절대경로가 없으면 'WatchOut_dataset' 뒤의 상대경로를 dataset-root 아래에서 찾음).
"""
import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path


def resolve(original: str, dataset_root: Path | None) -> Path:
    path = Path(original).expanduser()
    if path.is_file() or dataset_root is None:
        return path
    parts = [unicodedata.normalize("NFC", p) for p in path.parts]
    if "WatchOut_dataset" in parts:
        return dataset_root.joinpath(*parts[parts.index("WatchOut_dataset") + 1:])
    if not path.is_absolute():
        return dataset_root / path
    return path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--dataset-root", type=Path)
    args = ap.parse_args(argv)
    out = args.out.expanduser().resolve()
    root = args.dataset_root.expanduser().resolve() if args.dataset_root else None
    items = json.loads((out / "inputs_B2_B3.json").read_text(encoding="utf-8"))
    from PIL import Image
    problems = []
    if not isinstance(items, list):
        problems.append("최상위가 리스트가 아닙니다")
        items = []
    ids = [i["video_id"] for i in items]
    if len(ids) != len(set(ids)):
        problems.append("중복 video_id")
    for item in items:
        vid = item["video_id"]
        frames = item["frames"]
        trace = json.loads((out / "selection" / f"{vid}.json").read_text(encoding="utf-8"))["frames"]
        fids = [f["frame_id"] for f in frames]
        ts = [f["timestamp_sec"] for f in frames]
        if len(frames) != 16 or len(set(fids)) != 16:
            problems.append(f"{vid}: 서로 다른 프레임 16장이 아닙니다")
        if ts != sorted(ts) or len(set(ts)) != len(ts):
            problems.append(f"{vid}: 시간순이 아니거나 같은 시각이 있습니다")
        if fids != [t["frame_id"] for t in trace]:
            problems.append(f"{vid}: 선택 기록과 frame_id 불일치")
        for f, t in zip(frames, trace):
            p = resolve(f["frame_path"], root)
            try:
                with Image.open(p) as im:
                    im.load()
                    if im.size != (960, 540):
                        problems.append(f"{vid}: 크기 {im.size} {p}")
            except Exception as e:  # noqa: BLE001
                problems.append(f"{vid}: 사진 열기 실패 {p}: {e}")
                continue
            if hashlib.sha256(p.read_bytes()).hexdigest() != t["sha256"]:
                problems.append(f"{vid}: 해시 불일치 {p}")
    print(f"검사 영상 {len(items)}개, 사진 {sum(len(i['frames']) for i in items)}장")
    for p in problems[:50]:
        print(" -", p)
    print("통과" if not problems else f"문제 {len(problems)}건")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
