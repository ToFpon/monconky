"""Aperçu Cairo local, y compris sur une machine sans Conky."""

import base64
import functools
import io
import math
import os
import re
import time
from pathlib import Path

import cairo

from .document import METERS, STATIC, check_png

TAU = 2 * math.pi


def rgb(code):
    return tuple(int(code[i : i + 2], 16) / 255 for i in (0, 2, 4))


def paint(c, code, alpha=1):
    c.set_source_rgba(*rgb(code), alpha)


def number(value):
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(value))
    return float(m[0].replace(",", ".")) if m else 0


class Sensors:
    """Aucune évaluation Lua ou shell. Seules les mesures locales connues sont lues."""

    def __init__(self):
        self.prev = {}
        self.history = {}
        self.values = {}
        self.sample()

    def sample(self):
        now = time.monotonic()
        v = {
            "nodename": os.uname().nodename,
            "kernel": os.uname().release,
            "sysname": os.uname().sysname,
            "loadavg 1": "%.2f" % os.getloadavg()[0],
        }
        try:
            for line in Path("/proc/stat").read_text().splitlines():
                if not line.startswith("cpu"):
                    break
                key, *parts = line.split()
                fields = list(map(int, parts[:8]))
                total, idle = sum(fields), sum(fields[3:5])
                a, b = self.prev.get(key, (0, 0))
                self.prev[key] = total, idle
                v[key if key == "cpu" else "cpu cpu" + str(int(key[3:]) + 1)] = str(
                    max(0, round(100 * (1 - (idle - b) / max(1, total - a))))
                )
            m = {k: int(n) for k, n in re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)}
            used = m["MemTotal"] - m["MemAvailable"]
            v.update(
                memperc=str(round(100 * used / m["MemTotal"])),
                mem="%.1f Gio" % (used / 2**20),
                memmax="%.1f Gio" % (m["MemTotal"] / 2**20),
                swapperc=str(round(100 * (m["SwapTotal"] - m["SwapFree"]) / max(1, m["SwapTotal"]))),
            )
            fs = os.statvfs("/")
            v["fs_used_perc /"] = str(round(100 * (1 - fs.f_bfree / max(1, fs.f_blocks))))
            v["fs_free /"] = "%.1f Gio" % (fs.f_bavail * fs.f_frsize / 2**30)
            v["processes"] = str(sum(f.isdigit() for f in os.listdir("/proc")))
            mins = int(float(Path("/proc/uptime").read_text().split()[0])) // 60
            v["uptime_short"] = f"{mins // 60}h {mins % 60:02}m"
            for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
                device, data = line.strip().split(":")
                for i, key in [(0, "downspeedf "), (8, "upspeedf ")]:
                    k = key + device
                    count = int(data.split()[i])
                    then, old = self.prev.get(k, (now, count))
                    v[k] = "%.1f" % (max(0, count - old) / 1024 / max(0.01, now - then))
                    self.prev[k] = now, count
            for bat in Path("/sys/class/power_supply").glob("BAT*/capacity"):
                v["battery_percent " + bat.parent.name] = bat.read_text().strip()
        except (OSError, KeyError, ValueError, IndexError):
            pass
        v["cpu cpu0"] = v.get("cpu", "—")
        self.values = v
        if len(self.history) > 512:
            self.history.clear()
        for key in list(self.history):
            data = self.history[key]
            data.append(number(self.resolve(key)))
            del data[:-120]

    def resolve(self, text):
        def replace(m):
            key = m[1].strip()
            if key.startswith("time "):
                fmt = key[5:]
                if len(fmt) <= 100 and not re.search(r"\d{3}", fmt):
                    try:
                        return time.strftime(fmt)
                    except (ValueError, OverflowError):
                        pass
            return self.values.get(key, "—")

        return re.sub(r"\$\{([^{}]+)\}", replace, text)


class Demo:
    """Valeurs illustratives pour les modèles et les vignettes."""

    history = {}
    values = {
        "cpu": "38",
        "cpu cpu0": "38",
        "battery_percent BAT0": "74",
        "swapperc": "7",
        "memperc": "62",
        "fs_used_perc /": "74",
        "mem": "9,9 Gio",
        "memmax": "16 Gio",
        "time %H:%M": "10:28",
        "time %H:%M:%S": "10:28:42",
        "time %A %d %B": "vendredi 1 janvier",
        "nodename": "zorin",
        "downspeedf eth0": "682",
    }

    def resolve(self, text):
        return re.sub(r"\$\{([^{}]+)\}", lambda m: self.values.get(m[1], "56"), text)


@functools.lru_cache(maxsize=6)
def surface(data):
    raw = base64.b64decode(data, validate=True)
    check_png(raw)
    return cairo.ImageSurface.create_from_png(io.BytesIO(raw))


def rounded(c, x, y, w, h, r):
    r = min(w / 2, h / 2, r)
    if r <= 0:
        c.rectangle(x, y, w, h)
        return
    c.new_sub_path()
    for i, (cx, cy) in enumerate(((x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r))):
        c.arc(cx, cy, r, (i - 1) * TAU / 4, i * TAU / 4)
    c.close_path()


def label(c, s, w, h, face, size, bold, align):
    c.select_font_face(face, 0, int(bold))
    c.set_font_size(size)
    e = c.text_extents(s)
    x = (w - e.width) * dict(left=0, center=0.5, right=1)[align]
    c.move_to(x - e.x_bearing, (h - e.height) / 2 - e.y_bearing)
    c.show_text(s)


def draw(c, o, data):
    if not o["visible"]:
        return
    w, h, kind = o["w"], o["h"], o["kind"]
    c.save()
    c.translate(o["x"] + w / 2, o["y"] + h / 2)
    c.rotate(math.radians(o["rotation"]))
    c.translate(-w / 2, -h / 2)
    c.new_path()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    alpha, ink, thickness = o["opacity"] / 100, o["color"], o["stroke"]
    c.set_line_width(thickness)
    ratio = 0
    if kind in METERS:
        ratio = min(1, max(0, number(data.resolve(o["value"])) / o["maximum"]))
        if o["threshold"] and ratio * 100 >= o["alarm"]:
            ink = o["alert"]

    def brush():
        if o["gradient"] and ink == o["color"]:
            g = cairo.LinearGradient(0, 0, w, h)
            for i, code in enumerate((ink, o["second"])):
                g.add_color_stop_rgba(i, *rgb(code), alpha)
            c.set_source(g)
        else:
            paint(c, ink, alpha)

    brush()
    if kind == "text":
        c.rectangle(0, 0, w, h)
        c.clip()
        label(c, data.resolve(o["text"]), w, h, o["font"], o["size"], o["bold"], o["align"])
    elif kind == "image":
        im = surface(o["png"])
        c.scale(w / im.get_width(), h / im.get_height())
        c.set_source_surface(im)
        c.paint_with_alpha(alpha)
    elif kind == "dial":
        value = data.resolve(o["value"])
        n = number(value)
        if o["value"].startswith("${battery_percent"):
            if n <= o["critical"]:
                ink = o["alert"]
            elif n <= o["reserve"]:
                ink = o["mid_color"]
            elif n < o["enough"]:
                ink = o["low_color"]
        else:
            for at, key in [("high", "alert"), ("mid", "mid_color"), ("low", "low_color")]:
                if n >= o[at]:
                    ink = o[key]
                    break
        c.set_line_cap(cairo.LINE_CAP_ROUND if o["rounded"] else cairo.LINE_CAP_BUTT)
        r = min(w, h) / 2
        a, span = math.radians(o["start"] - 90), math.radians(o["sweep"])
        arc = c.arc if span >= 0 else c.arc_negative
        paint(c, o["rail"], o["back"] / 100)
        arc(w / 2, h / 2, r, a, a + span)
        c.stroke()
        if ratio:
            paint(c, ink, alpha)
            arc(w / 2, h / 2, r, a, a + ratio * span)
            c.stroke()
        paint(c, "FFFFFF")
        label(c, "—" if value == "—" else f"{n:.0f}" + o["unit"], w, h, o["font"], o["size"], True, "center")
        c.translate(0, r - 4)
        label(c, o["caption"], w, h, o["font"], max(9, o["size"] - 1), True, "center")
    elif kind in ("arc", "ring"):
        start, sweep = map(math.radians, (o["start"], o["sweep"]))
        for track in [True, False] if kind == "ring" else [False]:
            f = 1 if track or kind == "arc" else ratio
            if f:
                if track:
                    paint(c, o["rail"], alpha)
                else:
                    brush()
                arc = c.arc if sweep >= 0 else c.arc_negative
                arc(w / 2, h / 2, max(0.5, (min(w, h) - thickness) / 2), start, start + sweep * f)
                c.stroke()
    elif kind == "bar":
        paint(c, o["rail"], alpha)
        rounded(c, 0, 0, w, h, o["radius"])
        c.fill()
        if ratio:
            brush()
            rounded(c, 0, 0, w * ratio, h, o["radius"])
            c.fill()
    elif kind == "plot":
        if isinstance(data, Demo):
            series = [
                (0.43 + 0.19 * math.sin(i * 0.27) + 0.13 * math.sin(i * 0.72) + 0.095 * math.cos(i * 1.6))
                for i in range(90)
            ]
        else:
            key = o["value"]
            series = data.history.setdefault(key, [ratio * o["maximum"]] * 2)
            series = [min(1, max(0, n / o["maximum"])) for n in series]
        for i, f in enumerate(series):
            c.line_to(i * w / (len(series) - 1), (h - min(h, thickness)) * (1 - f) + min(h, thickness) / 2)
        c.stroke_preserve()
        c.line_to(w, h)
        c.line_to(0, h)
        paint(c, ink, alpha * 0.18)
        c.fill()
    elif kind == "clock":
        c.translate(w / 2, h / 2)
        r = min(w, h) / 2
        for i in range(60):
            c.rotate(TAU / 60)
            paint(c, ink, alpha * (1 if i % 5 == 4 else 0.35))
            c.set_line_width(2 if i % 5 == 4 else 1)
            c.move_to(0, r - 2)
            c.line_to(0, r * (0.88 if i % 5 == 4 else 0.95))
            c.stroke()
        t = time.localtime()
        for i, f in enumerate(((t.tm_hour + t.tm_min / 60) / 12, t.tm_min / 60, t.tm_sec / 60)):
            paint(c, ink if i == 0 else o["second"], alpha)
            c.set_line_width(thickness if i < 2 else 1.5)
            c.move_to(0, 0)
            a = f * TAU - TAU / 4
            c.line_to(r * (0.48 + i * 0.16) * math.cos(a), r * (0.48 + i * 0.16) * math.sin(a))
            c.stroke()
        c.arc(0, 0, thickness, 0, TAU)
        c.fill()
    elif kind == "line":
        c.move_to(0, h / 2)
        c.line_to(w, h / 2)
        c.stroke()
    else:
        if kind == "rect":
            rounded(c, 0, 0, w, h, o["radius"])
        elif kind == "ellipse":
            c.save()
            c.scale(w / 2, h / 2)
            c.arc(1, 1, 1, 0, TAU)
            c.restore()
        else:
            n = o["sides"] * (2 if kind == "star" else 1)
            pts = (
                o["points"]
                if kind == "path"
                else [
                    (0.5 + r * math.sin(TAU * i / n), 0.5 - r * math.cos(TAU * i / n))
                    for i in range(n)
                    for r in [0.22 if kind == "star" and i % 2 else 0.5]
                ]
            )
            c.move_to(pts[0][0] * w, pts[0][1] * h)
            if kind == "path" and o["smooth"]:
                # Catmull-Rom interpolant les sommets, converti en cubiques Cairo.
                count = len(pts)

                def point(i):
                    return pts[i % count if o["filled"] else min(count - 1, max(0, i))]

                for i in range(count if o["filled"] else count - 1):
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
            if kind != "path" or o["filled"]:
                c.close_path()
        c.fill() if o["filled"] else c.stroke()
    c.restore()


def draw_all(c, p, data, fixed=False):
    for o in p["items"]:
        if not fixed or o["kind"] in STATIC:
            draw(c, o, data)
