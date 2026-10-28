"""영상 길이 계산 (OpenCV)"""
from pathlib import Path

import cv2


class VideoProbeError(ValueError):
    pass


def probe_duration_sec(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise VideoProbeError("영상을 열 수 없습니다. 손상되었거나 지원하지 않는 코덱일 수 있습니다")
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if fps <= 0 or frames <= 0:
            raise VideoProbeError("영상 길이를 계산할 수 없습니다")
        return round(frames / fps, 3)
    finally:
        cap.release()
