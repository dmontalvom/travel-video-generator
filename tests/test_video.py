"""Tests for the parts of video.py that do not draw."""
import numpy as np

import pytest

import video
from airports import AIRPORTS
from basemap import LAT_N, LAT_S, LON0, LON1, project
from cities import CITIES
from gps import epoch, to_route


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


# --- Flights and the legs around them
def trip(start, end, legs, **fields):
    return {"name": "Made up", "start": start, "end": end, "seconds": 9, "legs": legs, "stops": {}, **fields}


@pytest.fixture
def prepare(monkeypatch):
    """Prepares the legs of a video without loading the base map."""
    monkeypatch.setattr(video, "load_basemap", lambda colors: None)
    return lambda *trips, **fields: video.Video({"year": 2030, "trips": list(trips), **fields}).trips


def ends(v, leg):
    P = v["lines"][leg][1]
    return P[0], P[-1]


def at(place):
    return pytest.approx(np.array(project(*place)))


def gps(*points):
    """Route from (time, lat, lon)."""
    return to_route([(epoch(2030, t), lat, lon) for t, lat, lon in points])


FLIGHT = trip("03-01T08:00", "03-01T10:00", [["plane", "Lima", "Chiclayo"]], stops={"Lima": "R", "Chiclayo": "L"})


def test_airports_belong_to_known_cities_inside_the_map():
    inside = lambda p: LAT_S < p[0] < LAT_N and LON0 < p[1] < LON1
    assert set(AIRPORTS) <= set(CITIES)
    assert all(inside(AIRPORTS[c]) for c in AIRPORTS if inside(CITIES[c]))


def test_next_trip_starts_at_the_airport(prepare):
    flight, drive = prepare(FLIGHT, trip("03-01T11:00", "03-01T18:00", [["car", "Chiclayo", "Trujillo"]]))
    assert ends(flight, 0)[1] == at(AIRPORTS["Chiclayo"])
    assert ends(drive, 0)[0] == at(AIRPORTS["Chiclayo"])
    assert ends(drive, 0)[1] == at(CITIES["Trujillo"])
    assert flight["appears"]["Chiclayo"][0] == at(AIRPORTS["Chiclayo"])     # the label goes with the line


def test_legs_of_the_same_trip_are_joined(prepare):
    v, = prepare(trip("03-01T08:00", "03-09T10:00", [["plane", "Lima", "Cusco"], ["car", "Cusco", "Puno"],
                                                    ["car", "Puno", "Cusco"], ["plane", "Cusco", "Lima"]]))
    for leg in range(3):
        assert ends(v, leg)[1] == pytest.approx(ends(v, leg + 1)[0])


def test_gps_route_is_joined_to_the_airport(prepare):
    drive = trip("03-01T11:00", "03-01T18:00", [["car", "03-01T11:00", "03-01T15:00"]],
                 route=gps(("03-01T11:10", -6.9, -79.8), ("03-01T14:00", -8.0, -79.1)))
    assert ends(prepare(FLIGHT, drive)[1], 0)[0] == at(AIRPORTS["Chiclayo"])


def test_distant_gps_route_is_not_joined(prepare):
    drive = trip("03-01T11:00", "03-01T18:00", [["car", "03-01T11:00", "03-01T15:00"]],
                 route=gps(("03-01T11:10", -12.0, -77.0), ("03-01T14:00", -14.0, -75.7)))
    assert ends(prepare(FLIGHT, drive)[1], 0)[0] == pytest.approx(np.array(project(-12.0, -77.0)), abs=.01)


def test_trip_weeks_later_is_not_joined(prepare):
    drive = trip("04-01T11:00", "04-01T18:00", [["car", "Chiclayo", "Trujillo"]])
    assert ends(prepare(FLIGHT, drive)[1], 0)[0] == at(CITIES["Chiclayo"])


def test_own_place_replaces_the_airport(prepare):
    own = [-6.8, -79.9]
    assert ends(prepare(FLIGHT, places={"Chiclayo": own})[0], 0)[1] == at(own)
