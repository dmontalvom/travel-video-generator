"""Copia el recorrido GPS de la Cronología al JSON del video.

    python add_route.py data/trips2026.json Rutas.json

Solo hace falta una vez: después, video.py ya no necesita la Cronología. Repítelo si
cambias 'start' o 'end' de un viaje, porque solo se guarda lo que ocurrió entre ambos.
"""
import argparse
import sys

import config
from gps import DataError, to_route, read_trips


def add_route_to(config_path, timeline_path):
    cfg = config.read(config_path)
    for v, points in zip(cfg["trips"], read_trips(timeline_path, cfg["year"], cfg["trips"])):
        v.pop("route", None)
        if points:
            v["route"] = to_route(points)
        print(f"{v['name']}: {len(points)} puntos")
    config.save(cfg, config_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="JSON del video, por ejemplo data/trips2026.json")
    ap.add_argument("timeline", help="Cronología exportada de Google Maps")
    op = ap.parse_args()
    try:
        add_route_to(op.config, op.timeline)
    except DataError as e:
        sys.exit(str(e))
