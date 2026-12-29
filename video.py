"""Genera el video de rutas.

    python video.py data/trips2026.json              -> videos/trips2026.mp4
    python video.py data/trips2026.json --preview 15  -> videos/preview.png (segundo 15)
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
import style as E
from cities import CITIES
from config import PAUSE_END, PAUSE_START, PAUSE_LEG, pauses
from style import GOLD, SEA, PERU, ROUTE, PAST_ROUTE, INK, FLIGHT, rgb
from gps import DataError, from_route, epoch
from basemap import LON0, PX, Y0, load_basemap, load_details, mercator, project

WIDTH, HEIGHT, FPS = 1080, 1920, 30
CENTER_Y = 1080                 # altura de la pantalla donde se centra la cámara
INTRO, OUTRO = 3.2, 6.5         # segundos
FLIGHT_ARC, GROUND_ARC = .10, .06
STEP = .008                     # grados entre puntos remuestreados
OUTPUT = "videos"
ZOOM_KM = 50                    # un viaje que cabe en esta distancia se muestra de cerca
MIN_WIDTH, MIN_ZOOM_WIDTH = 3, .12   # grados visibles como mínimo, sin y con acercamiento
CLOSE_WIDTH = 2                 # por debajo de este ancho, el mapa se redibuja con detalle
CLOSE_PAUSE = .8                # segundos extra al final, antes de alejarse
LABELS = {"R": (38, 12, "l"), "L": (-38, 12, "r"), "T": (0, -30, "c"),
           "B": (0, 58, "c"), "TR": (10, -28, "l")}


def ease(u):
    u = max(0, min(1, u))
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- preparación
def curve(a, b, arc):
    """Arco entre dos ciudades; 'arc' es su altura respecto de la distancia."""
    a, b = np.array(project(*CITIES[a])), np.array(project(*CITIES[b]))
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
    """Grados de longitud visibles para que se aprecie una ruta ya proyectada."""
    x, y = P.max(0) - P.min(0)
    km = math.hypot(x, y) * 111 * math.cos(math.radians(P[:, 1].mean()))
    needed = max(x, y * 1.2)
    return max(MIN_ZOOM_WIDTH, needed / .55) if km < ZOOM_KM else max(MIN_WIDTH, needed / .7)


class Video:
    def __init__(self, cfg):
        self.cfg, self.trips = cfg, [dict(v) for v in cfg["trips"]]
        self.icons = {kind: self._load_icon(path, E.ICON_SIZE[kind]) for kind, path in cfg.get("icons", {}).items()}
        t = INTRO
        for v in self.trips:
            v["t0"], v["t1"] = t, t + v["seconds"]
            t = v["t1"]
            self._prepare(v, from_route(v.get("route", [])))
        self.trips_end, self.total = t, t + OUTRO
        self.frames = int(self.total * FPS)
        self.camera = self._compute_camera()
        self.basemap = load_basemap()
        self.details = [d for v in self.trips if v["width"] < CLOSE_WIDTH
                        for d in load_details(*v["middle"], v["width"], WIDTH, HEIGHT)]

    def _prepare(self, v, points):
        lines, warnings = [], []
        for kind, a, b in v["legs"]:
            if a in CITIES:
                P = curve(a, b, FLIGHT_ARC if kind == "plane" else GROUND_ARC)
            else:
                ta, tb = epoch(self.cfg["year"], a) - 600, epoch(self.cfg["year"], b) + 600
                P = np.array([project(p[1], p[2]) for p in points if ta <= p[0] <= tb])
            if len(P) < 2:
                warnings.append(f"Aviso: sin puntos GPS en {v['name']}: {a} - {b}")
                continue
            lines.append((kind, *resample(P, kind != "plane")))
        if not lines:
            lines, warnings = self._between_stops(v), []
        for warning in warnings:
            print(warning)
        everything = np.vstack([P for _, P, _ in lines])
        v["middle"] = (everything.min(0) + everything.max(0)) / 2
        v.setdefault("width", auto_width(everything))
        extra = CLOSE_PAUSE if v["width"] < CLOSE_WIDTH else 0
        available = v["seconds"] - PAUSE_START - PAUSE_END - PAUSE_LEG * len(lines) - extra
        if available <= 0:
            raise DataError(f"{v['name']}: 'seconds' debe ser mayor que {pauses(len(lines)) + extra:.1f}.")
        weight = np.array([max(d, .15) ** .62 for _, _, d in lines])
        t, v["lines"] = v["t0"] + PAUSE_START, []
        for (kind, P, _), dur in zip(lines, weight / weight.sum() * available):
            v["lines"].append((kind, P, t, t + dur))
            t += dur + PAUSE_LEG
        # instante en que la ruta pasa por cada parada; de cerca se exige más precisión
        at_start, passing = min(.2, v["width"] * .15), min(.09, v["width"] * .1)
        v["appears"] = {}
        for city in v["stops"]:
            X = np.array(project(*CITIES[city]))
            when = v["t0"] + .25 if np.hypot(*(v["lines"][0][1][0] - X)) < at_start else None
            for _, P, a, b in v["lines"]:
                if when is not None:
                    break
                r = np.hypot(*(P - X).T)
                j = int(r.argmin())
                if r[j] < passing:
                    when = a + (b - a) * j / (len(P) - 1)
            if when is None:
                print(f"Aviso: la ruta de {v['name']} no pasa por {city}")
                continue
            v["appears"][city] = (X, when)

    @staticmethod
    def _between_stops(v):
        """Sin GPS: une las paradas en el orden en que están escritas."""
        stops = list(v["stops"])
        if len(stops) < 2:
            raise DataError(f"{v['name']} no tiene recorrido GPS: agrégalo con add_route.py, "
                             "escribe los tramos entre ciudades o pon al menos dos paradas.")
        print(f"Aviso: {v['name']} no tiene recorrido GPS; se unen sus paradas con líneas.")
        kind = "train" if all(leg[0] == "train" for leg in v["legs"]) else "car"
        return [(kind, *resample(curve(a, b, GROUND_ARC), False)) for a, b in zip(stops, stops[1:])]

    @staticmethod
    def position(v, t):
        """Punto, dirección y transporte del viaje v en el instante t."""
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
        moves, zooms = [], []        # instantes en que la cámara pasa a la escena siguiente
        for i, v in enumerate(scenes[1:]):
            t = v["t0"] if v else self.trips_end
            if close[i] == close[i + 1]:
                move = zoom = t - .5
            elif close[i + 1]:       # primero llega al lugar y después se acerca
                move, zoom = t - .9, t - .1
            else:                    # primero se aleja y después se va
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

    @staticmethod
    def _load_icon(path, size):
        if not os.path.exists(path):
            raise DataError(f"No existe el ícono {path}. Revisa 'icons' en el JSON.")
        if os.path.getsize(path) > E.ICON_MAX_KB * 1024:
            raise DataError(f"{path} pesa demasiado: el máximo es {E.ICON_MAX_KB} KB.")
        im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        if im is None:
            raise DataError(f"No pude leer {path}: usa un PNG o JPG.")
        if max(im.shape[:2]) > E.ICON_MAX_SIDE:
            raise DataError(f"{path} mide {im.shape[1]} × {im.shape[0]} px: "
                             f"el máximo es {E.ICON_MAX_SIDE} px por lado.")
        if im.dtype != np.uint8:
            im = (im / 257).astype(np.uint8)
        if im.ndim == 2:
            im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
        if im.shape[2] == 3:
            im = cv2.cvtColor(im, cv2.COLOR_BGR2BGRA)
        im = im.astype(np.float32)
        im[:, :, :3] *= im[:, :, 3:] / 255          # Cairo usa alfa premultiplicado
        k = size / max(im.shape[:2])
        im = cv2.resize(im, None, fx=k, fy=k,
                        interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        im = np.ascontiguousarray(np.clip(im, 0, 255).astype(np.uint8))
        h, w = im.shape[:2]
        return cairo.ImageSurface.create_for_data(bytearray(im.tobytes()), cairo.FORMAT_ARGB32, w, h, w * 4)

    # ------------------------------------------------------------------ dibujo
    @staticmethod
    def text(x, s, X, Y, size, color, bold=True, align="l", halo=None, a=1):
        x.select_font_face(E.FONT, cairo.FONT_SLANT_NORMAL,
                           cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        x.set_font_size(size)
        w = x.text_extents(s)[4]
        X -= {"l": 0, "c": w / 2, "r": w}[align]
        x.move_to(X, Y)
        if halo:
            x.text_path(s); x.set_source_rgba(*rgb(halo), .9 * a)
            x.set_line_width(size * .26); x.stroke(); x.move_to(X, Y)
        x.set_source_rgba(*rgb(color), a); x.show_text(s); x.new_path()

    def _vehicle(self, x, px, py, heading, kind):
        icon = self.icons.get(kind)
        x.save(); x.translate(px, py); x.new_path()
        if not icon or E.ICON_CIRCLE:
            radius = max(41, E.ICON_SIZE[kind] / 2 + 10) if icon else 41
            background = E.ICON_BACKGROUND[kind] if icon else FLIGHT if kind == "plane" else ROUTE
            border = E.ICON_BORDER[kind] if icon else (255, 255, 255)
            x.arc(0, 0, radius + 2, 0, 7); x.set_source_rgba(0, 0, 0, .18); x.fill()
            x.arc(0, -2, radius, 0, 7); x.set_source_rgb(*rgb(background)); x.fill_preserve()
            x.set_source_rgb(*rgb(border)); x.set_line_width(4); x.stroke()
        x.translate(0, -2)
        if icon:
            if kind == "plane" and E.ICON_ROTATE_PLANE:
                x.rotate(math.atan2(heading[1], heading[0]))
            elif kind == "car" and E.ICON_FLIP and heading[0] < 0:
                x.scale(-1, 1)
            x.set_source_surface(icon, -icon.get_width() / 2, -icon.get_height() / 2)
            x.paint()
        else:
            {"plane": self._plane, "train": self._train, "car": self._van}[kind](x, heading)
        x.restore()

    @staticmethod
    def _polygon(x, points):
        for i, p in enumerate(points):
            (x.line_to if i else x.move_to)(*p)
        x.close_path(); x.fill()

    def _plane(self, x, heading):
        x.rotate(math.atan2(heading[1], heading[0])); x.scale(1.2, 1.2); x.set_source_rgb(1, 1, 1)
        middle = [(21, 0), (17, -3), (6, -3.5), (-5, -19), (-10, -19), (-5, -3.5), (-13, -3), (-17, -9), (-20, -9), (-18, 0)]
        self._polygon(x, middle + [(a, -b) for a, b in middle[-2:0:-1]])

    def _train(self, x, heading):
        x.rotate(math.atan2(heading[1], heading[0])); x.scale(1.2, 1.2); x.set_source_rgb(1, 1, 1)
        for x0, w in ((-21, 12), (-7, 12), (7, 9)):
            x.rectangle(x0, -6, w, 12)
        x.fill(); x.arc(16, 0, 6, -math.pi / 2, math.pi / 2); x.fill()

    def _van(self, x, heading):
        x.scale(1.12 if heading[0] >= 0 else -1.12, 1.12); x.set_source_rgb(1, 1, 1)
        self._polygon(x, [(-23, 8), (-23, -2), (-20, -11), (-17, -13), (3, -13), (12, -3), (21, -1), (24, 3), (24, 8)])
        x.set_line_width(2); x.move_to(-15, -16.5); x.line_to(1, -16.5); x.stroke()
        x.set_source_rgb(*rgb(ROUTE))
        self._polygon(x, [(-18, -3), (-16.5, -9.5), (-9, -9.5), (-9, -3)])
        self._polygon(x, [(-6.5, -3), (-6.5, -9.5), (1.5, -9.5), (7.5, -3)])
        for cx in (-13, 13):
            x.arc(cx, 8, 7, 0, 7); x.set_source_rgb(*rgb(ROUTE)); x.fill()
            x.arc(cx, 8, 5, 0, 7); x.set_source_rgb(1, 1, 1); x.fill()

    def _background(self, cx, cy, scale):
        """Mapa de fondo del cuadro, tomado de la imagen con el detalle adecuado."""
        half_x, up, down = WIDTH / 2 / scale, CENTER_Y / scale, (HEIGHT - CENTER_Y) / scale
        sharp = [d for d in self.details if scale / d[3] > .49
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
                                                   borderValue=(SEA[2], SEA[1], SEA[0], 0)))

    def frame(self, f):
        """Dibuja el cuadro f y lo devuelve como imagen BGR."""
        t = f / FPS
        cx, cy, z = self.camera[f]
        scale = WIDTH / math.exp(z)                      # píxeles por grado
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
            x.set_dash([thickness * 2.2] * 2 if kind == "plane" else [])
            x.set_source_rgba(*rgb(color), a); x.set_line_width(thickness); x.stroke(); x.set_dash([])

        current = next((v for v in self.trips if v["t0"] <= t < v["t1"]), None)
        end = ease(t - self.trips_end)
        for v in self.trips:
            if t < v["t0"] or v is current:
                continue
            for kind, P, *_ in v["lines"]:
                final_color = FLIGHT if kind == "plane" else ROUTE
                line(P, kind, tuple(o + (n - o) * end for o, n in zip(PAST_ROUTE, final_color)), 5 + end)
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
            if kind != "plane":
                line(partial, kind, (255, 250, 240), 15, .9)
            line(partial, kind, FLIGHT if kind == "plane" else ROUTE, 8)
        fade = 1 - ease((t - v["t1"] + (.6 if v["width"] < CLOSE_WIDTH else .35)) / .35)
        for city, (X, when) in v["appears"].items():
            u = ease((t - when) / .25) * fade
            if u <= 0:
                continue
            px, py = screen(X[None])[0]
            x.new_path(); x.arc(px, py, 13 * u, 0, 7); x.set_source_rgb(1, 1, 1); x.fill()
            x.arc(px, py, 8 * u, 0, 7); x.set_source_rgb(*rgb(INK)); x.fill()
            ox, oy, align = LABELS[v["stops"][city]]
            self.text(x, city, px + ox, py + oy, 33 if v["width"] > 4.5 else 37, INK, align=align, halo=PERU, a=u)
        point, heading, kind = self.position(v, t)
        self._vehicle(x, *screen(point[None])[0], heading, kind)

    def _header(self, x, v, t):
        g = cairo.LinearGradient(0, 0, 0, 640)
        g.add_color_stop_rgba(0, *rgb(SEA), 1); g.add_color_stop_rgba(.68, *rgb(SEA), .96); g.add_color_stop_rgba(1, *rgb(SEA), 0)
        x.rectangle(0, 0, WIDTH, 640); x.set_source(g); x.fill()
        a = (1 - ease((t - INTRO + .4) / .4)) * ease(t / .5 + .35)
        if a > 0:
            self.text(x, self.cfg["title"], WIDTH / 2, 300, 104, PERU, align="c", a=a)
            self.text(x, self.cfg["subtitle"], WIDTH / 2, 378, 48, GOLD, bold=False, align="c", a=a)
        if v:
            a = ease((t - v["t0"]) / .35) * (1 - ease((t - v["t1"] + .3) / .3))
            km = f"{v['km']:,}".replace(",", " ")
            self.text(x, v["label"], 72, 212, 32, GOLD, a=a)
            self.text(x, v["name"], 70, 290, 68 if len(v["name"]) < 22 else 60, PERU, a=a)
            self.text(x, f"{v['date']}   ·   ≈ {km} km", 72, 350, 38, (190, 211, 218), bold=False, a=a)

    def _closing(self, x, t, end):
        g = cairo.LinearGradient(0, 1470, 0, 1590)
        g.add_color_stop_rgba(0, *rgb(SEA), 0); g.add_color_stop_rgba(1, *rgb(SEA), .95 * end)
        x.rectangle(0, 1470, WIDTH, HEIGHT - 1470); x.set_source(g); x.fill()
        self.text(x, self.cfg["closing"], WIDTH / 2, 300, 92, PERU, align="c", a=end)
        for j, (number, caption) in enumerate(self.cfg["summary"]):
            a = ease((t - self.trips_end - .5 - j * .22) / .4)
            X, Y = (290, 790)[j % 2], 1625 + j // 2 * 140
            self.text(x, number, X, Y, 78, GOLD, align="c", a=a)
            self.text(x, caption, X, Y + 45, 34, PERU, bold=False, align="c", a=a)

    def _month_bar(self, x, current, t):
        a = ease((t - INTRO + .3) / .4)
        if a <= 0:
            return
        x0, x1, y = 72, WIDTH - 72, 415
        day = lambda s: dt.date(self.cfg["year"], int(s[:2]), int(s[3:5])).timetuple().tm_yday
        days = day("12-31")
        pos = lambda d: x0 + (x1 - x0) * (d - 1) / days
        x.set_line_width(10); x.move_to(x0, y); x.line_to(x1, y); x.set_source_rgba(*rgb((52, 86, 102)), a); x.stroke()
        for v in self.trips:
            if t < v["t0"]:
                break
            u = min(1, (t - v["t0"]) / (v["seconds"] - .5))
            d0, d1 = day(v["start"]), day(v["end"]) + 1
            x.move_to(pos(d0), y); x.line_to(pos(d0 + (d1 - d0) * u), y)
            x.set_source_rgba(*rgb(ROUTE if v is current else GOLD), a); x.stroke()
        for i, month in enumerate("EFMAMJJASOND"):
            self.text(x, month, x0 + (x1 - x0) * (i + .5) / 12, y + 44, 26, (150, 178, 188), bold=False, align="c", a=a)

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
            sys.exit("ffmpeg falló.")
        os.replace(temporary, target)
        print(f"\rListo: {target} ({self.total:.0f} s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="JSON del video, por ejemplo data/example.json")
    ap.add_argument("--preview", type=float, metavar="SEG", help="guarda solo el cuadro de ese segundo")
    op = ap.parse_args()
    if op.preview is None and not shutil.which("ffmpeg"):
        sys.exit("Falta FFmpeg. En el README, sección Requisitos, está cómo instalarlo.")
    try:
        video = Video(config.read(op.config))
    except DataError as e:
        sys.exit(str(e))
    os.makedirs(OUTPUT, exist_ok=True)
    if op.preview is not None:
        target = os.path.join(OUTPUT, "preview.png")
        cv2.imwrite(target, video.frame(max(0, min(int(op.preview * FPS), video.frames - 1))))
        print("Guardado", target)
    else:
        name = os.path.splitext(os.path.basename(op.config))[0]
        video.export(os.path.join(OUTPUT, name + ".mp4"))


if __name__ == "__main__":
    main()
