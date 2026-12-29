"""Lee la Cronología exportada de Google Maps y la separa en viajes."""
import datetime as dt
import json
import math

UTC_OFFSET = "-05:00"  # hora de Perú

# Un grupo de puntos seguidos se descarta si se aleja y regresa a una velocidad imposible
JUMP_KM = 30
GROUP_MAX = 5
GROUP_SECONDS = 3600
IMPOSSIBLE_SPEED = 200  # km/h


class DataError(Exception):
    """Problema en los archivos de la persona; el mensaje se muestra tal cual."""


def epoch(year, text):
    """'01-04T12:56' -> segundos epoch, en hora local."""
    return dt.datetime.fromisoformat(f"{year}-{text}:00{UTC_OFFSET}").timestamp()


def distance_km(a, b):
    """Distancia haversine entre dos puntos (lat, lon)."""
    r = math.radians
    x = (math.sin(r(b[0] - a[0]) / 2) ** 2
         + math.cos(r(a[0])) * math.cos(r(b[0])) * math.sin(r(b[1] - a[1]) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(x))


def _point(text):
    """'-12.05°, -77.04°' -> (-12.05, -77.04)."""
    try:
        lat, lon = (float(v.strip(" °")) for v in text.split(","))
    except (AttributeError, ValueError):
        raise DataError(f"No entiendo la coordenada {text!r} de la Cronología. "
                         "Se espera el formato de Android: '-12.05°, -77.04°'.") from None
    return lat, lon


def _remove_isolated(points):
    """Descarta puntos aislados que se alejan más de 30 km y vuelven enseguida."""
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
    """km/h entre dos puntos (epoch, lat, lon)."""
    hours = (q[0] - p[0]) / 3600
    return distance_km(p[1:], q[1:]) / hours if hours > 0 else math.inf


def _jump_end(points, i):
    """Si en i empieza un grupo de 2 a GRUPO_MAX puntos falsos, devuelve dónde termina."""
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
    """Descarta de 2 a 5 puntos falsos seguidos: van y vuelven en menos de una hora."""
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


def read_points(json_path, year):
    """Todos los puntos del año como (epoch, lat, lon), ordenados y sin saltos."""
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise DataError(f"No existe el archivo {json_path}.") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise DataError(f"{json_path} no es un JSON válido: {e}") from None
    if not isinstance(data, dict) or "semanticSegments" not in data:
        raise DataError(f"{json_path} no parece una Cronología exportada desde Android: falta "
                         "'semanticSegments'. Las exportaciones de iPhone aún no se admiten.")
    seconds = lambda t: dt.datetime.fromisoformat(t).timestamp()
    begin, end = epoch(year, "01-01T00:00") - 7200, epoch(year, "12-31T23:59") + 7200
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
        print(f"Aviso: se descartaron {len(points) - len(clean)} puntos de GPS con saltos falsos.")
    return clean


def split_trips(points, year, trips, spacing_km=1.5):
    """Devuelve, por cada viaje, sus puntos separados al menos spacing_km."""
    result = []
    for v in trips:
        a, b = epoch(year, v["start"]), epoch(year, v["end"])
        leg = []
        for p in points:
            if a <= p[0] <= b and (not leg or distance_km(leg[-1][1:], p[1:]) > spacing_km):
                leg.append(p)
        result.append(leg)
    return result


def read_trips(json_path, year, trips, spacing_km=1.5):
    """Devuelve, por cada viaje, una lista de (epoch, lat, lon)."""
    return split_trips(read_points(json_path, year), year, trips, spacing_km)


def to_route(points):
    """(epoch, lat, lon) -> [hora ISO, lat, lon], como se guarda en el JSON del video."""
    zone = dt.datetime.fromisoformat(f"2000-01-01T00:00:00{UTC_OFFSET}").tzinfo
    return [[dt.datetime.fromtimestamp(t, zone).isoformat(), lat, lon] for t, lat, lon in points]


def from_route(route):
    """Inverso de a_recorrido."""
    return [(dt.datetime.fromisoformat(t).timestamp(), lat, lon) for t, lat, lon in route]
