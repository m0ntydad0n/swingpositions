"""Synthetic demo for the viewer: stick-figure swing videos, analysed from their synthetic tracks.

`swingpositions viewer --demo --out DIR` builds a viewer site without any real footage:

1. ``synthetic.synthetic_track`` generates a pose/club track for each demo swing, with planted P-positions.
2. The real analyzer (``analyze_video_track``) runs on that track (not on pixels) and its output goes
   through ``report.build_result``, exactly as `swingpositions analyze` would write it.
3. The same track is drawn with OpenCV as a simple stick figure with a club, one video frame per track
   frame. Slow-motion demo swings use phone "flattened" semantics: 120 (or 240) captured frames per real
   second, stored on a 30 fps timeline, so they play 4x (8x) slower than real time. Real-time ones are 30 fps.
4. ``viewer.build_site`` turns results + videos into the site, with the planted positions as the
   optional ``reference`` field ("Planted (synthetic truth)").
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile

import numpy as np

from .features import L_HIP, L_SHOULDER, L_WRIST, NOSE, R_HIP, R_SHOULDER, R_WRIST, SHORT

SIZE = (540, 720)  # rendered frame size (3:4)
TORSO_PX = 130.0

# name, capture fps, takeaway start times, tempo, (backswing, downswing, follow-through) stretch, seed
DEMO_SWINGS = [
    ("demo-slowmo-a", 120, [1.0], 1.00, (0.80, 1.10, 1.0), 11),
    ("demo-slowmo-b", 120, [1.0], 1.00, (0.86, 1.00, 1.0), 12),
    ("demo-slowmo-c", 120, [1.0], 1.00, (0.74, 1.12, 0.9), 13),
    ("demo-slowmo-240", 240, [0.8], 1.00, (0.80, 1.05, 0.8), 14),
    ("demo-realtime-a", 30, [1.0], 1.00, (0.85, 1.00, 1.0), 15),
    ("demo-range-pair", 30, [1.0, 6.5], 1.00, (0.78, 1.15, 1.0), 16),
]
REFERENCE_LABEL = "Planted (synthetic truth)"


def _interp_nan(x):
    x = np.asarray(x, float).copy()
    ok = ~np.isnan(x)
    if ok.sum() == 0:
        return np.zeros_like(x)
    idx = np.arange(len(x))
    x[~ok] = np.interp(idx[~ok], idx[ok], x[ok])
    return x


def _elbow(shoulder, hand, upper, fore, bend):
    """Elbow position for a two-segment arm (bend: +1 / -1 picks the side the elbow bends to)."""
    d = hand - shoulder
    dist = float(np.hypot(*d))
    if dist < 1e-6:
        return shoulder
    if dist >= upper + fore:
        return shoulder + d * upper / (upper + fore)
    a = (upper**2 - fore**2 + dist**2) / (2 * dist)
    h = np.sqrt(max(upper**2 - a**2, 0.0))
    base = shoulder + d * a / dist
    perp = np.array([-d[1], d[0]]) / dist
    return base + bend * h * perp


def render_frames(track, truth, size=SIZE, torso_px=TORSO_PX):
    """Yield BGR frames (uint8) drawing the track as a stick-figure golfer with a club and a ball."""
    import cv2

    W, H = size
    lm = np.asarray(track["lm"], float)
    T = len(lm)
    px = lambda j, t: np.array([lm[t, j, 0] * W, lm[t, j, 1] * H])  # noqa: E731
    tip = _interp_nan(np.asarray(track["club"], float)[:, 4])
    impacts = [int(round(tr["P7"])) for tr in truth]
    addresses = [int(round(tr["P1"])) for tr in truth]

    # background: sky gradient over a mown-grass band
    hip0 = (px(L_HIP, 0) + px(R_HIP, 0)) / 2
    ground_y = int(hip0[1] + 1.62 * torso_px)
    bg = np.zeros((H, W, 3), np.uint8)
    for y in range(H):
        if y < ground_y:
            k = y / max(1, ground_y)
            bg[y] = (int(236 - 30 * k), int(226 - 12 * k), int(206 - 2 * k))
        else:
            k = (y - ground_y) / max(1, H - ground_y)
            band = 10 if ((y - ground_y) // 18) % 2 else 0
            bg[y] = (int(70 - 20 * k + band), int(128 - 30 * k + band), int(84 - 25 * k + band))
    cv2.line(bg, (0, ground_y), (W, ground_y), (60, 96, 66), 2, cv2.LINE_AA)
    cv2.putText(bg, "synthetic demo", (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (90, 90, 90), 1, cv2.LINE_AA)

    ink = (40, 44, 36)
    skin = (150, 180, 214)
    shirt = (96, 74, 46)
    club_col = (225, 225, 230)
    upper, fore = 0.62 * torso_px, 0.62 * torso_px
    L = 1.5 * torso_px

    def club_head(t):
        hands = (px(L_WRIST, t) + px(R_WRIST, t)) / 2
        dy = float(np.clip(tip[t] * 0.75, -1.45, 1.45)) * torso_px
        dx = np.sqrt(max(L**2 - dy**2, 0.0))
        return hands, hands + np.array([dx, -dy])

    ball = None
    for t in range(T):
        im = bg.copy()
        ls, rs = px(L_SHOULDER, t), px(R_SHOULDER, t)
        lh, rh = px(L_HIP, t), px(R_HIP, t)
        sc, hc = (ls + rs) / 2, (lh + rh) / 2
        nose = px(NOSE, t)
        hands, head = club_head(t)
        # the ball sits where the clubhead is at address and leaves at impact
        swing_i = max([i for i, a in enumerate(addresses) if a <= t + 30] or [0])
        if t <= impacts[swing_i]:
            _, ball_at = club_head(max(0, min(T - 1, addresses[swing_i])))
            ball = (int(ball_at[0] + 8), int(min(ground_y - 7, ball_at[1])))
        else:
            ball = None
        if ball is not None:
            cv2.circle(im, ball, 7, (250, 250, 250), -1, cv2.LINE_AA)
            cv2.circle(im, ball, 7, (170, 170, 170), 1, cv2.LINE_AA)
        # legs
        for hip, side in ((lh, -1), (rh, 1)):
            knee = hip + np.array([0.18 * torso_px, 0.82 * torso_px])
            foot = np.array([hip[0] + side * 0.12 * torso_px + 0.05 * torso_px, ground_y - 4])
            cv2.line(im, tuple(hip.astype(int)), tuple(knee.astype(int)), ink, 13, cv2.LINE_AA)
            cv2.line(im, tuple(knee.astype(int)), tuple(foot.astype(int)), ink, 11, cv2.LINE_AA)
            cv2.ellipse(im, (int(foot[0] + 10), int(foot[1])), (18, 6), 0, 0, 360, ink, -1, cv2.LINE_AA)
        # torso
        poly = np.array([ls, rs, rh, lh]).astype(np.int32)
        cv2.fillConvexPoly(im, poly, shirt, cv2.LINE_AA)
        cv2.line(im, tuple(sc.astype(int)), tuple(hc.astype(int)), shirt, 30, cv2.LINE_AA)
        # club (behind the arms)
        cv2.line(im, tuple(hands.astype(int)), tuple(head.astype(int)), club_col, 4, cv2.LINE_AA)
        cv2.line(im, tuple(hands.astype(int)), tuple(head.astype(int)), (120, 120, 120), 1, cv2.LINE_AA)
        cv2.circle(im, tuple(head.astype(int)), 8, (70, 70, 74), -1, cv2.LINE_AA)
        # arms
        for sh, wr, bend in ((ls, px(L_WRIST, t), -1), (rs, px(R_WRIST, t), 1)):
            el = _elbow(sh, wr, upper, fore, bend)
            cv2.line(im, tuple(sh.astype(int)), tuple(el.astype(int)), shirt, 12, cv2.LINE_AA)
            cv2.line(im, tuple(el.astype(int)), tuple(wr.astype(int)), skin, 10, cv2.LINE_AA)
        cv2.circle(im, tuple(hands.astype(int)), 8, skin, -1, cv2.LINE_AA)
        # head and cap
        r = int(0.24 * torso_px)
        cv2.circle(im, tuple(nose.astype(int)), r, skin, -1, cv2.LINE_AA)
        cv2.ellipse(
            im,
            (int(nose[0]), int(nose[1] - r * 0.35)),
            (r + 2, int(r * 0.75)),
            0,
            180,
            360,
            (50, 60, 150),
            -1,
            cv2.LINE_AA,
        )
        yield im


def _open_writer(path, fps, size):
    import cv2

    for code in ("avc1", "mp4v"):
        w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*code), float(fps), size)
        if w.isOpened():
            return w
        w.release()
    raise OSError("OpenCV could not open a video writer")


def write_video(track, truth, path, size=SIZE, ffmpeg=None):
    """Render the track into a video at its stored frame rate. Returns the number of frames written."""
    fps = float(track["fps"])
    n = 0
    if ffmpeg:
        import subprocess

        cmd = [
            ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{size[0]}x{size[1]}",
            "-r", f"{fps:g}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-an", str(path),
        ]  # fmt: skip
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for im in render_frames(track, truth, size):
                proc.stdin.write(im.tobytes())
                n += 1
            proc.stdin.close()
            err = proc.stderr.read()
        finally:
            rc = proc.wait()
        if rc != 0:
            raise OSError(f"ffmpeg failed writing {path}: {err.decode(errors='replace').strip()}")
        return n
    w = _open_writer(path, fps, size)
    try:
        for im in render_frames(track, truth, size):
            w.write(im)
            n += 1
    finally:
        w.release()
    return n


def demo_results(swings=None):
    """Generate and analyse the demo swings without rendering anything.

    Yields (name, track, truth, result document, reference {swing id: planted frames}) per demo video.
    """
    from .analyzer import analyze_video_track
    from .report import build_result
    from .synthetic import scaled_times, synthetic_track

    for name, capture, starts, tempo, (b, d, f), seed in swings or DEMO_SWINGS:
        track, truth = synthetic_track(
            capture_fps=capture,
            swings=starts,
            tempo=tempo,
            seed=seed,
            size=SIZE,
            torso_px=TORSO_PX,
            times=scaled_times(b, d, f),
        )
        fps, source, results = analyze_video_track(track)
        video = {
            "name": f"{name}.mp4",
            "stored_fps": float(track["fps"]),
            "frames": int(len(track["lm"])),
            "width": SIZE[0],
            "height": SIZE[1],
        }
        doc = build_result(results, fps, source, video=video, track=track)
        many = len(doc["swings"]) > 1
        reference = {}
        for s in doc["swings"]:
            # match each detected swing to the planted swing whose impact is nearest
            p7 = s["events"][6]["frame"]
            tr = min(truth, key=lambda x: abs(x["P7"] - p7))
            sid = f"{name}-{s['index']}" if many else name
            reference[sid] = [int(round(tr[p])) for p in SHORT]
        yield name, track, truth, doc, reference


def make_demo_inputs(work_dir, swings=None, ffmpeg=None):
    """Generate, analyse and render the demo swings into work_dir.

    Returns (inputs for build_site, reference {swing id: frames}).
    """
    from .tracking import save_track

    os.makedirs(work_dir, exist_ok=True)
    inputs, reference = [], {}
    for name, track, truth, doc, ref in demo_results(swings):
        video_path = os.path.join(work_dir, f"{name}.mp4")
        frames = write_video(track, truth, video_path, ffmpeg=ffmpeg)
        if frames != doc["video"]["frames"]:
            raise OSError(f"{name}: rendered {frames} frames for a {doc['video']['frames']}-frame track")
        with open(os.path.join(work_dir, f"{name}.json"), "w") as fh:
            json.dump(doc, fh, indent=2)
            fh.write("\n")
        save_track(track, os.path.join(work_dir, f"{name}.npz"))
        reference.update(ref)
        inputs.append((doc, video_path))
    return inputs, reference


def build_demo(out_dir, ffmpeg="auto", work_dir=None, swings=None, keep_work=False):
    """Build the demo site in out_dir. Returns the data.json document."""
    from .viewer import build_site, find_ffmpeg

    ff = find_ffmpeg(ffmpeg)
    tmp = work_dir or tempfile.mkdtemp(prefix="swingpositions-demo-")
    try:
        inputs, reference = make_demo_inputs(tmp, swings=swings, ffmpeg=ff)
        return build_site(
            inputs,
            out_dir,
            title="Swing positions demo",
            intro="Synthetic demo: stick-figure swings drawn from generated tracks, no real footage.",
            accuracy="bundled",
            reference=reference,
            reference_label=REFERENCE_LABEL,
            ffmpeg=ff or "none",
        )
    finally:
        if not work_dir and not keep_work:
            shutil.rmtree(tmp, ignore_errors=True)
