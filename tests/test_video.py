"""Pruebas de las partes de video.py que no dibujan."""
import numpy as np
import pytest

import video
from basemap import project
from gps import DataError


def path(*points):
    return np.array([project(*p) for p in points])


def test_short_trip_is_shown_up_close():
    # Unos 14 km, de Callao a Lima
    assert video.auto_width(path((-12.02, -77.11), (-12.09, -77.0))) < .5


def test_long_trip_fits_on_screen():
    # De Lima a Cusco hay unos 5 grados de longitud
    assert 5 < video.auto_width(path((-12.05, -77.04), (-13.53, -71.97))) < 10


def test_zoom_has_a_limit():
    assert video.auto_width(path((-12.05, -77.04), (-12.0501, -77.0401))) == video.MIN_ZOOM_WIDTH


def test_missing_icon_fails_clearly():
    with pytest.raises(DataError, match="No existe el ícono"):
        video.Video._load_icon("icons/nada.png", 66)


def test_big_icon_is_rejected(tmp_path):
    big = str(tmp_path / "grande.png")
    video.cv2.imwrite(big, np.zeros((300, 10, 3), np.uint8))
    with pytest.raises(DataError, match="el máximo es 256 px"):
        video.Video._load_icon(big, 66)
