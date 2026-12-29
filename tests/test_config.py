"""Tests for config.py and add_route.py. All the data is made up."""
import json
from pathlib import Path

import pytest

import config
from add_route import add_route_to
from gps import DataError

EXAMPLE = Path(__file__).parent.parent / "examples" / "example_routes.json"


@pytest.fixture
def cfg():
    return {
        "year": 2030, "title": "Title", "subtitle": "Subtitle", "closing": "The end", "summary": [["1", "trip"]],
        "trips": [{"label": "TRIP 1", "name": "Made up", "date": "March", "km": 100,
                    "start": "03-01T00:00", "end": "03-02T00:00", "width": 5, "seconds": 5,
                    "legs": [["car", "03-01T08:00", "03-01T09:00"]], "stops": {"Lima": "R", "Ica": "L"}}],
    }


def test_published_example_is_valid():
    config.read(str(EXAMPLE))


def test_correct_config_has_no_errors(cfg):
    assert config.validate(cfg) == []


@pytest.mark.parametrize("field, value, message", [
    ("start", "2030-03-01", "MM-DDTHH:MM"),
    ("end", "02-01T00:00", "must be after"),
    ("km", "hundred", "wrong type"),
    ("width", 0, "greater than 0"),
    ("seconds", 1.5, "greater than 1.6"),
    ("legs", [], "at least one leg"),
    ("legs", [["boat", "Lima", "Ica"]], "transport 'boat'"),
    ("legs", [["plane", "Lima", "Atlantis"]], "'Atlantis' is neither"),
    ("legs", [["plane", "03-01T08:00", "03-01T09:00"]], "between places"),
    ("legs", [["car", "03-01T09:00", "03-01T08:00"]], "is not after"),
    ("legs", [["car", "03-01T08:00", "Lima"]], "two places or two times"),
    ("stops", {"Lima": "X"}, "side 'X'"),
    ("stops", {"Santiago": "R"}, "outside the map"),
    ("route", [["yesterday", -12, -77]], "ISO time"),
])
def test_explains_each_error(cfg, field, value, message):
    cfg["trips"][0][field] = value
    errors = config.validate(cfg)
    assert any(message in e for e in errors), errors
    assert all("Made up" in e for e in errors)


def test_width_is_optional(cfg):
    del cfg["trips"][0]["width"]
    assert config.validate(cfg) == []


def test_texts_and_km_are_optional(cfg):
    for field in ("title", "subtitle", "closing", "summary"):
        del cfg[field]
    for field in ("label", "date", "km"):
        del cfg["trips"][0][field]
    assert config.validate(cfg) == []


def test_places_can_be_used_as_stops(cfg):
    cfg["places"] = {"Home": [-12.1, -77.0]}
    cfg["trips"][0].update(legs=[["helicopter", "Lima", "Home"]], stops={"Home": "R"})
    assert config.validate(cfg) == []


@pytest.mark.parametrize("field, value, message", [
    ("language", "xx", "no labels for language 'xx'"),
    ("theme", "nope", "Theme 'nope' does not exist"),
    ("theme", "../classic", "does not exist"),
    ("timezone", "Lima", "Time zone 'Lima' does not exist"),
    ("timezone", "../Lima", "does not exist"),
    ("timezone", "America", "does not exist"),
    ("timezone", "", "does not exist"),
    ("places", {"Home": [-120, 0]}, "[latitude, longitude]"),
    ("title", {}, "wrong type"),
])
def test_explains_general_errors(cfg, field, value, message):
    cfg[field] = value
    assert any(message in e for e in config.validate(cfg))


def test_shows_all_errors_together(cfg):
    cfg["trips"][0].update(width=-1, start="wrong")
    assert len(config.validate(cfg)) == 2


def test_tells_timeline_from_config(tmp_path):
    path = tmp_path / "Rutas.json"
    path.write_text('{"semanticSegments": []}', encoding="utf-8")
    with pytest.raises(DataError, match="is the Google Timeline"):
        config.read(str(path))


def test_save_and_read_round_trip(cfg, tmp_path):
    path = str(tmp_path / "v.json")
    config.save(cfg, path)
    assert config.read(path) == cfg


def test_add_route(cfg, tmp_path):
    path, timeline = str(tmp_path / "v.json"), tmp_path / "Rutas.json"
    config.save(cfg, path)
    timeline.write_text(json.dumps({"semanticSegments": [
        {"startTime": "2030-03-01T08:00:00.000-05:00", "endTime": "2030-03-01T09:00:00.000-05:00",
         "timelinePath": [{"point": "-12.0°, -77.0°", "time": "2030-03-01T08:00:00.000-05:00"},
                          {"point": "-12.2°, -76.9°", "time": "2030-03-01T08:30:00.000-05:00"}]}]}), encoding="utf-8")
    add_route_to(path, str(timeline))
    assert config.read(path)["trips"][0]["route"] == [
        ["2030-03-01T08:00:00-05:00", -12.0, -77.0], ["2030-03-01T08:30:00-05:00", -12.2, -76.9]]


def test_add_route_uses_the_time_zone(cfg, tmp_path):
    # 07:30 UTC is 08:30 in Madrid and 02:30 in Lima, before the trip
    cfg["timezone"] = "Europe/Madrid"
    cfg["trips"][0]["start"] = "03-01T08:00"
    video, timeline = tmp_path / "video.json", tmp_path / "timeline.json"
    video.write_text(json.dumps(cfg), encoding="utf-8")
    timeline.write_text(json.dumps({"semanticSegments": [{
        "startTime": "2030-03-01T07:00:00Z", "endTime": "2030-03-01T09:00:00Z",
        "timelinePath": [{"point": "-12.0°, -77.0°", "time": "2030-03-01T07:30:00Z"}]}]}), encoding="utf-8")
    add_route_to(str(video), str(timeline))
    assert config.read(str(video))["trips"][0]["route"] == [["2030-03-01T08:30:00+01:00", -12.0, -77.0]]
