"""`swingpositions quickstart`: from nothing to results in one command.

    swingpositions quickstart VIDEO [VIDEO ...] [--coach coach.json] [--out DIR] [--serve PORT] [--open] [--json]
    swingpositions quickstart --example [...]

Steps: make sure the pose model is there (downloaded once if needed), analyse every video, write a Coach Brain read
of all swings, build the viewer, then print a short summary with the next steps (or a JSON summary with --json).

Output folder (default ./swingpositions-results):
    results/<video name>.json   analyze result (schema_version 1)
    results/<video name>.npz    pose/club track (lets `coach` and refits skip pose estimation)
    coach/coach_report.json, coach/READOUT.md
    site/                       the viewer (open with --serve; any static host works)
    summary.json                the quickstart summary (same as --json)

--example uses the three example swings from the repository (see swingpositions.examples): their committed pose
tracks are analysed, so no pose model is needed; --retrack runs pose estimation on the clips instead.
"""

from __future__ import annotations

import json
import os
import re

from . import __version__
from .errors import NO_SWING, SwingError, classify
from .summary import analyze_input, capture_fps_warning, coach_summary, swing_summaries

SCHEMA = "swingpositions/quickstart.v1"
DEFAULT_OUT = "swingpositions-results"


def _stem(path, used):
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.splitext(os.path.basename(str(path)))[0]).strip("-") or "swing"
    stem, k = base, 2
    while stem in used:
        stem = f"{base}-{k}"
        k += 1
    used.add(stem)
    return stem


def _write_json(path, doc):
    with open(path, "w") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")


def run(
    videos=(),
    *,
    example=False,
    coach_profile=None,
    out=DEFAULT_OUT,
    capture_fps=None,
    ffmpeg="auto",
    retrack=False,
    opener=None,
    progress=None,
):
    """Run the whole pipeline and return the quickstart summary (schema swingpositions/quickstart.v1).

    Raises SwingError when nothing could be analysed or an input is invalid.
    """
    from .coach import coach as run_coach
    from .coach.engine import load_kb
    from .coach.profiles import load_coach
    from .examples import EXAMPLE_LICENSE, EXAMPLE_SWINGS, ensure_examples
    from .models import ensure_model, model_path
    from .tracking import save_track
    from .viewer import build_site, find_ffmpeg

    log = progress or (lambda msg: None)
    videos = [str(v) for v in (videos or [])]
    if example and videos:
        raise SwingError(
            "give either --example or video files, not both",
            code=2,
            kind="usage",
            hint="`swingpositions quickstart --example` or `swingpositions quickstart VIDEO ...`",
        )
    if not example and not videos:
        raise SwingError(
            "no videos given",
            code=2,
            kind="usage",
            hint="Pass your swing videos, or --example to try the bundled example swings first.",
        )
    if coach_profile:
        load_coach(coach_profile, {f["id"] for f in load_kb()["faults"]})  # fail fast, before any heavy work

    warnings, inputs, origin = [], [], None
    if example:
        ex_dir, origin = ensure_examples(opener=opener, progress=log)
        for name in EXAMPLE_SWINGS:
            inputs.append((str(ex_dir / f"{name}.mp4"), None if retrack else str(ex_dir / f"{name}.npz")))
    else:
        for v in videos:
            if not os.path.isfile(v):
                raise SwingError(
                    f"video not found: {v}",
                    code=1,
                    kind="file_not_found",
                    hint="Check the path; quote paths that contain spaces.",
                )
            inputs.append((v, None))

    needs_model = any(track is None and not v.lower().endswith(".npz") for v, track in inputs)
    model = None
    if needs_model:
        if not model_path().exists():
            log("downloading the MediaPipe pose model (about 30 MB, once) ...")
        try:
            model = str(ensure_model())
        except Exception as exc:  # noqa: BLE001
            err = classify(exc)
            if err.kind == "network":
                err.message = f"could not download the pose model ({err.message})"
                err.hint = (
                    "Connect to the internet once (the model is cached afterwards), or set SWINGPOSITIONS_MODEL to a "
                    "local copy of pose_landmarker_heavy.task."
                )
            raise err from exc

    out = os.path.abspath(out)
    res_dir = os.path.join(out, "results")
    os.makedirs(res_dir, exist_ok=True)
    used, analysed, skipped, inferred = set(), [], [], {}
    for video, track_path in inputs:
        stem = _stem(video, used)
        try:
            doc, track, video_path = analyze_input(video, capture_fps=capture_fps, track_path=track_path, progress=log)
        except Exception as exc:  # noqa: BLE001 - one bad video should not stop the others
            err = classify(exc)
            skipped.append({"video": video, "error": err.as_dict()})
            log(f"{os.path.basename(video)}: {err.message}")
            continue
        rp = os.path.join(res_dir, f"{stem}.json")
        _write_json(rp, doc)
        save_track(track, os.path.join(res_dir, f"{stem}.npz"))
        if capture_fps_warning(doc):
            inferred.setdefault(doc["capture_fps"], []).append(os.path.basename(video))
        for s in doc["swings"]:
            if s["flags"]["address_before_clip"]:
                warnings.append(
                    f"{os.path.basename(video)} swing {s['index']}: address is before the clip starts "
                    "(P1 is the first frame)"
                )
            if s["flags"]["finish_after_clip"]:
                warnings.append(
                    f"{os.path.basename(video)} swing {s['index']}: the clip ends before the finish "
                    "(P10 is the last frame)"
                )
        analysed.append({"video": video, "video_path": video_path, "result": rp, "doc": doc})
        log(f"{os.path.basename(video)}: {len(doc['swings'])} swing(s), {doc['capture_fps']} fps")

    for fps, names in sorted(inferred.items()):
        warnings.append(
            f"{', '.join(names)}: treated as {fps} fps slow motion (inferred from the downswing length); "
            "pass --capture-fps if that is wrong"
        )
    if not analysed:
        first = skipped[0]["error"] if skipped else {}
        raise SwingError(
            "no swing found in "
            + ", ".join(os.path.basename(s["video"]) for s in skipped)
            + (f" ({first.get('message')})" if first.get("message") else ""),
            code=NO_SWING if all(s["error"]["exit_code"] == NO_SWING for s in skipped) else first.get("exit_code", 1),
            kind="no_swing_found" if all(s["error"]["exit_code"] == NO_SWING for s in skipped) else first.get("kind"),
            hint=first.get("hint"),
        )

    coach = None
    coach_dir = os.path.join(out, "coach")
    rep = None
    try:
        rep, md = run_coach(
            [a["result"] for a in analysed],
            coach_path=coach_profile,
            label="the example clips" if example else None,
            progress=log,
        )
        os.makedirs(coach_dir, exist_ok=True)
        _write_json(os.path.join(coach_dir, "coach_report.json"), rep)
        with open(os.path.join(coach_dir, "READOUT.md"), "w") as f:
            f.write(md)
        coach = coach_summary(rep, coach_dir)
        coach.pop("schema", None)
        coach.pop("ok", None)
        coach.pop("version", None)
    except Exception as exc:  # noqa: BLE001 - positions and the viewer are still useful without the read
        err = classify(exc)
        warnings.append(f"coach read skipped: {err.message}")

    viewer = None
    site_inputs = [(a["doc"], a["video_path"]) for a in analysed if a["video_path"]]
    site_dir = os.path.join(out, "site")
    if site_inputs:
        build_site(
            site_inputs,
            site_dir,
            title="Example swings" if example else None,
            ffmpeg=ffmpeg,
            coach_report=rep,
        )
        viewer = {
            "dir": site_dir,
            "index": os.path.join(site_dir, "index.html"),
            "url": None,
            "serve_command": f'swingpositions viewer --out "{site_dir}" --serve 8000',
        }
    else:
        warnings.append("no viewer built: the inputs were saved tracks (.npz), not videos")

    swings = []
    for a in analysed:
        for s in swing_summaries(a["doc"]):
            swings.append(
                {
                    "video": os.path.basename(a["video"]),
                    "result": a["result"],
                    "capture_fps": a["doc"]["capture_fps"],
                    "capture_fps_source": a["doc"]["capture_fps_source"],
                    **s,
                }
            )
    if viewer and ffmpeg == "auto" and find_ffmpeg("auto") is None:
        warnings.append("ffmpeg not found: the viewer uses copies of the original videos (see `swingpositions doctor`)")

    summary = {
        "schema": SCHEMA,
        "ok": True,
        "version": __version__,
        "source": "example" if example else "videos",
        "examples": {"origin": origin, "license": EXAMPLE_LICENSE} if example else None,
        "pose_model": model,
        "out_dir": out,
        "n_swings": len(swings),
        "swings": swings,
        "skipped": skipped,
        "coach": coach,
        "viewer": viewer,
        "warnings": warnings,
        "next_steps": next_steps(example, out, viewer, coach),
    }
    _write_json(os.path.join(out, "summary.json"), summary)
    return summary


def next_steps(example, out, viewer, coach):
    steps = []
    if viewer:
        steps.append(f"Open the viewer: {viewer['serve_command']} then http://127.0.0.1:8000/")
    if coach:
        steps.append(f"Read the coaching summary: {coach['readout']}")
    if example:
        steps.append("Analyse your own swings: swingpositions quickstart path/to/swing1.mov path/to/swing2.mov")
        steps.append("Filming tips: swingpositions explain filming")
    else:
        steps.append("Fix any position in the viewer (drag it); corrections stay in the browser and export as JSON")
        steps.append(
            "Add your coach's focus: swingpositions profile template coach > coach.json, edit it, rerun with "
            "--coach coach.json"
        )
    steps.append("Explain a position or tempo: swingpositions explain P4 | tempo | confidence")
    return steps


def format_text(s) -> str:
    lines = []
    src = "the example swings" if s["source"] == "example" else f"{len({w['video'] for w in s['swings']})} video(s)"
    lines.append(f"Analysed {s['n_swings']} swing(s) from {src}.")
    for w in s["swings"]:
        pos = " ".join(f"{p['p']}={p['time_s']:.2f}s" for p in w["positions"])
        lines.append(f"  {w['video']} swing {w['index']} ({w['capture_fps']} fps): tempo {w['tempo_text']}")
        lines.append(f"    {pos}")
        if w["low_confidence"]:
            lines.append(f"    lower confidence: {', '.join(w['low_confidence'])} (check these in the viewer)")
    for sk in s["skipped"]:
        lines.append(f"  skipped {os.path.basename(sk['video'])}: {sk['error']['message']}")
        if sk["error"].get("hint"):
            lines.append(f"    hint: {sk['error']['hint']}")
    if s["coach"]:
        lines += ["", "Coach Brain: " + s["coach"]["headline"]]
    if s["warnings"]:
        lines += ["", "Warnings:"] + [f"  - {w}" for w in s["warnings"]]
    lines += ["", f"Everything is in {s['out_dir']}", "", "Next steps:"]
    lines += [f"  {i}. {t}" for i, t in enumerate(s["next_steps"], 1)]
    return "\n".join(lines)
