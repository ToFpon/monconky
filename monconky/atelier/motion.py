"""Les distances sont mesurées sur le contour réel, en pixels, avant l'export Lua."""

import bisect
import functools
import math

import cairo

from .render import Demo, number, paint, rgb, rounded

TAU = math.tau


def track(o):
    return _track(
        o["kind"],
        o["w"],
        o["h"],
        o["radius"],
        o["sides"],
        o["start"],
        o["sweep"],
        o["stroke"],
        o["smooth"],
        o["filled"],
        tuple(map(tuple, o["points"])),
    )


@functools.lru_cache(maxsize=64)
def _track(kind, w, h, radius, sides, start, sweep, stroke, smooth, closed, points):
    cr = cairo.Context(cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None))
    cr.set_tolerance(0.35)
    if kind == "rect":
        rounded(cr, 0, 0, w, h, radius)
    elif kind == "ellipse":
        cr.save()
        cr.scale(w / 2, h / 2)
        cr.arc(1, 1, 1, -TAU / 4, 3 * TAU / 4)
        cr.restore()
    elif kind == "arc":
        arc = cr.arc if sweep >= 0 else cr.arc_negative
        arc(w / 2, h / 2, max(0.5, (min(w, h) - stroke) / 2), math.radians(start), math.radians(start + sweep))
    elif kind == "line":
        cr.move_to(0, h / 2)
        cr.line_to(w, h / 2)
    else:
        outline(cr, kind, w, h, sides, smooth, closed, points)
    pts = []
    length = 0
    for cmd, xy in cr.copy_path_flat():
        if cmd == cairo.PATH_CLOSE_PATH:
            xy = pts[0][:2]
        if cmd == cairo.PATH_MOVE_TO and pts:
            break
        if pts:
            distance = math.dist(pts[-1][:2], xy)
            if distance < 1e-6:
                continue
            length += distance
        pts.append((*xy, length))
    if length == 0:
        x, y = pts[0][:2] if pts else (w / 2, h / 2)
        return ((x, y, 0), (x, y, 1))
    return tuple((x, y, d / length) for x, y, d in pts)


def outline(c, kind, w, h, sides, smooth, closed, points):
    n = sides * (2 if kind == "star" else 1)
    pts = (
        points
        if kind == "path"
        else [
            (0.5 + r * math.sin(TAU * i / n), 0.5 - r * math.cos(TAU * i / n))
            for i in range(n)
            for r in [0.22 if kind == "star" and i % 2 else 0.5]
        ]
    )
    c.move_to(pts[0][0] * w, pts[0][1] * h)
    if kind == "path" and smooth:
        count = len(pts)

        def point(i):
            return pts[i % count if closed else min(count - 1, max(0, i))]

        for i in range(count if closed else count - 1):
            a, b, d, e = (point(i + j) for j in (-1, 0, 1, 2))
            c.curve_to(
                (b[0] + (d[0] - a[0]) / 6) * w,
                (b[1] + (d[1] - a[1]) / 6) * h,
                (d[0] - (e[0] - b[0]) / 6) * w,
                (d[1] - (e[1] - b[1]) / 6) * h,
                d[0] * w,
                d[1] * h,
            )
    else:
        for x, y in pts[1:]:
            c.line_to(x * w, y * h)
    if kind != "path" or closed:
        c.close_path()


def locate(pts, t):
    """Coordonnées du point et normale unitaire au contour."""
    i = max(1, min(len(pts) - 1, bisect.bisect_left(pts, t, key=lambda p: p[2])))
    x, y, a = pts[i - 1]
    u, v, b = pts[i]
    dx, dy = u - x, v - y
    size = math.hypot(dx, dy) or 1
    f = (t - a) / (b - a)
    return x + dx * f, y + dy * f, dy / size, -dx / size


def fraction(o, value):
    f = min(1, max(0, (value - o["minimum"]) / max(1e-12, o["maximum"] - o["minimum"])))
    return 1 - f if o["reverse"] else f


def draw_effect(c, o, data):
    effect = o["effect"]
    pts = track(o)
    w, h, s = o["w"], o["h"], o["stroke"]
    n, amp, glow = o["steps"], o["amplitude"], o["glow"]
    v = number(data.resolve(o["value"]))
    f = fraction(o, v)
    color = o["alert"] if o["threshold"] and f * 100 >= o["alarm"] else o["color"]
    alpha = o["opacity"] / 100
    a, b = rgb(color), rgb(o["second"] if o["gradient"] and color == o["color"] else color)

    def mix(t, opacity=1):
        c.set_source_rgba(*(x + (y - x) * t for x, y in zip(a, b)), opacity * alpha)

    def brush(opacity=1):
        g = cairo.LinearGradient(0, 0, w, h)
        g.add_color_stop_rgba(0, *a, alpha * opacity)
        g.add_color_stop_rgba(1, *b, alpha * opacity)
        c.set_source(g)

    def line(limit=1):
        c.move_to(*pts[0][:2])
        for x, y, t in pts[1:]:
            if t > limit:
                c.line_to(*locate(pts, limit)[:2])
                break
            c.line_to(x, y)

    def soft(width):
        if glow:
            for scale, opacity in ((2, 0.06), (1.2, 0.1), (0.5, 0.2)):
                brush(opacity)
                c.set_line_width(width + scale * glow)
                c.stroke_preserve()
        brush()
        c.set_line_width(width)
        c.stroke()

    def rail():
        paint(c, o["rail"], alpha * o["back"] / 100)

    if effect in ("orbit", "trace"):
        line()
        rail()
        c.stroke()
        if effect == "trace" and f > 0:
            line(f)
            soft(s)
        x, y = locate(pts, f)[:2]
        r = amp / 2
        if glow:
            aura = cairo.RadialGradient(x, y, 0, x, y, glow * 2 + r)
            col = tuple(u + (z - u) * f for u, z in zip(a, b))
            aura.add_color_stop_rgba(0, *col, 0.95 * alpha)
            aura.add_color_stop_rgba(1, *col, 0)
            c.set_source(aura)
            c.arc(x, y, glow * 2 + r, 0, TAU)
            c.fill()
        if r:
            mix(f)
            c.arc(x, y, r, 0, TAU)
            c.fill()
            paint(c, "FFFFFF", alpha)
            c.arc(x, y, r * 0.54, 0, TAU)
            c.fill()
    elif effect in ("ticks", "wave"):
        wave = effect == "wave"
        series = []
        if wave:
            if isinstance(data, Demo):
                phase = getattr(data, "phase", 0)
                series = [
                    f
                    + 0.26 * math.sin(i * 0.25 + phase)
                    + 0.19 * math.sin(i * 1.63 + phase)
                    + 0.21 * math.cos(i * 0.55 + phase)
                    for i in range(n)
                ]
                series[-1] = f
            else:
                series = [fraction(o, value) for value in data.history.setdefault(o["value"], [v, v])[-n:]]
        for i in range(n):
            t = (i + 0.5) / n
            x, y, nx, ny = locate(pts, t)
            active = t <= f
            length = amp
            if wave:
                j = i - n + len(series)
                active = j >= 0
                length = amp * min(1, max(0.02, series[j])) if active else 1
            if active:
                mix(t)
            else:
                rail()
            c.move_to(x - nx * length / 2, y - ny * length / 2)
            c.line_to(x + nx * length / 2, y + ny * length / 2)
            c.stroke()
    elif effect == "water":
        line()
        c.close_path()
        rail()
        c.fill_preserve()
        c.clip()
        phase = getattr(data, "phase", 0) + f * TAU
        for j in range(2):
            c.move_to(0, h + 1)
            for i in range(81):
                t = i / 80
                y = h * (1 - f) + min(f * 6, (1 - f) * 6, 1) * amp * math.sin(
                    t * TAU * 1.35 + phase * (1 if j else -1) + j
                )
                c.line_to(w * t, y)
            c.line_to(w, h + 1)
            if j:
                brush()
            else:
                mix(1, 0.5)
            c.fill()
    elif effect == "bloom":
        # Le motif choisi devient un pétale. La donnée règle l'ouverture de la corolle.
        for i in range(n):
            t = i / n
            c.save()
            c.translate(w / 2, h / 2)
            c.rotate(TAU * t)
            radius = min(w, h) / 2
            c.translate(0, -radius * 0.34)
            c.rotate(math.radians(o["twist"]) * (1 - f))
            c.scale(radius * (0.03 + amp / 100) * (0.6 + 0.4 * f) / w, radius * (0.20 + 0.44 * f) / h)
            c.translate(-w / 2, -h)
            line()
            c.restore()
            mix(0.5 - 0.5 * math.cos(TAU * t))
            if o["filled"]:
                c.fill()
            else:
                c.stroke()
