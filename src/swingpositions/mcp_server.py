"""Local MCP server (stdio) for AI agents: `swingpositions mcp [--out-dir DIR]`.

Needs the optional extra: `pip install "swingpositions[mcp]"` (the official `mcp` Python SDK, 1.x or 2.x).

Tools (all local; none uploads anything):
    doctor()                                    readiness checks (no network: the model URL check is skipped)
    analyze_video(path, capture_fps?)           P1-P10 + tempo for every swing; result + track under OUT/results/
    coach(results, coach_profile?, name?)       Coach Brain read; OUT/<name>/coach_report.json + READOUT.md
    build_viewer(results, videos?, name?)       static viewer site under OUT/<name>/ (not served)
    explain_position(p)                         plain-language explanation of P1-P10 or a topic (tempo, ...)
    quickstart(videos?, example?, coach_profile?)  the whole pipeline; OUT/quickstart/

Inputs (videos, results, profiles) are only read. Every file the tools write goes under the --out-dir folder
(default ./swingpositions-results); output names are plain names, never paths, so nothing can be written
elsewhere. Network: analyze_video/quickstart download the pose model once if it is missing, and
quickstart(example=True) fetches the example clips from GitHub once unless run inside a clone.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
from typing import Any

from . import __version__

INSTRUCTIONS = (
    "swingpositions finds the ten golf swing P-positions (P1 address to P10 finish) and tempo in down-the-line "
    "videos of a right-handed golfer, on this computer. Start with doctor; to show what results look like, run "
    "quickstart(example=True); for the user's own videos run quickstart(videos=[...]) or analyze_video then "
    "coach and build_viewer. Explain results in plain words with explain_position (P1-P10, 'tempo', "
    "'confidence', 'video-limits', 'filming'). Video cannot measure clubface, path in degrees or strike."
)

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _import_server():
    """(server class, ToolError, ToolAnnotations or None) from the installed MCP SDK (2.x or 1.x)."""
    try:
        from mcp.server.mcpserver import MCPServer as Server  # mcp 2.x
        from mcp.server.mcpserver.exceptions import ToolError
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP as Server  # mcp 1.x
            from mcp.server.fastmcp.exceptions import ToolError
        except ImportError as exc:
            raise ImportError('the MCP server needs the optional extra: pip install "swingpositions[mcp]"') from exc
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # very old SDKs
        ToolAnnotations = None
    return Server, ToolError, ToolAnnotations


def _safe_name(name, default):
    name = name or default
    if not NAME_RE.match(name) or name in (".", ".."):
        raise ValueError(f"output name must be a plain folder name (letters, digits, . _ -), got {name!r}")
    return name


def _run(fn, *a, **kw):
    """Call fn with stdout kept off the protocol stream; turn errors into one ToolError with kind and hint."""
    from .errors import classify

    _, ToolError, _ = _import_server()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            return fn(*a, **kw)
    except Exception as exc:  # noqa: BLE001
        err = classify(exc)
        raise ToolError(f"{err.message} [kind: {err.kind}] hint: {err.hint}") from exc


def build_server(out_dir="swingpositions-results"):
    Server, _, ToolAnnotations = _import_server()
    root = os.path.abspath(out_dir)
    server = Server("swingpositions", instructions=INSTRUCTIONS)

    def ann(read_only, title):
        if ToolAnnotations is None:
            return {}
        return {
            "annotations": ToolAnnotations(
                title=title, readOnlyHint=read_only, destructiveHint=False, openWorldHint=False
            )
        }

    @server.tool(**ann(True, "Check setup"))
    def doctor() -> dict[str, Any]:
        """Readiness checks: Python, dependencies, MediaPipe, pose model cached, cache folder, ffmpeg (optional).
        Each check has status ok/warn/fail and a one-line fix. Makes no network calls."""
        from .doctor import run

        return _run(run, offline=True)

    @server.tool(**ann(False, "Analyse a swing video"))
    def analyze_video(path: str, capture_fps: int | None = None) -> dict[str, Any]:
        """Find P1-P10 and tempo for every swing in a down-the-line video (or a saved .npz track).
        capture_fps: the real capture rate (120 or 240 for slow motion, 30/60 for real time); inferred if omitted.
        Writes the result JSON and the pose track under <out-dir>/results/ and returns a summary with paths.
        Downloads the pose model (about 30 MB) once if it is missing."""
        from .quickstart import _stem, _write_json
        from .summary import analyze_input, analyze_summary, capture_fps_warning
        from .tracking import save_track

        def go():
            doc, track, _ = analyze_input(os.path.expanduser(path), capture_fps=capture_fps, progress=_log)
            res = os.path.join(root, "results")
            os.makedirs(res, exist_ok=True)
            existing = {os.path.splitext(n)[0] for n in os.listdir(res) if n.endswith(".json")}
            stem = _stem(path, set())
            if stem in existing:
                stem = _stem(path, existing | {stem})
            rp = os.path.join(res, f"{stem}.json")
            _write_json(rp, doc)
            save_track(track, os.path.join(res, f"{stem}.npz"))
            w = capture_fps_warning(doc)
            return analyze_summary(doc, path, rp, [w] if w else [])

        return _run(go)

    @server.tool(**ann(False, "Coaching read"))
    def coach(results: list[str], coach_profile: str | None = None, name: str | None = None) -> dict[str, Any]:
        """Coach Brain read of analysed swings: at most one priority, what is working, drills with sources, what
        video cannot tell. results: result JSON paths (from analyze_video; their .npz tracks must sit next to
        them). coach_profile: optional coach.json. Writes <out-dir>/<name or 'coach'>/coach_report.json and
        READOUT.md; returns the headline, priority and the readout text."""
        from .coach import coach as run_coach
        from .quickstart import _write_json
        from .summary import coach_summary

        def go():
            d = os.path.join(root, _safe_name(name, "coach"))
            rep, md = run_coach([os.path.expanduser(r) for r in results], coach_path=coach_profile, progress=_log)
            os.makedirs(d, exist_ok=True)
            _write_json(os.path.join(d, "coach_report.json"), rep)
            with open(os.path.join(d, "READOUT.md"), "w") as f:
                f.write(md)
            out = coach_summary(rep, d)
            out["readout_markdown"] = md
            return out

        return _run(go)

    @server.tool(**ann(False, "Build the viewer"))
    def build_viewer(
        results: list[str], videos: list[str] | None = None, coach_report: str | None = None, name: str | None = None
    ) -> dict[str, Any]:
        """Build the static review site (frame-accurate player, gallery, tempo, compare) under
        <out-dir>/<name or 'site'>/. videos: one per result, same order (default: the video named in each result,
        next to it). coach_report: optional coach_report.json to add the Coach tab. It is not served; tell the user
        to run `swingpositions viewer --out DIR --serve 8000` and open http://127.0.0.1:8000/."""
        import json

        from .viewer import build_site

        def go():
            d = os.path.join(root, _safe_name(name, "site"))
            vids = list(videos or [])
            if vids and len(vids) != len(results):
                raise ValueError(f"give one video per result ({len(results)} results, {len(vids)} videos)")
            inputs = []
            for i, r in enumerate(results):
                r = os.path.expanduser(r)
                with open(r) as f:
                    doc = json.load(f)
                v = vids[i] if vids else os.path.join(os.path.dirname(os.path.abspath(r)), doc["video"]["name"])
                inputs.append((doc, os.path.expanduser(v)))
            data = build_site(inputs, d, coach_report=coach_report)
            return {
                "dir": d,
                "index": os.path.join(d, "index.html"),
                "n_swings": len(data["swings"]),
                "serve_command": f'swingpositions viewer --out "{d}" --serve 8000',
            }

        return _run(go)

    @server.tool(**ann(True, "Explain a position or topic"))
    def explain_position(p: str) -> dict[str, Any]:
        """Plain-language explanation of a P-position (P1-P10: what it looks like, how it is found, how precise)
        or a topic: tempo, confidence, flags, capture-fps, video-limits, filming, coach. Use 'all' for the list."""
        from .explain import explain

        return _run(explain, p)

    @server.tool(**ann(False, "Quickstart"))
    def quickstart(
        videos: list[str] | None = None, example: bool = False, coach_profile: str | None = None
    ) -> dict[str, Any]:
        """Whole pipeline in one call: analyse the videos (or example=True for the three example swings), write
        the coach read and build the viewer under <out-dir>/quickstart/. Returns per-swing tempo and positions,
        the coach headline, paths and next steps."""
        from . import quickstart as qs

        return _run(
            qs.run,
            [os.path.expanduser(v) for v in (videos or [])],
            example=example,
            coach_profile=coach_profile,
            out=os.path.join(root, "quickstart"),
            progress=_log,
        )

    return server


def _log(msg):
    print(msg, file=sys.stderr, flush=True)


def serve_stdio(out_dir="swingpositions-results"):
    server = build_server(out_dir)
    _log(f"swingpositions {__version__} MCP server on stdio; outputs under {os.path.abspath(out_dir)}")
    server.run("stdio")
    return 0
