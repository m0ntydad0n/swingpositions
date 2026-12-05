"""Command line interface: swingpositions analyze | track | fit | evaluate | model | viewer | coach | baseline."""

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


def cmd_coach(args):
    from .coach import coach
    from .coach.profiles import ProfileError

    try:
        rep, md = coach(
            args.results,
            tracks=args.track,
            clubs=args.club,
            coach_path=args.coach,
            player_path=args.player,
            baseline_path=args.baseline,
            label=args.label,
            viewer_url=args.viewer_url,
            progress=_err,
        )
    except ProfileError as exc:
        _err(f"error: profile problem\n  {exc}")
        return 2
    os.makedirs(args.out, exist_ok=True)
    rp = os.path.join(args.out, "coach_report.json")
    with open(rp, "w") as f:
        json.dump(rep, f, indent=1, ensure_ascii=False)
        f.write("\n")
    mp = os.path.join(args.out, "READOUT.md")
    with open(mp, "w") as f:
        f.write(md)
    _err(f"wrote {rp} and {mp} (number check OK)")
    print(rep["headline"])
    if rep["priority"]:
        print(f"priority: {rep['priority']} | {rep['priority_reason']}")
    if not args.baseline:
        _err("note: no --baseline given, so only research ranges were used (build one with `swingpositions baseline`)")
    return 0


def cmd_baseline(args):
    from .coach import baseline

    doc = baseline(args.results, tracks=args.track, clubs=args.club, label=args.label, progress=_err)
    with open(args.out, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    _err(f"wrote {args.out}: {doc['n_swings']} swings, {len(doc['bands'])} measurements")
    if doc["n_swings"] < 10:
        _err("note: fewer than 10 swings; personal bands are rough (20-50 swings of your normal swing work best)")
    return 0


def cmd_viewer(args):
    from .viewer import build_site, load_reference, serve

    if args.demo and args.results:
        _err("--demo builds the synthetic demo; give either --demo or result files, not both")
        return 2
    if args.demo:
        from .demo import build_demo

        data = build_demo(args.out, ffmpeg=args.ffmpeg)
        _err(f"built the demo viewer in {args.out}: {len(data['swings'])} synthetic swings")
    elif args.results:
        videos = list(args.video or [])
        if videos and len(videos) != len(args.results):
            _err(f"give one --video per result ({len(args.results)} results, {len(videos)} videos)")
            return 2
        inputs = []
        for i, rpath in enumerate(args.results):
            with open(rpath) as f:
                doc = json.load(f)
            if videos:
                vpath = videos[i]
            else:
                name = (doc.get("video") or {}).get("name")
                vpath = os.path.join(os.path.dirname(os.path.abspath(rpath)), name) if name else None
                if not vpath or not os.path.isfile(vpath):
                    _err(f"{rpath}: video not found next to the result; pass --video")
                    return 2
            inputs.append((doc, vpath))
        back = None
        if args.back_link:
            href, _, label = args.back_link.partition("=")
            back = {"href": href, "label": label or "Back"}
        data = build_site(
            inputs,
            args.out,
            title=args.title,
            intro=args.intro,
            back_link=back,
            accuracy=args.accuracy,
            reference=load_reference(args.reference) if args.reference else None,
            reference_label=args.reference_label,
            ffmpeg=args.ffmpeg,
            width=args.width,
            coach_report=args.coach_report,
        )
        _err(f"built the viewer in {args.out}: {len(data['swings'])} swings")
    elif args.serve is None:
        _err("nothing to do: give result files, --demo, or --serve to preview an existing site")
        return 2
    if args.serve is not None:
        return serve(args.out, args.serve)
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

    v = sub.add_parser(
        "viewer",
        help="build a static web viewer from analyze results and their videos",
        description="Build a self-contained static site (index.html, js, css, data.json, media/, stills/) "
        "for reviewing and correcting positions. See docs/viewer.md.",
    )
    v.add_argument("results", nargs="*", metavar="RESULT.json", help="result files from `swingpositions analyze`")
    v.add_argument(
        "--video",
        action="append",
        metavar="VIDEO",
        help="the video for each result, in the same order (default: the result's video name next to it)",
    )
    v.add_argument("--out", required=True, metavar="DIR", help="output directory for the site")
    v.add_argument("--serve", type=int, metavar="PORT", help="after building, serve DIR on 127.0.0.1:PORT")
    v.add_argument("--demo", action="store_true", help="build the synthetic demo (no video needed)")
    v.add_argument("--title", help='site title (default "Swing positions")')
    v.add_argument("--intro", help="one line shown under the title")
    v.add_argument("--back-link", metavar="URL=LABEL", help="optional link back to a parent site, e.g. '../=My site'")
    v.add_argument(
        "--accuracy",
        default="bundled",
        metavar="bundled|none|ROWS.json",
        help="accuracy table on the About page: the bundled parameters' figures (default), none, "
        "or rows written by `swingpositions evaluate --out`",
    )
    v.add_argument("--reference", metavar="LABELS.json", help="a person's picks to show next to the analyzer's")
    v.add_argument("--reference-label", default="Reference pick", help="what to call those picks")
    v.add_argument("--ffmpeg", default="auto", help="ffmpeg binary, 'auto' (PATH) or 'none' to copy videos as-is")
    v.add_argument("--width", type=int, default=432, help="clip width in pixels when re-encoding (default 432)")
    v.add_argument(
        "--coach-report",
        metavar="coach_report.json",
        help="add the Coach tab and knowledge library from `swingpositions coach` (same results, same order)",
    )
    v.set_defaults(func=cmd_viewer)

    def swing_inputs(p):
        p.add_argument("results", nargs="+", metavar="RESULT.json", help="result files from `swingpositions analyze`")
        p.add_argument(
            "--track",
            action="append",
            metavar="NPZ",
            help="the track for each result, in order (default: <result>.npz next to it, else the video is tracked)",
        )
        p.add_argument(
            "--club",
            action="append",
            choices=["driver", "fairway", "iron"],
            help="club for each swing, in order (default: estimated from the address shaft angle and club length)",
        )
        p.add_argument("--label", help='what to call these swings, e.g. "Range, 3 March"')

    c = sub.add_parser(
        "coach",
        help="evidence-graded coaching read of analysed swings (report + READOUT.md)",
        description="Measure the swings, compare them with research ranges (and your own baseline if given), pick at "
        "most one priority and write coach_report.json and READOUT.md. Coach Brain organises evidence; it does not "
        "replace a coach. See docs/coach-brain.md.",
    )
    swing_inputs(c)
    c.add_argument("--coach", metavar="coach.json", help="your coach's profile (docs/coach-profile.example.json)")
    c.add_argument("--player", metavar="player.json", help="your player profile (docs/player-profile.example.json)")
    c.add_argument("--baseline", metavar="baseline.json", help="your baseline from `swingpositions baseline`")
    c.add_argument(
        "--viewer-url", metavar="URL", help="link swings in READOUT.md to this viewer (built with --coach-report)"
    )
    c.add_argument("--out", required=True, metavar="DIR", help="output directory")
    c.set_defaults(func=cmd_coach)

    b = sub.add_parser(
        "baseline",
        help="build your personal baseline from your own analysed swings",
        description="Per-measurement bands (10th/25th/50th/75th/90th percentile, overall and per club) from your own "
        "swings, for `swingpositions coach --baseline`. Use 20-50 swings of your normal swing.",
    )
    swing_inputs(b)
    b.add_argument("--out", required=True, metavar="baseline.json")
    b.set_defaults(func=cmd_baseline)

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
