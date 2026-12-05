"""CLI end to end on synthetic tracks (no video decoding, no pose model, no network)."""

import json

import numpy as np

from swingpositions.cli import main
from swingpositions.features import SHORT
from swingpositions.synthetic import synthetic_track
from swingpositions.tracking import load_track, save_track


def _write_track(path, **kw):
    tr, truth = synthetic_track(**kw)
    save_track(tr, path)
    return truth


def test_analyze_track_writes_documented_schema(tmp_path):
    npz = tmp_path / "swing.npz"
    _write_track(npz, capture_fps=120, seed=1)
    out = tmp_path / "result.json"
    assert main(["analyze", str(npz), "--out", str(out)]) == 0
    doc = json.loads(out.read_text())
    assert doc["schema_version"] == 1
    assert doc["tool"]["name"] == "swingpositions"
    assert doc["capture_fps"] == 120 and doc["capture_fps_source"] == "downswing-length"
    assert doc["stored_fps"] == 30.0 and doc["slowmo_factor"] == 4.0
    assert doc["video"]["name"] == "swing.npz"
    assert len(doc["swings"]) == 1
    s = doc["swings"][0]
    assert set(s) == {"index", "frame_range", "mode", "events", "tempo", "flags", "torso_px"}
    assert [e["p"] for e in s["events"]] == SHORT
    for e in s["events"]:
        assert set(e) == {"p", "name", "frame", "time_s", "video_time_s", "cue", "confidence"}
    assert set(s["tempo"]) == {
        "backswing_s",
        "downswing_s",
        "ratio",
        "takeaway_s",
        "transition_s",
        "delivery_s",
        "release_s",
    }
    assert set(s["flags"]) == {"address_before_clip", "finish_after_clip"}


def test_analyze_capture_fps_override(tmp_path, capsys):
    npz = tmp_path / "swing.npz"
    _write_track(npz, capture_fps=120, seed=2)
    assert main(["analyze", str(npz), "--capture-fps", "240"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["capture_fps"] == 240 and doc["capture_fps_source"] == "override"


def test_track_roundtrip(tmp_path):
    tr, _ = synthetic_track(capture_fps=30, seed=3)
    p = tmp_path / "t.npz"
    save_track(tr, p)
    back = load_track(p)
    assert back["fps"] == 30.0
    np.testing.assert_array_equal(back["lm"], tr["lm"])


def test_fit_and_evaluate(tmp_path, capsys):
    tracks = tmp_path / "tracks"
    tracks.mkdir()
    labels = {"swings": {}}
    for i, tempo in enumerate([0.9, 1.0, 1.1, 1.05]):
        truth = _write_track(tracks / f"s{i}.npz", capture_fps=120, tempo=tempo, seed=30 + i)
        frames = [int(round(truth[0][p])) for p in SHORT]
        frames[9] = None  # unlabelled positions are skipped
        labels["swings"][f"s{i}"] = {"frames": frames}
    labels["swings"]["missing"] = {"frames": [None] * 10}
    lp = tmp_path / "labels.json"
    lp.write_text(json.dumps(labels))
    params = tmp_path / "params.json"
    assert main(["fit", str(lp), str(tracks), "--out", str(params)]) == 0
    P = json.loads(params.read_text())
    assert "p4_bias" in P and "thr_P5" in P
    assert main(["evaluate", str(lp), str(tracks), "--out", str(tmp_path / "rows.json")]) == 0
    text = capsys.readouterr().out
    assert "leave-one-swing-out, 4 swings" in text
    rows = json.loads((tmp_path / "rows.json").read_text())
    assert len(rows) == 4 * 9
    assert main(["evaluate", str(lp), str(tracks), "--params", str(params)]) == 0
    assert "fixed parameters" in capsys.readouterr().out


def test_model_path_command(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SWINGPOSITIONS_MODEL", raising=False)
    monkeypatch.setenv("SWINGPOSITIONS_CACHE", str(tmp_path))
    assert main(["model", "path"]) == 0
    assert capsys.readouterr().out.strip().endswith("pose_landmarker_heavy.task")


def test_missing_input_is_a_clean_error(tmp_path, capsys):
    assert main(["analyze", str(tmp_path / "nope.mp4")]) == 1
    assert "error:" in capsys.readouterr().err
