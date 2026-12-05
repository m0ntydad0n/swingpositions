"""`swingpositions doctor`: is this machine ready? Each check has a status (ok / warn / fail) and a one-line fix.

Network: only when the pose model is not cached, doctor sends one HEAD request to the model URL to see whether it
can be downloaded (no download). `--offline` skips that; `--fix` downloads the model.
"""

from __future__ import annotations

import os
import platform
import sys
import tempfile

from . import __version__
from .errors import OK, SETUP

SCHEMA = "swingpositions/doctor.v1"
MIN_PYTHON = (3, 10)


def _check(id, status, summary, fix=None, **details):
    return {"id": id, "status": status, "summary": summary, "fix": fix, "details": details}


def check_python():
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) >= MIN_PYTHON:
        return _check("python", "ok", f"Python {ver}", None, version=ver, executable=sys.executable)
    return _check(
        "python",
        "fail",
        f"Python {ver} is too old",
        "Install Python 3.10 or newer, then `pip install swingpositions` with it.",
        version=ver,
    )


def check_package():
    return _check("package", "ok", f"swingpositions {__version__}", None, version=__version__)


def check_dependencies():
    found, bad = {}, []
    for mod, dist in (("numpy", "numpy"), ("scipy", "scipy"), ("cv2", "opencv-contrib-python")):
        try:
            m = __import__(mod)
            found[dist] = getattr(m, "__version__", "?")
        except Exception as exc:  # noqa: BLE001 - report any import failure
            bad.append(f"{dist} ({exc.__class__.__name__}: {exc})")
    if bad:
        return _check(
            "dependencies",
            "fail",
            "cannot import " + "; ".join(bad),
            "Reinstall: `pip install --force-reinstall swingpositions` in a fresh virtual environment.",
            versions=found,
        )
    return _check("dependencies", "ok", ", ".join(f"{k} {v}" for k, v in found.items()), None, versions=found)


def check_mediapipe():
    try:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision  # noqa: F401 - what tracking.py uses

        ver = getattr(mp, "__version__", "?")
        return _check("mediapipe", "ok", f"MediaPipe {ver} imports", None, version=ver)
    except Exception as exc:  # noqa: BLE001
        return _check(
            "mediapipe",
            "fail",
            f"MediaPipe does not import ({exc.__class__.__name__}: {exc})",
            "Reinstall it (`pip install --force-reinstall mediapipe`) on a 64-bit Python that MediaPipe publishes "
            "wheels for (pypi.org/project/mediapipe). Without it only saved .npz tracks can be analysed.",
        )


def check_model(fix=False, offline=False, opener=None):
    from .models import MODEL_SHA256, MODEL_URL, download_model, model_path, sha256_file

    p = model_path()
    custom = bool(os.environ.get("SWINGPOSITIONS_MODEL"))
    if p.exists():
        if custom:
            return _check("pose_model", "ok", f"using SWINGPOSITIONS_MODEL ({p}); not hash-checked", None, path=str(p))
        if sha256_file(p) == MODEL_SHA256:
            return _check("pose_model", "ok", f"cached at {p}", None, path=str(p))
        if not fix:
            return _check(
                "pose_model",
                "fail",
                f"cached model at {p} has the wrong checksum",
                "Run `swingpositions model download --force` (or `swingpositions doctor --fix`).",
                path=str(p),
            )
    elif custom:
        return _check(
            "pose_model",
            "fail",
            f"SWINGPOSITIONS_MODEL points to a missing file: {p}",
            "Point SWINGPOSITIONS_MODEL at pose_landmarker_heavy.task or unset it to use the cache.",
            path=str(p),
        )
    if fix:
        try:
            download_model(dest=p, opener=opener)
            return _check("pose_model", "ok", f"downloaded to {p}", None, path=str(p), downloaded=True)
        except Exception as exc:  # noqa: BLE001
            return _check(
                "pose_model",
                "fail",
                f"download failed ({exc})",
                "Check the internet connection and run `swingpositions model download`.",
                path=str(p),
                url=MODEL_URL,
            )
    summary = f"not downloaded yet (about 30 MB, fetched from Google on first analysis into {p})"
    fix_line = "Run `swingpositions model download` (or `swingpositions doctor --fix`) while online."
    if offline:
        return _check("pose_model", "warn", summary, fix_line, path=str(p), url=MODEL_URL, reachable=None)
    import urllib.request

    try:
        req = urllib.request.Request(MODEL_URL, method="HEAD")
        with (opener or urllib.request.urlopen)(req, timeout=10) as resp:
            reachable = 200 <= getattr(resp, "status", 200) < 400
    except Exception:  # noqa: BLE001
        reachable = False
    if reachable:
        return _check(
            "pose_model",
            "warn",
            summary + "; the download URL is reachable",
            fix_line,
            path=str(p),
            url=MODEL_URL,
            reachable=True,
        )
    return _check(
        "pose_model",
        "fail",
        f"not downloaded and the download URL is not reachable from here ({MODEL_URL})",
        "Go online and run `swingpositions model download`, or copy pose_landmarker_heavy.task here and set "
        "SWINGPOSITIONS_MODEL to its path.",
        path=str(p),
        url=MODEL_URL,
        reachable=False,
    )


def check_cache():
    from .models import cache_dir

    d = cache_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=d, prefix=".doctor-", delete=True):
            pass
        return _check("cache_dir", "ok", f"writable: {d}", None, path=str(d))
    except OSError as exc:
        return _check(
            "cache_dir",
            "fail",
            f"cannot write to {d} ({exc})",
            "Set SWINGPOSITIONS_CACHE to a writable folder.",
            path=str(d),
        )


def check_ffmpeg():
    from .viewer import find_ffmpeg

    ff = find_ffmpeg("auto")
    if ff:
        return _check("ffmpeg", "ok", f"found: {ff} (viewer cuts frame-exact clips)", None, path=ff)
    return _check(
        "ffmpeg",
        "warn",
        "not on PATH (optional): the viewer copies videos unchanged instead of cutting short frame-exact clips; "
        "frame stepping is only exact with short keyframe intervals and HEVC .mov files may not play in the browser",
        "Optional: install ffmpeg (macOS `brew install ffmpeg`, Debian/Ubuntu `sudo apt install ffmpeg`, Windows "
        "`winget install ffmpeg`).",
    )


def check_browser():
    return _check(
        "browser",
        "ok",
        "no browser needed to analyse; the viewer is a static site that any modern browser opens "
        "(served locally with --serve)",
        None,
    )


def check_examples():
    from .examples import example_cache, local_examples

    local = local_examples()
    if local is not None:
        return _check("examples", "ok", f"example swings found locally: {local}", None, path=str(local))
    cache = example_cache()
    from .examples import _complete

    if cache.is_dir() and _complete(cache):
        return _check("examples", "ok", f"example swings cached: {cache}", None, path=str(cache))
    return _check(
        "examples",
        "ok",
        "example swings not downloaded (optional; `swingpositions quickstart --example` fetches about 16 MB "
        "from GitHub on first use)",
        None,
    )


def run(fix=False, offline=False, opener=None):
    """The doctor document: {schema, ok, exit_code, version, platform, checks: [...]}."""
    checks = [
        check_python(),
        check_package(),
        check_dependencies(),
        check_mediapipe(),
        check_cache(),
        check_model(fix=fix, offline=offline, opener=opener),
        check_ffmpeg(),
        check_browser(),
        check_examples(),
    ]
    ok = all(c["status"] != "fail" for c in checks)
    return {
        "schema": SCHEMA,
        "ok": ok,
        "exit_code": OK if ok else SETUP,
        "version": __version__,
        "platform": f"{platform.system()} {platform.machine()}",
        "checks": checks,
    }


def format_text(doc) -> str:
    mark = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}
    lines = [f"swingpositions {doc['version']} on {doc['platform']}"]
    for c in doc["checks"]:
        lines.append(f"  [{mark[c['status']]}] {c['id']}: {c['summary']}")
        if c["fix"] and c["status"] != "ok":
            lines.append(f"         fix: {c['fix']}")
    lines.append("ready" if doc["ok"] else "not ready: fix the FAIL lines above")
    return "\n".join(lines)
