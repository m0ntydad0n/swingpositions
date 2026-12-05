import pytest

from swingpositions.analyzer import analyze_track, decide_capture_fps
from swingpositions.synthetic import neutral_params, synthetic_track
from swingpositions.video import classify_capture_fps


@pytest.mark.parametrize(
    "downswing,stored,expected",
    [
        (7, 30, 30),  # real time: ~0.23 s at 30 fps
        (9, 30, 30),
        (14, 30, 30),
        (15, 30, 120),  # first frame count that is too slow for real time
        (27, 30, 120),  # typical 120 fps slow motion (0.225 s)
        (40, 30, 120),
        (44, 30, 120),
        (45, 30, 240),
        (60, 30, 240),  # typical 240 fps slow motion
        (14, 60, 60),  # 60 fps real time
        (27, 120, 120),  # high-frame-rate container: trust it
        (60, 240, 240),
        (8, 29.97, 30),
    ],
)
def test_classify_capture_fps(downswing, stored, expected):
    assert classify_capture_fps(downswing, stored) == expected


@pytest.mark.parametrize("fps", [30, 120])
def test_slowmo_detected_from_a_flattened_track(fps):
    tr, _ = synthetic_track(capture_fps=fps, seed=3)
    assert tr["fps"] == 30.0  # stored timeline is 30 fps either way
    got, source = decide_capture_fps(tr)
    assert (got, source) == (fps, "downswing-length")
    out = analyze_track(tr, neutral_params())
    assert out["capture_fps"] == fps
    assert out["mode"] == ("slow-motion" if fps == 120 else "real-time")
    assert out["slowmo_factor"] == fps / 30


def test_240_detected_for_a_normal_tempo_swing():
    tr, _ = synthetic_track(capture_fps=240, tempo=1.0, seed=1)
    assert decide_capture_fps(tr)[0] == 240


def test_high_fps_container_is_trusted():
    tr, _ = synthetic_track(capture_fps=120, stored_fps=120, seed=2)
    assert decide_capture_fps(tr) == (120, "container")


def test_override_wins():
    tr, _ = synthetic_track(capture_fps=120, seed=2)
    assert decide_capture_fps(tr, capture_fps=240) == (240, "override")
    out = analyze_track(tr, neutral_params(), capture_fps=240)
    assert out["capture_fps"] == 240
    assert out["capture_fps_source"] == "override"


def test_event_times_are_real_seconds():
    tr, truth = synthetic_track(capture_fps=120, seed=4)
    out = analyze_track(tr, neutral_params())
    for e in out["events"]:
        assert e["time_s"] == pytest.approx(e["frame"] / 120, abs=1e-4)
        assert e["video_time_s"] == pytest.approx(e["frame"] / 30, abs=1e-4)
