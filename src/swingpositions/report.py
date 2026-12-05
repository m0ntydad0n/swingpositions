"""Result document (schema_version 1) and P-position stills."""

from __future__ import annotations

import os

from . import __version__

SCHEMA_VERSION = 1


def build_result(swing_results, capture_fps, fps_source, video=None, track=None):
    """Assemble the JSON document written by `swingpositions analyze` (see docs/output-schema.md)."""
    swings = []
    for i, r in enumerate(swing_results, 1):
        swings.append(
            {
                "index": i,
                "frame_range": r["frame_range"],
                "mode": r["mode"],
                "events": r["events"],
                "tempo": r["tempo"],
                "flags": r["flags"],
                "torso_px": r["torso_px"],
            }
        )
    stored = swing_results[0]["stored_fps"] if swing_results else None
    doc = {
        "schema_version": SCHEMA_VERSION,
        "tool": {"name": "swingpositions", "version": __version__},
        "video": video,
        "capture_fps": capture_fps,
        "capture_fps_source": fps_source,
        "stored_fps": stored,
        "slowmo_factor": swing_results[0]["slowmo_factor"] if swing_results else None,
        "handedness": "right",
        "view": "down-the-line",
        "swings": swings,
    }
    if track is not None:
        doc["crop"] = [int(v) for v in track["crop"]] if "crop" in track else None
    return doc


def _even(x):
    return int(x) // 2 * 2


def still_crop(crop, size):
    """A 3:4 box around the golfer crop, widened so the club stays in frame at the top and the finish."""
    X0, Y0, X1, Y1 = [int(v) for v in crop]
    W, H = [int(v) for v in size]
    cw, ch = X1 - X0, Y1 - Y0
    cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
    h = min(H, max(ch * 1.05, cw * 4 / 3))
    w = min(W, h * 3 / 4)
    x0 = _even(max(0, min(W - w, cx - w / 2)))
    y0 = _even(max(0, min(H - h, cy - h / 2)))
    return x0, y0, _even(w), _even(h)


def write_stills(video_path, doc, track, out_dir, width=360):
    """One JPEG per P-position per swing: swing<N>_P<k>.jpg. Returns the written paths."""
    import cv2

    from .video import iter_frames

    os.makedirs(out_dir, exist_ok=True)
    x0, y0, w, h = still_crop(track["crop"], track["size"])
    size = (width, int(round(width * h / w)))
    want = {}
    for s in doc["swings"]:
        for e in s["events"]:
            want.setdefault(e["frame"], []).append(f"swing{s['index']}_{e['p']}.jpg")
    last = max(want) if want else -1
    written = []
    for i, f in iter_frames(video_path):
        if i > last:
            break
        if i in want:
            im = cv2.resize(f[y0 : y0 + h, x0 : x0 + w], size, interpolation=cv2.INTER_AREA)
            for name in want[i]:
                p = os.path.join(out_dir, name)
                cv2.imwrite(p, im, [cv2.IMWRITE_JPEG_QUALITY, 85])
                written.append(p)
    return written
