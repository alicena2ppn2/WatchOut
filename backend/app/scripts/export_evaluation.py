"""최종 보고서용 평가 결과 내보내기 (독립 정답 라벨 기준)

    python -m app.scripts.export_evaluation --experiments B0,B1,B2,B3 --out eval
      → eval.json          실험별 전체 결과
      → eval_by_type.csv   실험 × 수준(vlm/system) × 유형별 재현율·정밀도·F1·오탐률·근거 정확도
      → eval_errors.csv    시스템 기준 누락·오탐 목록 (정성 분석용)
"""
import argparse
import csv
import json

from app.db import SessionLocal
from app.services.evaluation import evaluate

TYPE_COLUMNS = ["gt", "tp", "fn", "fp", "recall", "precision", "f1", "false_alarm_rate"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--experiments", required=True, help="쉼표로 구분한 실험 ID")
    parser.add_argument("--split", default="test", choices=["dev", "test", "all"])
    parser.add_argument("--iou", type=float, default=0.3)
    parser.add_argument("--tolerance-sec", type=float, default=1.0)
    parser.add_argument("--out", default="evaluation", help="출력 파일 이름 앞부분")
    args = parser.parse_args()

    split = None if args.split == "all" else args.split
    db = SessionLocal()
    try:
        results = {
            exp: evaluate(db, experiment_id=exp, split=split, iou_threshold=args.iou, tolerance_sec=args.tolerance_sec)
            for exp in [e.strip() for e in args.experiments.split(",") if e.strip()]
        }
    finally:
        db.close()

    with open(f"{args.out}.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    with open(f"{args.out}_by_type.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["experiment_id", "uses_xml_candidates", "is_mock", "level", "event_type", *TYPE_COLUMNS,
                    "evidence_frame_accuracy"])
        for exp, r in results.items():
            for level in ("vlm", "system"):
                for t, v in r[level]["per_type"].items():
                    w.writerow([exp, r["runs"]["uses_xml_candidates"], r["is_mock"], level, t,
                                *[v[c] for c in TYPE_COLUMNS], v["evidence"]["frame_accuracy"]])
                o = r[level]["overall"]
                w.writerow([exp, r["runs"]["uses_xml_candidates"], r["is_mock"], level, "ALL",
                            o["gt"], o["tp"], o["fn"], o["fp"], o["recall"], o["precision"], o["f1"],
                            o["normal_video_false_positive_rate"], r[level]["evidence"]["frame_accuracy"]])

    with open(f"{args.out}_errors.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["experiment_id", "kind", "dataset_video_id", "video_id", "event_type", "start_sec", "end_sec",
                    "abstained", "candidate_source"])
        for exp, r in results.items():
            for m in r["errors"]["missed"]:
                w.writerow([exp, "missed", m["dataset_video_id"], m["video_id"], m["event_type"],
                            m["start_sec"], m["end_sec"], m["abstained"], ""])
            for p in r["errors"]["false_positives"]:
                w.writerow([exp, "false_positive", p["dataset_video_id"], p["video_id"], p["event_type"],
                            p["start_sec"], p["end_sec"], "", p["candidate_source"]])

    files = f"{args.out}.json, {args.out}_by_type.csv, {args.out}_errors.csv"
    print(f"{len(results)}개 실험 결과를 {files}에 저장했습니다.")


if __name__ == "__main__":
    main()
