"""Draws the vehicle that moves along the route, using the colors of the theme."""
import math

import cairocffi as cairo

from theme import rgb

RADIUS = 41


def _polygon(x, points):
    for i, p in enumerate(points):
        (x.line_to if i else x.move_to)(*p)
    x.close_path(); x.fill()


def _plane(x, heading, figure, background):
    x.rotate(math.atan2(heading[1], heading[0])); x.scale(1.2, 1.2); x.set_source_rgb(*figure)
    half = [(21, 0), (17, -3), (6, -3.5), (-5, -19), (-10, -19), (-5, -3.5), (-13, -3), (-17, -9), (-20, -9), (-18, 0)]
    _polygon(x, half + [(a, -b) for a, b in half[-2:0:-1]])


def _helicopter(x, heading, figure, background):
    x.scale(1.15 if heading[0] >= 0 else -1.15, 1.15); x.set_source_rgb(*figure)
    x.set_line_cap(cairo.LINE_CAP_ROUND)
    x.save(); x.translate(6, 1); x.scale(14, 9.5); x.arc(0, 0, 1, 0, 7); x.restore(); x.fill()      # cabin
    _polygon(x, [(-4, -5), (-25, -4), (-25, -1), (-4, 4)])                                          # tail
    _polygon(x, [(-28, -11), (-24, -11), (-21, -2), (-26, -2)])
    x.set_line_width(2.4)
    for a, b in (((6, -9), (6, -15)), ((-16, -15), (28, -15)),                                      # rotor
                 ((1, 9), (-1, 15)), ((11, 9), (13, 15)), ((-7, 15), (20, 15))):                    # skids
        x.move_to(*a); x.line_to(*b); x.stroke()
    x.set_source_rgb(*background)
    _polygon(x, [(9, -5), (13, -4), (17, 1), (9, 1)])                                               # window


def _train(x, heading, figure, background):
    x.rotate(math.atan2(heading[1], heading[0])); x.scale(1.2, 1.2); x.set_source_rgb(*figure)
    for x0, w in ((-21, 12), (-7, 12), (7, 9)):
        x.rectangle(x0, -6, w, 12)
    x.fill(); x.arc(16, 0, 6, -math.pi / 2, math.pi / 2); x.fill()


def _car(x, heading, figure, background):
    x.scale(1.12 if heading[0] >= 0 else -1.12, 1.12); x.set_source_rgb(*figure)
    _polygon(x, [(-23, 8), (-23, -2), (-20, -11), (-17, -13), (3, -13), (12, -3), (21, -1), (24, 3), (24, 8)])
    x.set_line_width(2); x.move_to(-15, -16.5); x.line_to(1, -16.5); x.stroke()
    x.set_source_rgb(*background)
    _polygon(x, [(-18, -3), (-16.5, -9.5), (-9, -9.5), (-9, -3)])
    _polygon(x, [(-6.5, -3), (-6.5, -9.5), (1.5, -9.5), (7.5, -3)])
    for cx in (-13, 13):
        x.arc(cx, 8, 7, 0, 7); x.set_source_rgb(*background); x.fill()
        x.arc(cx, 8, 5, 0, 7); x.set_source_rgb(*figure); x.fill()


FIGURES = {"car": _car, "train": _train, "plane": _plane, "helicopter": _helicopter}


def draw_vehicle(x, px, py, heading, kind, theme):
    """Draws the vehicle inside a circle centered on (px, py)."""
    background, figure = rgb(theme["routes"][kind]), rgb(theme["vehicles"]["figure"])
    x.save(); x.translate(px, py); x.new_path()
    x.arc(0, 0, RADIUS + 2, 0, 7); x.set_source_rgba(0, 0, 0, .18); x.fill()
    x.arc(0, -2, RADIUS, 0, 7); x.set_source_rgb(*background); x.fill_preserve()
    x.set_source_rgb(*rgb(theme["vehicles"]["border"])); x.set_line_width(4); x.stroke()
    x.translate(0, -2)
    FIGURES[kind](x, heading, figure, background)
    x.restore()
