"""Per-frame geometric features from pose landmarks (image y grows downward).

All lengths are normalised by the address torso length (shoulder centre to hip centre), so features do
not depend on how far the camera is from the golfer. Angles are in degrees in the image plane, measured
from the +x axis with y pointing UP (90 = straight up).

Landmark indices follow the MediaPipe Pose 33-point topology: 0 nose, 11/12 left/right shoulder,
15/16 left/right wrist, 19/20 left/right index finger, 23/24 left/right hip. For a right-handed golfer
the left side is the lead side.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import medfilt, savgol_filter

SHORT = ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10"]

LABELS = {
    "P1": "Address",
    "P2": "Shaft parallel · backswing",
    "P3": "Lead arm parallel · backswing",
    "P4": "Top",
    "P5": "Lead arm parallel · downswing",
    "P6": "Shaft parallel · downswing",
    "P7": "Impact",
    "P8": "Shaft parallel · follow-through",
    "P9": "Trail arm parallel · follow-through",
    "P10": "Finish",
}

# MediaPipe Pose landmark indices used by the analyzer
NOSE, L_SHOULDER, R_SHOULDER = 0, 11, 12
L_WRIST, R_WRIST, L_INDEX, R_INDEX = 15, 16, 19, 20
L_HIP, R_HIP = 23, 24


def smooth(x, win=9, poly=2):
    """Gap-fill (linear), knock out single-frame glitches (median 5), then Savitzky-Golay smooth."""
    x = np.asarray(x, float)
    if np.isnan(x).any():
        idx = np.arange(len(x))
        good = ~np.isnan(x)
        if not good.any():
            return np.zeros_like(x)
        x = np.interp(idx, idx[good], x[good])
    if len(x) < 5:
        return x
    x = medfilt(x, 5)
    if len(x) < win:
        return x
    return savgol_filter(x, win, poly)


def angle(dx, dy_img):
    """Angle of an image-space vector in degrees with y pointing up."""
    return np.degrees(np.arctan2(-dy_img, dx))


def clip_features(lm, size, win=9):
    """Hand, arm and body features for one clip.

    lm: (T, 33, >=2) landmarks with x, y normalised to the full frame. size: (W, H) in pixels.
    Returns (features dict of (T,) arrays, T0 address torso length in pixels).
    """
    W, H = size
    P = np.asarray(lm)[:, :, :2].astype(float).copy()
    P[:, :, 0] *= W
    P[:, :, 1] *= H

    def f(j):
        return smooth(P[:, j, 0], win), smooth(P[:, j, 1], win)

    ls, rs, lw, rw = f(L_SHOULDER), f(R_SHOULDER), f(L_WRIST), f(R_WRIST)
    lh, rh = f(L_HIP), f(R_HIP)
    li, ri = f(L_INDEX), f(R_INDEX)
    sh = ((ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2)
    hp = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
    torso = np.hypot(sh[0] - hp[0], sh[1] - hp[1])
    T0 = float(np.median(torso[:20]))
    hand = ((lw[0] + rw[0] + li[0] + ri[0]) / 4, (lw[1] + rw[1] + li[1] + ri[1]) / 4)
    feats = {
        "hand_x": (hand[0] - hp[0]) / T0,
        "hand_y": -(hand[1] - hp[1]) / T0,  # height above hip centre (up positive)
        "hand_rel_sh_y": -(hand[1] - sh[1]) / T0,  # height relative to the shoulders
        "lead_arm_ang": angle(lw[0] - ls[0], lw[1] - ls[1]),
        "trail_arm_ang": angle(rw[0] - rs[0], rw[1] - rs[1]),
        "shoulder_x": (sh[0] - hp[0]) / T0,
        "head_y": -(smooth(P[:, NOSE, 1], win) - hp[1]) / T0,
        "hip_x": hp[0] / T0,
    }
    vx = np.gradient(feats["hand_x"])
    vy = np.gradient(feats["hand_y"])
    feats["hand_vx"] = vx
    feats["hand_vy"] = vy
    feats["hand_speed"] = np.hypot(vx, vy)
    return feats, T0
