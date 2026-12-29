"""Downloads Natural Earth (public domain) and draws the base map only once per theme."""
import functools
import glob
import hashlib
import json
import math
import os
import urllib.request

import cairocffi as cairo
import cv2
import numpy as np

from theme import rgb

LON0, LON1, LAT_N, LAT_S, PX = -86, -64, 6, -25, 300  # PX = pixels per degree
URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
LAYERS = ["ne_10m_admin_0_countries", "ne_10m_admin_1_states_provinces_lines",
         "ne_10m_lakes", "ne_10m_rivers_lake_centerlines"]
CACHE = "cache"
DETAIL_SPAN = 1.6          # a detail sheet covers 1.6 times what the screen shows
DETAIL_LINES = 1.5         # thickness of its lines compared with the base map


def mercator(lat):
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def project(lat, lon):
    return lon, -mercator(lat)


Y0 = -mercator(LAT_N)


@functools.lru_cache(maxsize=None)
def _layer(name):
    """Geometries of a layer that touch the map."""
    os.makedirs(CACHE, exist_ok=True)
    target = os.path.join(CACHE, name + ".geojson")
    if not os.path.exists(target):
        print("Downloading", name)
        urllib.request.urlretrieve(URL + name + ".geojson", target + ".tmp")
        os.replace(target + ".tmp", target)
    with open(target, encoding="utf-8") as f:
        features = [x for x in json.load(f)["features"] if x["geometry"]]
    return [x for x in features if any(_visible(ring) for ring in _rings(x["geometry"]))]


def _polygons(g):
    return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]


def _lines(g):
    return [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]


def _rings(g):
    return [q[0] for q in _polygons(g)] if "Polygon" in g["type"] else _lines(g)


def _visible(ring):
    return any(LON0 - 3 < p[0] < LON1 + 3 and LAT_S - 3 < p[1] < LAT_N + 3 for p in ring)


def _draw(colors, lon0, lon1, y0, y1, px, scale=1):
    """Draws an area (in projected coordinates) at px pixels per degree."""
    width, height = int((lon1 - lon0) * px), int((y1 - y0) * px)
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    x = cairo.Context(surface)
    x.set_source_rgb(*rgb(colors["sea"])); x.paint()
    x.set_line_join(cairo.LINE_JOIN_ROUND)

    def trace(ring, close=False):
        for i, p in enumerate(ring):
            X, Y = project(max(-80, min(80, p[1])), p[0])
            (x.line_to if i else x.move_to)((X - lon0) * px, (Y - y0) * px)
        if close:
            x.close_path()

    peru = []
    for f in _layer(LAYERS[0]):
        parts = [q for q in _polygons(f["geometry"]) if _visible(q[0])]
        if f["properties"]["ADM0_A3"] == "PER":
            peru = parts
            continue
        for q in parts:
            for ring in q:
                trace(ring, True)
        x.set_source_rgb(*rgb(colors["land"])); x.fill_preserve()
        x.set_source_rgb(*rgb(colors["border"])); x.set_line_width(4 * scale); x.stroke()

    def outline():
        for q in peru:
            trace(q[0], True)

    for thickness, alpha in ((40, .10), (24, .14), (12, .2)):  # glow along the coast
        outline(); x.set_source_rgba(*rgb(colors["highlight"]), alpha); x.set_line_width(thickness * scale); x.stroke()
    outline(); x.set_source_rgb(*rgb(colors["highlight"])); x.fill()

    x.save(); outline(); x.clip()
    for layer, color, thickness in ((LAYERS[3], colors["river"], 5), (LAYERS[1], colors["region"], 4)):
        for f in _layer(layer):
            for line in _lines(f["geometry"]):
                if _visible(line):
                    trace(line)
                    x.set_source_rgb(*rgb(color)); x.set_line_width(thickness * scale); x.stroke()
    x.restore()
    for f in _layer(LAYERS[2]):
        for q in _polygons(f["geometry"]):
            if _visible(q[0]):
                trace(q[0], True); x.set_source_rgb(*rgb(colors["lake"])); x.fill()
    surface.flush()
    return np.frombuffer(surface.get_data(), np.uint8).reshape(height, width, 4).copy()


def load_basemap(colors):
    """Map in three sizes; one is chosen according to the zoom so that it does not flicker."""
    # The colors are part of the file name, so changing them redraws the map. Only one map
    # is kept, because each one takes about 250 MB.
    key = hashlib.sha256(json.dumps(colors, sort_keys=True).encode()).hexdigest()[:12]
    path = os.path.join(CACHE, f"basemap-{key}.npy")
    if not os.path.exists(path):
        base = _draw(colors, LON0, LON1, Y0, -mercator(LAT_S), PX)
        for old in glob.glob(os.path.join(CACHE, "basemap*.npy")):
            os.remove(old)
        temporary = f"{path}.{os.getpid()}.tmp"
        with open(temporary, "wb") as f:
            np.save(f, base)
        os.replace(temporary, path)
    levels = [np.load(path)]
    for _ in range(2):
        levels.append(cv2.resize(levels[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    return levels


def load_details(colors, cx, cy, width, screen_width, screen_height):
    """Sharp sheets for a trip shown up close: (image, lon0, y0, pixels per degree).

    The base map would look blurry. Each sheet covers twice as much as the previous one, to
    follow the camera as it zooms in, until the base map has enough detail.
    """
    details = []
    while screen_width / width > PX:
        half_x = width * DETAIL_SPAN / 2
        half_y = half_x * screen_height / screen_width
        px = screen_width / width
        image = _draw(colors, cx - half_x, cx + half_x, cy - half_y, cy + half_y, px, DETAIL_LINES)
        details.append((image, cx - half_x, cy - half_y, px))
        width *= 2
    return details
