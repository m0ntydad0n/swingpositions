"""P1-P10 analyzer for down-the-line swing video (right-handed golfer).

Input: a track (see tracking.py) for one video. Output: ten events per swing, each with a frame index,
the cue that placed it and a confidence, plus tempo in real seconds.

Event definitions (down-the-line camera):
  P1  Address: last still frame before the club starts back (takeaway onset).
  P2  Shaft parallel, backswing: the clubhead passes the height of the hands on the way up.
  P3  Lead arm parallel to the ground, backswing.
  P4  Top: the club's change of direction.
  P5  Lead arm parallel, downswing.
  P6  Shaft parallel, downswing: clubhead passes hand height on the way down.
  P7  Impact.
  P8  Shaft parallel, follow-through: clubhead passes hand height after impact.
  P9  Trail arm parallel, follow-through.
  P10 Finish: the body and club come to rest.

Every frame window below is written for 120 fps capture and scaled by capture_fps/120. Thresholds are in
torso lengths, so they do not depend on frame rate or camera distance; every *_bias parameter is in
120 fps frames and is scaled the same way.
"""

from __future__ import annotations

import json
from importlib import resources

import numpy as np

from .features import LABELS, SHORT, clip_features, smooth
from .video import classify_capture_fps, frame_time, slowmo_factor

SWING_MAX_DOWN_S = 0.45  # a real downswing (top -> lowest hands) takes less real time than this
SWING_MIN_GAP_S = 3.0  # two separate swings have impacts at least this far apart (real seconds)
SLICE_PAD_S = 3.0  # multi-swing videos: analyse impact +/- this many real seconds per swing
MIN_POSE_COVERAGE = 0.2  # fraction of frames that must have a detected golfer


def load_default_params():
    """The fitted default parameters shipped with the package."""
    with resources.files("swingpositions").joinpath("data/default_params.json").open() as f:
        return json.load(f)


def load_params(path=None):
    if path is None:
        return load_default_params()
    with open(path) as f:
        P = json.load(f)
    base = load_default_params()
    base.update(P)
    return base


# ---------------------------------------------------------------------------------------------- helpers


def crossing(y, a, b, thr, direction, last=False):
    """Fractional index where y crosses thr inside [a, b). direction +1 upward, -1 downward.

    Returns the first crossing (or the last one with last=True), linearly interpolated between the two
    samples that straddle the threshold, or None.
    """
    a = max(int(a), 1)
    b = min(int(b), len(y))
    rng = range(b - 1, a - 1, -1) if last else range(a, b)
    for i in rng:
        y0, y1 = y[i - 1], y[i]
        if direction > 0 and y0 < thr <= y1:
            return i - 1 + (thr - y0) / (y1 - y0)
        if direction < 0 and y0 > thr >= y1:
            return i - 1 + (y0 - thr) / (y0 - y1)
    return None


def club_up(track):
    """+1 when the visible shaft points up from the grip, -1 when down, 0 unknown (per frame)."""
    ang = track["club"][:, 0]
    n = track["club"][:, 1]
    return np.where(np.isnan(ang) | (n < 40), 0, np.sign(np.sin(np.radians(np.nan_to_num(ang)))))


def flip(sign, a, b, frm, to, min_run):
    """First index in [a, b) where a sign series changes from `frm` to `to` and holds for min_run frames.

    Returns (boundary, gap): the midpoint between the last `frm` frame and the first `to` frame, and the
    number of unknown frames in between. (None, None) if there is no such flip.
    """
    a = max(int(a), 0)
    b = min(int(b), len(sign))
    last_frm = None
    i = a
    while i < b:
        if sign[i] == frm:
            last_frm = i
        elif sign[i] == to and last_frm is not None:
            j = i
            run = 0
            while j < len(sign) and sign[j] == to and run < min_run:
                run += 1
                j += 1
            if run >= min_run:
                return (last_frm + i) / 2.0, i - last_frm - 1
        i += 1
    return None, None


def find_swings(F, max_down=60):
    """Candidate swings: a high hand position followed within `max_down` frames by a low one.

    Returns [(drop, top, low)] sorted by drop (largest first); candidates sharing a top are merged.
    """
    y = F["hand_y"]
    T = len(y)
    cands = []
    for low in range(1, T):
        a = max(0, low - max_down)
        top = a + int(np.argmax(y[a : low + 1]))
        drop = y[top] - y[low]
        if y[low] < 0.35 and y[top] > 1.2 and drop > 1.0:
            lo_ok = (low == T - 1 or y[low] <= y[low + 1]) and y[low] <= y[low - 1]
            if lo_ok:
                cands.append((float(drop), top, low))
    best = {}
    for d, t, l in cands:
        if t not in best or d > best[t][0]:
            best[t] = (d, t, l)
    return sorted(best.values(), reverse=True)


def downswing(F, max_down=60):
    """(top, low) of the main swing: highest hands within `max_down` frames before the lowest point."""
    sw = find_swings(F, max_down)
    y = F["hand_y"]
    if sw:
        _, top, low = sw[0]
    else:
        pk = int(np.argmax(F["hand_speed"]))
        top = int(np.argmax(y[: pk + 1]))
        low = top + int(np.argmin(y[top : top + max_down]))
    a = max(0, low - max_down)
    top = a + int(np.argmax(y[a : low + 1]))
    low = top + int(np.argmin(y[top : top + max_down]))
    return top, low


def _check_pose(track):
    lm = np.asarray(track["lm"])
    if lm.ndim != 3 or len(lm) < 10:
        raise ValueError("track too short to analyse (need at least 10 frames)")
    seen = ~np.isnan(lm[:, 11, 0])
    if seen.mean() < MIN_POSE_COVERAGE:
        raise ValueError(
            f"golfer detected in only {seen.mean():.0%} of frames; film the whole body from down the line"
        )


def decide_capture_fps(track, capture_fps=None, stored_fps=None):
    """(capture_fps, source) for a track: explicit override, high-fps container, or inferred."""
    stored = float(stored_fps or track.get("fps", 30.0) or 30.0)
    if capture_fps:
        return int(capture_fps), "override"
    F, _ = clip_features(track["lm"], track["size"])
    top, low = downswing(F)
    fps = classify_capture_fps(low - top, stored)
    return fps, ("container" if stored >= 100 else "downswing-length")


# ---------------------------------------------------------------------------------------------- analysis


def analyze_track(track, params=None, capture_fps=None, stored_fps=None):
    """Analyse one swing. `track` needs lm (T,33,4), size (W,H), club (T,5); optional fps (stored)."""
    _check_pose(track)
    P = params or load_default_params()
    stored = float(stored_fps or track.get("fps", 30.0) or 30.0)
    F, T0 = clip_features(track["lm"], track["size"])
    top0, low0 = downswing(F)
    if capture_fps:
        fps, fps_source = int(capture_fps), "override"
    else:
        fps = classify_capture_fps(low0 - top0, stored)
        fps_source = "container" if stored >= 100 else "downswing-length"
    if fps < 100:  # real-time footage: lighter smoothing so 1-frame events survive
        F, T0 = clip_features(track["lm"], track["size"], win=5)
        htop, _ = downswing(F)
    elif fps > 120:  # 240 fps: the downswing is longer than the 120 fps search window
        htop, _ = downswing(F, max_down=int(60 * fps / 120))
    else:
        htop = top0
    k = fps / 120.0
    pm = {key: (v * k if ("bias" in key) else v) for key, v in P.items()}
    y = F["hand_y"]
    T = len(y)
    ev, cue, conf = {}, {}, {}

    # --- P7 impact: lowest hands after the top (sub-frame parabola), nudged by the fitted bias
    win = max(4, int(60 * k))
    low = htop + int(np.argmin(y[htop : htop + win]))
    seg = y[max(low - 1, 0) : low + 2]
    sub = 0.0
    if len(seg) == 3:
        den = seg[0] - 2 * seg[1] + seg[2]
        if den > 1e-9:
            sub = 0.5 * (seg[0] - seg[2]) / den
    ev["P7"] = low + sub + pm["p7_bias"]
    cue["P7"] = "hands lowest point"
    conf["P7"] = 0.9

    # --- P4 top: middle of the plateau of highest hands, plus the club's own lag (fitted)
    wtop = int(40 * k) + 1
    seg_idx = np.arange(max(0, htop - wtop), min(T, htop + wtop))
    plateau = seg_idx[y[seg_idx] >= y[htop] - pm["p4_plateau"]]
    ev["P4"] = float(plateau.mean()) + pm["p4_bias"]
    cue["P4"] = "middle of the pause at the top"
    conf["P4"] = 0.8

    def hc(name, a, b, direction, last=False):
        return crossing(y, a, b, pm["thr_" + name], direction, last)

    W_, H_ = track["size"]
    Pp = np.asarray(track["lm"])[:, :, :2].astype(float) * [W_, H_]
    sw = 9 if fps >= 100 else 5
    lead_rel = (smooth(Pp[:, 11, 1], sw) - smooth(Pp[:, 15, 1], sw)) / T0  # lead wrist above lead shoulder
    trail_rel = (smooth(Pp[:, 12, 1], sw) - smooth(Pp[:, 16, 1], sw)) / T0

    # --- P5: hands drop through lead-arm-parallel height; P3: lead wrist reaches lead-shoulder height
    p5 = hc("P5", htop, low + 1, -1)
    ev["P5"] = (p5 if p5 is not None else (htop + low) / 2) + pm.get("bias_P5", 0)
    cue["P5"] = "hands drop through lead-arm-parallel height"
    conf["P5"] = 0.85
    p3 = crossing(lead_rel, 0, htop + 1, pm["thr_P3_lead"], +1, last=True)
    ev["P3"] = (p3 if p3 is not None else htop - 30 * k) + pm.get("bias_P3", 0)
    cue["P3"] = "lead wrist rises to lead-shoulder height"
    conf["P3"] = 0.75

    # --- P2 / P6 / P8: the clubhead passes the height of the hands (shaft parallel to the ground).
    # From down the line the shaft can be end-on and invisible for a few frames, so short gaps in the
    # clubhead track are bridged linearly. Fallback: hand height crossing.
    tip = np.asarray(track["club"])[:, 4].astype(float).copy()
    reach = np.asarray(track["club"])[:, 2].astype(float)
    tip[~(reach >= pm["tip_min_reach"])] = np.nan  # short rays are hands/sleeves, not the clubhead
    good = ~np.isnan(tip)
    gi = np.nonzero(good)[0]

    def tip_cross(center, direction, half):
        if good.sum() < 10:
            return None
        a = max(1, int(center - half))
        b = min(T - 1, int(center + half))
        best = None
        for u, v in zip(gi[:-1], gi[1:]):
            if v < a or u > b or v - u > max(2, int(10 * k)):
                continue
            t0, t1 = tip[u], tip[v]
            if (direction > 0 and t0 < 0 <= t1) or (direction < 0 and t0 > 0 >= t1):
                # require a clear sign on both sides nearby
                lo = tip[max(0, u - int(6 * k) - 1) : u + 1]
                hi = tip[v : v + int(6 * k) + 2]
                lo = lo[~np.isnan(lo)]
                hi = hi[~np.isnan(hi)]
                if len(lo) == 0 or len(hi) == 0:
                    continue
                if direction > 0 and not (lo.min() < -0.2 and hi.max() > 0.2):
                    continue
                if direction < 0 and not (lo.max() > 0.2 and hi.min() < -0.2):
                    continue
                x = u + (0 - t0) / (t1 - t0) * (v - u)
                if best is None or abs(x - center) < abs(best[0] - center):
                    best = (x, v - u - 1)
        return best

    for name, direction, hlo, hhi, hdir, fallback in (
        ("P2", +1, 0, ev["P3"] + 1, +1, ev["P3"] - 15 * k),
        ("P6", -1, ev["P5"], low + 1, -1, (ev["P5"] + ev["P7"]) / 2),
        ("P8", +1, low, low + int(60 * k) + 1, +1, ev["P7"] + 8 * k),
    ):
        h = hc(name, hlo, hhi, hdir, last=(name == "P2"))
        h = (h if h is not None else fallback) + pm.get("bias_" + name, 0)
        c = tip_cross(h, direction, pm["tip_win"] * k)
        if c is not None:
            ev[name] = c[0] + pm["tip_bias_" + name]
            cue[name] = "clubhead passes hand height" + (" (shaft end-on, bridged)" if c[1] > 0 else "")
            conf[name] = 0.85 if c[1] <= 2 else 0.75
        else:
            ev[name] = h
            cue[name] = "hand height (club not trackable)"
            conf[name] = 0.6

    # --- P9: trail arm parallel. From down the line the arms are hidden behind the body here, so the
    # cue is the club: with the trail arm parallel and the wrists re-hinged the shaft points well up,
    # clubhead about thr_P9_tip torso lengths above the hands. Fallback: trail wrist height.
    p9 = None
    a9, b9 = ev["P8"] + 1, ev["P8"] + int(50 * k) + 1
    for u, v in zip(gi[:-1], gi[1:]):
        if v < a9 or u > b9 or v - u > max(2, int(10 * k)):
            continue
        if tip[u] < pm["thr_P9_tip"] <= tip[v]:
            p9 = u + (pm["thr_P9_tip"] - tip[u]) / (tip[v] - tip[u]) * (v - u)
            break
    if p9 is not None:
        ev["P9"] = p9 + pm.get("tip_bias_P9", 0)
        cue["P9"] = "shaft points up in the follow-through"
        conf["P9"] = 0.75
    else:
        p9 = crossing(trail_rel, ev["P8"], ev["P8"] + int(60 * k) + 1, pm["thr_P9_trail"], +1)
        ev["P9"] = (p9 if p9 is not None else ev["P8"] + 14 * k) + pm.get("bias_P9", 0)
        cue["P9"] = "trail wrist rises to trail-shoulder height"
        conf["P9"] = 0.6

    # --- P1 takeaway onset: walk back from P2 while the hands are still moving toward their P2 spot;
    # address is where that distance stops growing (hands at rest).
    hx, hy = F["hand_x"], F["hand_y"]
    i2 = int(round(min(max(ev["P2"], 0), T - 1)))
    d = np.hypot(hx - hx[i2], hy - hy[i2])
    w = max(2, int(pm["p1_win"] * k))
    p1 = None
    for t in range(i2 - w, w, -1):
        if d[t - w] - d[t] < pm["p1_eps"]:
            p1 = t
            break
    left_censored = p1 is None or p1 <= w + 1
    if p1 is None:
        p1 = 0
    ev["P1"] = p1 + pm["p1_bias"]
    cue["P1"] = "hands at rest just before the takeaway"
    conf["P1"] = 0.7

    # --- P10 finish: hands come to rest after the follow-through
    sp = F["hand_speed"]
    peak = float(np.max(sp))
    start = int(ev["P9"] + 10 * k)
    hold = max(3, int(pm["p10_hold"] * k))
    p10 = None
    for i in range(start, T - hold):
        if np.all(sp[i : i + hold] < pm["p10_speed"] * peak):
            p10 = i
            break
    right_censored = p10 is None
    ev["P10"] = (p10 if p10 is not None else T - 1) + pm["p10_bias"]
    cue["P10"] = "body and club come to rest" if p10 is not None else "clip ends before the finish settles"
    conf["P10"] = 0.7 if p10 is not None else 0.4

    # --- order + clamp
    events = []
    prev = -1
    for name in SHORT:
        f = int(round(min(max(ev[name], 0), T - 1)))
        f = max(f, prev + (1 if prev >= 0 else 0))
        f = min(f, T - 1)
        prev = f
        events.append(
            {
                "p": name,
                "name": LABELS[name],
                "frame": f,
                "time_s": frame_time(f, fps),
                "video_time_s": frame_time(f, stored),
                "cue": cue[name],
                "confidence": round(conf[name], 2),
            }
        )
    return {
        "capture_fps": fps,
        "capture_fps_source": fps_source,
        "stored_fps": stored,
        "slowmo_factor": slowmo_factor(fps, stored),
        "mode": "slow-motion" if fps > 1.5 * stored else "real-time",
        "frames_total": T,
        "events": events,
        "tempo": tempo([e["frame"] for e in events], fps),
        "flags": {"address_before_clip": bool(left_censored), "finish_after_clip": bool(right_censored)},
        "torso_px": round(float(T0), 1),
    }


def tempo(frames, fps):
    """Tempo from the ten event frames, in real seconds (ratio = backswing / downswing)."""

    def sec(a, b):
        return round((frames[b] - frames[a]) / fps, 4)

    return {
        "backswing_s": sec(0, 3),  # P1 -> P4
        "downswing_s": sec(3, 6),  # P4 -> P7
        "ratio": round((frames[3] - frames[0]) / max(1, frames[6] - frames[3]), 2),
        "takeaway_s": sec(0, 1),  # P1 -> P2
        "transition_s": sec(3, 4),  # P4 -> P5
        "delivery_s": sec(4, 6),  # P5 -> P7
        "release_s": sec(6, 9),  # P7 -> P10
    }


# ---------------------------------------------------------------------------------------------- videos


def select_swings(F, fps, max_down=60):
    """Separate swings in one track: [(top, low)] sorted in time.

    Keeps the biggest candidate, plus every other candidate whose drop is fast (a real downswing) and whose
    lowest point is at least SWING_MIN_GAP_S real seconds from every swing already kept. This rejects the
    hands coming down after the finish, which is a slow drop right after a real swing.
    """
    cands = find_swings(F, max_down)
    kept = []
    for drop, top, low in cands:
        if kept:
            if (low - top) / fps > SWING_MAX_DOWN_S:
                continue
            if any(abs(low - l) < SWING_MIN_GAP_S * fps for _, l in kept):
                continue
        kept.append((top, low))
    return sorted(kept, key=lambda tl: tl[1])


def _slice_track(track, a, b):
    out = dict(track)
    out["lm"] = np.asarray(track["lm"])[a:b]
    out["club"] = np.asarray(track["club"])[a:b]
    return out


def analyze_video_track(track, params=None, capture_fps=None, stored_fps=None):
    """Analyse every swing in a track. Returns (capture_fps, fps_source, [swing results])."""
    _check_pose(track)
    stored = float(stored_fps or track.get("fps", 30.0) or 30.0)
    fps, source = decide_capture_fps(track, capture_fps, stored)
    T = len(track["lm"])
    F, _ = clip_features(track["lm"], track["size"], win=9 if fps >= 100 else 5)
    swings = select_swings(F, fps, max_down=max(60, int(60 * fps / 120)))
    if len(swings) <= 1:
        r = analyze_track(track, params, capture_fps=fps, stored_fps=stored)
        r["capture_fps_source"] = source
        r["frame_range"] = [0, T - 1]
        return fps, source, [r]
    results = []
    pad = int(SLICE_PAD_S * fps)
    for i, (top, low) in enumerate(swings):
        lo_bound = 0 if i == 0 else (swings[i - 1][1] + top) // 2
        hi_bound = T if i == len(swings) - 1 else (low + swings[i + 1][0]) // 2
        a = max(lo_bound, low - pad)
        b = min(hi_bound, low + pad)
        try:
            r = analyze_track(_slice_track(track, a, b), params, capture_fps=fps, stored_fps=stored)
        except ValueError:
            continue
        r["capture_fps_source"] = source
        for e in r["events"]:
            e["frame"] += a
            e["time_s"] = frame_time(e["frame"], fps)
            e["video_time_s"] = frame_time(e["frame"], stored)
        r["frame_range"] = [a, b - 1]
        results.append(r)
    return fps, source, results
