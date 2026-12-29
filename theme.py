"""Loads the colors and font of the video from themes/<name>.json."""
import json
import re
from pathlib import Path

from gps import DataError

FOLDER = Path(__file__).parent / "themes"
DEFAULT = "classic"


def rgb(color):
    """(0-255, 0-255, 0-255) -> the 0-1 values Cairo expects."""
    return tuple(v / 255 for v in color)


def _read(name):
    path = FOLDER / f"{name}.json"
    if not re.fullmatch(r"[\w-]+", name) or not path.exists():
        available = ", ".join(sorted(p.stem for p in FOLDER.glob("*.json")))
        raise DataError(f"Theme '{name}' does not exist. Available: {available}.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise DataError(f"{path} is not valid JSON: {e}") from None


def _parse(color, where):
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise DataError(f"{where}: {color!r} is not a color like '#DE4A28'.")
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def load_theme(name=DEFAULT):
    """Theme with its colors as (r, g, b). Whatever a theme omits comes from the default one."""
    base, custom = _read(DEFAULT), _read(name)
    unknown = [f"{group}.{key}" for group, colors in custom.items() if isinstance(colors, dict)
               for key in colors if key not in base.get(group, {})]
    unknown += [group for group in custom if group not in base]
    if unknown:
        raise DataError(f"Theme '{name}' has unknown fields: {', '.join(unknown)}.")
    theme = {"font": custom.get("font", base["font"])}
    for group in base:
        if group != "font":
            merged = {**base[group], **custom.get(group, {})}
            theme[group] = {key: _parse(color, f"Theme '{name}', {group}.{key}") for key, color in merged.items()}
    return theme
