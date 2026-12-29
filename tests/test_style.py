"""Tests for theme.py, localization.py and vehicles.py."""
import json

import cairocffi as cairo
import numpy as np
import pytest

import localization
import theme
from config import MODES
from gps import DataError
from vehicles import FIGURES, draw_vehicle

TRIP = {"name": {"es": "Lima", "en": "Lima!"}, "start": "03-01T00:00", "end": "03-04T00:00"}


# --- Themes
@pytest.fixture
def themes(tmp_path, monkeypatch):
    """Temporary folder with only the default theme."""
    default = (theme.FOLDER / "classic.json").read_text(encoding="utf-8")
    (tmp_path / "classic.json").write_text(default, encoding="utf-8")
    monkeypatch.setattr(theme, "FOLDER", tmp_path)
    return tmp_path


def test_theme_inherits_what_it_omits(themes):
    (themes / "night.json").write_text(json.dumps({"map": {"sea": "#000001"}}), encoding="utf-8")
    night, classic = theme.load_theme("night"), theme.load_theme()
    assert night["map"]["sea"] == (0, 0, 1)
    assert night["map"]["land"] == classic["map"]["land"]
    assert night["routes"] == classic["routes"]


@pytest.mark.parametrize("data, message", [
    ({"map": {"sea": "blue"}}, "is not a color"),
    ({"map": {"ocean": "#000000"}}, "map.ocean"),
])
def test_theme_errors_are_clear(themes, data, message):
    (themes / "bad.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DataError, match=message):
        theme.load_theme("bad")


# --- Languages
def test_all_languages_have_the_same_labels():
    files = list(localization.FOLDER.glob("labels.*.json"))
    labels = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    assert len(files) >= 2
    assert all(x.keys() == labels[0].keys() and len(x["months"]) == len(x["month_initials"]) == 12 for x in labels)


@pytest.mark.parametrize("start, end, es, en", [
    ("11-13T07:00", "11-13T20:00", "13 nov", "Nov 13"),
    ("11-13T07:00", "11-14T20:00", "13 – 14 nov", "Nov 13 – 14"),
    ("04-30T07:00", "05-03T20:00", "30 abr – 3 may", "Apr 30 – May 3"),
])
def test_dates_in_each_language(start, end, es, en):
    assert localization.format_date(start, end, localization.load_labels("es")) == es
    assert localization.format_date(start, end, localization.load_labels("en")) == en


def test_default_texts():
    cfg = localization.localize({"year": 2030, "language": "en", "trips": [{**TRIP, "km": 1200}]})
    assert cfg["title"] == "My 2030 on the road"
    assert cfg["trips"][0]["label"] == "TRIP 1 OF 1"
    assert cfg["trips"][0]["name"] == "Lima!"
    assert cfg["trips"][0]["details"] == "Mar 1 – 4   ·   ≈ 1,200 km"


def test_spanish_is_the_default_and_own_texts_win():
    cfg = localization.localize({"year": 2030, "title": "Mi viaje", "trips": [{**TRIP, "date": "Marzo"}]})
    assert cfg["title"] == "Mi viaje"
    assert cfg["trips"][0]["label"] == "VIAJE 1 DE 1"
    assert cfg["trips"][0]["details"] == "Marzo"


# --- Vehicles
def test_every_transport_has_a_figure_and_a_color():
    assert set(FIGURES) == set(MODES)
    assert set(MODES) <= set(theme.load_theme()["routes"])


@pytest.mark.parametrize("kind", MODES)
def test_vehicle_uses_the_theme_color(kind):
    colors = theme.load_theme()
    colors["routes"][kind] = (1, 2, 3)
    image = np.zeros((100, 100, 4), np.uint8)
    surface = cairo.ImageSurface.create_for_data(image, cairo.FORMAT_RGB24, 100, 100, 400)
    draw_vehicle(cairo.Context(surface), 50, 50, np.array([1., 0.]), kind, colors)
    surface.flush()
    assert tuple(image[15, 50, :3]) == (3, 2, 1)        # inside the circle, above the figure; BGR
