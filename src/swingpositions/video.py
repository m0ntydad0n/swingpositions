"""Video I/O and the slow-motion question: how many frames per real second were captured?

Phones store slow motion in two ways:

* "flattened" exports (what you usually get after sharing or editing an iPhone slow-mo clip): every
  captured frame is kept but the file plays back at 30 fps, so a 120 fps capture plays 4x slower and a
  240 fps capture 8x slower. The container says 30 fps; the real capture rate is hidden.
* high-frame-rate files: the container itself says 120 or 240 fps.

The analyzer needs the capture rate to scale its frame windows and to report real seconds. Without an
explicit ``--capture-fps`` it is inferred from the length of the downswing (top of the hands to their
lowest point) in stored frames. A real downswing lasts roughly 0.2-0.35 s, so:

* container fps >= 100: the file is a real high-frame-rate file -> capture fps = container fps.
* downswing < 0.5 s at the container rate (fewer than 15 frames at 30 fps) -> real time.
* downswing < 45 stored frames -> 120 fps slow motion (under 0.375 s real at 120 fps).
* otherwise -> 240 fps slow motion.

The 120/240 boundary is ambiguous for very fast or very slow swings (45 frames is a slow 0.37 s downswing
at 120 fps or a fast 0.19 s one at 240 fps). If you film at 240 fps, pass ``--capture-fps 240``. The same
applies to any other unusual export: when in doubt, say what the camera recorded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

REALTIME_MAX_DOWNSWING_S = 0.5  # stored-time downswing shorter than this -> real-time footage
SLOWMO_120_MAX_FRAMES = 45  # downswing in stored frames below this -> 120 fps capture, else 240
HIGH_FPS_CONTAINER = 100.0  # container fps at or above this is a real high-frame-rate file
SUPPORTED_SLOWMO = (120, 240)


@dataclass
class VideoInfo:
    name: str
    stored_fps: float
    frames: int
    width: int
    height: int


def probe(path) -> VideoInfo:
    """Container fps, frame count and size (frame count is the container's estimate)."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OSError(f"cannot open video: {path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    cap.release()
    return VideoInfo(os.path.basename(str(path)), round(fps, 3) if fps > 0 else 30.0, n, w, h)


def iter_frames(path, step=1):
    """Yield (index, BGR frame) for every `step`-th decoded frame."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OSError(f"cannot open video: {path}")
    i = 0
    try:
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if i % step == 0:
                yield i, f
            i += 1
    finally:
        cap.release()


def classify_capture_fps(downswing_frames, stored_fps=30.0):
    """Infer the capture frame rate from the downswing length in stored frames (see module doc)."""
    stored_fps = float(stored_fps or 30.0)
    if stored_fps >= HIGH_FPS_CONTAINER:
        return int(round(stored_fps))
    if downswing_frames < REALTIME_MAX_DOWNSWING_S * stored_fps:
        return int(round(stored_fps))
    if downswing_frames < SLOWMO_120_MAX_FRAMES:
        return 120
    return 240


def slowmo_factor(capture_fps, stored_fps):
    """How many times slower than real time the file plays (1.0 for real-time footage)."""
    if not stored_fps:
        return 1.0
    return round(float(capture_fps) / float(stored_fps), 3)


def frame_time(frame, fps):
    """Seconds from the first frame for a frame index at a given rate."""
    return round(float(frame) / float(fps), 4)
