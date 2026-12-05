"""Coach Brain: an evidence-graded coaching read of analysed swings.

    swingpositions coach RESULT.json [...] [--coach coach.json] [--player player.json] [--baseline baseline.json] --out DIR
    swingpositions baseline RESULT.json [...] --out baseline.json

Python:
    from swingpositions.coach import coach, baseline
    report, readout_md = coach(["swing-1.json"])

Every swing needs its pose/club track: pass ``tracks`` (one per result) or keep ``<result name>.npz`` next to the
result (``swingpositions analyze --save-track``); otherwise the result's video is tracked again (needs the pose model).
Coach Brain organises evidence from video. It does not replace a coach.
"""

from __future__ import annotations

import json
import os

from .engine import (
    build_baseline,
    build_report,
    load_kb,
    load_profiles,
    measure_results,
    report_inputs,
)
from .narrate import check_readout, readout

__all__ = ["coach", "baseline", "find_track", "build_report", "build_baseline", "readout", "check_readout", "load_kb"]


def find_track(result_path, result, track_path=None, progress=None):
    """Track dict for a result: the given .npz, <result stem>.npz next to it, or a fresh track of its video."""
    from ..tracking import load_track, track_video

    if track_path:
        return load_track(track_path)
    stem = os.path.splitext(result_path)[0]
    if os.path.isfile(stem + ".npz"):
        return load_track(stem + ".npz")
    name = (result.get("video") or {}).get("name")
    video = os.path.join(os.path.dirname(os.path.abspath(result_path)), name) if name else None
    if not video or not os.path.isfile(video):
        raise FileNotFoundError(
            f"{result_path}: no track ({os.path.basename(stem)}.npz) and no video next to it; "
            "pass --track or run `swingpositions analyze --save-track`"
        )
    if progress:
        progress(f"tracking {name} (no saved track found) ...")
    return track_video(video)


def _load_items(result_paths, track_paths=None, progress=None):
    tracks = list(track_paths or [])
    if tracks and len(tracks) != len(result_paths):
        raise ValueError(f"give one track per result ({len(result_paths)} results, {len(tracks)} tracks)")
    items = []
    for i, p in enumerate(result_paths):
        with open(p) as f:
            result = json.load(f)
        items.append((result, p, find_track(p, result, tracks[i] if tracks else None, progress)))
    return items


def baseline(result_paths, tracks=None, clubs=None, label=None, progress=None):
    """Personal baseline document from your own analysed swings."""
    swings = measure_results(_load_items(result_paths, tracks, progress), clubs)
    return build_baseline(swings, label)


def coach(result_paths, tracks=None, clubs=None, coach_path=None, player_path=None, baseline_path=None, label=None,
          viewer_url=None, progress=None):  # fmt: skip
    """(report dict, READOUT.md text). Raises ValueError if the readout fails its number check."""
    kb = load_kb()
    coach_doc, player_doc = load_profiles(kb, coach_path, player_path)
    base = None
    if baseline_path:
        with open(baseline_path) as f:
            base = json.load(f)
    swings = measure_results(_load_items(result_paths, tracks, progress), clubs)
    kb_bytes = json.dumps(kb, sort_keys=True).encode()
    inputs = report_inputs(kb_bytes, result_paths, coach_path, player_path, baseline_path)
    rep = build_report(swings, kb=kb, baseline=base, coach=coach_doc, player=player_doc, label=label, inputs=inputs)
    md = readout(rep, viewer_url=viewer_url)
    bad = check_readout(md, rep)
    if bad:
        raise ValueError(f"readout number check failed: {bad}")
    return rep, md
