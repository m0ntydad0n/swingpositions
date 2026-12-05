"""Viewer build: demo site files, data.json schema, real-result builds, the preview server."""

import http.client
import json
import os
import threading

import pytest

from swingpositions import cli
from swingpositions.demo import DEMO_SWINGS, demo_results, write_video
from swingpositions.features import SHORT
from swingpositions.viewer import (
    KIND,
    build_site,
    check_back_link,
    find_ffmpeg,
    load_accuracy,
    load_reference,
    make_server,
    static_files,
    validate_data,
)

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "viewer", "fixtures", "data.json")
HAVE_FFMPEG = find_ffmpeg() is not None

# two short demo swings keep the build tests quick: one 120 fps slow motion, one 30 fps real time
SMALL = [DEMO_SWINGS[0], DEMO_SWINGS[4]]


def _site_files(root):
    out = []
    for d, _, files in os.walk(root):
        for f in files:
            out.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    return sorted(out)


@pytest.fixture(scope="module")
def demo_site(tmp_path_factory):
    out = tmp_path_factory.mktemp("demo") / "site"
    assert cli.main(["viewer", "--demo", "--out", str(out)]) == 0
    return out


def test_demo_build_has_every_file(demo_site):
    files = _site_files(demo_site)
    data = json.loads((demo_site / "data.json").read_text())
    static = sorted(rel for rel, _ in static_files())
    expected = set(static) | {"data.json"}
    for s in data["swings"]:
        expected.add(s["video"])
        expected.update(s["stills"].values())
    assert files == sorted(expected)
    for rel in ("index.html", "app.css", "icon.svg", "js/app.mjs", "js/core.mjs", "fonts/OFL.txt"):
        assert rel in files
    # one clip per demo swing (re-encoded) or per demo video (copied without ffmpeg)
    n_media = len([f for f in files if f.startswith("media/")])
    assert n_media == (len(data["swings"]) if HAVE_FFMPEG else len(DEMO_SWINGS))
    assert len([f for f in files if f.startswith("stills/")]) == 10 * len(data["swings"])


def test_demo_data_json_schema(demo_site):
    data = json.loads((demo_site / "data.json").read_text())
    assert validate_data(data) == []
    assert data["kind"] == KIND and data["schema_version"] == 1
    assert data["site"]["title"] == "Swing positions demo"
    assert "back_link" not in data["site"]
    assert [p["p"] for p in data["positions"]] == SHORT
    # six demo videos, one of them with two swings
    assert len(data["swings"]) == len(DEMO_SWINGS) + 1
    assert [s["n"] for s in data["swings"]] == list(range(1, len(data["swings"]) + 1))
    assert {s["mode"] for s in data["swings"]} == {"slow-motion", "real-time"}
    assert {s["capture_fps"] for s in data["swings"]} == {30, 120, 240}
    for s in data["swings"]:
        frames = [e["frame"] for e in s["events"]]
        assert frames == sorted(frames)
        assert all(e["video_frame"] - e["frame"] == s["source"]["clip_start"] for e in s["events"])
        assert set(s["reference"]["frames"]) <= set(SHORT)
        assert s["reference"]["label"] == "Planted (synthetic truth)"
        assert s["video"].startswith("media/") and all(v.startswith("stills/") for v in s["stills"].values())
    assert data["accuracy"]["rows"] and data["accuracy"]["reference_labels"]


def test_demo_media_and_stills_are_real_files(demo_site):
    import cv2

    data = json.loads((demo_site / "data.json").read_text())
    s = data["swings"][0]
    im = cv2.imread(str(demo_site / s["stills"]["P4"]))
    assert im is not None and im.shape[:2] == (480, 360)
    cap = cv2.VideoCapture(str(demo_site / s["video"]))
    n = 0
    while cap.grab():
        n += 1
    cap.release()
    if HAVE_FFMPEG:
        assert n == s["frames"]
        assert s["timeline_fps"] == 30
        with open(demo_site / s["video"], "rb") as f:
            head = f.read(4096)
        assert b"avc1" in head or b"avcC" in head or b"ftyp" in head


def test_fixture_matches_the_demo_analysis():
    """tests/viewer/fixtures/data.json (used by the node tests) must reflect the current analyzer."""
    data = json.loads(open(FIXTURE).read())
    assert validate_data(data) == []
    got = {s["id"]: s for s in data["swings"]}
    n = 0
    for name, _track, _truth, doc, reference in demo_results():
        many = len(doc["swings"]) > 1
        for sw in doc["swings"]:
            sid = f"{name}-{sw['index']}" if many else name
            fx = got[sid]
            assert [e["video_frame"] for e in fx["events"]] == [e["frame"] for e in sw["events"]], sid
            assert fx["tempo"] == sw["tempo"], sid
            assert fx["capture_fps"] == doc["capture_fps"]
            planted = {p: f - fx["source"]["clip_start"] for p, f in zip(SHORT, reference[sid])}
            assert fx["reference"]["frames"] == {p: f for p, f in planted.items() if 0 <= f < fx["frames"]}
            n += 1
    assert n == len(got)


def _small_inputs(tmp_path):
    inputs, refs = [], {}
    for name, track, truth, doc, ref in demo_results(SMALL):
        path = tmp_path / f"{name}.mp4"
        write_video(track, truth, str(path), ffmpeg=find_ffmpeg())
        rpath = tmp_path / f"{name}.json"
        rpath.write_text(json.dumps(doc))
        inputs.append((rpath, path))
        refs.update(ref)
    return inputs, refs


def test_cli_build_from_results_with_options(tmp_path):
    inputs, refs = _small_inputs(tmp_path)
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"swings": {k: {"frames": v[:5] + [None] * 5} for k, v in refs.items()}}))
    out = tmp_path / "site"
    argv = ["viewer"] + [str(r) for r, _ in inputs]
    for _, v in inputs:
        argv += ["--video", str(v)]
    argv += [
        "--out", str(out), "--title", "Range day", "--intro", "Two swings.", "--back-link", "../=My site",
        "--accuracy", "none", "--reference", str(labels), "--reference-label", "Coach",
    ]  # fmt: skip
    assert cli.main(argv) == 0
    data = json.loads((out / "data.json").read_text())
    assert validate_data(data) == []
    assert data["site"] == {
        "title": "Range day",
        "intro": "Two swings.",
        "back_link": {"href": "../", "label": "My site"},
    }
    assert "accuracy" not in data
    assert [s["id"] for s in data["swings"]] == [SMALL[0][0], SMALL[1][0]]
    for s in data["swings"]:
        assert s["reference"]["label"] == "Coach"
        assert set(s["reference"]["frames"]) <= {"P1", "P2", "P3", "P4", "P5"}


def test_cli_finds_the_video_next_to_the_result(tmp_path):
    inputs, _ = _small_inputs(tmp_path)
    out = tmp_path / "site"
    assert cli.main(["viewer", str(inputs[0][0]), "--out", str(out), "--ffmpeg", "none"]) == 0
    data = json.loads((out / "data.json").read_text())
    assert "reference" not in data["swings"][0]  # optional: omitted when no labels were given


def test_build_without_ffmpeg_copies_the_video(tmp_path):
    inputs, _ = _small_inputs(tmp_path)
    out = tmp_path / "site"
    data = build_site(inputs, str(out), ffmpeg="none")
    s = data["swings"][0]
    assert s["source"]["clip_start"] == 0
    assert s["timeline_fps"] == 30.0 and s["frames"] == json.loads(open(inputs[0][0]).read())["video"]["frames"]
    assert (out / s["video"]).stat().st_size == os.path.getsize(inputs[0][1])
    assert all(e["frame"] == e["video_frame"] for e in s["events"])


def test_cli_rejects_mismatched_video_count(tmp_path):
    inputs, _ = _small_inputs(tmp_path)
    argv = ["viewer", str(inputs[0][0]), str(inputs[1][0]), "--video", str(inputs[0][1]), "--out", str(tmp_path / "s")]
    assert cli.main(argv) == 2


def test_back_link_validation():
    assert check_back_link({"href": "../", "label": "Home"}) == {"href": "../", "label": "Home"}
    assert check_back_link({"href": "https://example.com/x", "label": "x"})["href"] == "https://example.com/x"
    for href in ("javascript:alert(1)", "data:text/html,x", "//evil.example", "a b"):
        with pytest.raises(ValueError):
            check_back_link({"href": href, "label": "x"})


def test_validate_data_catches_problems():
    data = json.loads(open(FIXTURE).read())
    assert validate_data(data) == []
    bad = json.loads(json.dumps(data))
    bad["swings"][0]["events"][3]["frame"] = bad["swings"][0]["frames"]
    bad["swings"][1]["id"] = "has space"
    bad["swings"][2]["video"] = "../outside.mp4"
    bad["swings"][3]["reference"] = {"label": "x", "frames": {"P11": 3}}
    problems = " | ".join(validate_data(bad))
    for needle in ("outside the clip", "id must match", "relative inside the site", "reference P11"):
        assert needle in problems


def test_accuracy_sources(tmp_path):
    bundled = load_accuracy("bundled")
    assert {r["capture_fps"] for r in bundled["rows"]} == {120, 30}
    assert load_accuracy("none") is None
    rows = [{"p": "P4", "tier": "me", "capture_fps": 120, "err": e} for e in (0, 1, -2, 3)] + [
        {"p": "P7", "tier": "me", "capture_fps": 120, "err": 0}
    ]
    f = tmp_path / "rows.json"
    f.write_text(json.dumps(rows))
    acc = load_accuracy(str(f))
    p4 = next(r for r in acc["rows"] if r["p"] == "P4")
    assert p4 == {"p": "P4", "reference": "me", "capture_fps": 120, "n": 4, "mae": 1.5, "within1": 0.5,
                  "within2": 0.75, "within3": 1.0}  # fmt: skip


def test_load_reference(tmp_path):
    f = tmp_path / "labels.json"
    f.write_text(json.dumps({"swings": {"a": {"frames": [1, 2, 3, 4, 5, 6, 7, 8, 9, None]}}}))
    assert load_reference(str(f)) == {"a": [1, 2, 3, 4, 5, 6, 7, 8, 9, None]}
    f.write_text(json.dumps({"swings": {"a": {"frames": [1, 2]}}}))
    with pytest.raises(ValueError):
        load_reference(str(f))


def test_preview_server_ranges(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>")
    blob = bytes(i % 256 for i in range(1000))
    (tmp_path / "media").mkdir()
    (tmp_path / "media" / "a.mp4").write_bytes(blob)
    (tmp_path / "js").mkdir()
    (tmp_path / "js" / "app.mjs").write_text("export {};")
    srv = make_server(str(tmp_path), 0)
    port = srv.server_address[1]
    assert srv.server_address[0] == "127.0.0.1"
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    def get(path, headers=None, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r, body

    try:
        r, body = get("/media/a.mp4", {"Range": "bytes=0-99"})
        assert r.status == 206 and body == blob[:100]
        assert r.getheader("Content-Range") == "bytes 0-99/1000"
        assert r.getheader("Content-Type") == "video/mp4"
        r, body = get("/media/a.mp4", {"Range": "bytes=-10"})
        assert r.status == 206 and body == blob[-10:]
        r, body = get("/media/a.mp4", {"Range": "bytes=990-"})
        assert r.status == 206 and body == blob[990:]
        r, _ = get("/media/a.mp4", {"Range": "bytes=1000-"})
        assert r.status == 416 and r.getheader("Content-Range") == "bytes */1000"
        r, body = get("/media/a.mp4")
        assert r.status == 200 and body == blob and r.getheader("Accept-Ranges") == "bytes"
        r, body = get("/media/a.mp4", {"Range": "bytes=0-9"}, method="HEAD")
        assert r.status == 206 and body == b""
        r, _ = get("/")
        assert r.status == 200 and "text/html" in r.getheader("Content-Type")
        r, _ = get("/js/app.mjs")
        assert r.getheader("Content-Type").startswith("text/javascript")
        r, _ = get("/../../etc/passwd")
        assert r.status == 404
    finally:
        srv.shutdown()
        srv.server_close()
