"""Command line interface: swingpositions analyze | track | fit | evaluate | model."""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__


def _err(msg):
    print(msg, file=sys.stderr)


def _progress(t, n):
    if n:
        _err(f"  tracking frame {t}/{n}")


def _load_input(path, args):
    """(track, video_info dict or None, video path or None) from a video or a saved .npz track."""
    from .tracking import load_track, track_video
    from .video import probe

    if path.lower().endswith(".npz"):
        tr = load_track(path)
        return tr, {"name": os.path.basename(path), "stored_fps": float(tr.get("fps", 30.0))}, None
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    info = probe(path)
    _err(f"tracking {info.name}: {info.frames} frames at {info.stored_fps:g} fps ...")
    tr = track_video(path, progress=_progress if args.verbose else None)
    video = {
        "name": info.name,
        "stored_fps": info.stored_fps,
        "frames": int(len(tr["lm"])),
        "width": info.width,
        "height": info.height,
    }
    return tr, video, path


def cmd_analyze(args):
    from .analyzer import analyze_video_track, load_params
    from .report import build_result, write_stills
    from .tracking import save_track

    params = load_params(args.params)
    track, video, video_path = _load_input(args.input, args)
    if args.save_track:
        save_track(track, args.save_track)
        _err(f"wrote track {args.save_track}")
    fps, source, results = analyze_video_track(track, params, capture_fps=args.capture_fps)
    doc = build_result(results, fps, source, video=video, track=track)
    text = json.dumps(doc, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
        _err(f"wrote {args.out}")
    else:
        print(text)
    for s in doc["swings"]:
        frames = " ".join(f"{e['p']}={e['frame']}" for e in s["events"])
        t = s["tempo"]
        _err(
            f"swing {s['index']} ({doc['capture_fps']} fps, {doc['capture_fps_source']}): {frames} | "
            f"backswing {t['backswing_s']:.2f}s downswing {t['downswing_s']:.2f}s ratio {t['ratio']:.1f}:1"
        )
    if source == "downswing-length" and doc["stored_fps"] and doc["capture_fps"] != round(doc["stored_fps"]):
        _err(f"note: treated as {doc['capture_fps']} fps slow motion; pass --capture-fps if that is wrong")
    if args.stills:
        if video_path is None:
            _err("--stills needs the video, not a saved track; skipped")
        else:
            paths = write_stills(video_path, doc, track, args.stills)
            _err(f"wrote {len(paths)} stills to {args.stills}")
    return 0


def cmd_track(args):
    from .tracking import save_track

    track, _, _ = _load_input(args.video, args)
    save_track(track, args.out)
    _err(f"wrote {args.out} ({len(track['lm'])} frames)")
    return 0


def cmd_fit(args):
    from .fit import fit, load_dataset

    data, missing = load_dataset(args.labels, args.tracks_dir)
    for sid in missing:
        _err(f"no track for {sid}; skipped")
    if not data:
        _err("no labelled swings with tracks")
        return 2
    P = fit(data)
    text = json.dumps(P, indent=1)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
        _err(f"fitted on {len(data)} swings; wrote {args.out}")
    else:
        print(text)
    return 0


def cmd_evaluate(args):
    from .analyzer import load_params
    from .evaluate import fixed_params, format_summary, leave_one_out
    from .fit import load_dataset

    data, missing = load_dataset(args.labels, args.tracks_dir)
    for sid in missing:
        _err(f"no track for {sid}; skipped")
    if not data:
        _err("no labelled swings with tracks")
        return 2
    if args.params:
        rows = fixed_params(data, load_params(args.params))
        title = f"fixed parameters ({os.path.basename(args.params)}), {len(data)} swings"
    else:
        prog = (lambda j, n: _err(f"  fold {j}/{n}")) if args.verbose else None
        rows = leave_one_out(data, progress=prog)
        title = f"leave-one-swing-out, {len(data)} swings"
    print(format_summary(rows, title))
    if args.out:
        with open(args.out, "w") as f:
            json.dump(rows, f, indent=1)
        _err(f"wrote {args.out}")
    return 0


def cmd_model(args):
    from .models import MODEL_TERMS_URL, MODEL_URL, download_model, ensure_model, model_path

    if args.action == "path":
        print(model_path())
        return 0
    p = model_path()
    if p.exists() and not args.force:
        print(f"model already present: {p}")
    elif os.environ.get("SWINGPOSITIONS_MODEL"):
        ensure_model()
    else:
        p = download_model(dest=p)
        print(f"downloaded {MODEL_URL}\n  -> {p}")
    print(f"model terms: {MODEL_TERMS_URL}")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(
        prog="swingpositions",
        description="Golf swing P1-P10 positions and tempo from a down-the-line video (right-handed golfer).",
    )
    ap.add_argument("--version", action="version", version=f"swingpositions {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="find P1-P10 and tempo for every swing in a video")
    a.add_argument("input", help="video file, or a track saved with `swingpositions track` (.npz)")
    a.add_argument(
        "--capture-fps",
        type=int,
        default=None,
        help="real capture rate, e.g. 120 or 240 for slow motion, 30/60 for real time "
        "(default: inferred from the downswing length)",
    )
    a.add_argument("--out", help="write the result JSON here (default: stdout)")
    a.add_argument("--stills", metavar="DIR", help="write one JPEG per P-position per swing into DIR")
    a.add_argument("--params", help="parameters JSON from `swingpositions fit` (default: bundled)")
    a.add_argument("--save-track", metavar="NPZ", help="also save the pose/club track for re-analysis or fitting")
    a.add_argument("-v", "--verbose", action="store_true")
    a.set_defaults(func=cmd_analyze)

    t = sub.add_parser("track", help="track pose and club through a video and save it (.npz)")
    t.add_argument("video")
    t.add_argument("--out", required=True, help="output .npz path")
    t.add_argument("-v", "--verbose", action="store_true")
    t.set_defaults(func=cmd_track)

    f = sub.add_parser("fit", help="fit parameters from your own labelled swings")
    f.add_argument("labels", help="labels JSON (see docs/labels.md)")
    f.add_argument("tracks_dir", help="directory of <swing id>.npz tracks")
    f.add_argument("--out", help="write parameters JSON here (default: stdout)")
    f.set_defaults(func=cmd_fit)

    e = sub.add_parser("evaluate", help="accuracy against labelled swings (leave-one-swing-out by default)")
    e.add_argument("labels")
    e.add_argument("tracks_dir")
    e.add_argument("--params", help="evaluate this fixed parameter set instead of leave-one-out refits")
    e.add_argument("--out", help="write per-position error rows (JSON) here")
    e.add_argument("-v", "--verbose", action="store_true")
    e.set_defaults(func=cmd_evaluate)

    m = sub.add_parser("model", help="manage the MediaPipe pose model (downloaded on first use)")
    m.add_argument("action", choices=["download", "path"])
    m.add_argument("--force", action="store_true", help="download again even if present")
    m.set_defaults(func=cmd_model)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, OSError, ValueError) as exc:
        _err(f"error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
