"""Lee, valida y guarda el JSON que describe el video de un año."""
import datetime as dt
import json
import os

from cities import CITIES
from gps import DataError, from_route
from basemap import LAT_N, LAT_S, LON0, LON1

PAUSE_START, PAUSE_END, PAUSE_LEG = .7, .7, .22   # segundos sin movimiento en cada viaje
MODES = ("car", "train", "plane")
ICONS = ("car", "plane")
SIDES = ("R", "L", "T", "B", "TR")
MAX_SUMMARY = 4                                   # más filas no entran en la pantalla
NUMBER = (int, float)


def pauses(legs):
    """Segundos de un viaje que se van en pausas, según su cantidad de tramos."""
    return PAUSE_START + PAUSE_END + PAUSE_LEG * legs


def _time(year, text):
    """Fecha de 'MM-DDTHH:MM', o None si no tiene ese formato."""
    try:
        return dt.datetime.strptime(f"{year}-{text}", "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def _is(value, kind):
    return isinstance(value, kind) and not isinstance(value, bool)


def _fields(data, types, where, errors):
    """Anota los campos que faltan o tienen otro tipo; devuelve si están todos bien."""
    before = len(errors)
    for field, kind in types.items():
        if field not in data:
            errors.append(f"{where}: falta '{field}'")
        elif not _is(data[field], kind):
            errors.append(f"{where}: '{field}' tiene un tipo de dato incorrecto")
    return len(errors) == before


def _city(name, where, errors):
    if name not in CITIES:
        errors.append(f"{where}: '{name}' no está en cities.py")
        return
    lat, lon = CITIES[name]
    if not (LAT_S < lat < LAT_N and LON0 < lon < LON1):
        errors.append(f"{where}: '{name}' queda fuera del mapa, que por ahora cubre Perú y alrededores")


def _leg(leg, year, where, errors):
    if not (isinstance(leg, list) and len(leg) == 3 and all(isinstance(x, str) for x in leg)):
        errors.append(f"{where}: debe ser [transporte, salida, llegada]")
        return
    kind, a, b = leg
    if kind not in MODES:
        errors.append(f"{where}: transporte '{kind}' desconocido; usa {', '.join(MODES)}")
    ta, tb = _time(year, a), _time(year, b)
    if ta and tb:
        if kind == "plane":
            errors.append(f"{where}: un vuelo va entre ciudades, no entre horas")
        if ta >= tb:
            errors.append(f"{where}: la llegada {b} no es posterior a la salida {a}")
    elif ta or tb or any(x[:1].isdigit() for x in (a, b)):
        errors.append(f"{where}: usa dos ciudades o dos horas MM-DDTHH:MM, no '{a}' y '{b}'")
    else:
        _city(a, where, errors)
        _city(b, where, errors)
        if a == b:
            errors.append(f"{where}: sale y llega a la misma ciudad")


def _route(route, where, errors):
    try:
        for _, lat, lon in from_route(route):
            if not (_is(lat, NUMBER) and _is(lon, NUMBER) and abs(lat) <= 90 and abs(lon) <= 180):
                raise ValueError
    except (TypeError, ValueError):
        errors.append(f"{where}: 'route' debe ser una lista de [hora ISO, latitud, longitud]")


def _trip(v, i, year, errors):
    if not isinstance(v, dict):
        errors.append(f"Viaje {i}: debe ser un objeto con sus campos")
        return
    where = f"Viaje {i} ({v.get('name', 'sin nombre')})"
    if not _fields(v, {"label": str, "name": str, "date": str, "km": NUMBER, "start": str, "end": str,
                       "seconds": NUMBER, "legs": list, "stops": dict}, where, errors):
        return
    start, end = _time(year, v["start"]), _time(year, v["end"])
    for field, value in (("start", start), ("end", end)):
        if value is None:
            errors.append(f"{where}: '{field}' debe tener el formato MM-DDTHH:MM, no '{v[field]}'")
    if start and end and start >= end:
        errors.append(f"{where}: 'end' debe ser posterior a 'start'")
    if "width" in v and not (_is(v["width"], NUMBER) and v["width"] > 0):
        errors.append(f"{where}: 'width' debe ser un número mayor que 0")
    if not v["legs"]:
        errors.append(f"{where}: necesita al menos un tramo")
    minimum = pauses(len(v["legs"]))
    if v["seconds"] <= minimum:
        errors.append(f"{where}: con {len(v['legs'])} tramos, 'seconds' debe ser mayor que {minimum:.1f}")
    for j, leg in enumerate(v["legs"], 1):
        _leg(leg, year, f"{where}, tramo {j}", errors)
    for city, side in v["stops"].items():
        _city(city, f"{where}, paradas", errors)
        if side not in SIDES:
            errors.append(f"{where}, paradas: lado '{side}' de {city} desconocido; usa {', '.join(SIDES)}")
    if "route" in v:
        _route(v["route"], where, errors)


def validate(cfg):
    """Devuelve la lista de errores de la configuración; vacía si está bien."""
    if not isinstance(cfg, dict):
        return ["El archivo debe contener un objeto JSON"]
    errors = []
    if not _fields(cfg, {"year": int, "title": str, "subtitle": str, "closing": str,
                         "summary": list, "trips": list}, "General", errors):
        return errors
    if not 1970 <= cfg["year"] <= 9999:
        return [f"General: 'year' no es válido: {cfg['year']}"]
    if len(cfg["summary"]) > MAX_SUMMARY:
        errors.append(f"General: 'summary' admite hasta {MAX_SUMMARY} datos")
    if not all(isinstance(r, list) and len(r) == 2 and all(isinstance(x, str) for x in r) for r in cfg["summary"]):
        errors.append('General: cada dato de \'resumen\' debe ser ["número", "texto"], ambos entre comillas')
    icons = cfg.get("icons", {})
    if not isinstance(icons, dict) or any(k not in ICONS or not isinstance(p, str) for k, p in icons.items()):
        errors.append(f"General: 'icons' admite {' y '.join(ICONS)}, cada uno con la ruta de una imagen")
    if not cfg["trips"]:
        errors.append("General: 'trips' está vacío")
    for i, v in enumerate(cfg["trips"], 1):
        _trip(v, i, cfg["year"], errors)
    return errors


def read(path):
    """Devuelve la configuración ya validada."""
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        raise DataError(f"No existe el archivo {path}.") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"{path} no es un JSON válido: {e}") from None
    if isinstance(cfg, dict) and "semanticSegments" in cfg:
        raise DataError(f"{path} es la Cronología de Google, no la configuración del video. Revisa el README.")
    errors = validate(cfg)
    if errors:
        raise DataError(f"Hay errores en {path}:\n" + "\n".join(f"  - {e}" for e in errors))
    return cfg


def _to_text(item, level=0):
    """JSON con sangría, pero con las listas y los objetos simples en una sola línea."""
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
