import pytest

from obmiarownia.popup_position import popup_rectangle


@pytest.mark.parametrize('area,anchor,expected', [
    ((0, 0, 1920, 1040), (400, 200, 210, 30), (400, 233, 450, 240)),
    ((1920, 0, 3840, 1040), (2400, 200, 210, 30), (2400, 233, 450, 240)),
    ((-1920, 0, 0, 1040), (-1500, 200, 210, 30), (-1500, 233, 450, 240)),
    ((0, -1080, 1920, -40), (400, -900, 210, 30), (400, -867, 450, 240)),
    ((1920, 0, 3840, 1040), (3700, 950, 100, 30), (3382, 707, 450, 240)),
    ((0, 40, 1920, 1080), (0, 40, 210, 30), (8, 73, 450, 240)),
])
def test_popup_stays_with_anchor_monitor(area, anchor, expected):
    assert popup_rectangle(anchor, area) == expected


def test_scaled_popup_keeps_desktop_coordinates():
    assert popup_rectangle((2400, 200, 420, 60), (1920, 0, 3840, 1040), 2) == (
        2400, 263, 900, 480)


def test_popup_fits_small_work_area():
    assert popup_rectangle((0, 0, 210, 30), (0, 0, 400, 200)) == (8, 8, 384, 184)
