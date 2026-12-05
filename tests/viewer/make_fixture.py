"""Regenerate tests/viewer/fixtures/data.json (the demo site's data.json, used by the node tests).

    python tests/viewer/make_fixture.py

Builds the synthetic demo (needs ffmpeg on PATH so clips are cut like a real build) into a temporary
directory and keeps only data.json, with a fixed `generated` stamp. test_viewer.py checks that the fixture
still matches what the analyzer produces for the demo swings.
"""

import json
import os
import sys
import tempfile

from swingpositions.demo import build_demo
from swingpositions.viewer import find_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fixtures", "data.json")

if __name__ == "__main__":
    if not find_ffmpeg():
        sys.exit("ffmpeg is needed to regenerate the fixture")
    with tempfile.TemporaryDirectory() as tmp:
        data = build_demo(os.path.join(tmp, "site"))
    data["generated"] = "2026-01-01T00:00:00+00:00"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {OUT}: {len(data['swings'])} swings")
