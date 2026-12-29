"""Extracts the GPS points of each trip from the Google Timeline into the video's JSON.

    python add_route.py data/trips2026.json Rutas.json

It is only needed once: after that, video.py no longer needs the Timeline. Run it again if
you change the 'start' or 'end' of a trip, because only what happened between them is stored.
"""
import argparse
import sys

import config
from gps import DEFAULT_ZONE, DataError, read_trips, to_route


def add_route_to(config_path, timeline_path):
    cfg = config.read(config_path)
    zone = cfg.get("timezone", DEFAULT_ZONE)
    routes = read_trips(timeline_path, cfg["year"], cfg["trips"], zone)
    for i, (v, points) in enumerate(zip(cfg["trips"], routes), 1):
        v.pop("route", None)
        if points:
            v["route"] = to_route(points, zone)
        print(f"Trip {i}: {len(points)} points")
    config.save(cfg, config_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="JSON of the video, for example data/trips2026.json")
    ap.add_argument("timeline", help="Timeline exported from Google Maps")
    op = ap.parse_args()
    try:
        add_route_to(op.config, op.timeline)
    except DataError as e:
        sys.exit(str(e))
