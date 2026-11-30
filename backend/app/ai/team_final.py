"""Web provider for the team's whole-video B5 → B4 experiment."""
import json
import math
from functools import lru_cache
from pathlib import Path

from app.ai import local
from app.ai.interfaces import ModuleInfo, Providers, VlmResponse
from app.ai.rag_adapter import RagReportGenerator, RagRetriever
from app.ai.team_assets import frames as b2
from app.ai.team_assets import runner
from app.config import settings
from app.schemas import Preprocessing, PreprocessingFrame, PreprocessingSegment
from app.services import storage

PROVIDER = "mlx+rag"
VERSION = "team_B5_then_B4_if_no_concrete_v1"
CONCRETE = {"theft", "damage", "smoking", "dumping", "abandonment"}
LABELS = {"theft": "unpaid_exit", "damage": "vandalism", "dumping": "abandonment"}


@lru_cache(maxsize=2)
def _prompt(branch):
    assets = Path(runner.__file__).parent
    return (assets / f"prompt{branch}.txt").read_text(encoding="utf-8").strip()


class B2Preprocessor:
    info = ModuleInfo(name="uniform8-motion8", model_version="uniform8_motion8_v2")

    def run(self, video, options):
        import cv2

        cap = cv2.VideoCapture(str(video.path))
        try:
            if not cap.isOpened():
                raise ValueError("Cannot open the uploaded video")
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError("The uploaded video has no valid frame rate")
            count, scores, _ = b2.analyze(cap, fps, cv2.INTER_LINEAR)
        finally:
            cap.release()

        selected, _, _ = b2.select_indices(count, fps, scores)
        segment = PreprocessingSegment(segment_id=f"{video.video_id}_full",
                                       start_sec=0, end_sec=video.duration_sec)
        prefix = f"frames/{video.job_id}"
        destination = storage.resolve(prefix)
        destination.mkdir(parents=True, exist_ok=True)
        paths = b2.save_frames(video.path, selected, destination, cv2.INTER_LINEAR)
        frames = [
            PreprocessingFrame(frame_id=f"f_{slot:04d}", segment_id=segment.segment_id,
                               timestamp_sec=round(index / fps, 6), storage_key=f"{prefix}/{path.name}",
                               source_frame_index=index)
            for slot, (index, path) in enumerate(zip(selected, paths, strict=True))
        ]
        return Preprocessing(generator=self.info.name, segments=[segment], frames=frames)


class TeamFinalAnalyzer:
    @property
    def info(self):
        return ModuleInfo(name="mlx-vlm", model_version=settings.vlm_model, prompt_version=VERSION)

    def analyze(self, video, segment, frames, options):
        item = {
            "video_id": Path(video.original_name).stem if video.original_name else video.video_id,
            "segment_id": segment.segment_id,
            "duration_sec": video.duration_sec,
            "frames": [
                {"frame_id": frame.frame_id, "timestamp_sec": frame.timestamp_sec,
                 "frame_path": str(storage.resolve(frame.storage_key))}
                for frame in frames
            ],
        }
        unclear = {}
        with local._inference_lock:
            if not settings.vlm_model:
                raise ValueError("Set VLM_MODEL to the local MLX model snapshot")
            backend = local._load_model(settings.vlm_model)
            for branch in ("B5", "B4"):
                raw = runner.infer(item, _prompt(branch), *backend, 1024)
                parsed, errors = runner.parse_output(raw, item)
                if errors:
                    raise ValueError(f"{branch} output validation failed: {'; '.join(errors)}")
                events = parsed["events"]
                unclear[branch] = [event for event in events if event["event_type"] == "unclear"]
                if any(event["event_type"] in CONCRETE for event in events):
                    break
        converted = []
        for event in events:
            converted.append({
                **{key: value for key, value in event.items() if key not in {"start_time", "end_time"}},
                "video_id": video.video_id,
                "segment_id": segment.segment_id,
                "event_type": LABELS.get(event["event_type"], event["event_type"]),
                "start_sec": event["start_time"],
                "end_sec": event["end_time"],
            })
        return VlmResponse(
            json.dumps({"events": converted}, ensure_ascii=False),
            metadata={
                "decision_source": branch,
                "abstained": not any(event["event_type"] in CONCRETE for event in events)
                and any(unclear.values()),
                "source_unclear": unclear,
            },
        )


def build_team_final_providers():
    retriever = RagRetriever()
    return Providers(name=PROVIDER, preprocessor=B2Preprocessor(), vlm=TeamFinalAnalyzer(),
                     verifier=local.MlxVerifier(), retriever=retriever,
                     report_generator=RagReportGenerator(retriever))
