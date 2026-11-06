"""맥에서 돌린 근거 검증 결과를 이미 가져온 사건에 붙이기

    python -m app.scripts.import_vlm_results --inputs ... --outputs vlm_B0.jsonl --experiment B0
    python -m app.scripts.import_verifications --experiment B0 --file verify_B0.jsonl

형식은 app/services/verification_import.py 참고. 한 줄이 틀려도 나머지는 반영한다.
"""
import argparse
import json

from app.db import SessionLocal
from app.services.verification_import import import_verifications
from app.services.vlm_import import load_records


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--experiment", required=True, help="VLM 결과를 가져올 때 쓴 실험 ID")
    parser.add_argument("--file", required=True, help="검증 결과 JSON 배열 또는 JSONL")
    args = parser.parse_args(argv)
    db = SessionLocal()
    try:
        summary = import_verifications(db, load_records(args.file), args.experiment)
    finally:
        db.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    main()
