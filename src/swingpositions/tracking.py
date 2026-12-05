"""Per-frame tracking for one video: body pose and the club shaft.

A track is a dict (saved as .npz by ``swingpositions track``):
  lm     (T,33,4)  pose landmarks: x, y normalised to the full frame, z, visibility (NaN = no golfer)
  club   (T,5)     shaft from moving pixels: ray angle (deg, y up), ray strength (pixel count),
                   tip distance, tip dx, tip dy (torso lengths, relative to the grip; dy up positive)
  crop   (4,)      golfer crop box x0, y0, x1, y1 in full-frame pixels
  size   (2,)      frame width, height
  fps    ()        container (stored) frame rate
  version          swingpositions version that wrote it

Pose: MediaPipe Pose Landmarker (heavy) in VIDEO mode on a crop around the golfer, upscaled so its long
side is 960 px. Club: the shaft is thin and fast, so instead of a detector it is read from pixels that
changed against both neighbouring frames, outside the person mask, around the grip (see club_from_motion).
"""

from __future__ import annotations

import numpy as np

from .video import iter_frames, probe

CROP_LONG_SIDE = 960
MOTION_DIFF_THRESHOLD = 14


def landmarker(model_path, mode, seg=False):
    from mediapipe.tasks.python import BaseOptions, vision

    return vision.PoseLandmarker.create_from_options(
        vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=mode,
            num_poses=1,
            min_pose_detection_confidence=0.3,
            min_pose_presence_confidence=0.3,
            min_tracking_confidence=0.3,
            output_segmentation_masks=seg,
        )
    )


def golfer_box(sample_frames, model_path):
    """Crop box around the golfer from pose detections on a few sample frames (generous above the head
    for the club at the top and the finish)."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import vision

    lmk = landmarker(model_path, vision.RunningMode.IMAGE)
    H, W = sample_frames[0].shape[:2]
    xs, ys = [], []
    try:
        for f in sample_frames[::2]:
            r = lmk.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)))
            if r.pose_landmarks:
                for p in r.pose_landmarks[0]:
                    xs.append(p.x * W)
                    ys.append(p.y * H)
    finally:
        lmk.close()
    if not xs:
        return 0, 0, W, H
    return box_from_points(xs, ys, W, H)


def box_from_points(xs, ys, W, H):
    x0, x1 = np.percentile(xs, 1), np.percentile(xs, 99)
    y0, y1 = np.percentile(ys, 1), np.percentile(ys, 99)
    h = y1 - y0
    cx = (x0 + x1) / 2
    hw = max(x1 - x0, h) * 0.95
    return (int(max(0, cx - hw)), int(max(0, y0 - 0.75 * h)), int(min(W, cx + hw)), int(min(H, y1 + 0.12 * h)))


def club_from_motion(prev, cur, nxt, person, g, T0, off):
    """Shaft direction from moving pixels around the grip.

    moving = pixels that changed against both neighbouring frames, outside the (dilated) person mask, in an
    annulus 0.3-2.5 torso lengths from the grip `g` (full-frame px). The shaft is the dominant ray from the
    grip in a polar histogram; the tip is the farthest moving pixels on that ray. Frames are grayscale
    crops whose top-left corner is at `off` in the full frame.
    Returns [ray angle deg (y up), ray strength (px), tip dist, tip dx, tip dy] in torso units.
    """
    import cv2

    X0, Y0 = off
    d1 = cv2.absdiff(cur, prev)
    d2 = cv2.absdiff(nxt, cur)
    mov = (np.minimum(d1, d2) > MOTION_DIFF_THRESHOLD).astype(np.uint8)
    mov[cv2.dilate(person, np.ones((9, 9), np.uint8)) > 0] = 0
    ys, xs = np.nonzero(mov)
    if len(xs) == 0:
        return [np.nan, 0, np.nan, np.nan, np.nan]
    dx = (xs + X0 - g[0]) / T0
    dy = -(ys + Y0 - g[1]) / T0
    r = np.hypot(dx, dy)
    sel = (r > 0.3) & (r < 2.5)
    dx, dy, r = dx[sel], dy[sel], r[sel]
    if len(r) < 8:
        return [np.nan, int(len(r)), np.nan, np.nan, np.nan]
    th = np.degrees(np.arctan2(dy, dx))
    hist, edges = np.histogram(th, bins=180, range=(-180, 180), weights=np.sqrt(r))
    hs = hist + np.roll(hist, 1) + np.roll(hist, -1)
    k = int(np.argmax(hs))
    ang = (edges[k] + edges[k + 1]) / 2
    on = np.abs(((th - ang) + 180) % 360 - 180) <= 5
    if on.sum() < 6:
        return [ang, int(on.sum()), np.nan, np.nan, np.nan]
    far = r[on] >= np.percentile(r[on], 90)
    return [float(ang), int(on.sum()), float(r[on].max()), float(dx[on][far].mean()), float(dy[on][far].mean())]


def track_video(path, model_path=None, crop=None, progress=None):
    """Track pose and club through a whole video. Returns the track dict described in the module doc.

    Streams frames: the club for frame t is measured once frame t+1 arrives, so memory stays flat for long
    videos.
    """
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import vision

    from . import __version__
    from .models import ensure_model

    model_path = model_path or ensure_model()
    info = probe(path)
    samples = [f for _, f in iter_frames(path, step=8)]
    if not samples:
        raise OSError(f"no frames decoded from {path}")
    H, W = samples[0].shape[:2]
    X0, Y0, X1, Y1 = crop or golfer_box(samples[: max(4, len(samples) // 3)], model_path)
    del samples
    cw, ch = X1 - X0, Y1 - Y0
    scale = CROP_LONG_SIDE / max(cw, ch)
    lmk = landmarker(model_path, vision.RunningMode.VIDEO, seg=True)
    lms, clubs = [], []
    T0 = None
    ring = []  # last three (gray crop, person mask, landmarks px)

    def club_for_middle():
        (g0, _, _), (g1, person, px), (g2, _, _) = ring
        if T0 is None or np.isnan(px[15, 0]):
            return [np.nan] * 5
        g = np.nanmean(px[[15, 16, 19, 20]], axis=0)
        return club_from_motion(g0, g1, g2, person, g, T0, (X0, Y0))

    try:
        for t, f in iter_frames(path):
            crop_img = cv2.resize(
                f[Y0:Y1, X0:X1], (int(cw * scale), int(ch * scale)), interpolation=cv2.INTER_AREA
            )
            r = lmk.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop_img, cv2.COLOR_BGR2RGB)),
                int(t * 10),
            )
            lm = np.full((33, 4), np.nan, np.float32)
            person = np.zeros((ch, cw), np.uint8)
            if r.pose_landmarks:
                for j, p in enumerate(r.pose_landmarks[0]):
                    lm[j] = ((X0 + p.x * cw) / W, (Y0 + p.y * ch) / H, p.z, p.visibility)
                if r.segmentation_masks:
                    m = r.segmentation_masks[0].numpy_view()
                    person = cv2.resize((m > 0.4).astype(np.uint8), (cw, ch), interpolation=cv2.INTER_NEAREST)
            lms.append(lm)
            px = lm[:, :2] * [W, H]
            if T0 is None and not np.isnan(px[11, 0]):
                sh = (px[11] + px[12]) / 2
                hp = (px[23] + px[24]) / 2
                T0 = float(np.hypot(*(sh - hp)))
            gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)[Y0:Y1, X0:X1].copy()
            ring.append((gray, person, px))
            if len(ring) > 3:
                ring.pop(0)
            if len(ring) == 3:
                clubs.append(club_for_middle())  # club for frame t-1
            if progress and t % 30 == 0:
                progress(t, info.frames)
    finally:
        lmk.close()
    T = len(lms)
    club = np.full((T, 5), np.nan)
    if T >= 3:
        club[1 : T - 1] = np.array(clubs, float)
    return {
        "lm": np.array(lms),
        "club": club,
        "crop": np.array([X0, Y0, X1, Y1]),
        "size": np.array([W, H]),
        "fps": np.float64(info.stored_fps),
        "version": np.array(__version__),
    }


def save_track(track, path):
    np.savez_compressed(path, **track)


def load_track(path):
    z = dict(np.load(path, allow_pickle=False))
    if "fps" in z:
        z["fps"] = float(z["fps"])
    return z
