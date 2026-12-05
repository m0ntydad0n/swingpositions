"""Running the pipeline on one input, and the compact JSON summaries that `--json` prints (for agents).

Summary schemas (documented in AGENTS.md):
    swingpositions/analyze.v1     `analyze --json`
    swingpositions/coach.v1       `coach --json`
    swingpositions/quickstart.v1  `quickstart --json`
    swingpositions/doctor.v1      `doctor --json`
    swingpositions/error.v1       any command with --json that fails
"""

from __future__ import annotations

import os

from . import __version__

TEMPO_KEYS = ("backswing_s", "downswing_s", "ratio")


def analyze_input(path, capture_fps=None, params=None, track_path=None, progress=None, frame_progress=None):
    """(result document, track, video path or None) for a video or a saved .npz track.

    With `track_path` the pose/club track is loaded from that .npz instead of running pose estimation on the
    video (the video is still probed for its name, frame rate and size).
    """
    from .analyzer import analyze_video_track, load_params
    from .report import build_result
    from .tracking import load_track, track_video
    from .video import probe

    P = load_params(params) if (params is None or isinstance(params, (str, os.PathLike))) else params
    path = str(path)
    if path.lower().endswith(".npz"):
        tr = load_track(path)
        video = {"name": os.path.basename(path), "stored_fps": float(tr.get("fps", 30.0))}
        video_path = None
    else:
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        info = probe(path)
        if track_path:
            tr = load_track(track_path)
        else:
            if progress:
                progress(f"tracking {info.name}: {info.frames} frames at {info.stored_fps:g} fps ...")
            tr = track_video(path, progress=frame_progress)
        video = {
            "name": info.name,
            "stored_fps": info.stored_fps,
            "frames": int(len(tr["lm"])),
            "width": info.width,
            "height": info.height,
        }
        video_path = path
    fps, source, results = analyze_video_track(tr, P, capture_fps=capture_fps)
    return build_result(results, fps, source, video=video, track=tr), tr, video_path


def swing_summaries(doc):
    """Per swing: index, mode, tempo (backswing/downswing/ratio), positions with times, flags, low-confidence list."""
    out = []
    for s in doc["swings"]:
        t = s["tempo"]
        low = [e["p"] for e in s["events"] if e["confidence"] < 0.7]
        out.append(
            {
                "index": s["index"],
                "mode": s["mode"],
                "tempo": {k: t[k] for k in TEMPO_KEYS},
                "tempo_text": f"{t['backswing_s']:.2f} s back, {t['downswing_s']:.2f} s down, {t['ratio']:.1f}:1",
                "positions": [
                    {
                        "p": e["p"],
                        "name": e["name"],
                        "frame": e["frame"],
                        "time_s": e["time_s"],
                        "video_time_s": e["video_time_s"],
                        "confidence": e["confidence"],
                    }
                    for e in s["events"]
                ],
                "flags": s["flags"],
                "low_confidence": low,
            }
        )
    return out


def analyze_summary(doc, input_path, result_path=None, warnings=None):
    return {
        "schema": "swingpositions/analyze.v1",
        "ok": True,
        "version": __version__,
        "input": str(input_path),
        "result": os.path.abspath(result_path) if result_path else None,
        "capture_fps": doc["capture_fps"],
        "capture_fps_source": doc["capture_fps_source"],
        "stored_fps": doc["stored_fps"],
        "n_swings": len(doc["swings"]),
        "swings": swing_summaries(doc),
        "warnings": list(warnings or []),
    }


def coach_summary(rep, out_dir=None):
    s = rep.get("session") or {}
    return {
        "schema": "swingpositions/coach.v1",
        "ok": True,
        "version": __version__,
        "headline": rep["headline"],
        "priority": rep["priority"],
        "priority_reason": rep["priority_reason"],
        "supporting": rep["supporting"],
        "provisional": bool(s.get("provisional")),
        "swings_used": s.get("swings_used"),
        "baseline_used": rep.get("baseline") is not None,
        "coach_named": ((rep.get("wording") or {}).get("coach_name")) or None,
        "report": os.path.abspath(os.path.join(out_dir, "coach_report.json")) if out_dir else None,
        "readout": os.path.abspath(os.path.join(out_dir, "READOUT.md")) if out_dir else None,
    }


def error_doc(err):
    """JSON body for a failed command (err is a SwingError)."""
    return {"schema": "swingpositions/error.v1", "ok": False, "version": __version__, "error": err.as_dict()}


def capture_fps_warning(doc):
    if (
        doc["capture_fps_source"] == "downswing-length"
        and doc["stored_fps"]
        and doc["capture_fps"] != round(doc["stored_fps"])
    ):
        return f"treated as {doc['capture_fps']} fps slow motion (inferred); pass --capture-fps if that is wrong"
    return None
