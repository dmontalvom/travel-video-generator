"""Reads the Timeline exported from Google Maps and splits it into trips."""
import datetime as dt
import json
import math
from zoneinfo import ZoneInfo

DEFAULT_ZONE = "America/Lima"

# A group of consecutive points is discarded if it leaves and returns at an impossible speed
JUMP_KM = 30
GROUP_MAX = 5
GROUP_SECONDS = 3600
IMPOSSIBLE_SPEED = 200  # km/h


class DataError(Exception):
    """Problem in the user's files; the message is shown as is."""


def load_zone(name):
    """Time zone from its IANA name, such as 'America/Lima'."""
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):     # unknown, badly written or a folder of zones
        raise DataError(f"Time zone '{name}' does not exist; use a name such as 'America/Lima' "
                        "or 'Europe/Madrid'.") from None


def epoch(year, text, zone=DEFAULT_ZONE):
    """'01-04T12:56' -> epoch seconds, from the local time of the zone."""
    return dt.datetime.fromisoformat(f"{year}-{text}").replace(tzinfo=load_zone(zone)).timestamp()


def distance_km(a, b):
    """Haversine distance between two points (lat, lon)."""
    r = math.radians
    x = (math.sin(r(b[0] - a[0]) / 2) ** 2
         + math.cos(r(a[0])) * math.cos(r(b[0])) * math.sin(r(b[1] - a[1]) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(x))


def _point(text):
    """'-12.05°, -77.04°' -> (-12.05, -77.04)."""
    try:
        lat, lon = (float(v.strip(" °")) for v in text.split(","))
    except (AttributeError, ValueError):
        raise DataError(f"Cannot read the Timeline coordinate {text!r}. "
                         "The Android format is expected: '-12.05°, -77.04°'.") from None
    return lat, lon


def _remove_isolated(points):
    """Discards isolated points that go more than 30 km away and come right back."""
    clean = []
    for i, p in enumerate(points):
        if 0 < i < len(points) - 1:
            a, b = points[i - 1][1:], points[i + 1][1:]
            outbound, inbound = distance_km(a, p[1:]), distance_km(p[1:], b)
            if outbound > JUMP_KM and inbound > JUMP_KM and distance_km(a, b) < 0.4 * outbound:
                continue
        clean.append(p)
    return clean


def _speed(p, q):
    """km/h between two points (epoch, lat, lon)."""
    hours = (q[0] - p[0]) / 3600
    return distance_km(p[1:], q[1:]) / hours if hours > 0 else math.inf


def _jump_end(points, i):
    """If a group of 2 to GROUP_MAX false points starts at i, returns where it ends."""
    a = points[i - 1]
    outbound = distance_km(a[1:], points[i][1:])
    if outbound <= JUMP_KM or _speed(a, points[i]) <= IMPOSSIBLE_SPEED:
        return None
    for j in range(i + 2, min(i + GROUP_MAX, len(points) - 1) + 1):
        last, b = points[j - 1], points[j]
        if b[0] - a[0] > GROUP_SECONDS:
            return None
        if (distance_km(last[1:], b[1:]) > JUMP_KM
                and _speed(last, b) > IMPOSSIBLE_SPEED
                and distance_km(a[1:], b[1:]) < 0.4 * outbound):
            return j
    return None


def _remove_groups(points):
    """Discards 2 to 5 false points in a row: they leave and return in less than an hour."""
    clean, i = [], 0
    while i < len(points):
        end = _jump_end(points, i) if i else None
        if end:
            i = end
            continue
        clean.append(points[i])
        i += 1
    return clean


def _remove_jumps(points):
    return _remove_groups(_remove_isolated(points))


def read_points(json_path, year, zone=DEFAULT_ZONE):
    """All the points of the year as (epoch, lat, lon), sorted and without jumps."""
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise DataError(f"File {json_path} does not exist.") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"{json_path} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or "semanticSegments" not in data:
        raise DataError(f"{json_path} does not look like a Timeline exported from Android: it has no "
                         "'semanticSegments'. iPhone exports are not supported yet.")
    seconds = lambda t: dt.datetime.fromisoformat(t).timestamp()
    begin, end = epoch(year, "01-01T00:00", zone) - 7200, epoch(year, "12-31T23:59", zone) + 7200
    points = []
    for s in data["semanticSegments"]:
        if seconds(s["endTime"]) < begin or seconds(s["startTime"]) > end:
            continue
        if "timelinePath" in s:
            points += [(seconds(p["time"]), *_point(p["point"])) for p in s["timelinePath"]]
        elif "activity" in s:
            a = s["activity"]
            points.append((seconds(s["startTime"]), *_point(a["start"]["latLng"])))
            points.append((seconds(s["endTime"]), *_point(a["end"]["latLng"])))
    clean = _remove_jumps(sorted(points))
    if len(clean) < len(points):
        print(f"Warning: discarded {len(points) - len(clean)} GPS points with false jumps.")
    return clean


def split_trips(points, year, trips, zone=DEFAULT_ZONE, spacing_km=1.5):
    """Returns the points of each trip, at least spacing_km apart."""
    result = []
    for v in trips:
        a, b = epoch(year, v["start"], zone), epoch(year, v["end"], zone)
        leg = []
        for p in points:
            if a <= p[0] <= b and (not leg or distance_km(leg[-1][1:], p[1:]) > spacing_km):
                leg.append(p)
        result.append(leg)
    return result


def read_trips(json_path, year, trips, zone=DEFAULT_ZONE, spacing_km=1.5):
    """Returns a list of (epoch, lat, lon) for each trip."""
    return split_trips(read_points(json_path, year, zone), year, trips, zone, spacing_km)


def to_route(points, zone=DEFAULT_ZONE):
    """(epoch, lat, lon) -> [ISO time, lat, lon], as stored in the video's JSON."""
    zone = load_zone(zone)
    return [[dt.datetime.fromtimestamp(t, zone).isoformat(), lat, lon] for t, lat, lon in points]


def from_route(route):
    """Inverse of to_route."""
    return [(dt.datetime.fromisoformat(t).timestamp(), lat, lon) for t, lat, lon in route]
