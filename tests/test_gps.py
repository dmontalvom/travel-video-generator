"""Tests for gps.py. All the data is made up."""
import json

import pytest

import gps

LIMA = (-12.05, -77.04)
FAR = (-12.05, -75.0)   # more than 200 km away from Lima


def at(minute, place):
    """Point (epoch, lat, lon) at a given minute."""
    return (minute * 60, *place)


def track(n, opening=0):
    """n consecutive points moving about 2 km per minute in a straight line."""
    return [at(opening + i, (-12.05 + i * .02, -77.04)) for i in range(n)]


def write(folder, data):
    path = folder / "Rutas.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


# --- Data conversion
def test_point_parses_google_text():
    assert gps._point("-12.05°, -77.04°") == (-12.05, -77.04)


@pytest.mark.parametrize("text", ["geo:-12.05,-77.04", "", "-12.05°", None])
def test_point_with_other_format_fails_clearly(text):
    with pytest.raises(gps.DataError, match="coordinate"):
        gps._point(text)


def test_epoch_uses_peru_time():
    # January 1st, 1970, 00:00 in Peru = 05:00 UTC
    assert gps.epoch(1970, "01-01T00:00") == 5 * 3600


def test_epoch_follows_daylight_saving_time():
    # Madrid is UTC+1 in winter and UTC+2 in summer
    assert gps.epoch(2030, "01-15T12:00", "Europe/Madrid") == gps.epoch(2030, "01-15T11:00", "UTC")
    assert gps.epoch(2030, "07-15T12:00", "Europe/Madrid") == gps.epoch(2030, "07-15T10:00", "UTC")


def test_distance_of_one_latitude_degree():
    assert gps.distance_km((0, 0), (1, 0)) == pytest.approx(111.2, abs=.1)
    assert gps.distance_km(LIMA, LIMA) == 0


def test_route_round_trip():
    points = [(1893456000.0, *LIMA), (1893456060.5, *FAR)]
    assert gps.from_route(gps.to_route(points)) == points


# --- False jumps
def test_removes_isolated_point():
    points = [at(0, LIMA), at(1, FAR), at(2, LIMA)]
    assert gps._remove_jumps(points) == [points[0], points[2]]


@pytest.mark.parametrize("amount", [2, 3, 5])
def test_removes_consecutive_fake_points(amount):
    before, after = track(3), track(3, opening=20)
    fakes = [at(5 + i, FAR) for i in range(amount)]
    assert gps._remove_jumps(before + fakes + after) == before + after


def test_keeps_group_of_more_than_five():
    points = track(3) + [at(5 + i, FAR) for i in range(6)] + track(3, opening=20)
    assert gps._remove_jumps(points) == points


def test_keeps_normal_trip():
    points = track(60)
    assert gps._remove_jumps(points) == points


def test_keeps_round_trip_by_plane():
    # It flies fast, but stays for two days: not a GPS error
    points = [at(0, LIMA), at(30, FAR), at(2880, FAR), at(2910, LIMA)]
    assert gps._remove_jumps(points) == points


def test_keeps_jump_without_return():
    points = track(3) + [at(5 + i, FAR) for i in range(4)]
    assert gps._remove_jumps(points) == points


# --- Reading the file
def test_reads_timeline_path_and_activity(tmp_path):
    path = write(tmp_path, {"semanticSegments": [
        {"startTime": "2030-03-01T10:00:00.000-05:00", "endTime": "2030-03-01T11:00:00.000-05:00",
         "activity": {"start": {"latLng": "-12.0°, -77.0°"}, "end": {"latLng": "-12.1°, -77.0°"}}},
        {"startTime": "2030-03-01T08:00:00.000-05:00", "endTime": "2030-03-01T09:00:00.000-05:00",
         "timelinePath": [{"point": "-11.9°, -77.0°", "time": "2030-03-01T08:30:00.000-05:00"}]},
        {"startTime": "2030-03-01T12:00:00.000-05:00", "endTime": "2030-03-01T13:00:00.000-05:00", "visit": {}},
        {"startTime": "2029-03-01T08:00:00.000-05:00", "endTime": "2029-03-01T09:00:00.000-05:00",
         "timelinePath": [{"point": "-1.0°, -77.0°", "time": "2029-03-01T08:30:00.000-05:00"}]},
    ]})
    points = gps.read_points(path, 2030)
    assert [p[1] for p in points] == [-11.9, -12.0, -12.1]   # sorted by time and only from 2030
    assert points[0][0] == gps.epoch(2030, "03-01T08:30")


def test_reports_discarded_points(tmp_path, capsys):
    track_json = [{"point": f"{lat}°, {lon}°", "time": f"2030-03-01T08:0{i}:00.000-05:00"}
                   for i, (lat, lon) in enumerate([LIMA, FAR, LIMA])]
    path = write(tmp_path, {"semanticSegments": [
        {"startTime": "2030-03-01T08:00:00.000-05:00", "endTime": "2030-03-01T09:00:00.000-05:00",
         "timelinePath": track_json}]})
    assert len(gps.read_points(path, 2030)) == 2
    assert "discarded 1 GPS points" in capsys.readouterr().out


@pytest.mark.parametrize("data", [[], {}, {"timelineObjects": []}])
def test_rejects_json_that_is_not_android_timeline(tmp_path, data):
    with pytest.raises(gps.DataError, match="semanticSegments"):
        gps.read_points(write(tmp_path, data), 2030)


def test_rejects_missing_or_broken_files(tmp_path):
    with pytest.raises(gps.DataError, match="does not exist"):
        gps.read_points(str(tmp_path / "nothing.json"), 2030)
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(gps.DataError, match="valid JSON"):
        gps.read_points(str(tmp_path / "broken.json"), 2030)


# --- Splitting by trip
def test_each_point_goes_to_its_trip():
    day = lambda text, lat: (gps.epoch(2030, text), lat, -77.0)
    points = [day("01-05T10:00", -12.0), day("02-05T10:00", -11.0), day("03-05T10:00", -10.0)]
    trips = [{"start": "01-01T00:00", "end": "01-31T00:00"}, {"start": "03-01T00:00", "end": "03-31T00:00"}]
    assert gps.split_trips(points, 2030, trips) == [[points[0]], [points[2]]]


def test_skips_points_closer_than_spacing():
    t = gps.epoch(2030, "01-05T10:00")
    points = [(t, -12.0, -77.0), (t + 60, -12.001, -77.0), (t + 120, -12.05, -77.0)]
    trips = [{"start": "01-01T00:00", "end": "01-31T00:00"}]
    assert gps.split_trips(points, 2030, trips) == [[points[0], points[2]]]
