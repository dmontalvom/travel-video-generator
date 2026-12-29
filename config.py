"""Reads, validates and saves the JSON that describes the video of a year."""
import datetime as dt
import json
import os

from basemap import LAT_N, LAT_S, LON0, LON1
from cities import CITIES
from gps import DEFAULT_ZONE, DataError, from_route, load_zone
from localization import DEFAULT as DEFAULT_LANGUAGE
from localization import load_labels
from theme import DEFAULT as DEFAULT_THEME
from theme import load_theme

PAUSE_START, PAUSE_END, PAUSE_LEG = .7, .7, .22   # seconds without movement in each trip
MODES = ("car", "train", "plane", "helicopter")
AIR_MODES = ("plane", "helicopter")
SIDES = ("R", "L", "T", "B", "TR")
MAX_SUMMARY = 4                                   # more rows do not fit on the screen
NUMBER = (int, float)


def pauses(legs):
    """Seconds of a trip spent in pauses, according to its number of legs."""
    return PAUSE_START + PAUSE_END + PAUSE_LEG * legs


def all_places(cfg):
    """Catalog of cities plus the places defined in the video's JSON."""
    return {**CITIES, **cfg.get("places", {})}


def _time(year, text):
    """Date of 'MM-DDTHH:MM', or None if the format is different."""
    try:
        return dt.datetime.strptime(f"{year}-{text}", "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def _is(value, kind):
    return isinstance(value, kind) and not isinstance(value, bool)


def _is_text(value):
    """A text is a string, or one string per language: {"es": ..., "en": ...}."""
    if isinstance(value, dict):
        return bool(value) and all(isinstance(x, str) for x in value.values())
    return isinstance(value, str)


def _fields(data, types, where, errors, required=True):
    """Records missing fields and wrong types; returns whether everything is right."""
    before = len(errors)
    for field, kind in types.items():
        if field not in data:
            if required:
                errors.append(f"{where}: '{field}' is missing")
        elif not (_is_text(data[field]) if kind == "text" else _is(data[field], kind)):
            errors.append(f"{where}: '{field}' has the wrong type of data")
    return len(errors) == before


def _is_position(value):
    return (isinstance(value, (list, tuple)) and len(value) == 2 and all(_is(x, NUMBER) for x in value)
            and abs(value[0]) <= 90 and abs(value[1]) <= 180)


def _place(name, places, where, errors):
    if name not in places:
        errors.append(f"{where}: '{name}' is neither in cities.py nor in 'places'")
        return
    lat, lon = places[name]
    if not (LAT_S < lat < LAT_N and LON0 < lon < LON1):
        errors.append(f"{where}: '{name}' is outside the map, which only covers Peru and its surroundings for now")


def _leg(leg, year, places, where, errors):
    if not (isinstance(leg, list) and len(leg) == 3 and all(isinstance(x, str) for x in leg)):
        errors.append(f"{where}: it must be [transport, departure, arrival]")
        return
    kind, a, b = leg
    if kind not in MODES:
        errors.append(f"{where}: unknown transport '{kind}'; use {', '.join(MODES)}")
    ta, tb = _time(year, a), _time(year, b)
    if ta and tb:
        if kind in AIR_MODES:
            errors.append(f"{where}: a flight goes between places, not between times")
        if ta >= tb:
            errors.append(f"{where}: arrival {b} is not after departure {a}")
    elif ta or tb or any(x[:1].isdigit() for x in (a, b)):
        errors.append(f"{where}: use two places or two times MM-DDTHH:MM, not '{a}' and '{b}'")
    else:
        _place(a, places, where, errors)
        _place(b, places, where, errors)
        if a == b:
            errors.append(f"{where}: it departs from and arrives at the same place")


def _route(route, where, errors):
    try:
        if not all(_is_position([lat, lon]) for _, lat, lon in from_route(route)):
            raise ValueError
    except (TypeError, ValueError):
        errors.append(f"{where}: 'route' must be a list of [ISO time, latitude, longitude]")


def _trip(v, i, year, places, errors):
    if not isinstance(v, dict):
        errors.append(f"Trip {i}: it must be an object with its fields")
        return
    name = v.get("name", "unnamed")
    where = f"Trip {i} ({next(iter(name.values()), '') if isinstance(name, dict) else name})"
    complete = _fields(v, {"name": "text", "start": str, "end": str, "seconds": NUMBER,
                           "legs": list, "stops": dict}, where, errors)
    optional = _fields(v, {"label": "text", "date": "text", "km": NUMBER, "width": NUMBER}, where, errors, False)
    if not (complete and optional):
        return
    start, end = _time(year, v["start"]), _time(year, v["end"])
    for field, value in (("start", start), ("end", end)):
        if value is None:
            errors.append(f"{where}: '{field}' must have the format MM-DDTHH:MM, not '{v[field]}'")
    if start and end and start >= end:
        errors.append(f"{where}: 'end' must be after 'start'")
    if v.get("width", 1) <= 0:
        errors.append(f"{where}: 'width' must be greater than 0")
    if not v["legs"]:
        errors.append(f"{where}: it needs at least one leg")
    minimum = pauses(len(v["legs"]))
    if v["seconds"] <= minimum:
        errors.append(f"{where}: with {len(v['legs'])} legs, 'seconds' must be greater than {minimum:.1f}")
    for j, leg in enumerate(v["legs"], 1):
        _leg(leg, year, places, f"{where}, leg {j}", errors)
    for place, side in v["stops"].items():
        _place(place, places, f"{where}, stops", errors)
        if side not in SIDES:
            errors.append(f"{where}, stops: unknown side '{side}' for {place}; use {', '.join(SIDES)}")
    if "route" in v:
        _route(v["route"], where, errors)


def validate(cfg):
    """Returns the list of errors in the configuration; empty if it is right."""
    if not isinstance(cfg, dict):
        return ["The file must contain a JSON object"]
    errors = []
    complete = _fields(cfg, {"year": int, "trips": list}, "General", errors)
    optional = _fields(cfg, {"language": str, "theme": str, "timezone": str, "title": "text", "subtitle": "text", "closing": "text",
                             "summary": list, "places": dict}, "General", errors, False)
    if not (complete and optional):
        return errors
    if not 1970 <= cfg["year"] <= 9999:
        return [f"General: 'year' is not valid: {cfg['year']}"]
    for load, name in ((load_labels, cfg.get("language", DEFAULT_LANGUAGE)),
                       (load_theme, cfg.get("theme", DEFAULT_THEME)),
                       (load_zone, cfg.get("timezone", DEFAULT_ZONE))):
        try:
            load(name)
        except DataError as e:
            errors.append(f"General: {e}")
    wrong = [name for name, position in cfg.get("places", {}).items() if not _is_position(position)]
    if wrong:
        return errors + [f"General: in 'places', {', '.join(wrong)} must be [latitude, longitude]"]
    summary = cfg.get("summary", [])
    if len(summary) > MAX_SUMMARY:
        errors.append(f"General: 'summary' accepts up to {MAX_SUMMARY} items")
    if not all(isinstance(r, list) and len(r) == 2 and all(map(_is_text, r)) for r in summary):
        errors.append('General: each item of \'summary\' must be ["number", "text"], both in quotes')
    if not cfg["trips"]:
        errors.append("General: 'trips' is empty")
    for i, v in enumerate(cfg["trips"], 1):
        _trip(v, i, cfg["year"], all_places(cfg), errors)
    return errors


def read(path):
    """Returns the configuration, already validated."""
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        raise DataError(f"File {path} does not exist.") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"{path} is not valid JSON: {e}") from None
    if isinstance(cfg, dict) and "semanticSegments" in cfg:
        raise DataError(f"{path} is the Google Timeline, not the configuration of the video. See the README.")
    errors = validate(cfg)
    if errors:
        raise DataError(f"There are errors in {path}:\n" + "\n".join(f"  - {e}" for e in errors))
    return cfg


def _to_text(item, level=0):
    """Indented JSON, but with simple lists and objects on a single line."""
    children = list(item.values()) if isinstance(item, dict) else item if isinstance(item, list) else []
    if not any(isinstance(h, (dict, list)) for h in children):
        return json.dumps(item, ensure_ascii=False)
    if isinstance(item, dict):
        parts = [f"{json.dumps(k, ensure_ascii=False)}: {_to_text(h, level + 1)}" for k, h in item.items()]
    else:
        parts = [_to_text(h, level + 1) for h in item]
    margin, opening, closing = "  " * level, *("{}" if isinstance(item, dict) else "[]")
    return opening + "\n" + ",\n".join(f"{margin}  {p}" for p in parts) + f"\n{margin}{closing}"


def save(cfg, path):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(_to_text(cfg) + "\n")
    os.replace(path + ".tmp", path)
