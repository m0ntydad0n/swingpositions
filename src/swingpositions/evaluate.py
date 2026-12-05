"""Measure accuracy against labelled swings.

Leave-one-swing-out (default): every swing is predicted with parameters fitted on all the other swings
only, so the numbers estimate how the analyzer does on a swing it has never seen. Errors are in stored
frames of each swing's own capture rate (a 120 fps frame is 8.3 ms, a 30 fps frame 33 ms).
"""

from __future__ import annotations

import numpy as np

from .analyzer import analyze_track
from .features import SHORT
from .fit import fit


def predict_rows(sid, label, track, params):
    out = analyze_track(track, params, capture_fps=label.get("capture_fps"))
    rows = []
    for i, e in enumerate(out["events"]):
        if label["frames"][i] is None:
            continue
        rows.append(
            {
                "swing": sid,
                "p": e["p"],
                "tier": label["tiers"][i],
                "capture_fps": out["capture_fps"],
                "predicted": e["frame"],
                "label": label["frames"][i],
                "err": e["frame"] - label["frames"][i],
                "cue": e["cue"],
            }
        )
    return rows


def leave_one_out(data, base=None, progress=None):
    """Rows of per-position errors, each swing predicted by parameters fitted without it."""
    rows = []
    for j, (sid, l, z) in enumerate(data):
        train = data[:j] + data[j + 1 :]
        P = fit(train, base)
        rows.extend(predict_rows(sid, l, z, P))
        if progress:
            progress(j + 1, len(data))
    return rows


def fixed_params(data, params):
    """Rows of per-position errors with one parameter set (in-sample if it was fitted on the same data)."""
    rows = []
    for sid, l, z in data:
        rows.extend(predict_rows(sid, l, z, params))
    return rows


def summary(rows):
    """[(p, tier, capture_fps, n, mae, pct<=1, pct<=2, pct<=3)] grouped by position, tier and frame rate."""
    out = []
    tiers = sorted({r["tier"] for r in rows})
    rates = sorted({r["capture_fps"] for r in rows}, reverse=True)
    for p in SHORT:
        for tier in tiers:
            for fps in rates:
                e = np.array(
                    [r["err"] for r in rows if r["p"] == p and r["tier"] == tier and r["capture_fps"] == fps], float
                )
                if len(e) == 0:
                    continue
                a = np.abs(e)
                out.append(
                    (
                        p,
                        tier,
                        fps,
                        len(e),
                        float(a.mean()),
                        float(np.mean(a <= 1)),
                        float(np.mean(a <= 2)),
                        float(np.mean(a <= 3)),
                    )
                )
    return out


def format_summary(rows, title="leave-one-swing-out"):
    lines = [f"== {title}", "P    tier         fps    n   MAE  <=1  <=2  <=3   (error in frames at that fps)"]
    for p, tier, fps, n, mae, a1, a2, a3 in summary(rows):
        lines.append(
            f"{p:4s} {tier[:12]:12s} {fps:3d} {n:4d} {mae:5.2f} {a1 * 100:4.0f}% {a2 * 100:4.0f}% {a3 * 100:4.0f}%"
        )
    return "\n".join(lines)
