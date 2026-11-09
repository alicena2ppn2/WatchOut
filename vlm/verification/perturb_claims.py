"""환각 검출률 측정용: VLM 결과의 주장을 일부러 틀리게 바꾼 결과 JSONL을 만든다.

    python perturb_claims.py --inputs vlm_inputs_400.json --vlm-results results/vlm_B0.jsonl \\
        --out results/vlm_B0_perturbed.jsonl
    python run_verify.py ... --vlm-results results/vlm_B0_perturbed.jsonl --out results/verify_B0_perturbed.jsonl
    python summarize.py results/verify_B0_perturbed.jsonl     # '환각 검출률'

- 개수가 있는 주장은 개수를 바꾸고(count), 없으면 근거 프레임을 사건 구간 밖의 가장 먼 프레임으로 바꾼다(far_frame).
- 바꾼 주장은 SUPPORTED가 나오면 안 된다. far_frame은 우연히 같은 장면일 수 있어 근사치다.
- 이 파일은 측정 전용이다. 백엔드에 가져오지 않는다 (사건 시간은 원본과 같지만 주장이 틀림).
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from run_verify import load_records  # noqa: E402
from verify_core import ABNORMAL_TYPES, extract_events, parse_json_text, perturb_claim  # noqa: E402


def perturb_record(record: dict, frames: list[dict]) -> dict | None:
    """run_batch 레코드 1줄 -> 주장을 바꾼 레코드 (perturbation: {claim_id: 종류}). 바꿀 사건이 없으면 None."""
    if not extract_events(record):
        return None
    data = parse_json_text(record["raw_text"])
    items = data.get("events", []) if isinstance(data, dict) and set(data) <= {"events"} else data
    items = [items] if isinstance(items, dict) else items
    kinds = {}
    for item in items:
        if not isinstance(item, dict) or item.get("event_type") not in ABNORMAL_TYPES:
            continue
        start = float(item.get("start_sec", item.get("start_time", 0)))
        end = float(item.get("end_sec", item.get("end_time", 0)))
        new_claims = []
        for c in item.get("claims") or []:
            claim = {"claim_id": c.get("claim_id"), "text": c.get("text") or "", "frame_ids": c.get("frame_ids") or []}
            changed = perturb_claim(claim, frames, start, end)
            if changed:
                claim, kind = changed
                kinds[f"{item.get('segment_id')}|{claim['claim_id']}"] = kind
            new_claims.append({**c, "text": claim["text"], "frame_ids": claim["frame_ids"]})
        item["claims"] = new_claims
    if not kinds:
        return None
    return {**record, "raw_text": json.dumps(items, ensure_ascii=False), "perturbation": kinds}


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--inputs", required=True)
    p.add_argument("--vlm-results", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    frames = {i["video_id"]: i.get("frames", []) for i in load_records(args.inputs)}
    written, kinds = 0, {}
    with Path(args.out).open("w", encoding="utf-8") as f:
        for r in load_records(args.vlm_results):
            new = perturb_record(r, frames.get(r.get("video_id"), []))
            if new:
                f.write(json.dumps(new, ensure_ascii=False) + "\n")
                written += 1
                for k in new["perturbation"].values():
                    kinds[k] = kinds.get(k, 0) + 1
    summary = {"records": written, "perturbed_claims": kinds}
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    main()
