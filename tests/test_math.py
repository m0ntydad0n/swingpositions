import numpy as np
import pytest

from swingpositions.analyzer import club_up, crossing, flip, tempo
from swingpositions.features import smooth
from swingpositions.video import frame_time, slowmo_factor


def test_crossing_upward_interpolates():
    y = np.array([0.0, 0.0, 1.0, 2.0, 3.0])
    assert crossing(y, 0, 5, 1.5, +1) == pytest.approx(2.5)


def test_crossing_downward_interpolates():
    y = np.array([3.0, 2.0, 1.0, 0.0])
    assert crossing(y, 0, 4, 1.25, -1) == pytest.approx(1.75)


def test_crossing_exact_hit_counts_on_the_later_sample():
    y = np.array([0.0, 1.0, 2.0])
    assert crossing(y, 0, 3, 1.0, +1) == pytest.approx(1.0)


def test_crossing_first_vs_last():
    y = np.array([0, 2, 0, 2, 0], float)
    assert crossing(y, 0, 5, 1.0, +1) == pytest.approx(0.5)
    assert crossing(y, 0, 5, 1.0, +1, last=True) == pytest.approx(2.5)


def test_crossing_respects_window_and_direction():
    y = np.array([0, 2, 0, 2, 0], float)
    assert crossing(y, 2, 5, 1.0, +1) == pytest.approx(2.5)
    assert crossing(y, 0, 5, 5.0, +1) is None
    assert crossing(np.arange(5.0), 0, 5, 2.5, -1) is None


def test_flip_midpoint_and_gap():
    s = np.array([-1, -1, -1, 0, 0, 1, 1, 1, 1])
    mid, gap = flip(s, 0, len(s), -1, 1, min_run=3)
    assert mid == pytest.approx((2 + 5) / 2)
    assert gap == 2


def test_flip_needs_a_run():
    s = np.array([-1, -1, 1, -1, -1, 1, 1, 1])
    mid, gap = flip(s, 0, len(s), -1, 1, min_run=3)
    assert mid == pytest.approx(4.5)
    assert gap == 0
    assert flip(np.array([-1, -1, 1]), 0, 3, -1, 1, min_run=3) == (None, None)


def test_club_up_sign():
    club = np.array(
        [
            [80.0, 60, 1.5, 0.1, 1.4],
            [-80.0, 60, 1.5, 0.1, -1.4],
            [np.nan, 0, np.nan, np.nan, np.nan],
            [80.0, 10, 1.5, 0.1, 1.4],
        ]
    )
    assert list(club_up({"club": club})) == [1, -1, 0, 0]


def test_smooth_fills_gaps_and_removes_single_frame_glitch():
    x = np.linspace(0, 1, 40)
    noisy = x.copy()
    noisy[10] = np.nan
    noisy[20] += 5.0
    out = smooth(noisy)
    assert not np.isnan(out).any()
    assert np.abs(out - x).max() < 0.05


def test_smooth_short_and_empty_inputs():
    assert len(smooth([1.0, 2.0, 3.0])) == 3
    assert np.all(smooth([np.nan] * 12) == 0)


def test_frame_time_and_slowmo_factor():
    assert frame_time(240, 120) == pytest.approx(2.0)
    assert frame_time(240, 30) == pytest.approx(8.0)
    assert slowmo_factor(120, 30) == 4.0
    assert slowmo_factor(240, 30) == 8.0
    assert slowmo_factor(30, 30) == 1.0


def test_tempo_real_seconds():
    frames = [0, 30, 60, 100, 110, 120, 125, 135, 145, 200]
    t = tempo(frames, 120)
    assert t["backswing_s"] == pytest.approx(100 / 120, abs=1e-4)
    assert t["downswing_s"] == pytest.approx(25 / 120, abs=1e-4)
    assert t["ratio"] == 4.0
    assert t["takeaway_s"] == pytest.approx(0.25)
    assert t["release_s"] == pytest.approx(75 / 120, abs=1e-4)
    # the same swing filmed in real time at 30 fps gives the same seconds
    t30 = tempo([f / 4 for f in frames], 30)
    assert t30["backswing_s"] == pytest.approx(t["backswing_s"], abs=1e-3)
