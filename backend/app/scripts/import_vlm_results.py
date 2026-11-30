"""맥(학교 서버)에서 돌린 VLM 결과를 DB로 가져오기

    python -m app.scripts.import_vlm_results \\
        --inputs vlm_inputs_400.json --outputs vlm_outputs_B0.jsonl \\
        --experiment B0 --frame-strategy uniform --prompt-version basic --model-version qwen3-vl-8b \\
        --frames-root /path/to/WatchOut_dataset --source "AI-Hub 238" \\
        --durations durations.csv            # 또는 --videos-root /path/to/mp4 (길이를 영상에서 읽음)
        [--copy-frames --copy-videos]        # 데모용: 근거 이미지·영상 재생

- 영상은 dataset_video_id(= VLM 입력의 video_id)로 찾고, 없으면 파일 없이 등록한다.
- 같은 실험을 다시 가져오면 새 분석 작업이 생기고, 평가는 영상별 최신 작업을 쓴다.
- 근거 검증은 기본으로 하지 않는다(--verify none). 검증 모듈이 준비되면 --verify <provider>로 실행한다.
  --verify mock은 화면·흐름 확인용이며 결과에 mock으로 표시된다.
"""
import argparse
import json

from app.ai.registry import PROVIDERS, get_providers
from app.db import SessionLocal
from app.services.vlm_import import ImportOptions, import_results, load_durations, load_records


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inputs", required=True, help="VLM 입력 JSON (vlm_inputs_400.json)")
    parser.add_argument("--outputs", required=True, help="VLM 출력 JSON 배열 또는 JSONL")
    parser.add_argument("--experiment", required=True, help="실험 ID (예: B0)")
    parser.add_argument("--frame-strategy", default="uniform", choices=["uniform", "candidate"])
    parser.add_argument("--prompt-version")
    parser.add_argument("--model-version")
    parser.add_argument("--report-provider", choices=sorted(PROVIDERS),
                        help="Provider used to generate reports for imported events")
    parser.add_argument("--frames-root", help="프레임 경로의 기준 폴더 (저장소 dataset/ 아래로 매핑)")
    parser.add_argument("--source", help="영상 출처 (예: AI-Hub 238)")
    parser.add_argument("--empty-if-missing", action="store_true",
                        help="출력이 없는 영상을 '이상 없음'으로 저장 (오탐이 0으로 보이므로 평가 실험에는 쓰지 않기)")
    parser.add_argument("--durations", help="영상 길이 파일 (JSON {video_id: 초} 또는 CSV video_id,duration_sec)")
    parser.add_argument("--videos-root", help="원본 MP4 폴더 (video_id.mp4로 찾아 길이를 읽음)")
    parser.add_argument("--copy-frames", action="store_true", help="프레임 JPG를 저장소로 복사 (데모 근거 이미지)")
    parser.add_argument("--copy-videos", action="store_true",
                        help="원본 MP4를 저장소로 복사 (데모 영상 재생, --videos-root 필요)")
    parser.add_argument("--verify", default="none", help=f"none 또는 provider 이름 ({', '.join(PROVIDERS)})")
    args = parser.parse_args(argv)

    verifier = None if args.verify == "none" else get_providers(args.verify).verifier
    opts = ImportOptions(
        experiment_id=args.experiment, frame_strategy=args.frame_strategy, prompt_version=args.prompt_version,
        model_version=args.model_version, report_provider=args.report_provider,
        frames_root=args.frames_root, source=args.source,
        empty_if_missing=args.empty_if_missing, verifier=verifier,
        durations=load_durations(args.durations) if args.durations else None, videos_root=args.videos_root,
        copy_frames=args.copy_frames, copy_videos=args.copy_videos,
    )
    db = SessionLocal()
    try:
        summary = import_results(db, load_records(args.inputs), load_records(args.outputs), opts)
    finally:
        db.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    main()
