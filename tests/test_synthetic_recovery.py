"""The analyzer recovers planted P-positions from synthetic swings (no video, no network)."""

import numpy as np
import pytest

from swingpositions.analyzer import analyze_track, analyze_video_track, load_default_params
from swingpositions.evaluate import leave_one_out, summary
from swingpositions.features import SHORT
from swingpositions.synthetic import neutral_params, synthetic_track

# |error| limits in frames of the capture rate, with neutral (zero-bias) parameters.
# P1 and P10 are judgement calls: their cues fire a little after the hands start moving and a little
# before they fully stop; the fitted biases absorb that (see test_fit_recovers_p1_and_p10).
TOL = {
    120: {"P2": 1.5, "P3": 1.5, "P4": 2.5, "P5": 1.5, "P6": 3.5, "P7": 1.5, "P8": 1.5, "P9": 2.0},
    30: {"P2": 1.0, "P3": 1.0, "P4": 1.0, "P5": 1.0, "P6": 1.0, "P7": 1.0, "P8": 1.0, "P9": 1.5},
    240: {"P2": 2.5, "P3": 2.5, "P4": 3.0, "P5": 2.5, "P6": 5.0, "P7": 2.5, "P8": 2.5, "P9": 3.5},
}
P1_RANGE = {120: (0, 10), 30: (0, 2), 240: (0, 16)}  # cue lands after the planted onset
P10_RANGE = {120: (-32, 0), 30: (-7, 0), 240: (-40, 0)}  # cue lands before the planted full stop


def _errors(out, truth):
    return {e["p"]: e["frame"] - truth[e["p"]] for e in out["events"]}


@pytest.mark.parametrize("fps", [120, 30, 240])
@pytest.mark.parametrize("tempo", [0.85, 1.0, 1.2])
@pytest.mark.parametrize("seed", [0, 1])
def test_planted_positions_recovered(fps, tempo, seed):
    tr, truth = synthetic_track(capture_fps=fps, tempo=tempo, seed=seed)
    out = analyze_track(tr, neutral_params(), capture_fps=fps)
    err = _errors(out, truth[0])
    for p, tol in TOL[fps].items():
        assert abs(err[p]) <= tol, (p, err[p])
    lo, hi = P1_RANGE[fps]
    assert lo <= err["P1"] <= hi, err["P1"]
    lo, hi = P10_RANGE[fps]
    assert lo <= err["P10"] <= hi, err["P10"]


def test_club_cues_used_and_end_on_gap_bridged():
    tr, _ = synthetic_track(capture_fps=120, seed=5)
    out = analyze_track(tr, neutral_params())
    cues = {e["p"]: e["cue"] for e in out["events"]}
    assert cues["P2"].startswith("clubhead passes hand height (shaft end-on, bridged)")
    assert cues["P6"].startswith("clubhead passes hand height (shaft end-on, bridged)")
    assert cues["P8"] == "clubhead passes hand height"
    assert cues["P9"] == "shaft points up in the follow-through"


def test_hand_height_fallback_without_club():
    tr, truth = synthetic_track(capture_fps=120, seed=6)
    tr["club"][:] = np.nan
    out = analyze_track(tr, neutral_params())
    ev = {e["p"]: e for e in out["events"]}
    assert ev["P2"]["cue"] == "hand height (club not trackable)"
    assert ev["P2"]["confidence"] == 0.6
    assert abs(ev["P2"]["frame"] - truth[0]["P2"]) <= 2


def test_default_params_give_ordered_plausible_events():
    tr, truth = synthetic_track(capture_fps=120, seed=7)
    out = analyze_track(tr)  # bundled defaults, biases included
    frames = [e["frame"] for e in out["events"]]
    assert frames == sorted(frames) and len(set(frames)) == 10
    assert [e["p"] for e in out["events"]] == SHORT
    assert out["flags"] == {"address_before_clip": False, "finish_after_clip": False}
    t = out["tempo"]
    assert 0.5 < t["backswing_s"] < 1.5
    assert 0.15 < t["downswing_s"] < 0.45
    assert 0 < out["torso_px"]
    for e in out["events"]:
        assert 0 < e["confidence"] <= 1
        assert abs(e["frame"] - truth[0][e["p"]]) < 0.5 * 120  # within half a second


def test_finish_after_clip_flag():
    tr, _ = synthetic_track(capture_fps=120, seed=8)
    T = len(tr["lm"])
    cut = {**tr, "lm": tr["lm"][: int(T * 0.62)], "club": tr["club"][: int(T * 0.62)]}
    out = analyze_track(cut, neutral_params())
    assert out["flags"]["finish_after_clip"] is True
    assert out["events"][-1]["confidence"] == 0.4


@pytest.mark.parametrize("fps", [120, 30])
def test_multi_swing_video(fps):
    tr, truth = synthetic_track(capture_fps=fps, swings=[1.0, 8.0, 15.0], seed=1)
    got_fps, source, res = analyze_video_track(tr, neutral_params())
    assert got_fps == fps and source == "downswing-length"
    assert len(res) == 3  # the slow club-lowering after each finish is not a swing
    ranges = [r["frame_range"] for r in res]
    assert all(a[1] < b[0] for a, b in zip(ranges, ranges[1:]))
    for r, t in zip(res, truth):
        err = _errors(r, t)
        for p, tol in TOL[fps].items():
            assert abs(err[p]) <= tol, (p, err[p])
        for e in r["events"]:
            assert r["frame_range"][0] <= e["frame"] <= r["frame_range"][1]
            assert e["time_s"] == pytest.approx(e["frame"] / fps, abs=1e-4)


def test_single_swing_video_equals_track_analysis():
    tr, _ = synthetic_track(capture_fps=120, seed=9)
    a = analyze_track(tr)
    _, _, res = analyze_video_track(tr)
    assert len(res) == 1
    assert [e["frame"] for e in res[0]["events"]] == [e["frame"] for e in a["events"]]
    assert res[0]["frame_range"] == [0, len(tr["lm"]) - 1]


def test_no_golfer_is_an_error():
    tr, _ = synthetic_track(capture_fps=120, seed=0)
    tr["lm"][:] = np.nan
    with pytest.raises(ValueError, match="golfer detected"):
        analyze_track(tr)


def _dataset(specs, offset=None):
    data = []
    for i, (fps, tempo) in enumerate(specs):
        tr, truth = synthetic_track(capture_fps=fps, tempo=tempo, seed=20 + i)
        frames = [int(round(truth[0][p] + (offset or {}).get(p, 0) * fps / 120)) for p in SHORT]
        data.append((f"syn{i}", {"frames": frames, "tiers": ["synthetic"] * 10, "capture_fps": None}, tr))
    return data


def test_fit_recovers_p1_and_p10():
    """Leave-one-out on synthetic swings: fitted biases pull every cue onto the planted frames, including a
    labeller who consistently marks the top 4 frames (at 120 fps) after the hands' pause."""
    specs = [(120, 0.9), (120, 1.0), (120, 1.1), (120, 0.95), (120, 1.05), (30, 1.0), (30, 0.9), (120, 1.15)]
    rows = leave_one_out(_dataset(specs, offset={"P4": 4}))
    for p, _tier, fps, _n, mae, *_ in summary(rows):
        limit = 3.0 if p == "P10" else 1.5
        assert mae <= limit, (p, fps, mae)
    p4 = [r for r in rows if r["p"] == "P4" and r["capture_fps"] == 120]
    assert np.mean([abs(r["err"]) for r in p4]) <= 1.5


def test_fit_thresholds_use_slow_motion_only():
    from swingpositions.fit import fit

    data = _dataset([(120, 1.0), (120, 1.1), (30, 1.0)])
    P = fit(data)
    base = load_default_params()
    # planted signals cross the bundled thresholds at the labelled frames, so the fit finds them again
    for name in ["P2", "P5", "P6", "P8"]:
        assert P["thr_" + name] == pytest.approx(base["thr_" + name], abs=0.08), name


def test_fit_on_real_time_only_keeps_bundled_thresholds():
    from swingpositions.fit import fit

    P = fit(_dataset([(30, 1.0), (30, 0.9), (30, 1.1)]))
    base = load_default_params()
    for name in ["P2", "P3", "P5", "P6", "P8", "P9"]:
        assert P["thr_" + name] == base["thr_" + name]
