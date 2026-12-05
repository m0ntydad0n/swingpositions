"""The three example swings in the repository's examples/ folder, for `swingpositions quickstart --example`.

The clips are not in the wheel (about 15 MB). They are used from, in this order:

1. ``SWINGPOSITIONS_EXAMPLES_DIR`` if set (a folder holding the files below; no network),
2. an ``examples/`` folder in the current directory or one of its parents, as in a clone of the repository
   (no network),
3. the cache (``<cache>/examples``), filled on first use from GitHub
   (``raw.githubusercontent.com/m0ntydad0n/swingpositions/<ref>/examples/<file>``), trying the tag of the
   installed version first and then ``EXAMPLES_FALLBACK_REF``.

Every file is checked against the SHA-256 pinned below wherever it comes from, so a ref can never change what
runs. The clips are the author's own swings under CC BY 4.0 (see examples/README.md in the repository).
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .models import cache_dir

REPO = "m0ntydad0n/swingpositions"
RAW_URL = "https://raw.githubusercontent.com/{repo}/{ref}/examples/{name}"
# the example files have not changed since this tag; used when the installed version's tag is not published yet
EXAMPLES_FALLBACK_REF = "v0.2.0"
EXAMPLE_LICENSE = "CC BY 4.0, (c) 2026 the swingpositions author; see examples/README.md in the repository"

EXAMPLE_SWINGS = ("swing-1", "swing-2", "swing-3")
EXAMPLE_FILES = {
    "swing-1.json": "d14674df4a68afca3aab1becb142f1347a2d2a31266890e243a9e97ac453e8da",
    "swing-1.mp4": "2bea99ae2335e4f2fb2308bd7aef9266e8d19f50ad9c8b4a4aaee374bf9d7222",
    "swing-1.npz": "e02e5e39868474c207801392dc9b9496b45e0cb1193d3072fa7c056a60fccf72",
    "swing-2.json": "2125377a1c23ed48cb2523fdfca3f7e52cc9eef4bb41c9c0bfe2926f2646e976",
    "swing-2.mp4": "1cd6b5143c9da7a3655851ffeef8ac24d270f2a340aafc8535e5d97a913b0504",
    "swing-2.npz": "1ffba2056202c19ec2f2167a846dbaabb171539cd48bdcd4c20514dd15cb042c",
    "swing-3.json": "b8740929855e912ecc25ce65272abd40a4240353e3914cf62127e72c115ee786",
    "swing-3.mp4": "29304c6119a393dc037b199ca744f4689bedd8691234c9c1f76eb1259a368e2b",
    "swing-3.npz": "f6bda9101e907e6491e547436bf67f43fcfc5639e8630098d817386efca6f763",
}


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _complete(d) -> bool:
    """All example files present in d with the pinned hashes."""
    d = Path(d)
    return all((d / n).is_file() and _sha256(d / n) == h for n, h in EXAMPLE_FILES.items())


def local_examples(start=None):
    """A folder with every example file (verified), from SWINGPOSITIONS_EXAMPLES_DIR or an examples/ folder in
    the current directory or its parents. None if there is none."""
    env = os.environ.get("SWINGPOSITIONS_EXAMPLES_DIR")
    if env:
        return Path(env).expanduser() if _complete(Path(env).expanduser()) else None
    here = Path(start or os.getcwd()).resolve()
    for d in (here, *here.parents):
        cand = d / "examples"
        if (cand / "swing-1.json").is_file() and _complete(cand):
            return cand
    return None


def example_cache() -> Path:
    return cache_dir() / "examples"


def refs():
    """Git refs tried for the download, in order."""
    out = [f"v{__version__}"]
    if EXAMPLES_FALLBACK_REF not in out:
        out.append(EXAMPLES_FALLBACK_REF)
    return out


def _download(url, dest, expected, opener, timeout):
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out, opener(url, timeout=timeout) as resp:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
        got = _sha256(tmp)
        if got != expected:
            raise ValueError(f"checksum mismatch for {url}: expected {expected}, got {got}")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def fetch_examples(dest=None, opener=None, timeout=60, progress=None):
    """Download the example files into dest (default: the cache) unless already there. Returns (dir, ref) where
    ref is the git ref used, or None if nothing had to be downloaded."""
    dest = Path(dest) if dest else example_cache()
    dest.mkdir(parents=True, exist_ok=True)
    opener = opener or urllib.request.urlopen
    missing = [n for n, h in EXAMPLE_FILES.items() if not ((dest / n).is_file() and _sha256(dest / n) == h)]
    if not missing:
        return dest, None
    last = None
    for ref in refs():
        try:
            for name in list(missing):
                url = RAW_URL.format(repo=REPO, ref=ref, name=name)
                if progress:
                    progress(f"downloading {url}")
                _download(url, dest / name, EXAMPLE_FILES[name], opener, timeout)
                missing.remove(name)
            return dest, ref
        except urllib.error.HTTPError as exc:  # e.g. 404: this version's tag is not published; try the next ref
            last = exc
            continue
    raise urllib.error.URLError(f"could not download the example swings from GitHub ({last})")


def ensure_examples(opener=None, progress=None):
    """(folder with the example files, origin) where origin is 'local', 'cache' or 'github:<ref>'."""
    local = local_examples()
    if local is not None:
        return local, "local"
    if os.environ.get("SWINGPOSITIONS_EXAMPLES_DIR"):
        raise FileNotFoundError(
            f"SWINGPOSITIONS_EXAMPLES_DIR={os.environ['SWINGPOSITIONS_EXAMPLES_DIR']} does not hold the example "
            "files (swing-1..3 .json/.mp4/.npz with the expected checksums)"
        )
    d, ref = fetch_examples(opener=opener, progress=progress)
    return d, ("cache" if ref is None else f"github:{ref}")
