"""Command line interface.

swingpositions doctor | quickstart | analyze | coach | viewer | explain | profile | baseline | track | fit | evaluate |
model | mcp. Exit codes: see swingpositions.errors (0 ok, 1 error, 2 usage/invalid input, 3 no swing found,
4 setup not ready, 5 network/download failure).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .errors import SwingError, classify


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


def _print_json(doc):
    print(json.dumps(doc, indent=2, ensure_ascii=False), flush=True)


def cmd_analyze(args):
    from .analyzer import load_params
    from .report import write_stills
    from .summary import analyze_input, analyze_summary, capture_fps_warning
    from .tracking import save_track

    params = load_params(args.params)
    if not args.input.lower().endswith(".npz") and not os.path.exists(args.input):
        raise FileNotFoundError(args.input)
    doc, track, video_path = analyze_input(
        args.input,
        capture_fps=args.capture_fps,
        params=params,
        progress=_err,
        frame_progress=_progress if args.verbose else None,
    )
    if args.save_track:
        save_track(track, args.save_track)
        _err(f"wrote track {args.save_track}")
    text = json.dumps(doc, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
        _err(f"wrote {args.out}")
    elif not args.json:
        print(text)
    for s in doc["swings"]:
        frames = " ".join(f"{e['p']}={e['frame']}" for e in s["events"])
        t = s["tempo"]
        _err(
            f"swing {s['index']} ({doc['capture_fps']} fps, {doc['capture_fps_source']}): {frames} | "
            f"backswing {t['backswing_s']:.2f}s downswing {t['downswing_s']:.2f}s ratio {t['ratio']:.1f}:1"
        )
    warnings = []
    note = capture_fps_warning(doc)
    if note:
        warnings.append(note)
        _err(f"note: {note}")
    if args.stills:
        if video_path is None:
            warnings.append("--stills needs the video, not a saved track; skipped")
            _err("--stills needs the video, not a saved track; skipped")
        else:
            paths = write_stills(video_path, doc, track, args.stills)
            _err(f"wrote {len(paths)} stills to {args.stills}")
    if args.json:
        summary = analyze_summary(doc, args.input, args.out, warnings)
        if not args.out:
            summary["document"] = doc
        _print_json(summary)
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
        if args.json:
            raise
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
    if not args.baseline:
        _err("note: no --baseline given, so only research ranges were used (build one with `swingpositions baseline`)")
    if args.json:
        from .summary import coach_summary

        _print_json(coach_summary(rep, args.out))
        return 0
    print(rep["headline"])
    if rep["priority"]:
        print(f"priority: {rep['priority']} | {rep['priority_reason']}")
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


def cmd_doctor(args):
    from . import doctor

    doc = doctor.run(fix=args.fix, offline=args.offline)
    if args.json:
        _print_json(doc)
    else:
        print(doctor.format_text(doc))
    return doc["exit_code"]


def _open_later(url, delay=0.6):
    import threading
    import webbrowser

    threading.Timer(delay, lambda: webbrowser.open(url)).start()


def cmd_quickstart(args):
    from . import quickstart
    from .viewer import make_server

    summary = quickstart.run(
        args.videos,
        example=args.example,
        coach_profile=args.coach,
        out=args.out,
        capture_fps=args.capture_fps,
        ffmpeg=args.ffmpeg,
        retrack=args.retrack,
        progress=_err,
    )
    srv = None
    if summary["viewer"] and (args.serve is not None or args.open):
        port = args.serve if args.serve is not None else 8000
        try:
            srv = make_server(summary["viewer"]["dir"], port)
        except OSError:
            if args.serve is not None:
                raise
            srv = make_server(summary["viewer"]["dir"], 0)  # 8000 busy: any free port
        summary["viewer"]["url"] = f"http://127.0.0.1:{srv.server_address[1]}/"
        quickstart._write_json(os.path.join(summary["out_dir"], "summary.json"), summary)
    if args.json:
        _print_json(summary)
    else:
        print(quickstart.format_text(summary), flush=True)
    if srv is not None:
        url = summary["viewer"]["url"]
        _err(f"serving the viewer at {url}  (Ctrl+C to stop)")
        if args.open:
            _open_later(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
    return 0


def cmd_explain(args):
    from .explain import explain, format_text

    doc = explain(args.topic)
    if args.json:
        _print_json(doc)
    else:
        print(format_text(doc))
    return 0


def cmd_profile(args):
    from importlib import resources

    if args.action == "template":
        name = f"data/{args.kind}-profile.example.json"
        print(resources.files("swingpositions").joinpath(name).read_text(), end="")
        return 0
    from .coach.engine import load_kb
    from .coach.profiles import COACH_SCHEMA, PLAYER_SCHEMA, load_coach, load_json, load_player

    if not args.file:
        raise SwingError(
            "give the profile file to check", code=2, kind="usage", hint="swingpositions profile validate coach.json"
        )
    kb = load_kb()
    kind = args.kind
    if kind == "auto":
        schema = load_json(args.file).get("schema") if isinstance(load_json(args.file), dict) else None
        kind = "player" if schema == PLAYER_SCHEMA else "coach"
    if kind == "coach":
        doc = load_coach(args.file, {f["id"] for f in kb["faults"]})
        what = f"coach profile ({COACH_SCHEMA}) for {doc['name']}"
    else:
        load_player(args.file, set(kb.get("ball_flight_patterns", {})))
        what = f"player profile ({PLAYER_SCHEMA})"
    if args.json:
        _print_json({"schema": "swingpositions/profile-check.v1", "ok": True, "kind": kind, "file": args.file})
    else:
        print(f"OK: {args.file} is a valid {what}")
    return 0


def agent_guide_text():
    """The agent guide (docs/agent-guide.md): packaged in the wheel, read from the source tree otherwise."""
    from importlib import resources

    node = resources.files("swingpositions").joinpath("data/agent-guide.md")
    if node.is_file():
        return node.read_text(encoding="utf-8")
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "agent-guide.md")
    with open(src, encoding="utf-8") as f:
        return f.read()


def cmd_guide(args):
    print(agent_guide_text(), end="")
    return 0


def cmd_mcp(args):
    from .mcp_server import serve_stdio

    return serve_stdio(out_dir=args.out_dir)


def build_parser():
    ap = argparse.ArgumentParser(
        prog="swingpositions",
        description="Golf swing P1-P10 positions and tempo from a down-the-line video (right-handed golfer).",
        epilog="New here, or an AI agent setting this up? Read `swingpositions guide` first, then run `swingpositions "
        "doctor` and `swingpositions quickstart --example` (or `quickstart VIDEO ...`); add --json for "
        "machine-readable output.",
    )
    ap.add_argument("--version", action="version", version=f"swingpositions {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser(
        "doctor",
        help="check this machine is ready (Python, MediaPipe, pose model, cache, ffmpeg)",
        description="Each check reports ok / warn / fail with a one-line fix. Exit 0 when nothing fails, 4 when a "
        "check fails. Only when the pose model is not cached, one HEAD request checks its download URL "
        "(--offline skips it).",
    )
    d.add_argument("--json", action="store_true", help="machine-readable output")
    d.add_argument("--fix", action="store_true", help="download the pose model if it is missing or corrupt")
    d.add_argument("--offline", action="store_true", help="no network at all (skip the model URL check)")
    d.set_defaults(func=cmd_doctor)

    q = sub.add_parser(
        "quickstart",
        help="one command from videos (or --example) to positions, tempo, a coach read and the viewer",
        description="Analyse every video, write a Coach Brain read, build the viewer and print a summary with next "
        "steps. Network: the pose model download (once, if missing) and, with --example, the example clips from "
        "GitHub (once, unless run inside a clone). Works offline with local videos and a cached model.",
    )
    q.add_argument("videos", nargs="*", metavar="VIDEO", help="swing videos filmed down the line")
    q.add_argument("--example", action="store_true", help="use the three example swings from the repository")
    q.add_argument("--coach", metavar="coach.json", help="your coach's profile (swingpositions profile template coach)")
    q.add_argument(
        "--out",
        default="swingpositions-results",
        metavar="DIR",
        help="output folder (default ./swingpositions-results)",
    )
    q.add_argument("--capture-fps", type=int, default=None, help="real capture rate for every video (120, 240, 60, 30)")
    q.add_argument("--serve", type=int, metavar="PORT", help="after building, serve the viewer on 127.0.0.1:PORT")
    q.add_argument("--open", action="store_true", help="open the viewer in the browser (serves on 8000 if no --serve)")
    q.add_argument("--ffmpeg", default="auto", help="ffmpeg binary, 'auto' (PATH) or 'none' to copy videos as-is")
    q.add_argument(
        "--retrack",
        action="store_true",
        help="with --example: run pose estimation on the clips instead of using their saved tracks",
    )
    q.add_argument("--json", action="store_true", help="print the JSON summary (for agents) instead of text")
    q.set_defaults(func=cmd_quickstart)

    gd = sub.add_parser(
        "guide",
        help="print the guide for AI agents (onboarding script, explanations, troubleshooting, JSON shapes)",
    )
    gd.set_defaults(func=cmd_guide)

    x = sub.add_parser("explain", help="plain-language explanation of a position (P1-P10) or a topic")
    x.add_argument(
        "topic", nargs="?", help="P1..P10, tempo, confidence, flags, capture-fps, video-limits, filming or coach"
    )
    x.add_argument("--json", action="store_true")
    x.set_defaults(func=cmd_explain)

    pr = sub.add_parser("profile", help="coach/player profile: print a template or validate a file")
    pr.add_argument("action", choices=["template", "validate"])
    pr.add_argument("file", nargs="?", help="profile to validate")
    pr.add_argument(
        "--kind",
        choices=["coach", "player", "auto"],
        default=None,
        help='template: coach (default) or player; validate: auto-detected from "schema"',
    )
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(func=cmd_profile)

    mc = sub.add_parser(
        "mcp",
        help="run the MCP server on stdio (needs `pip install swingpositions[mcp]`)",
        description="Local Model Context Protocol server for AI agents: doctor, analyze_video, coach, build_viewer, "
        "explain_position. Outputs are written only under --out-dir.",
    )
    mc.add_argument(
        "--out-dir",
        default="swingpositions-results",
        metavar="DIR",
        help="the only folder the tools write to (default ./swingpositions-results)",
    )
    mc.set_defaults(func=cmd_mcp)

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
    a.add_argument("--json", action="store_true", help="print a compact JSON summary (for agents) on stdout")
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
    c.add_argument("--json", action="store_true", help="print a JSON summary (headline, priority, paths) on stdout")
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
    if getattr(args, "cmd", None) == "profile" and args.kind is None:
        args.kind = "coach" if args.action == "template" else "auto"
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - every failure becomes a message, a hint and a documented exit code
        if os.environ.get("SWINGPOSITIONS_DEBUG"):
            raise
        err = classify(exc)
        if getattr(args, "json", False):
            from .summary import error_doc

            _print_json(error_doc(err))
        _err(f"error: {err.message}")
        if err.hint:
            _err(f"hint: {err.hint}")
        return err.code


if __name__ == "__main__":
    sys.exit(main())
