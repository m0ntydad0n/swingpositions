"""Synthetic swing tracks with planted P-positions (for tests, demos and sanity checks).

A parametric down-the-line swing: the hands rest at address, rise to the top, pause, drop fast to impact
and rise to a held finish; the clubhead (tip height relative to the hands) passes hand height at P2, P6 and
P8 and points well up at P9. Signals are monotone cubic (PCHIP) curves through knots placed at the planted
event times, so every event is exactly where its cue says it should be in the noise-free signal; landmark
and club noise, single-frame glitches and short end-on club dropouts are then added. No video involved.
"""

from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator

from .features import L_HIP, L_INDEX, L_SHOULDER, L_WRIST, NOSE, R_HIP, R_INDEX, R_SHOULDER, R_WRIST, SHORT

# event times in real seconds after the takeaway starts (P1 = 0), at tempo 1.0
DEFAULT_TIMES = {
    "P1": 0.0,
    "P2": 0.35,
    "P3": 0.55,
    "top_start": 0.80,
    "P4": 0.84,
    "top_end": 0.88,
    "P5": 0.98,
    "P6": 1.04,
    "P7": 1.09,
    "P8": 1.17,
    "P9": 1.25,
    "P10": 1.85,
}

# hand heights (torso lengths above the hip centre) that make each cue fire at its planted time with the
# bundled default thresholds
ADDRESS_Y = -0.35
TOP_Y = 1.85
IMPACT_Y = -0.30
FINISH_Y = 1.70


def _knots(times, thr):
    """(hand_y knots, hand_x knots, tip dy knots) for one swing; times in seconds."""
    t = times
    hand_y = [
        (t["P1"], ADDRESS_Y),
        (t["P2"], thr["thr_P2"]),
        (t["P3"], 1.0 + thr["thr_P3_lead"]),  # lead wrist at lead-shoulder height
        (t["top_start"], TOP_Y),
        (t["top_end"], TOP_Y),
        (t["P5"], thr["thr_P5"]),
        (t["P6"], thr["thr_P6"]),
        (t["P7"], IMPACT_Y),
        (t["P8"], thr["thr_P8"]),
        (t["P9"], 1.2),
        (t["P10"], FINISH_Y),
    ]
    hand_x = [(t["P1"], 0.6), (t["P4"], 0.15), (t["P7"], 0.6), (t["P10"], 0.1)]
    tip = [
        (t["P1"], -1.8),
        (t["P2"], 0.0),
        (t["P3"], 1.1),
        (t["top_start"], 0.7),
        (t["P6"], 0.0),
        (t["P7"], -1.6),
        (t["P8"], 0.0),
        (t["P9"], thr["thr_P9_tip"]),
        (t["P10"], 1.5),
    ]
    return hand_y, hand_x, tip


def _curve(knots, ts, before, after):
    """PCHIP through knots, held flat before the first and after the last knot."""
    kt = np.array([k[0] for k in knots])
    kv = np.array([k[1] for k in knots])
    out = PchipInterpolator(kt, kv)(np.clip(ts, kt[0], kt[-1]))
    out[ts < kt[0]] = before
    out[ts > kt[-1]] = after
    return out


def swing_times(tempo=1.0, start=1.0, base=None):
    """Planted event times in seconds for one swing whose takeaway starts at `start`.

    base: relative event times to use instead of DEFAULT_TIMES (same keys, P1 = 0, increasing).
    """
    return {k: start + v * tempo for k, v in (base or DEFAULT_TIMES).items()}


def scaled_times(backswing=1.0, downswing=1.0, follow=1.0):
    """DEFAULT_TIMES with the backswing (P1 to the end of the pause at the top), the downswing (to P7)
    and the follow-through (to P10) stretched independently, e.g. to vary the tempo ratio."""
    d = DEFAULT_TIMES
    out = {}
    for k, v in d.items():
        if v <= d["top_end"]:
            out[k] = v * backswing
        elif v <= d["P7"]:
            out[k] = d["top_end"] * backswing + (v - d["top_end"]) * downswing
        else:
            out[k] = d["top_end"] * backswing + (d["P7"] - d["top_end"]) * downswing + (v - d["P7"]) * follow
    return out


def synthetic_track(
    capture_fps=120,
    stored_fps=None,
    swings=None,
    duration=None,
    tempo=1.0,
    seed=0,
    noise_px=1.0,
    club_noise=0.03,
    glitches=3,
    dropout=True,
    torso_px=150.0,
    size=(1080, 1920),
    params=None,
    times=None,
):
    """Build a track dict (same layout as tracking.track_video) and the planted truth.

    swings: list of takeaway start times in seconds (default one swing starting at 1.0 s).
    times: relative event times for every swing (default DEFAULT_TIMES; see scaled_times).
    Between swings the hands come down slowly from the finish and rest at address again.
    Returns (track, truth) where truth is a list (one per swing) of {P1..P10: fractional frame index}.
    """
    from .analyzer import load_default_params

    thr = dict(load_default_params())
    if params:
        thr.update(params)
    stored_fps = stored_fps or (30.0 if capture_fps > 60 else float(capture_fps))
    starts = list(swings or [1.0])
    per = [swing_times(tempo, s, times) for s in starts]
    end_default = per[-1]["P10"] + 1.2
    duration = duration or end_default
    T = int(round(duration * capture_fps))
    ts = np.arange(T) / capture_fps

    hand_y = np.full(T, ADDRESS_Y)
    hand_x = np.full(T, 0.6)
    tip = np.full(T, -1.8)
    lead_in, hold = 0.3, 0.6  # still address before P1 and held finish after P10 (seconds)
    for i, tm in enumerate(per):
        ky, kx, kt = _knots(tm, thr)
        # flat knots on both sides make P1 and P10 interior knots: motion starts and stops smoothly
        hold_end = tm["P10"] + hold
        ky = [(tm["P1"] - lead_in, ADDRESS_Y)] + ky + [(hold_end, FINISH_Y)]
        kx = [(tm["P1"] - lead_in, 0.6)] + kx + [(hold_end, 0.1)]
        kt = [(tm["P1"] - lead_in, -1.8)] + kt + [(hold_end, 1.5)]
        nxt = per[i + 1]["P1"] - lead_in if i + 1 < len(per) else None
        if nxt is not None:
            # after the finish: lower the club slowly back to address before the next swing
            lower_end = min(hold_end + 1.5, nxt - 0.5)
            ky.append((lower_end, ADDRESS_Y))
            kx.append((lower_end, 0.6))
            kt.append((lower_end, -1.8))
        a = tm["P1"] - lead_in
        b = nxt if nxt is not None else ts[-1] + 1.0
        seg = (ts >= a) & (ts < b)
        hand_y[seg] = _curve(ky, ts[seg], ADDRESS_Y, ky[-1][1])
        hand_x[seg] = _curve(kx, ts[seg], 0.6, kx[-1][1])
        tip[seg] = _curve(kt, ts[seg], -1.8, kt[-1][1])

    rng = np.random.default_rng(seed)
    W, H = size
    hip = np.array([W * 0.5, H * 0.55])
    lm = np.full((T, 33, 4), np.nan, np.float32)
    lm[:, :, 2] = 0.0
    lm[:, :, 3] = 0.99

    def put(j, x, y):
        lm[:, j, 0] = (x + rng.normal(0, noise_px, T)) / W
        lm[:, j, 1] = (y + rng.normal(0, noise_px, T)) / H

    ones = np.ones(T)
    put(L_HIP, hip[0] - 0.15 * torso_px * ones, hip[1] * ones)
    put(R_HIP, hip[0] + 0.15 * torso_px * ones, hip[1] * ones)
    put(L_SHOULDER, hip[0] - 0.25 * torso_px * ones, (hip[1] - torso_px) * ones)
    put(R_SHOULDER, hip[0] + 0.25 * torso_px * ones, (hip[1] - torso_px) * ones)
    put(NOSE, hip[0] * ones, (hip[1] - 1.45 * torso_px) * ones)
    hx = hip[0] + hand_x * torso_px
    hy = hip[1] - hand_y * torso_px
    for j in (L_WRIST, R_WRIST, L_INDEX, R_INDEX):
        put(j, hx, hy)
    # single-frame pose glitches (the median filter in features.smooth should remove them)
    for _ in range(glitches):
        g = int(rng.integers(5, T - 5))
        lm[g, [L_WRIST, R_WRIST, L_INDEX, R_INDEX], 1] += 0.4 * torso_px / H
    # trail wrist slightly lower than lead wrist so the arm fallbacks have something to read
    lm[:, R_WRIST, 1] += 0.05 * torso_px / H

    club = np.full((T, 5), np.nan)
    club[:, 0] = np.degrees(np.arctan2(tip, 0.5))
    club[:, 1] = 60
    club[:, 2] = 1.6
    club[:, 3] = 0.5
    club[:, 4] = tip + rng.normal(0, club_noise, T)
    club[0] = np.nan
    club[-1] = np.nan
    truth = []
    for tm in per:
        truth.append({p: tm[p] * capture_fps for p in SHORT})
        if dropout:
            # shaft end-on to the camera around P2 and P6: a short gap in the clubhead track
            for p in ("P2", "P6"):
                c = int(round(tm[p] * capture_fps))
                gap = max(1, int(round(2 * capture_fps / 120)))
                club[c - gap : c + gap + 1, 4] = np.nan
    track = {
        "lm": lm,
        "club": club,
        "crop": np.array([0, 0, W, H]),
        "size": np.array([W, H]),
        "fps": float(stored_fps),
    }
    return track, truth


def neutral_params(params=None):
    """Bundled defaults with every bias set to zero: the cue frames themselves, no fitted offsets."""
    from .analyzer import load_default_params

    P = dict(params or load_default_params())
    for k in list(P):
        if "bias" in k:
            P[k] = 0.0
    return P
