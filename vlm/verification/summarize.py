"""검증 결과 JSONL 요약 — 주장별 판정 분포, 사건 종합(strict vs majority), 환각 검출률.

    python summarize.py results/verify_B0.jsonl
    python summarize.py results/verify_B0_perturbed.jsonl     # perturb_claims.py로 만든 결과면 검출률도 나옴
    python summarize.py results/verify_B0.jsonl --json        # JSON으로 출력
    python summarize.py results/verify_B0.jsonl results/verify_B0_ctx1.jsonl   # 파일마다 따로 (맥락 프레임 비교)

사건 종합 규칙 결정용: 사건 유형별 strict/majority 분포와, majority로 바꾸면 새로 SUPPORTED가 되는 사건 수를 보여 준다.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from run_verify import load_records  # noqa: E402


def _dist(counter: Counter) -> dict:
    total = sum(counter.values())
    return {k: {"n": v, "rate": round(v / total, 3) if total else None} for k, v in sorted(counter.items())}


def summarize(records: list[dict]) -> dict:
    ok = [r for r in records if r.get("status") in ("ok", "filled")]
    claims = [(r, v) for r in ok for v in r.get("verdicts", [])]
    by_type: dict[str, Counter] = {}
    for r, v in claims:
        by_type.setdefault(r["event_type"], Counter())[v["verdict"]] += 1
    latencies = [r.get("latency_sec", 0) for r in ok if r.get("model_calls")]
    out = {
        "records": dict(Counter(r.get("status") for r in records)),
        "claims": _dist(Counter(v["verdict"] for _, v in claims)),
        "claims_by_source": dict(Counter(v.get("source", "model") for _, v in claims)),
        "claims_by_event_type": {t: _dist(c) for t, c in sorted(by_type.items())},
        "events_strict": _dist(Counter(r["preview_strict"] for r in ok)),
        "events_majority": _dist(Counter(r["preview_majority"] for r in ok)),
        "events_by_event_type": {
            t: {"strict": _dist(Counter(r["preview_strict"] for r in ok if r["event_type"] == t)),
                "majority": _dist(Counter(r["preview_majority"] for r in ok if r["event_type"] == t))}
            for t in sorted({r["event_type"] for r in ok})},
        # majority 규칙이면 SUPPORTED, 지금(strict) 규칙이면 아닌 사건 — 규칙을 바꾸면 시스템 예측에 새로 들어오는 사건
        "majority_only_supported": sum(r["preview_majority"] == "SUPPORTED" != r["preview_strict"] for r in ok),
        "context_frames": sorted({r.get("context_frames", 0) for r in ok}),
        "avg_latency_sec": round(sum(latencies) / len(latencies), 2) if latencies else None,
    }
    perturbed = [(r, v, r["perturbation"][key]) for r, v in claims
                 if (key := f"{r.get('segment_id')}|{v['claim_id']}") in (r.get("perturbation") or {})]
    if perturbed:
        kinds = Counter(k for _, _, k in perturbed)
        caught = Counter(k for _, v, k in perturbed if v["verdict"] != "SUPPORTED")
        contradicted = Counter(k for _, v, k in perturbed if v["verdict"] == "CONTRADICTED")
        out["hallucination_check"] = {
            # 틀리게 바꾼 주장이 SUPPORTED로 통과하지 않은 비율 (높을수록 좋음)
            "caught_rate": round(sum(caught.values()) / len(perturbed), 3),
            "contradicted_rate": round(sum(contradicted.values()) / len(perturbed), 3),
            "by_kind": {k: {"n": n, "caught": caught[k], "contradicted": contradicted[k]} for k, n in kinds.items()},
        }
    return out


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    results = {f: summarize(load_records(f)) for f in args.files}
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return results
    for f, result in results.items():
        if len(results) > 1:
            print(f"\n=== {f}")
        _print(result)
    return results


def _print(result: dict) -> None:
    def line(name, dist):
        print(f"{name:<14} " + "  ".join(f"{k} {d['n']} ({d['rate']:.0%})" for k, d in dist.items()))

    print(f"레코드: {result['records']}   평균 검증 시간: {result['avg_latency_sec']}초   "
          f"맥락 프레임: {result['context_frames']}")
    line("주장 판정", result["claims"])
    print(f"{'판정 출처':<14} {result['claims_by_source']}  (model / rule 규칙 판정 / filled 자동 채움)")
    for t, d in result["claims_by_event_type"].items():
        line(f"  {t}", d)
    line("사건 strict", result["events_strict"])
    line("사건 majority", result["events_majority"])
    for t, d in result["events_by_event_type"].items():
        line(f"  {t} strict", d["strict"])
        line(f"  {t} majority", d["majority"])
    print(f"majority로 바꾸면 새로 SUPPORTED: {result['majority_only_supported']}건")
    if "hallucination_check" in result:
        h = result["hallucination_check"]
        print(f"환각 검출률: {h['caught_rate']:.0%} (SUPPORTED로 통과하지 않음), 반박률 {h['contradicted_rate']:.0%}, "
              f"종류별 {h['by_kind']}")


if __name__ == "__main__":
    main()
