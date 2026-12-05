"""The MediaPipe Pose Landmarker model: where it lives and how it is fetched.

The model file is not bundled with this package. On first use it is downloaded from Google's official
MediaPipe model storage into a per-user cache directory and checked against a pinned SHA-256.

Locations, in order of precedence:
  SWINGPOSITIONS_MODEL   path to a .task file to use as-is (no download, no hash check)
  SWINGPOSITIONS_CACHE   cache directory
  XDG_CACHE_HOME/swingpositions, else ~/.cache/swingpositions (LOCALAPPDATA on Windows)

Model terms: https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

MODEL_NAME = "pose_landmarker_heavy.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/"
    "pose_landmarker_heavy.task"
)
MODEL_SHA256 = "64437af838a65d18e5ba7a0d39b465540069bc8aae8308de3e318aad31fcbc7b"
MODEL_TERMS_URL = "https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker"


def cache_dir() -> Path:
    env = os.environ.get("SWINGPOSITIONS_CACHE")
    if env:
        return Path(env).expanduser()
    if sys.platform.startswith("win") and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "swingpositions"
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join("~", ".cache")
    return Path(base).expanduser() / "swingpositions"


def model_path() -> Path:
    env = os.environ.get("SWINGPOSITIONS_MODEL")
    if env:
        return Path(env).expanduser()
    return cache_dir() / MODEL_NAME


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_model(url=MODEL_URL, dest=None, expected_sha256=MODEL_SHA256, opener=None, quiet=False) -> Path:
    """Download the model to `dest` (default: the cache), verify its hash, move it into place atomically."""
    dest = Path(dest) if dest else cache_dir() / MODEL_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = opener or urllib.request.urlopen
    if not quiet:
        print(f"downloading MediaPipe pose model to {dest} ...", file=sys.stderr)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out, opener(url) as resp:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
        got = sha256_file(tmp)
        if expected_sha256 and got != expected_sha256:
            raise OSError(f"model checksum mismatch: expected {expected_sha256}, got {got}")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return dest


def ensure_model(download=True) -> Path:
    """Path to a usable model file, downloading it on first use."""
    p = model_path()
    if p.exists():
        return p
    if os.environ.get("SWINGPOSITIONS_MODEL"):
        raise FileNotFoundError(f"SWINGPOSITIONS_MODEL points to a missing file: {p}")
    if not download:
        raise FileNotFoundError(f"pose model not found at {p}; run `swingpositions model download`")
    return download_model(dest=p)
