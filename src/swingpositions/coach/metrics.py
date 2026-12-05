"""Coach Brain measurement layer: 2D down-the-line geometry at the P positions.

Input: a track (``swingpositions track`` / ``analyze --save-track``) and one swing as a dict with
``capture_fps``, ``events`` [{p, frame}] (frames index the track) and ``tempo``.

Everything is in the image plane, right-handed golfer, camera behind the hands looking down the target
line. Lengths are in address torso lengths (T, hip-centre to shoulder-centre at P1); "toward the ball"
is the direction from the hips to the hands at address. Angles are degrees.

These are 2D proxies. They are reliable for *changes within one swing and between swings filmed the
same way*; absolute values depend on camera height and position.
"""

from __future__ import annotations

import numpy as np

from ..features import smooth

L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN, L_HEEL, R_HEEL, NOSE = 23, 24, 25, 26, 27, 28, 29, 30, 0


def _pts(track, win):
    W, H = track["size"]
    P = track["lm"][:, :, :2].astype(float) * [W, H]
    S = np.empty_like(P)
    for j in range(P.shape[1]):
        S[:, j, 0] = smooth(P[:, j, 0], win)
        S[:, j, 1] = smooth(P[:, j, 1], win)
    return S


def _ang(v):
    """angle of a 2D image vector from vertical-up, degrees (positive = leaning toward +x)."""
    return float(np.degrees(np.arctan2(v[0], -v[1])))


def _joint(a, b, c):
    v1, v2 = a - b, c - b
    cosv = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9)
    return float(np.degrees(np.arccos(np.clip(cosv, -1, 1))))


def swing_metrics(track, result):
    fps = result["capture_fps"]
    win = 9 if fps >= 100 else 5
    P = _pts(track, win)
    f = {e["p"]: e["frame"] for e in result["events"]}
    p1, p2, p4, p6, p7, p10 = (f[k] for k in ("P1", "P2", "P4", "P6", "P7", "P10"))
    hip = (P[:, L_HIP] + P[:, R_HIP]) / 2
    sh = (P[:, L_SH] + P[:, R_SH]) / 2
    hands = (P[:, L_WR] + P[:, R_WR]) / 2
    T = float(np.linalg.norm(sh[p1] - hip[p1]))
    toward = np.sign(hands[p1, 0] - hip[p1, 0]) or 1.0
    X = lambda v: float(v[0] * toward / T)  # + toward the ball
    Y = lambda v: float(-v[1] / T)  # + up
    spine = lambda t: _ang((sh[t] - hip[t]) * [toward, 1])  # forward bend: + toward ball
    m = {}
    # --- address
    m["address_spine_tilt_deg"] = round(spine(p1), 1)
    m["address_trail_knee_deg"] = round(_joint(P[p1, R_HIP], P[p1, R_KN], P[p1, R_AN]), 1)
    m["address_hands_from_shoulders_T"] = round(X(hands[p1] - sh[p1]), 3)  # arm hang: hands ahead of shoulders
    # --- posture through the swing (early extension / loss of posture / head)
    m["hips_toward_ball_P4_T"] = round(X(hip[p4] - hip[p1]), 3)
    m["hips_toward_ball_P7_T"] = round(X(hip[p7] - hip[p1]), 3)
    rear = P[:, R_HIP]  # trail hip is nearest the camera's "butt line"
    m["butt_line_P7_T"] = round(X(rear[p7] - rear[p1]), 3)
    m["spine_tilt_change_P4_deg"] = round(spine(p4) - spine(p1), 1)
    m["spine_tilt_change_P7_deg"] = round(spine(p7) - spine(p1), 1)
    m["head_rise_P4_T"] = round(Y(P[p4, NOSE] - P[p1, NOSE]), 3)
    m["head_change_P7_T"] = round(Y(P[p7, NOSE] - P[p1, NOSE]), 3)
    m["head_toward_ball_P7_T"] = round(X(P[p7, NOSE] - P[p1, NOSE]), 3)
    m["trail_knee_P4_deg"] = round(_joint(P[p4, R_HIP], P[p4, R_KN], P[p4, R_AN]), 1)
    m["trail_heel_lift_P7_T"] = round(Y(P[p7, R_HEEL] - P[p1, R_HEEL]), 3)
    # --- top of the swing
    m["hands_height_P4_T"] = round(Y(hands[p4] - sh[p4]), 3)  # hands above shoulder line
    m["hands_depth_P4_T"] = round(-X(hands[p4] - sh[p4]), 3)  # hands behind shoulders (away from ball)
    m["lead_arm_P4_deg"] = round(_ang((P[p4, L_WR] - P[p4, L_SH]) * [toward, 1]), 1)
    club = track["club"]

    def club_ang(t, span=2):
        rows = [club[i, 0] for i in range(max(0, t - span), min(len(club), t + span + 1)) if not np.isnan(club[i, 0])]
        return round(float(np.median(rows)), 1) if rows else None

    m["shaft_angle_P4_deg"] = club_ang(p4)  # image angle of shaft at top (y up, +x toward ball side flipped below)
    # --- delivery: hand path (shallow / steep proxy)
    m["hands_P6_vs_P2_height_T"] = round(Y(hands[p6] - hands[p2]), 3)  # below backswing path = shallower
    m["hands_P6_vs_P2_depth_T"] = round(-X(hands[p6] - hands[p2]), 3)  # + = hands deeper/behind on the way down
    m["hands_P7_vs_P1_height_T"] = round(Y(hands[p7] - hands[p1]), 3)  # + = hands higher at impact than address
    m["hands_P7_vs_P1_out_T"] = round(X(hands[p7] - hands[p1]), 3)  # + = hands farther from the body at impact
    # --- finish
    m["finish_hands_height_T"] = round(Y(hands[p10] - sh[p10]), 3)
    m["finish_spine_deg"] = round(spine(p10), 1)
    t = result["tempo"]
    for k in ("backswing_s", "downswing_s", "ratio", "takeaway_s", "transition_s"):
        m[k] = t[k]
    m.update(extended_metrics(track, result, P, toward, T))
    return m


# ---------------------------------------------------------------------------------------------
# Extended checks (TPI line tests, tilt maintenance, hand path, slot, width, trail side).
# All positions are converted to "golfer coordinates": x = toward the ball (+), y = up (+), in
# address torso lengths T, origin at the address hip centre. Right-handed golfer, trail = right.
# ---------------------------------------------------------------------------------------------
L_EAR, R_EAR = 7, 8


def _gc(P, toward, T, origin):
    """Image px -> golfer coordinates (x toward ball, y up, torso units)."""
    G = np.empty_like(P)
    G[..., 0] = (P[..., 0] - origin[0]) * toward / T
    G[..., 1] = -(P[..., 1] - origin[1]) / T
    return G


def _deg_between(u, v):
    cosv = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-9)
    return float(np.degrees(np.arccos(np.clip(cosv, -1, 1))))


def _normal_up(u):
    """Unit normal of a line direction u that points up (+y): 'above the line'."""
    n = np.array([-u[1], u[0]])
    if n[1] < 0:
        n = -n
    return n / (np.linalg.norm(n) + 1e-9)


def _line_elev(u):
    """Elevation (deg) of an undirected line that rises away from the ball: 0 = flat, 90 = vertical."""
    psi = np.degrees(np.arctan2(u[1], u[0])) % 180.0
    return float((180.0 - psi) % 180.0)


def shaft_dir(track, toward, t, span=3, min_strength=40, prefer=None):
    """Unit shaft direction (grip -> clubhead) in golfer coords near frame t, or None.

    Uses the median of valid moving-pixel rays within +-span frames. The motion tracker only sees the
    shaft while it moves, so a static address shaft is read from the first frames of the takeaway.
    """
    club = track["club"]
    frames = range(max(0, t - span), min(len(club), t + span + 1)) if prefer is None else prefer
    angs = [
        club[i, 0] for i in frames if 0 <= i < len(club) and not np.isnan(club[i, 0]) and club[i, 1] >= min_strength
    ]
    if not angs:
        return None
    # circular median via unit vectors
    v = np.array([[np.cos(np.radians(a)), np.sin(np.radians(a))] for a in angs])
    ref = np.median(v, axis=0)
    ref = ref / (np.linalg.norm(ref) + 1e-9)
    return np.array([ref[0] * toward, ref[1]])


def extended_metrics(track, result, P, toward, T):
    fps = result["capture_fps"]
    f = {e["p"]: e["frame"] for e in result["events"]}
    p1, p2, p3, p4, p5, p6, p7, p8, p9 = (f[k] for k in ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9"))
    hip_img = (P[:, L_HIP] + P[:, R_HIP]) / 2
    G = _gc(P, toward, T, hip_img[p1])
    hip = (G[:, L_HIP] + G[:, R_HIP]) / 2
    sh = (G[:, L_SH] + G[:, R_SH]) / 2
    hands = (G[:, L_WR] + G[:, R_WR]) / 2
    m = {}
    r3 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 3)
    r1 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 1)

    # --- forward tilt as in Yamamoto 2023: trail ear -> trail hip line vs horizontal (deg) --------
    def tilt(t):
        v = G[t, R_EAR] - G[t, R_HIP]  # ear is up and toward the ball from the hip
        return float(np.degrees(np.arctan2(v[1], abs(v[0]) + 1e-9)))

    seq = np.array([tilt(t) for t in range(p1, p7 + 1)])
    m["tilt_ear_hip_P1_deg"] = r1(tilt(p1))
    m["tilt_change_P4_deg"] = r1(tilt(p4) - tilt(p1))  # + = more upright (stood up) by the top
    m["tilt_change_P7_deg"] = r1(tilt(p7) - tilt(p1))  # + = more upright at impact
    m["tilt_change_P4_P7_deg"] = r1(tilt(p7) - tilt(p4))  # tilt maintenance top -> impact
    m["tilt_sd_P1_P7_deg"] = r1(np.std(seq))  # within-swing variability (Yamamoto)

    # --- TPI posture line: ear offset from the P1 ear-hip line (loss of posture) ----------------
    a, b = G[p1, R_HIP], G[p1, R_EAR]
    u = (b - a) / (np.linalg.norm(b - a) + 1e-9)
    n = np.array([-u[1], u[0]])
    if n[0] > 0:  # normal pointing away from the ball (behind / up the back)
        n = -n
    m["ear_off_posture_line_P4_T"] = r3(np.dot(G[p4, R_EAR] - a, n))  # + = head moved back / up off the line
    m["ear_off_posture_line_P7_T"] = r3(np.dot(G[p7, R_EAR] - a, n))

    # --- TPI tailbone line (early extension): most posterior hip keypoint vs address ------------
    post = np.minimum(G[:, L_HIP, 0], G[:, R_HIP, 0])  # the hip farthest from the ball
    m["tailbone_line_P4_T"] = r3(post[p4] - post[p1])  # <= 0: glutes stay on / behind the line
    m["tailbone_line_P7_T"] = r3(post[p7] - post[p1])  # + = pelvis moved toward the ball
    cross = [t for t in range(p4, p7 + 1) if post[t] - post[p1] > 0.10]
    m["tailbone_cross_before_impact_s"] = round((p7 - cross[0]) / fps, 3) if cross else 0.0

    # --- TPI dot on the trail hip (hiking) --------------------------------------------------------
    m["trail_hip_rise_P4_P5_T"] = r3(G[p5, R_HIP, 1] - G[p4, R_HIP, 1])
    m["trail_hip_rise_P4_P6_T"] = r3(G[p6, R_HIP, 1] - G[p4, R_HIP, 1])
    m["hips_toward_ball_P4_P6_T"] = r3(hip[p6, 0] - hip[p4, 0])

    # --- flat shoulder plane (TPI line test): lead shoulder at P4 vs a line parallel to the P1 spine
    #     through the trail shoulder at P1. + = above the line (flatter turn).
    spine_u = sh[p1] - hip[p1]
    spine_u = spine_u / (np.linalg.norm(spine_u) + 1e-9)
    # the spine leans toward the ball, so the upward normal points up and back: + = lead shoulder sits
    # above the line (a flatter turn); - = it worked down toward the ball (turn on the spine tilt)
    m["flat_shoulder_P4_T"] = r3(np.dot(G[p4, L_SH] - G[p1, R_SH], _normal_up(spine_u)))
    m["shoulder_line_P4_deg"] = r1(np.degrees(np.arctan2(*(G[p4, L_SH] - G[p4, R_SH])[::-1])))

    # --- hand path: downswing vs backswing at the lead-arm-parallel checkpoints (P5 vs P3) -------
    m["hands_P5_vs_P3_out_T"] = r3(hands[p5, 0] - hands[p3, 0])  # + = hands farther out on the way down
    m["hands_P5_vs_P3_height_T"] = r3(hands[p5, 1] - hands[p3, 1])  # + = hands higher on the way down

    # --- TPI slot: line A = address shaft line, line B = shaft line at P3; hands vs the slot -----
    takeaway = list(range(p1 + 1, p1 + max(3, int(0.35 * (p2 - p1))) + 1))
    uA = shaft_dir(track, toward, p1, prefer=takeaway, min_strength=25)
    uB = shaft_dir(track, toward, p3, span=2)
    m["address_shaft_elev_deg"] = r1(_line_elev(uA)) if uA is not None else None
    m["shaft_P3_elev_deg"] = r1(_line_elev(uB)) if uB is not None else None
    if uA is not None and uB is not None:
        nA, nB = _normal_up(uA), _normal_up(uB)
        dB = np.array([np.dot(hands[t] - hands[p3], nB) for t in range(p4, p6 + 1)])
        dA6 = float(np.dot(hands[p6] - hands[p1], nA))
        # sustained (2-frame) maximum above line B between P5 and P6
        seg = dB[p5 - p4 :]
        sus = max((min(seg[i], seg[i + 1]) for i in range(len(seg) - 1)), default=seg[0] if len(seg) else np.nan)
        m["slot_above_B_P5_P6_T"] = r3(sus)
        m["slot_above_B_P5_T"] = r3(dB[p5 - p4])
        m["slot_vs_A_P6_T"] = r3(dA6)  # - = hands under the address shaft line
    else:
        m["slot_above_B_P5_P6_T"] = m["slot_above_B_P5_T"] = m["slot_vs_A_P6_T"] = None
    u6 = shaft_dir(track, toward, p6, span=3, min_strength=25)
    m["shaft_P6_vs_address_deg"] = r1(_line_elev(u6) - _line_elev(uA)) if (u6 is not None and uA is not None) else None

    # --- casting proxy: lead arm vs shaft angle at the wrist (180 = straight line, 90 = an L) -----
    def arm_shaft(t, span=2):
        u = shaft_dir(track, toward, t, span=span)
        if u is None:
            return None
        return 180.0 - _deg_between(G[t, L_WR] - G[t, L_SH], u)

    for k, t in (("P4", p4), ("P5", p5), ("P6", p6)):
        m[f"arm_shaft_{k}_deg"] = r1(arm_shaft(t))
    rel = None
    for t in range(p4 + 1, p7 + 1):
        a_ = arm_shaft(t, span=0)
        if a_ is not None and a_ > 150:
            rel = (p7 - t) / fps
            break
    m["release_150_before_impact_s"] = round(rel, 3) if rel is not None else None

    # --- top: width and trail arm (flying elbow) -------------------------------------------------
    head = G[:, NOSE]
    m["hands_head_dist_P4_T"] = r3(np.linalg.norm(hands[p4] - head[p4]))
    ua = G[p4, R_EL] - G[p4, R_SH]
    m["trail_upper_arm_P4_deg"] = r1(np.degrees(np.arctan2(-ua[0], -ua[1])))  # 0 = straight down, + = toward the back
    m["trail_elbow_behind_shoulder_P4_T"] = r3(G[p4, R_SH, 0] - G[p4, R_EL, 0])

    # --- after impact: late buckle and trail heel (hanging-back proxy) ---------------------------
    m["hip_drop_P7_P9_T"] = r3(hip[p7, 1] - min(hip[p7 : p9 + 1, 1]))
    m["trail_heel_lift_P8_T"] = r3(G[p8, R_HEEL, 1] - G[p1, R_HEEL, 1])
    return m


def face_on_metrics(track, result):
    """Face-on checks only (sway, slide, hip shift, upper-body lean). x = toward the target (+), y = up.

    In a face-on view the target line runs across the image, so lateral motion is visible; plane and
    toward-the-ball motion are not. The target side is read from which shoulder is the lead (left) one.
    """
    fps = result["capture_fps"]
    win = 9 if fps >= 100 else 5
    P = _pts(track, win)
    f = {e["p"]: e["frame"] for e in result["events"]}
    p1, p4, p6, p7 = (f[k] for k in ("P1", "P4", "P6", "P7"))
    hip = (P[:, L_HIP] + P[:, R_HIP]) / 2
    sh = (P[:, L_SH] + P[:, R_SH]) / 2
    T = float(np.linalg.norm(sh[p1] - hip[p1]))
    tgt = np.sign(P[p1, L_SH, 0] - P[p1, R_SH, 0]) or 1.0  # lead side is toward the target
    X = lambda v: float(v * tgt / T)
    lean = lambda t: float(
        np.degrees(np.arctan2((sh[t, 0] - hip[t, 0]) * tgt, -(sh[t, 1] - hip[t, 1])))
    )  # + = upper body toward target
    m = {
        "fo_trail_hip_sway_P4_T": round(
            -X(P[p4, R_HIP, 0] - P[p1, R_HIP, 0]), 3
        ),  # + = trail hip moved away from target
        "fo_hip_shift_P7_T": round(X(hip[p7, 0] - hip[p1, 0]), 3),  # + = pelvis toward target at impact
        "fo_lead_hip_slide_P7_T": round(X(P[p7, L_HIP, 0] - P[p1, L_HIP, 0]), 3),
        "fo_head_shift_P4_T": round(X(P[p4, NOSE, 0] - P[p1, NOSE, 0]), 3),
        "fo_upper_lunge_P4_P6_T": round(X((sh[p6, 0] - sh[p4, 0]) - (hip[p6, 0] - hip[p4, 0])), 3),
        "fo_trunk_lean_P1_deg": round(lean(p1), 1),
        "fo_trunk_lean_P4_deg": round(lean(p4), 1),  # + at the top = reverse-spine look
        "fo_trunk_lean_P7_deg": round(lean(p7), 1),
    }
    t = result["tempo"]
    for k in ("backswing_s", "downswing_s", "ratio", "takeaway_s", "transition_s"):
        m[k] = t[k]
    return m


# Which body parts each v2 metric (and the posture/hip metrics above) needs in frame. Used to switch a
# metric off for a clip where that part is cut off (e.g. a waist-up framing).
GROUPS = {
    "head": [0, 7, 8],
    "shoulders": [11, 12],
    "arms": [13, 14, 15, 16],
    "hips": [23, 24],
    "knees": [25, 26],
    "feet": [27, 28, 29, 30],
}
METRIC_NEEDS = {
    "address_trail_knee_deg": ["hips", "knees", "feet"],
    "trail_knee_P4_deg": ["hips", "knees", "feet"],
    "trail_heel_lift_P7_T": ["feet"],
    "trail_heel_lift_P8_T": ["feet"],
    "hips_toward_ball_P4_T": ["hips"],
    "hips_toward_ball_P7_T": ["hips"],
    "butt_line_P7_T": ["hips"],
    "tailbone_line_P4_T": ["hips"],
    "tailbone_line_P7_T": ["hips"],
    "tailbone_cross_before_impact_s": ["hips"],
    "trail_hip_rise_P4_P5_T": ["hips"],
    "trail_hip_rise_P4_P6_T": ["hips"],
    "hips_toward_ball_P4_P6_T": ["hips"],
    "hip_drop_P7_P9_T": ["hips"],
    "tilt_ear_hip_P1_deg": ["hips", "head"],
    "tilt_change_P4_deg": ["hips", "head"],
    "tilt_change_P7_deg": ["hips", "head"],
    "tilt_change_P4_P7_deg": ["hips", "head"],
    "tilt_sd_P1_P7_deg": ["hips", "head"],
    "ear_off_posture_line_P4_T": ["hips", "head"],
    "ear_off_posture_line_P7_T": ["hips", "head"],
    "address_spine_tilt_deg": ["hips", "shoulders"],
    "spine_tilt_change_P4_deg": ["hips", "shoulders"],
    "spine_tilt_change_P7_deg": ["hips", "shoulders"],
    "finish_spine_deg": ["hips", "shoulders"],
    "flat_shoulder_P4_T": ["hips", "shoulders"],
}


def coverage(track, result, margin=0.01):
    """Share of P1-P10 frames where each body group is inside the image (normalised coords)."""
    lm = track["lm"]
    f = {e["p"]: e["frame"] for e in result["events"]}
    frames = [f[p] for p in ("P1", "P4", "P5", "P6", "P7", "P8", "P9")]
    out = {}
    for g, idx in GROUPS.items():
        pts = lm[frames][:, idx, :]
        inside = (
            (pts[..., 0] > margin)
            & (pts[..., 0] < 1 - margin)
            & (pts[..., 1] > margin)
            & (pts[..., 1] < 1 - margin)
            & (pts[..., 3] > 0.3)
        )
        out[g] = round(float(np.mean(inside)), 2)
    return out


def drop_uncovered(m, cov, need=0.8):
    """Set metrics to None when a body part they need is out of frame; returns the list of dropped keys."""
    dropped = []
    for k, groups in METRIC_NEEDS.items():
        if k in m and m[k] is not None and any(cov.get(g, 1) < need for g in groups):
            m[k] = None
            dropped.append(k)
    return dropped


def club_estimate(m, track, result):
    """Rough club class from the address shaft angle and club length (club length in torso units).

    driver: flattest shaft and longest club; fairway: long club, a bit steeper; iron: the rest. The cut-offs
    were set on one golfer's swings filmed down the line at hand height; pass the club explicitly when you know it.
    """
    f = {e["p"]: e["frame"] for e in result["events"]}
    tip = track["club"][f["P1"] + 1 : f["P2"], 2]
    length = float(np.nanmedian(tip)) if np.isfinite(tip).any() else None
    el = m.get("address_shaft_elev_deg")
    if el is None or length is None:
        return None, length
    if el <= 47.5 and length >= 2.25:
        return "driver", round(length, 2)
    if length >= 2.15:
        return "fairway", round(length, 2)
    return "iron", round(length, 2)


# Visual validation verdicts from development testing (one golfer, about 50 down-the-line swings, geometry drawn on
# the frames of the most extreme swings per metric). 'valid' = the drawn geometry matched the frames; 'descriptor' =
# plausible but only for comparing a golfer with their own baseline; 'unreliable' = the frames showed the measurement
# is often wrong from down the line, so it never drives a check.
VERDICTS = {
    "tilt_ear_hip_P1_deg": ("valid", "Ear and hip keypoints sit on the body at P1, P4 and P7."),
    "tilt_change_P4_deg": ("valid", "Small changes; matched the frames."),
    "tilt_change_P7_deg": ("valid", "The largest values visibly stood up at impact."),
    "tilt_change_P4_P7_deg": ("valid", "Same check as above."),
    "tilt_sd_P1_P7_deg": ("descriptor", "Narrow spread; slow motion reads a little higher than real time."),
    "ear_off_posture_line_P4_T": ("valid", "The ear stayed near the address ear-hip line at the top."),
    "ear_off_posture_line_P7_T": ("valid", "The ear ended slightly in front of the line at impact on most swings."),
    "tailbone_line_P4_T": ("valid", "The back hip moved behind the line at the top, as expected."),
    "tailbone_line_P7_T": (
        "valid",
        "The highest values visibly moved the backside toward the ball; the lowest stayed on the line. Keypoint proxy, not the silhouette edge.",
    ),
    "tailbone_cross_before_impact_s": ("descriptor", "Real-time clips read 0 (too few frames); use slow motion."),
    "trail_hip_rise_P4_P5_T": ("valid", "The trail hip keypoint sits on the hip."),
    "trail_hip_rise_P4_P6_T": ("valid", "Same check; the most-rising swings stayed level by eye."),
    "hips_toward_ball_P4_P6_T": ("valid", "Hip centre motion; slow motion and real time agreed."),
    "flat_shoulder_P4_T": ("valid", "The lead shoulder keypoint sits on the front of the chest at P4."),
    "shoulder_line_P4_deg": ("descriptor", "The shoulder line is foreshortened from down the line."),
    "hands_P5_vs_P3_out_T": (
        "descriptor",
        "Hands are tracked well; the hips moving toward the ball also pushes this up.",
    ),
    "hands_P5_vs_P3_height_T": ("descriptor", "Hand keypoints; fine."),
    "address_shaft_elev_deg": ("valid", "Separated drivers from irons when spot-checked on the clubheads."),
    "shaft_P3_elev_deg": ("valid", "The drawn P3 line followed the real shaft."),
    "slot_above_B_P5_P6_T": (
        "descriptor",
        "Lines followed the shafts, but slow motion and real time disagreed (real time has 1-2 frames between P5 and P6) and the TPI margin flagged most normal swings from a standard camera.",
    ),
    "slot_above_B_P5_T": ("descriptor", "As above."),
    "slot_vs_A_P6_T": (
        "descriptor",
        "The hands sat above the address line at P6 on every swing (they are higher than at address); only useful against a personal baseline.",
    ),
    "shaft_P6_vs_address_deg": (
        "unreliable",
        "The shaft points near the lens at P6; values were all over the place. Not used.",
    ),
    "arm_shaft_P4_deg": ("descriptor", "Shaft line correct at the top; the arm is foreshortened."),
    "arm_shaft_P5_deg": (
        "unreliable",
        "Arm and shaft both point near the lens at P5; the 2D angle is meaningless on the extremes.",
    ),
    "arm_shaft_P6_deg": ("unreliable", "The tracker often grabbed a wrong ray at P6. Not used."),
    "release_150_before_impact_s": ("unreliable", "Built on the P5/P6 arm-shaft angle; needs face-on video."),
    "hands_head_dist_P4_T": ("valid", "Hands and head are visible at the top."),
    "trail_upper_arm_P4_deg": (
        "descriptor",
        "The 2D upper-arm angle was near horizontal on every top from a standard camera; elbow direction is not visible.",
    ),
    "trail_elbow_behind_shoulder_P4_T": (
        "descriptor",
        "The elbow keypoint sits on the elbow; only meaningful against a personal baseline.",
    ),
    "hip_drop_P7_P9_T": ("descriptor", "Small values; no visible dip."),
    "trail_heel_lift_P8_T": (
        "valid",
        "The heel keypoint is visible; the trail heel was clearly up by P8 on almost every swing.",
    ),
}


def session_consistency(per_swing):
    """Swing-to-swing tempo spread for a session (Grober 2010: pros' SD is a few % of the mean)."""
    out = {}
    for k in ("backswing_s", "downswing_s", "ratio"):
        v = np.array([m[k] for m in per_swing if m.get(k) is not None], float)
        if len(v) >= 2:
            out[k] = {
                "n": int(len(v)),
                "median": round(float(np.median(v)), 3),
                "sd": round(float(np.std(v, ddof=1)), 4),
                "cv_pct": round(float(np.std(v, ddof=1) / np.mean(v) * 100), 1),
            }
        elif len(v) == 1:
            out[k] = {"n": 1, "median": round(float(v[0]), 3), "sd": None, "cv_pct": None}
    return out


METRIC_INFO = {
    "address_spine_tilt_deg": (
        "Forward bend at address",
        "deg",
        "How far your upper body tilts toward the ball at setup.",
    ),
    "address_trail_knee_deg": ("Trail knee at address", "deg", "Trail knee angle at setup (180 = straight)."),
    "address_hands_from_shoulders_T": (
        "Arm hang at address",
        "T",
        "Hands ahead of the shoulders at setup; near 0 = arms hang straight down.",
    ),
    "hips_toward_ball_P4_T": ("Hips toward ball at the top", "T", "Positive = hips moved toward the ball by the top."),
    "hips_toward_ball_P7_T": (
        "Hips toward ball at impact",
        "T",
        "Positive = early extension (hips move toward the ball).",
    ),
    "butt_line_P7_T": (
        "Trail hip off the butt line at impact",
        "T",
        "Positive = trail hip moved toward the ball from address.",
    ),
    "spine_tilt_change_P4_deg": ("Posture change to the top", "deg", "Negative = standing up in the backswing."),
    "spine_tilt_change_P7_deg": (
        "Posture change to impact",
        "deg",
        "Negative = standing up (losing posture) into impact.",
    ),
    "head_rise_P4_T": ("Head height change to the top", "T", "Positive = head rose in the backswing."),
    "head_change_P7_T": ("Head height change to impact", "T", "Negative = head dropped by impact."),
    "head_toward_ball_P7_T": ("Head toward ball at impact", "T", "Positive = head moved toward the ball."),
    "trail_knee_P4_deg": ("Trail knee at the top", "deg", "Higher than address = trail leg straightened."),
    "trail_heel_lift_P7_T": ("Trail heel lift at impact", "T", "How far the trail heel is off the ground at impact."),
    "hands_height_P4_T": ("Hands height at the top", "T", "Hands above the shoulder line at the top."),
    "hands_depth_P4_T": ("Hands depth at the top", "T", "Hands behind the shoulders (away from the ball) at the top."),
    "lead_arm_P4_deg": ("Lead arm at the top", "deg", "Lead arm angle in the image at the top."),
    "shaft_angle_P4_deg": ("Shaft direction at the top", "deg", "Image angle of the shaft at the top."),
    "hands_P6_vs_P2_height_T": (
        "Hands at P6 vs P2 (height)",
        "T",
        "Negative = hands come down lower than they went back (shallower).",
    ),
    "hands_P6_vs_P2_depth_T": (
        "Hands at P6 vs P2 (depth)",
        "T",
        "Positive = hands come down deeper / more behind than they went back.",
    ),
    "hands_P7_vs_P1_height_T": (
        "Hands at impact vs address (height)",
        "T",
        "Positive = hands higher at impact than at setup.",
    ),
    "hands_P7_vs_P1_out_T": (
        "Hands at impact vs address (out)",
        "T",
        "Positive = hands farther from the body at impact.",
    ),
    "finish_hands_height_T": ("Hands height at the finish", "T", "Hands above the shoulder line at the finish."),
    "finish_spine_deg": ("Finish posture", "deg", "Upper-body lean at the finish."),
    "backswing_s": ("Backswing time", "s", "P1 to P4, real seconds."),
    "downswing_s": ("Downswing time", "s", "P4 to P7, real seconds."),
    "ratio": ("Tempo ratio", ":1", "Backswing time / downswing time."),
    "takeaway_s": ("Takeaway time", "s", "P1 to P2."),
    "transition_s": ("Transition time", "s", "P4 to P5."),
    "tilt_ear_hip_P1_deg": (
        "Forward tilt at address (ear-hip)",
        "deg",
        "Trail ear to trail hip line vs horizontal, as in Yamamoto 2023 (lower = more bent over).",
    ),
    "tilt_change_P4_deg": ("Tilt change to the top", "deg", "Positive = more upright at the top than at address."),
    "tilt_change_P7_deg": (
        "Tilt change to impact",
        "deg",
        "Positive = more upright at impact than at address (lost forward tilt).",
    ),
    "tilt_change_P4_P7_deg": ("Tilt change top to impact", "deg", "Positive = stood up between the top and impact."),
    "tilt_sd_P1_P7_deg": (
        "Tilt wobble within the swing",
        "deg",
        "Standard deviation of the ear-hip tilt from address to impact (Yamamoto 2023).",
    ),
    "ear_off_posture_line_P4_T": (
        "Head off the posture line at the top",
        "T",
        "Trail ear distance from the address ear-hip line; positive = back/up off it.",
    ),
    "ear_off_posture_line_P7_T": (
        "Head off the posture line at impact",
        "T",
        "Trail ear distance from the address ear-hip line at impact.",
    ),
    "tailbone_line_P4_T": (
        "Tailbone line at the top",
        "T",
        "Back of the pelvis vs its address line; positive = moved toward the ball.",
    ),
    "tailbone_line_P7_T": (
        "Tailbone line at impact",
        "T",
        "Back of the pelvis vs its address line at impact; positive = toward the ball (TPI early extension).",
    ),
    "tailbone_cross_before_impact_s": (
        "Pelvis crosses the line before impact",
        "s",
        "How long before impact the pelvis was 0.1 T past its address line (0 = never).",
    ),
    "trail_hip_rise_P4_P5_T": (
        "Trail hip rise, top to P5",
        "T",
        "TPI dot-on-the-trail-hip check; positive = hip rose.",
    ),
    "trail_hip_rise_P4_P6_T": ("Trail hip rise, top to P6", "T", "Positive = trail hip rose in transition (hiking)."),
    "hips_toward_ball_P4_P6_T": (
        "Hips toward ball, top to P6",
        "T",
        "Positive = hips moved toward the ball early in the downswing.",
    ),
    "flat_shoulder_P4_T": (
        "Lead shoulder vs spine line at the top",
        "T",
        "TPI flat-shoulder-plane line test; positive = lead shoulder above the line.",
    ),
    "shoulder_line_P4_deg": (
        "Shoulder line at the top",
        "deg",
        "Image angle of the trail-to-lead shoulder line at the top.",
    ),
    "hands_P5_vs_P3_out_T": (
        "Hands at P5 vs P3 (out)",
        "T",
        "Positive = hands farther from the body coming down than going back.",
    ),
    "hands_P5_vs_P3_height_T": (
        "Hands at P5 vs P3 (height)",
        "T",
        "Positive = hands higher coming down than going back.",
    ),
    "address_shaft_elev_deg": ("Shaft angle at address", "deg", "Address shaft line above horizontal in the image."),
    "shaft_P3_elev_deg": ("Shaft angle at P3", "deg", "Shaft line above horizontal at lead-arm parallel going back."),
    "slot_above_B_P5_P6_T": (
        "Hands above the slot, P5-P6",
        "T",
        "TPI slot test: hands above the P3 shaft line (positive = over the top).",
    ),
    "slot_above_B_P5_T": ("Hands vs P3 shaft line at P5", "T", "Positive = above the P3 shaft line."),
    "slot_vs_A_P6_T": (
        "Hands vs address shaft line at P6",
        "T",
        "Negative = hands under the address shaft line (deep / from the inside).",
    ),
    "shaft_P6_vs_address_deg": (
        "Shaft at P6 vs address shaft line",
        "deg",
        "Positive = steeper than the address shaft line, negative = flatter.",
    ),
    "arm_shaft_P4_deg": (
        "Lead arm-shaft angle at the top",
        "deg",
        "Angle at the wrist between lead arm and shaft (90 = L, 180 = straight).",
    ),
    "arm_shaft_P5_deg": (
        "Lead arm-shaft angle at P5",
        "deg",
        "Wrist set kept at lead-arm parallel down (lower = more lag).",
    ),
    "arm_shaft_P6_deg": ("Lead arm-shaft angle at P6", "deg", "Wrist set at shaft parallel down."),
    "release_150_before_impact_s": (
        "Release timing",
        "s",
        "Seconds before impact that the arm-shaft angle passed 150 deg (bigger = earlier release).",
    ),
    "hands_head_dist_P4_T": ("Hands-to-head width at the top", "T", "Distance from hands to head at the top."),
    "trail_upper_arm_P4_deg": (
        "Trail upper arm at the top",
        "deg",
        "Trail upper arm from straight down; positive = pointing behind.",
    ),
    "trail_elbow_behind_shoulder_P4_T": (
        "Trail elbow behind shoulder at the top",
        "T",
        "Positive = trail elbow behind the trail shoulder.",
    ),
    "hip_drop_P7_P9_T": ("Hip drop after impact", "T", "How far the hips sink after impact (late buckle check)."),
    "trail_heel_lift_P8_T": ("Trail heel lift at P8", "T", "Trail heel off the ground just after impact."),
}

FACE_ON_INFO = {
    "fo_trail_hip_sway_P4_T": (
        "Trail hip sway to the top",
        "T",
        "Face-on: trail hip moving away from the target by the top (TPI sway).",
    ),
    "fo_hip_shift_P7_T": (
        "Hip shift at impact",
        "T",
        "Face-on: pelvis centre toward the target at impact (TPI norm about 4 in).",
    ),
    "fo_lead_hip_slide_P7_T": ("Lead hip slide at impact", "T", "Face-on: lead hip toward the target at impact."),
    "fo_head_shift_P4_T": (
        "Head shift to the top",
        "T",
        "Face-on: head toward the target by the top (negative = moved back).",
    ),
    "fo_upper_lunge_P4_P6_T": (
        "Upper body vs hips, top to P6",
        "T",
        "Face-on: chest shift minus hip shift toward the target (TPI forward lunge).",
    ),
    "fo_trunk_lean_P1_deg": (
        "Trunk lean at address",
        "deg",
        "Face-on: shoulders-over-hips lean; negative = away from the target.",
    ),
    "fo_trunk_lean_P4_deg": (
        "Trunk lean at the top",
        "deg",
        "Face-on: positive = upper body toward the target (reverse-spine look).",
    ),
    "fo_trunk_lean_P7_deg": ("Trunk lean at impact", "deg", "Face-on: negative = upper body behind the ball."),
}
