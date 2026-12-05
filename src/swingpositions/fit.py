"""Fit analyzer parameters from your own labelled swings.

Labels file (JSON)::

    {
      "swings": {
        "<swing id>": {
          "frames": [P1, P2, ..., P10],      # frame index per position, null = not labelled
          "tiers": ["me", "me", ...],         # optional: who placed each label (grouping in reports only)
          "capture_fps": 120                  # optional: override the slow-motion detection
        }
      }
    }

Frame indices refer to the stored frames of the video the track was made from. Tracks live in a directory
as ``<swing id>.npz`` (``swingpositions track VIDEO --out DIR/<swing id>.npz``).

Fitting has two parts:
1. Hand-height thresholds for P2, P3, P5, P6, P8, P9: the median hand height at the labelled frames of the
   slow-motion swings (real-time footage is too coarse to give clean values); positions without
   slow-motion labels keep the bundled thresholds.
2. Biases: for every cue, the median difference between the label and the cue's frame (in 120 fps frames),
   two rounds so that later cues see the corrected earlier ones.
"""

from __future__ import annotations

import copy
import json
import os

import numpy as np

from .analyzer import analyze_track, decide_capture_fps, load_default_params
from .features import SHORT, clip_features

BASE = {
    "p7_bias": 0.0,
    "p4_bias": 0.0,
    "thr_P2": 0.2,
    "thr_P3": 1.1,
    "thr_P5": 0.8,
    "thr_P6": -0.05,
    "thr_P8": 0.09,
    "thr_P9": 0.58,
    "bias_P2": 0.0,
    "bias_P3": 0.0,
    "bias_P5": 0.0,
    "bias_P6": 0.0,
    "bias_P8": 0.0,
    "bias_P9": 0.0,
    "tip_win": 12,
    "tip_min_reach": 0.0,
    "tip_bias_P2": 0.0,
    "tip_bias_P6": 0.0,
    "tip_bias_P8": 0.0,
    "p1_win": 8,
    "p1_eps": 0.01,
    "p1_bias": 0.0,
    "p4_plateau": 0.02,
    "thr_P3_lead": -0.1,
    "thr_P9_trail": -0.2,
    "thr_P9_tip": 1.15,
    "tip_bias_P9": 0.0,
    "p10_hold": 12,
    "p10_speed": 0.04,
    "p10_bias": 0.0,
}

BIAS_KEYS = {"P1": "p1_bias", "P4": "p4_bias", "P7": "p7_bias", "P10": "p10_bias"}


def load_labels(path):
    """Read a labels file into {swing id: {"frames": [...10], "tiers": [...10], "capture_fps": int|None}}."""
    with open(path) as f:
        d = json.load(f)
    swings = d.get("swings", d)
    out = {}
    for sid, l in swings.items():
        if isinstance(l, list):
            l = {"frames": l}
        frames = list(l["frames"])
        if len(frames) != 10:
            raise ValueError(f"{sid}: expected 10 frames (P1-P10), got {len(frames)}")
        tiers = l.get("tiers") or ["label"] * 10
        out[sid] = {
            "frames": [None if v is None else int(v) for v in frames],
            "tiers": [str(t) for t in tiers],
            "capture_fps": l.get("capture_fps"),
        }
    return out


def load_dataset(labels_path, tracks_dir):
    """[(swing id, label, track)] for every labelled swing that has a track; missing tracks are reported."""
    from .tracking import load_track

    labels = load_labels(labels_path)
    data, missing = [], []
    for sid in sorted(labels):
        p = os.path.join(tracks_dir, sid + ".npz")
        if not os.path.exists(p):
            missing.append(sid)
            continue
        data.append((sid, labels[sid], load_track(p)))
    return data, missing


def usable(label, i):
    return label["frames"][i] is not None


def fit(train, base=None):
    """Fit parameters on [(swing id, label, track)]. Returns a params dict."""
    P = copy.deepcopy(base or BASE)
    defaults = load_default_params()
    # thresholds: hand height at the labelled frames of slow-motion swings
    # (no slow-motion labels for a position -> keep the bundled threshold)
    for name in ["P2", "P3", "P5", "P6", "P8", "P9"]:
        if base is None:
            P["thr_" + name] = defaults["thr_" + name]
        i = SHORT.index(name)
        vals = []
        for _sid, l, z in train:
            if not usable(l, i):
                continue
            fps, _ = decide_capture_fps(z, l.get("capture_fps"))
            if fps < 100:
                continue
            F, _ = clip_features(z["lm"], z["size"])
            f = l["frames"][i]
            if 0 <= f < len(F["hand_y"]):
                vals.append(F["hand_y"][f])
        if vals:
            P["thr_" + name] = float(np.median(vals))
    # biases: median residual (in 120 fps frames) for each cue, two rounds
    for _ in range(2):
        res = {}
        for _sid, l, z in train:
            out = analyze_track(z, P, capture_fps=l.get("capture_fps"))
            k = out["capture_fps"] / 120.0
            for i, e in enumerate(out["events"]):
                if not usable(l, i):
                    continue
                key = BIAS_KEYS.get(e["p"])
                if key is None:
                    tip_cue = "clubhead passes" in e["cue"] or "shaft points up" in e["cue"]
                    key = ("tip_bias_" if tip_cue else "bias_") + e["p"]
                res.setdefault(key, []).append((l["frames"][i] - e["frame"]) / k)
        for key, v in res.items():
            P[key] = P[key] + float(np.median(v))
    return P
