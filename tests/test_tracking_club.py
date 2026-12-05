"""Club-from-motion on drawn frames (OpenCV only; no pose model, no video file)."""

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from swingpositions.report import still_crop  # noqa: E402
from swingpositions.tracking import box_from_points, club_from_motion  # noqa: E402

T0 = 100.0
GRIP = (200.0, 200.0)


def _frame(angle_deg, length=180):
    img = np.full((400, 400), 40, np.uint8)
    a = np.radians(angle_deg)
    tip = (int(GRIP[0] + length * np.cos(a)), int(GRIP[1] - length * np.sin(a)))
    cv2.line(img, (int(GRIP[0]), int(GRIP[1])), tip, 230, 3)
    return img


@pytest.mark.parametrize("angle", [-60.0, 20.0, 75.0, 150.0])
def test_shaft_angle_and_tip_from_moving_pixels(angle):
    prev, cur, nxt = _frame(angle - 25), _frame(angle), _frame(angle + 25)
    person = np.zeros_like(cur)
    ang, strength, dist, dx, dy = club_from_motion(prev, cur, nxt, person, GRIP, T0, (0, 0))
    assert abs(((ang - angle) + 180) % 360 - 180) <= 3
    assert strength >= 6
    assert dist == pytest.approx(1.8, abs=0.15)
    assert np.sign(dy) == np.sign(np.sin(np.radians(angle)))


def test_person_mask_hides_motion():
    prev, cur, nxt = _frame(0), _frame(30), _frame(60)
    person = np.ones_like(cur)
    out = club_from_motion(prev, cur, nxt, person, GRIP, T0, (0, 0))
    assert np.isnan(out[0]) and out[1] == 0


def test_crop_offset_is_applied():
    prev, cur, nxt = _frame(5), _frame(30), _frame(55)
    person = np.zeros_like(cur)
    a = club_from_motion(prev, cur, nxt, person, GRIP, T0, (0, 0))
    b = club_from_motion(prev, cur, nxt, person, (GRIP[0] + 50, GRIP[1] + 70), T0, (50, 70))
    assert a[0] == pytest.approx(b[0])
    assert a[4] == pytest.approx(b[4])


def test_golfer_box_and_still_crop():
    xs = [400, 500, 450, 480]
    ys = [600, 1400, 900, 1200]
    x0, y0, x1, y1 = box_from_points(xs, ys, 1080, 1920)
    assert 0 <= x0 < 400 and x1 > 500 and y0 < 600 and y1 > 1400
    cx0, cy0, w, h = still_crop((x0, y0, x1, y1), (1080, 1920))
    assert w % 2 == 0 and h % 2 == 0
    assert w / h <= 0.76  # 3:4, narrower only when the frame itself is too narrow
    assert cx0 >= 0 and cy0 >= 0 and cx0 + w <= 1080 and cy0 + h <= 1920
    # a small golfer in a big frame gets an exact 3:4 box
    _, _, w2, h2 = still_crop((900, 900, 1100, 1300), (3840, 2160))
    assert w2 / h2 == pytest.approx(0.75, abs=0.01)
