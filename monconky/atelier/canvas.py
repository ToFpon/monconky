"""Interactions du plan de travail. Toutes les modifications d'un glissement ne font qu'un pas."""

import copy
import math

from gi.repository import Gdk, Gtk

from . import document as doc
from .motion import track
from .render import draw_all, label, paint, rounded


def hit(o, x, y):
    w, h = o["w"], o["h"]
    a = math.radians(o["rotation"])
    dx, dy = x - o["x"] - w / 2, y - o["y"] - h / 2
    u, v = dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a)
    if o["effect"] == "bloom":
        return min(w, h) * 0.11 <= math.hypot(u, v) <= min(w, h) * 0.53
    if o["effect"] in ("wave", "ticks", "orbit", "trace") or (
        o["kind"] == "path" and not o["filled"] and o["effect"] == "none"
    ):
        margin = 5 + o["stroke"] / 2
        if o["effect"] not in ("none", "trace", "orbit"):
            margin += o["amplitude"] / 2
        u += w / 2
        v += h / 2
        pts = track(o)
        for (x0, y0, _), (x1, y1, _) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            t = max(0, min(1, ((u - x0) * dx + (v - y0) * dy) / (dx * dx + dy * dy or 1)))
            if math.hypot(u - x0 - t * dx, v - y0 - t * dy) <= margin:
                return True
        return False
    if o["kind"] in ("arc", "ring"):
        return abs(math.hypot(u, v) - (min(w, h) - o["stroke"]) / 2) <= o["stroke"] / 2 + 5
    if o["kind"] == "ellipse":
        return (u / (w / 2)) ** 2 + (v / (h / 2)) ** 2 <= 1
    return abs(u) <= w / 2 + 2 and abs(v) <= h / 2 + 3


def handles(rect):
    x, y, r, b = rect
    return {
        i + j: (u, v)
        for i, u in zip(("w", "", "e"), (x, (x + r) / 2, r))
        for j, v in zip(("n", "", "s"), (y, (y + b) / 2, b))
        if i + j
    }


def path_item(points, closed):
    xs, ys = zip(*points)
    x, y = min(xs), min(ys)
    w, h = max(1, max(xs) - x), max(1, max(ys) - y)
    return doc.layer(
        "path", x, y, w, h, filled=closed, stroke=3, points=[[(u - x) / w, (v - y) / h] for u, v in points]
    )


class Canvas(Gtk.DrawingArea):
    def __init__(self, editor):
        super().__init__(hexpand=True, vexpand=True, focusable=True, overflow=Gtk.Overflow.HIDDEN)
        self.ed = editor
        self.scale, self.zoom = 1.0, 0
        self.pan = (0, 0)
        self.left = self.top = 0
        self.snap = True
        self.grid = False
        self.step = 10
        self.points = None
        self.nodes = False
        self.guide = []
        self.marquee = self.action = None
        self.mouse = None
        self.set_draw_func(self.draw)
        drag = Gtk.GestureDrag(button=1)
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.drag)
        drag.connect("drag-end", self.end)
        self.add_controller(drag)
        middle = Gtk.GestureDrag(button=2)
        middle.connect("drag-begin", self.begin)
        middle.connect("drag-update", self.drag)
        middle.connect("drag-end", self.end)
        self.add_controller(middle)
        move = Gtk.EventControllerMotion()
        move.connect("motion", self.motion)
        self.add_controller(move)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", lambda _, dx, dy: self.magnify(1.14 ** (-dy), True) or True)
        self.add_controller(scroll)
        files = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        files.connect("drop", lambda _, files, x, y: self.ed.drop_files(files.get_files(), self.local(x, y)))
        self.add_controller(files)
        drop = Gtk.DropTarget.new(str, Gdk.DragAction.COPY)
        drop.connect("drop", self.dropped)
        self.add_controller(drop)
        right = Gtk.GestureClick(button=3)
        right.connect("pressed", self.context)
        self.add_controller(right)

    def context(self, click, n, x, y):
        if self.points is not None:
            return self.finish(False)
        index = self.pick(*self.local(x, y))
        if index is not None and index not in self.ed.ids:
            self.ed.select([index])
        self.ed.popup(int(x), int(y))

    def local(self, x, y):
        return round((x - self.left) / self.scale), round((y - self.top) / self.scale)

    def dropped(self, target, key, x, y):
        if key in self.ed.patterns:
            self.ed.place_pattern(key, self.local(x, y))
            return True
        if key in {k for group in doc.LIBRARY.values() for k, _ in group}:
            self.ed.add(key, self.local(x, y))
            return True
        return False

    def magnify(self, factor, mouse=False):
        self.zoom = min(6, max(0.08, self.scale * factor)) if factor else 0
        if not factor:
            self.pan = (0, 0)
        else:
            x, y = self.mouse if mouse and self.mouse else (self.get_width() / 2, self.get_height() / 2)
            self.pan = tuple(
                coord + (old - coord) * self.zoom / self.scale
                for old, coord in zip(self.pan, (x - self.get_width() / 2, y - self.get_height() / 2))
            )
        self.queue_draw()

    def pick(self, x, y):
        for i, o in reversed(list(enumerate(self.ed.items))):
            if o["visible"] and not o["locked"] and hit(o, x, y):
                return i
        return None

    def vertices(self):
        if self.nodes and len(self.ed.ids) == 1 and self.ed.selected[0]["kind"] == "path":
            o = self.ed.selected[0]
            a = math.radians(o["rotation"])
            for i, (x, y) in enumerate(o["points"]):
                u, v = (x - 0.5) * o["w"], (y - 0.5) * o["h"]
                yield (
                    i,
                    o["x"] + o["w"] / 2 + u * math.cos(a) - v * math.sin(a),
                    o["y"] + o["h"] / 2 + v * math.cos(a) + u * math.sin(a),
                )

    def handle(self, x, y):
        for i, u, v in self.vertices():
            if math.hypot(u - x, v - y) * self.scale <= 7:
                return "point" + str(i)
        if self.ed.selected:
            for k, (u, v) in handles(doc.bounds(self.ed.selected)).items():
                if abs(x - u) * self.scale <= 6 and abs(y - v) * self.scale <= 6:
                    return k
        return None

    def motion(self, _, x, y):
        self.mouse = x, y
        u, v = self.local(x, y)
        if self.points is not None:
            self.queue_draw()
            return
        if self.action:
            return
        k = self.handle(u, v)
        cursor = dict(wn="nw", ws="sw", en="ne", es="se").get(k, k)
        if k and k.startswith("point"):
            self.set_cursor_from_name("crosshair")
        else:
            self.set_cursor_from_name(
                cursor + "-resize" if k else "move" if self.pick(u, v) is not None else "default"
            )

    def start_path(self):
        self.points = []
        self.set_cursor_from_name("crosshair")
        self.ed.select([])
        self.grab_focus()
        self.ed.hint()

    def finish(self, closed=True):
        pts, self.points = self.points, None
        self.set_cursor_from_name("default")
        if pts and len(set(pts)) >= 2:
            self.ed.insert([path_item(pts, closed and len(pts) >= 3)])
        self.ed.hint()
        self.queue_draw()

    def begin(self, drag, x, y):
        self.grab_focus()
        self.action = None
        self.start = self.local(x, y)
        u, v = self.start
        if drag.get_current_button() == 2:
            self.origin = self.pan
            self.action = "pan"
            return
        if self.points is not None:
            if len(self.points) >= 3 and math.dist(self.start, self.points[0]) * self.scale <= 8:
                return self.finish()
            if len(self.points) < 512:
                self.points.append(self.start)
            self.action = "pen"
            self.queue_draw()
            return
        many = drag.get_current_event_state() & (Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK)
        k = self.handle(u, v)
        if not k:
            i = self.pick(u, v)
            if i is None:
                self.previous = self.ed.ids[:] if many else []
                self.ed.select(self.previous)
                self.action = "select"
                return
            if many:
                current = self.ed.ids
                self.ed.select([j for j in current if i != j] if i in current else current + [i])
                if i not in self.ed.ids:
                    return
            elif i not in self.ed.ids:
                self.ed.select([i])
        self.action = k or "move"
        self.before = copy.deepcopy(self.ed.p)
        self.old = [self.before["items"][i] for i in self.ed.ids]
        self.rect = doc.bounds(self.old)

    def snap_axis(self, pos, size, axis):
        limit = self.ed.p[("width", "height")[axis]]
        marks = [0, limit / 2, limit]
        for i, o in enumerate(self.ed.items):
            if i not in self.ed.ids and o["visible"]:
                a = o[("x", "y")[axis]]
                w = o[("w", "h")[axis]]
                marks.extend((a, a + w / 2, a + w))
        delta, mark = min(((m - pos - j, m) for m in marks for j in (0, size / 2, size)), key=lambda t: abs(t[0]))
        if abs(delta) * self.scale < 5:
            self.guide.append((axis, mark))
            return round(pos + delta)
        return round(pos / self.step) * self.step if self.grid else round(pos)

    def drag(self, gesture, dx, dy):
        k = self.action
        if k is None:
            return
        self.guide = []
        dx, dy = round(dx / self.scale), round(dy / self.scale)
        x, y = self.start
        if k == "pan":
            self.pan = (self.origin[0] + dx * self.scale, self.origin[1] + dy * self.scale)
        elif k == "pen":
            pt = x + dx, y + dy
            if self.points and len(self.points) < 512 and math.dist(pt, self.points[-1]) * self.scale > 4:
                self.points.append(pt)
        elif k.startswith("point"):
            o = self.ed.selected[0]
            key = int(k[5:])
            a = math.radians(o["rotation"])
            u, v = self.old[0]["points"][key]
            o["points"][key] = [
                min(1, max(0, u + (dx * math.cos(a) + dy * math.sin(a)) / o["w"])),
                min(1, max(0, v + (dy * math.cos(a) - dx * math.sin(a)) / o["h"])),
            ]
        elif k == "select":
            self.marquee = min(x, x + dx), min(y, y + dy), abs(dx), abs(dy)
        else:
            x, y, r, b = self.rect
            snap = self.snap and not gesture.get_current_event_state() & Gdk.ModifierType.ALT_MASK
            if k == "move":
                if snap:
                    dx = self.snap_axis(x + dx, r - x, 0) - x if dx else 0
                    dy = self.snap_axis(y + dy, b - y, 1) - y if dy else 0
                for new, old in zip(self.ed.selected, self.old):
                    new.update(x=max(-8192, min(8192, old["x"] + dx)), y=max(-8192, min(8192, old["y"] + dy)))
            else:

                def adjusted(q, a):
                    return self.snap_axis(q, 0, a) if snap else q

                nx = min(r - 4, adjusted(x + dx, 0)) if "w" in k else x
                ny = min(b - 4, adjusted(y + dy, 1)) if "n" in k else y
                nr = max(x + 4, adjusted(r + dx, 0)) if "e" in k else r
                nb = max(y + 4, adjusted(b + dy, 1)) if "s" in k else b
                sx, sy = (nr - nx) / (r - x), (nb - ny) / (b - y)
                if gesture.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK:
                    sx = sy = max(sx, sy) if max(sx, sy) > 1 else min(sx, sy)
                    if "w" in k:
                        nx = r - sx * (r - x)
                    if "n" in k:
                        ny = b - sy * (b - y)
                for new, old in zip(self.ed.selected, self.old):
                    if old["kind"] == "dial" and len(self.old) == 1:
                        sx = sy = sx if "w" in k or "e" in k else sy
                        if "w" in k:
                            nx = r - (r - x) * sx
                        if "n" in k:
                            ny = b - (b - y) * sy
                    new.update(
                        x=round(nx + (old["x"] - x) * sx),
                        y=round(ny + (old["y"] - y) * sy),
                        w=min(8192, max(1, round(old["w"] * sx))),
                        h=min(8192, max(1, round(old["h"] * sy))),
                    )
                    if old["kind"] == "dial":
                        new["w"] = new["h"] = max(2, 2 * round(min(new["w"], new["h"]) / 2))
            self.ed.hint()
        self.queue_draw()

    def end(self, *_):
        k, self.action = self.action, None
        self.guide = []
        if k == "select" and self.marquee:
            x, y, w, h = self.marquee
            self.marquee = None
            self.ed.select(
                sorted(
                    set(self.previous)
                    | {
                        i
                        for i, o in enumerate(self.ed.items)
                        if o["visible"]
                        and not o["locked"]
                        and x <= o["x"]
                        and y <= o["y"]
                        and o["x"] + o["w"] <= x + w
                        and o["y"] + o["h"] <= y + h
                    }
                )
            )
        elif k and k not in ("select", "pan", "pen"):
            self.ed.changed(self.before)
        self.queue_draw()

    def draw(self, _, c, width, height):
        p = self.ed.p
        w, h = p["width"], p["height"]
        s = self.scale = self.zoom or max(0.02, min(3.0, (width - 88) / w, (height - 104) / h))
        self.left, self.top = (
            round((width - w * s) / 2 + self.pan[0]),
            round((height - h * s) / 2 + self.pan[1] + 5),
        )
        paint(c, "15161E")
        c.paint()
        paint(c, "343440")
        for x in range(10, width, 20):
            for y in range(10, height, 20):
                c.rectangle(x, y, 1.5, 1.5)
        c.fill()
        c.translate(self.left, self.top)
        paint(c, "B6B4C8")
        c.select_font_face("Sans", 0, 1)
        c.set_font_size(11)
        c.move_to(0, -11)
        c.show_text(f"{w} × {h} px")
        c.save()
        c.rectangle(0, 0, w * s, h * s)
        c.clip()
        paint(c, "222331")
        c.paint()
        paint(c, "272938")
        for x in range(0, math.ceil(min(w * s, width + abs(self.left))), 12):
            for y in range(12 if x % 24 else 0, math.ceil(min(h * s, height + abs(self.top))), 24):
                c.rectangle(x, y, 12, 12)
        c.fill()
        c.scale(s, s)
        if not self.ed.items:
            paint(c, "C5BDD9")
            c.translate(0, h / 2 - 26)
            label(
                c,
                "Source conservée" if p["source"] else "Glisse un objet ici",
                w,
                52,
                "Sans",
                min(w / 13, 16 / s),
                True,
                "center",
            )
        else:
            draw_all(c, p, self.ed.preview_data())
        c.restore()
        c.set_line_width(1)
        paint(c, "626174")
        c.rectangle(-0.5, -0.5, w * s + 1, h * s + 1)
        c.stroke()
        c.scale(s, s)
        c.set_line_width(1.3 / s)
        if self.grid and s * self.step > 4:
            paint(c, "A29EC3", 0.16)
            for x in range(0, w, self.step):
                c.move_to(x, 0)
                c.line_to(x, h)
            for y in range(0, h, self.step):
                c.move_to(0, y)
                c.line_to(w, y)
            c.stroke()
        paint(c, "C4ABFF")
        if self.marquee:
            c.rectangle(*self.marquee)
            c.stroke_preserve()
            paint(c, "B79AFF", 0.12)
            c.fill()
        if self.ed.selected:
            if len(self.ed.ids) > 1:
                paint(c, "C4ABFF", 0.55)
                for o in self.ed.selected:
                    c.rectangle(o["x"], o["y"], o["w"], o["h"])
                c.stroke()
            rect = doc.bounds(self.ed.selected)
            x, y, r, b = rect
            paint(c, "BB97FF")
            c.rectangle(x, y, r - x, b - y)
            c.stroke()
            for u, v in handles(rect).values():
                rounded(c, u - 4 / s, v - 4 / s, 8 / s, 8 / s, 2 / s)
                paint(c, "FAF8FF")
                c.fill_preserve()
                paint(c, "8058D4")
                c.stroke()
        if self.nodes and len(self.ed.ids) == 1:
            obj = self.ed.selected[0]
            if obj["effect"] == "bloom":
                c.save()
                c.translate(obj["x"] + obj["w"] / 2, obj["y"] + obj["h"] / 2)
                c.rotate(math.radians(obj["rotation"]))
                c.translate(-obj["w"] / 2, -obj["h"] / 2)
                for u, v, _ in track(obj):
                    c.line_to(u, v)
                paint(c, "131324", 0.55)
                c.fill_preserve()
                paint(c, doc.MINT)
                c.stroke()
                c.restore()
        paint(c, doc.MINT)
        for _, u, v in self.vertices():
            c.arc(u, v, 4 / s, 0, math.tau)
            c.fill()
        for axis, m in self.guide:
            c.move_to(0 if axis else m, m if axis else 0)
            c.line_to(w if axis else m, m if axis else h)
            c.stroke()
        if self.points:
            for x, y in self.points:
                c.line_to(x, y)
            if self.mouse:
                c.line_to(*self.local(*self.mouse))
            c.stroke()
            c.arc(*self.points[0], 5 / s, 0, math.tau)
            c.fill()
