"""Generates the video of the routes.

    python video.py data/trips2026.json              -> videos/trips2026.mp4
    python video.py data/trips2026.json --preview 15  -> videos/preview.png (second 15)
"""
import argparse
import bisect
import datetime as dt
import math
import os
import shutil
import subprocess
import sys

import cairocffi as cairo
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

import config
from airports import AIRPORTS
from basemap import LON0, PX, Y0, load_basemap, load_details, mercator, project
from config import AIR_MODES, PAUSE_END, PAUSE_LEG, PAUSE_START, all_places, pauses
from gps import DEFAULT_ZONE, DataError, distance_km, epoch, from_route
from localization import localize
from theme import DEFAULT, load_theme, rgb
from vehicles import draw_vehicle

WIDTH, HEIGHT, FPS = 1080, 1920, 30
CENTER_Y = 1080                 # height of the screen where the camera is centered
INTRO, OUTRO = 3.2, 6.5         # seconds
FLIGHT_ARC, GROUND_ARC = .10, .06
STEP = .008                     # degrees between resampled points
OUTPUT = "videos"
ZOOM_KM = 50                    # a trip that fits in this distance is shown up close
MIN_WIDTH, MIN_ZOOM_WIDTH = 3, .03   # minimum visible degrees, without and with close-up
CLOSE_WIDTH = 2                 # below this width, the map is redrawn in detail
JOIN_HOURS = 24                 # a trip that starts sooner after a flight continues from its airport
JOIN_KM = 50                    # maximum distance between an airport and the GPS route joined to it
CLOSE_PAUSE = .8                # extra seconds at the end, before zooming out
DETAIL_TIME = 2                 # seconds around a trip during which its detailed map is kept
LABEL_OFFSETS = {"R": (38, 12, "l"), "L": (-38, 12, "r"), "T": (0, -30, "c"),
           "B": (0, 58, "c"), "TR": (10, -28, "l")}


def ease(u):
    u = max(0, min(1, u))
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- preparation
def curve(a, b, arc):
    """Arc between two (lat, lon) points; 'arc' is its height relative to the distance."""
    a, b = np.array(project(*a)), np.array(project(*b))
    u = np.linspace(0, 1, 90)[:, None]
    normal = np.array([-(b - a)[1], (b - a)[0]]) * arc
    return a + (b - a) * u + normal * np.sin(np.pi * u)


def resample(P, smooth):
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    ok = np.r_[True, np.diff(s) > 1e-9]
    P, s = P[ok], s[ok]
    n = max(40, int(s[-1] / STEP))
    u = np.linspace(0, s[-1], n)
    P = np.c_[np.interp(u, s, P[:, 0]), np.interp(u, s, P[:, 1])]
    if smooth and n > 20:
        P = gaussian_filter1d(P, 1.5, axis=0, mode="nearest")
    return P, s[-1]


def auto_width(P):
    """Visible degrees of longitude needed to appreciate a projected route."""
    x, y = P.max(0) - P.min(0)
    km = math.hypot(x, y) * 111 * math.cos(math.radians(P[:, 1].mean()))
    needed = max(x, y * 1.2)
    return max(MIN_ZOOM_WIDTH, needed / .55) if km < ZOOM_KM else max(MIN_WIDTH, needed / .7)


def flight_links(cfg):
    """How each trip connects with its flights: list of (airports, landing, takeoff).

    'airports' are the cities that the trip replaces with their airport. 'landing' and 'takeoff' are
    the places of the flight right before and right after the trip, or None.
    """
    trips, own = cfg["trips"], cfg.get("places", {})
    moment = lambda text: dt.datetime.fromisoformat(f"{cfg['year']}-{text}")
    near = [moment(b["start"]) - moment(a["end"]) <= dt.timedelta(hours=JOIN_HOURS)
            for a, b in zip(trips, trips[1:])]
    links = []
    for i, v in enumerate(trips):
        before = trips[i - 1]["legs"][-1] if i and near[i - 1] else None
        after = trips[i + 1]["legs"][0] if i < len(near) and near[i] else None
        landing = before[2] if before and before[0] == "plane" else None
        takeoff = after[1] if after and after[0] == "plane" else None
        cities = {place for kind, *ends in v["legs"] if kind == "plane" for place in ends}
        cities |= {landing} & {v["legs"][0][1]} | {takeoff} & {v["legs"][-1][2]}
        links.append(({c: AIRPORTS[c] for c in cities if c in AIRPORTS and c not in own}, landing, takeoff))
    return links


class Video:
    def __init__(self, cfg):
        self.cfg = localize(cfg)
        self.theme = load_theme(cfg.get("theme", DEFAULT))
        self.places = all_places(cfg)
        self.trips = self.cfg["trips"]
        t = INTRO
        for v, link in zip(self.trips, flight_links(cfg)):
            v["t0"], v["t1"] = t, t + v["seconds"]
            t = v["t1"]
            self._prepare(v, from_route(v.get("route", [])), *link)
        self.trips_end, self.total = t, t + OUTRO
        self.frames = int(self.total * FPS)
        self.camera = self._compute_camera()
        self.basemap = load_basemap(self.theme["map"])
        self.details = {}            # detailed maps of the trips close to the current frame

    def _prepare(self, v, points, airports, landing, takeoff):
        lines, warnings = [], []
        places = {**self.places, **airports}
        # places of the flights right before and right after each leg
        arrivals = [landing] + [b if kind == "plane" else None for kind, _, b in v["legs"]]
        departures = [a if kind == "plane" else None for kind, a, _ in v["legs"][1:]] + [takeoff]
        for (kind, a, b), arrival, departure in zip(v["legs"], arrivals, departures):
            if a in places:
                P = curve(places[a], places[b], FLIGHT_ARC if kind in AIR_MODES else GROUND_ARC)
            else:
                year, zone = self.cfg["year"], self.cfg.get("timezone", DEFAULT_ZONE)
                ta, tb = epoch(year, a, zone) - 600, epoch(year, b, zone) + 600
                route = [p[1:] for p in points if ta <= p[0] <= tb]
                P = np.array([project(*p) for p in self._join_flights(route, arrival, departure)])
            if len(P) < 2:
                warnings.append(f"Warning: no GPS points in {v['name']}: {a} - {b}")
                continue
            line, length = resample(P, smooth=a not in places)
            if arrival:              # smoothing moves the ends slightly away from the airport
                line[0] = P[0]
            if departure:
                line[-1] = P[-1]
            lines.append((kind, line, length))
        if not lines:
            lines, warnings = self._between_stops(v, places), []
        for warning in warnings:
            print(warning)
        everything = np.vstack([P for _, P, _ in lines])
        v["middle"] = (everything.min(0) + everything.max(0)) / 2
        v.setdefault("width", auto_width(everything))
        extra = CLOSE_PAUSE if v["width"] < CLOSE_WIDTH else 0
        available = v["seconds"] - PAUSE_START - PAUSE_END - PAUSE_LEG * len(lines) - extra
        if available <= 0:
            raise DataError(f"{v['name']}: 'seconds' must be greater than {pauses(len(lines)) + extra:.1f}.")
        # a minimum weight, so that very short legs can also be seen
        shortest = .15 if v["width"] >= CLOSE_WIDTH else .2 * max(d for _, _, d in lines)
        weight = np.array([max(d, shortest) ** .62 for _, _, d in lines])
        t, v["lines"] = v["t0"] + PAUSE_START, []
        for (kind, P, _), dur in zip(lines, weight / weight.sum() * available):
            v["lines"].append((kind, P, t, t + dur))
            t += dur + PAUSE_LEG
        # moment when the route goes through each stop; up close, more precision is required
        at_start, passing = min(.2, v["width"] * .15), min(.09, v["width"] * .1)
        v["appears"] = {}
        for place in v["stops"]:
            X = np.array(project(*places[place]))
            when = v["t0"] + .25 if np.hypot(*(v["lines"][0][1][0] - X)) < at_start else None
            for _, P, a, b in v["lines"]:
                if when is not None:
                    break
                r = np.hypot(*(P - X).T)
                j = int(r.argmin())
                if r[j] < passing:
                    when = a + (b - a) * j / (len(P) - 1)
            if when is None:
                print(f"Warning: the route of {v['name']} does not go through {place}")
                continue
            v["appears"][place] = (X, when)

    def _join_flights(self, route, arrival, departure):
        """Extends a GPS route to the airports of the flights right before and after it."""
        if len(route) < 2:
            return route
        spot = lambda place: {**self.places, **AIRPORTS, **self.cfg.get("places", {})}[place]
        start = [spot(arrival)] if arrival and distance_km(spot(arrival), route[0]) < JOIN_KM else []
        end = [spot(departure)] if departure and distance_km(spot(departure), route[-1]) < JOIN_KM else []
        return start + route + end

    def _between_stops(self, v, places):
        """Without GPS: joins the stops in the order in which they are written."""
        stops = list(v["stops"])
        if len(stops) < 2:
            raise DataError(f"{v['name']} has no GPS route: add it with add_route.py, "
                            "write the legs between places or set at least two stops.")
        print(f"Warning: {v['name']} has no GPS route; its stops are joined with lines.")
        kind = "train" if all(leg[0] == "train" for leg in v["legs"]) else "car"
        return [(kind, *resample(curve(places[a], places[b], GROUND_ARC), False))
                for a, b in zip(stops, stops[1:])]

    @staticmethod
    def position(v, t):
        """Point, heading and transport of trip v at time t."""
        kind, P0, *_ = v["lines"][0]
        point, heading = P0[0], np.array([1., 0.])
        for k, P, a, b in v["lines"]:
            if t < a:
                break
            j = min(1, (t - a) / (b - a)) * (len(P) - 1)
            i0 = int(j); i1 = min(i0 + 1, len(P) - 1)
            point = P[i0] + (P[i1] - P[i0]) * (j - i0)
            heading, kind = P[min(i0 + 6, len(P) - 1)] - P[max(i0 - 6, 0)], k
        return point, heading, kind

    def _compute_camera(self):
        opening = (-75.0, -mercator(-10.4), math.log(14.6))
        closing = (-75.0, -mercator(-11.9), math.log(20.5))
        scenes = [None, *self.trips, None]
        close = [v is not None and v["width"] < CLOSE_WIDTH for v in scenes]
        moves, zooms = [], []        # moments when the camera moves on to the next scene
        for i, v in enumerate(scenes[1:]):
            t = v["t0"] if v else self.trips_end
            if close[i] == close[i + 1]:
                move = zoom = t - .5
            elif close[i + 1]:       # first it gets there, then it zooms in
                move, zoom = t - .9, t - .1
            else:                    # first it zooms out, then it leaves
                move, zoom = t + .5, t - .2
            moves.append(move); zooms.append(zoom)
        cam = np.zeros((self.frames, 3))
        for f in range(self.frames):
            t = f / FPS
            i, j = bisect.bisect_right(moves, t), bisect.bisect_right(zooms, t)
            v = scenes[i]
            cam[f, :2] = (.68 * self.position(v, t + .35)[0] + .32 * v["middle"] if v
                          else opening[:2] if i == 0 else closing[:2])
            cam[f, 2] = math.log(scenes[j]["width"]) if scenes[j] else opening[2] if j == 0 else closing[2]
        return gaussian_filter1d(cam, .42 * FPS, axis=0, mode="nearest")

    # ------------------------------------------------------------------ drawing
    def text(self, x, s, X, Y, size, color, bold=True, align="l", halo=None, a=1):
        x.select_font_face(self.theme["font"], cairo.FONT_SLANT_NORMAL,
                           cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        x.set_font_size(size)
        w = x.text_extents(s)[4]
        X -= {"l": 0, "c": w / 2, "r": w}[align]
        x.move_to(X, Y)
        if halo:
            x.text_path(s); x.set_source_rgba(*rgb(halo), .9 * a)
            x.set_line_width(size * .26); x.stroke(); x.move_to(X, Y)
        x.set_source_rgba(*rgb(color), a); x.show_text(s); x.new_path()

    def _update_details(self, t):
        """Draws the detailed maps needed around time t and drops the others, which take a lot of memory."""
        needed = {i for i, v in enumerate(self.trips)
                  if v["width"] < CLOSE_WIDTH and v["t0"] - DETAIL_TIME <= t <= v["t1"] + DETAIL_TIME}
        self.details = {i: self.details.get(i) or load_details(self.theme["map"], *self.trips[i]["middle"],
                                                               self.trips[i]["width"], WIDTH, HEIGHT)
                        for i in needed}

    def _background(self, cx, cy, scale):
        """Background map of the frame, taken from the image with the right level of detail."""
        half_x, up, down = WIDTH / 2 / scale, CENTER_Y / scale, (HEIGHT - CENTER_Y) / scale
        sharp = [d for sheets in self.details.values() for d in sheets if scale / d[3] > .49
                 and d[1] <= cx - half_x and cx + half_x <= d[1] + d[0].shape[1] / d[3]
                 and d[2] <= cy - up and cy + down <= d[2] + d[0].shape[0] / d[3]]
        if sharp:
            image, lon0, y0, px = max(sharp, key=lambda d: d[3])
            k = scale / px
            M = np.float32([[k, 0, WIDTH / 2 - (cx - lon0) * px * k],
                            [0, k, CENTER_Y - (cy - y0) * px * k]])
        else:
            r = scale / PX
            level = 0 if r > .5 else 1 if r > .25 else 2
            m = 2 ** level; k = r * m
            M = np.float32([[k, 0, WIDTH / 2 - (cx - LON0) * PX / m * k],
                            [0, k, CENTER_Y - (cy - Y0) * PX / m * k]])
            image = self.basemap[level]
        return np.ascontiguousarray(cv2.warpAffine(image, M, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR,
                                                   borderValue=(*self.theme["map"]["sea"][::-1], 0)))

    def frame(self, f):
        """Draws frame f and returns it as a BGR image."""
        t = f / FPS
        cx, cy, z = self.camera[f]
        scale = WIDTH / math.exp(z)                      # pixels per degree
        self._update_details(t)
        im = self._background(cx, cy, scale)
        surface = cairo.ImageSurface.create_for_data(im, cairo.FORMAT_RGB24, WIDTH, HEIGHT, WIDTH * 4)
        x = cairo.Context(surface)
        x.set_line_cap(cairo.LINE_CAP_ROUND); x.set_line_join(cairo.LINE_JOIN_ROUND)
        screen = lambda P: np.c_[(P[:, 0] - cx) * scale + WIDTH / 2, (P[:, 1] - cy) * scale + CENTER_Y]

        def line(P, kind, color, thickness, a=1):
            Q = screen(P)
            stride = max(1, int(2.2 / (STEP * scale))) if len(P) > 60 else 1
            Q = np.vstack([Q[::stride], Q[-1:]])
            x.move_to(*Q[0])
            for p in Q[1:]:
                x.line_to(*p)
            x.set_dash([thickness * 2.2] * 2 if kind in AIR_MODES else [])
            x.set_source_rgba(*rgb(color), a); x.set_line_width(thickness); x.stroke(); x.set_dash([])

        current = next((v for v in self.trips if v["t0"] <= t < v["t1"]), None)
        end, routes = ease(t - self.trips_end), self.theme["routes"]
        for v in self.trips:
            if t < v["t0"] or v is current:
                continue
            for kind, P, *_ in v["lines"]:
                line(P, kind, tuple(o + (n - o) * end for o, n in zip(routes["past"], routes[kind])), 5 + end)
        if current:
            self._current_trip(x, current, t, line, screen)
        self._header(x, current, t)
        if end > 0:
            self._closing(x, t, end)
        self._month_bar(x, current, t)
        surface.flush()
        return im[:, :, :3]

    def _current_trip(self, x, v, t, line, screen):
        for kind, P, a, b in v["lines"]:
            if t <= a:
                continue
            j = min(1, (t - a) / (b - a)) * (len(P) - 1); i = int(j)
            partial = np.vstack([P[:i + 1], P[i] + (P[min(i + 1, len(P) - 1)] - P[i]) * (j - i)])
            if kind not in AIR_MODES:
                line(partial, kind, self.theme["routes"]["outline"], 15, .9)
            line(partial, kind, self.theme["routes"][kind], 8)
        fade = 1 - ease((t - v["t1"] + (.6 if v["width"] < CLOSE_WIDTH else .35)) / .35)
        colors = self.theme["text"]
        for place, (X, when) in v["appears"].items():
            u = ease((t - when) / .25) * fade
            if u <= 0:
                continue
            px, py = screen(X[None])[0]
            x.new_path(); x.arc(px, py, 13 * u, 0, 7); x.set_source_rgb(1, 1, 1); x.fill()
            x.arc(px, py, 8 * u, 0, 7); x.set_source_rgb(*rgb(colors["place"])); x.fill()
            ox, oy, align = LABEL_OFFSETS[v["stops"][place]]
            self.text(x, place, px + ox, py + oy, 33 if v["width"] > 4.5 else 37, colors["place"], align=align,
                      halo=colors["place_halo"], a=u)
        point, heading, kind = self.position(v, t)
        draw_vehicle(x, *screen(point[None])[0], heading, kind, self.theme)

    def _header(self, x, v, t):
        colors, sea = self.theme["text"], rgb(self.theme["map"]["sea"])
        g = cairo.LinearGradient(0, 0, 0, 640)
        g.add_color_stop_rgba(0, *sea, 1); g.add_color_stop_rgba(.68, *sea, .96); g.add_color_stop_rgba(1, *sea, 0)
        x.rectangle(0, 0, WIDTH, 640); x.set_source(g); x.fill()
        a = (1 - ease((t - INTRO + .4) / .4)) * ease(t / .5 + .35)
        if a > 0:
            self.text(x, self.cfg["title"], WIDTH / 2, 300, 104, colors["title"], align="c", a=a)
            self.text(x, self.cfg["subtitle"], WIDTH / 2, 378, 48, colors["accent"], bold=False, align="c", a=a)
        if v:
            a = ease((t - v["t0"]) / .35) * (1 - ease((t - v["t1"] + .3) / .3))
            self.text(x, v["label"], 72, 212, 32, colors["accent"], a=a)
            self.text(x, v["name"], 70, 290, 68 if len(v["name"]) < 22 else 60, colors["title"], a=a)
            self.text(x, v["details"], 72, 350, 38, colors["details"], bold=False, a=a)

    def _closing(self, x, t, end):
        colors, sea = self.theme["text"], rgb(self.theme["map"]["sea"])
        g = cairo.LinearGradient(0, 1470, 0, 1590)
        g.add_color_stop_rgba(0, *sea, 0); g.add_color_stop_rgba(1, *sea, .95 * end)
        x.rectangle(0, 1470, WIDTH, HEIGHT - 1470); x.set_source(g); x.fill()
        self.text(x, self.cfg["closing"], WIDTH / 2, 300, 92, colors["title"], align="c", a=end)
        for j, (number, caption) in enumerate(self.cfg["summary"]):
            a = ease((t - self.trips_end - .5 - j * .22) / .4)
            X, Y = (290, 790)[j % 2], 1625 + j // 2 * 140
            self.text(x, number, X, Y, 78, colors["accent"], align="c", a=a)
            self.text(x, caption, X, Y + 45, 34, colors["title"], bold=False, align="c", a=a)

    def _month_bar(self, x, current, t):
        a = ease((t - INTRO + .3) / .4)
        if a <= 0:
            return
        x0, x1, y, colors = 72, WIDTH - 72, 415, self.theme["timeline"]
        day = lambda s: dt.date(self.cfg["year"], int(s[:2]), int(s[3:5])).timetuple().tm_yday
        days = day("12-31")
        pos = lambda d: x0 + (x1 - x0) * (d - 1) / days
        x.set_line_width(10); x.move_to(x0, y); x.line_to(x1, y); x.set_source_rgba(*rgb(colors["track"]), a); x.stroke()
        for v in self.trips:
            if t < v["t0"]:
                break
            u = min(1, (t - v["t0"]) / (v["seconds"] - .5))
            d0, d1 = day(v["start"]), day(v["end"]) + 1
            x.move_to(pos(d0), y); x.line_to(pos(d0 + (d1 - d0) * u), y)
            x.set_source_rgba(*rgb(colors["current" if v is current else "past"]), a); x.stroke()
        for i, month in enumerate(self.cfg["month_initials"]):
            self.text(x, month, x0 + (x1 - x0) * (i + .5) / 12, y + 44, 26, self.theme["text"]["months"], bold=False,
                      align="c", a=a)

    def export(self, target):
        temporary = target + ".tmp.mp4"
        p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{WIDTH}x{HEIGHT}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", temporary], stdin=subprocess.PIPE)
        for f in range(self.frames):
            p.stdin.write(self.frame(f).tobytes())
            if f % 150 == 0:
                print(f"\r{100 * f // self.frames} %", end="", flush=True)
        p.stdin.close()
        if p.wait():
            sys.exit("ffmpeg failed.")
        os.replace(temporary, target)
        print(f"\rDone: {target} ({self.total:.0f} s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="JSON of the video, for example data/example.json")
    ap.add_argument("--preview", type=float, metavar="SEC", help="save only the frame at that second")
    op = ap.parse_args()
    if op.preview is None and not shutil.which("ffmpeg"):
        sys.exit("FFmpeg is missing. The Requirements section of the README explains how to install it.")
    try:
        video = Video(config.read(op.config))
    except DataError as e:
        sys.exit(str(e))
    os.makedirs(OUTPUT, exist_ok=True)
    if op.preview is not None:
        target = os.path.join(OUTPUT, "preview.png")
        cv2.imwrite(target, video.frame(max(0, min(int(op.preview * FPS), video.frames - 1))))
        print("Saved", target)
    else:
        name = os.path.splitext(os.path.basename(op.config))[0]
        video.export(os.path.join(OUTPUT, name + ".mp4"))


if __name__ == "__main__":
    main()
