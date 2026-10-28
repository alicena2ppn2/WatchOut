"""평가용 지표 내보내기

    python -m app.scripts.export_metrics                 # 요약 출력
    python -m app.scripts.export_metrics --csv jobs.csv  # 작업별 지표 CSV 저장
    python -m app.scripts.export_metrics --exclude-mock  # mock 작업 제외
"""
import argparse
import csv
import json

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AnalysisJob
from app.services import metrics

COLUMNS = [
    "job_id", "video_id", "is_mock", "status", "video_duration_sec", "queue_wait_sec", "processing_sec",
    "reanalysis_count", "events_total", "input_tokens", "output_tokens", "cost", "currency", "error_message",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", help="작업별 지표를 저장할 CSV 경로")
    parser.add_argument("--exclude-mock", action="store_true", help="mock 작업 제외")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        print(json.dumps(metrics.summary(db, include_mock=not args.exclude_mock), ensure_ascii=False, indent=2))
        if args.csv:
            jobs = db.scalars(select(AnalysisJob).order_by(AnalysisJob.created_at)).all()
            rows = [metrics.job_metrics(db, j) for j in jobs]
            if args.exclude_mock:
                rows = [r for r in rows if not r["is_mock"]]
            stages = sorted({s for r in rows for s in r["stages"]})
            with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(COLUMNS + [f"{s.lower()}_sec" for s in stages])
                for r in rows:
                    u = r["usage"]
                    writer.writerow([
                        r["job_id"], r["video_id"], r["is_mock"], r["status"], r["video_duration_sec"],
                        r["queue_wait_sec"], r["processing_sec"], r["reanalysis_count"], r["events"]["total"],
                        u["input_tokens"], u["output_tokens"], u["cost"], u["currency"], r["error_message"],
                    ] + [r["stages"].get(s, {}).get("total_sec") for s in stages])
            print(f"작업 {len(rows)}건을 {args.csv}에 저장했습니다.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
