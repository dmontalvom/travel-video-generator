"""Tests for the parts of video.py that do not draw."""
import numpy as np

import video
from basemap import project


def path(*points):
    return np.array([project(*p) for p in points])


def test_short_trip_is_shown_up_close():
    # About 14 km, from Callao to Lima
    assert video.auto_width(path((-12.02, -77.11), (-12.09, -77.0))) < .5


def test_long_trip_fits_on_screen():
    # Lima and Cusco are about 5 degrees of longitude apart
    assert 5 < video.auto_width(path((-12.05, -77.04), (-13.53, -71.97))) < 10


def test_zoom_has_a_limit():
    assert video.auto_width(path((-12.05, -77.04), (-12.0501, -77.0401))) == video.MIN_ZOOM_WIDTH
