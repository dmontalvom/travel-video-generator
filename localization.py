"""Fills in the on-screen texts of a video in the chosen language."""
import json
import re
from pathlib import Path

from gps import DataError

FOLDER = Path(__file__).parent / "labels"
DEFAULT = "es"


def load_labels(language=DEFAULT):
    path = FOLDER / f"labels.{language}.json"
    if not re.fullmatch(r"[\w-]+", language) or not path.exists():
        available = ", ".join(sorted(p.name.split(".")[1] for p in FOLDER.glob("labels.*.json")))
        raise DataError(f"There are no labels for language '{language}'. Available: {available}.")
    return json.loads(path.read_text(encoding="utf-8"))


def _pick(text, language):
    """A text can be a string or one string per language: {"es": ..., "en": ...}."""
    return text if isinstance(text, str) else text.get(language) or next(iter(text.values()))


def format_date(start, end, labels):
    """'11-13T07:40', '11-14T20:00' -> '13 – 14 nov'."""
    (month1, day1), (month2, day2) = ((int(s[:2]), int(s[3:5])) for s in (start, end))
    pattern = ("date_range" if month1 != month2 else "date_same_month" if day1 != day2 else "date_single")
    return labels[pattern].format(day1=day1, day2=day2, month1=labels["months"][month1 - 1],
                                  month2=labels["months"][month2 - 1])


def format_distance(km, labels):
    return labels["distance"].format(km=f"{km:,}".replace(",", labels["thousands"]))


def localize(cfg):
    """Copy of the configuration with every on-screen text resolved to a plain string."""
    language = cfg.get("language", DEFAULT)
    labels = load_labels(language)
    values = {"year": cfg["year"], "count": len(cfg["trips"])}
    result = {**cfg, "month_initials": labels["month_initials"], "trips": []}
    for field in ("title", "subtitle", "closing"):
        result[field] = _pick(cfg[field], language) if field in cfg else labels[field].format(**values)
    result["summary"] = [[_pick(text, language) for text in item] for item in cfg.get("summary", [])]
    for number, trip in enumerate(cfg["trips"], 1):
        label = (_pick(trip["label"], language) if "label" in trip
                 else labels["trip"].format(number=number, total=len(cfg["trips"])))
        date = _pick(trip["date"], language) if "date" in trip else format_date(trip["start"], trip["end"], labels)
        details = f"{date}   ·   {format_distance(trip['km'], labels)}" if "km" in trip else date
        result["trips"].append({**trip, "label": label, "name": _pick(trip["name"], language), "details": details})
    return result
