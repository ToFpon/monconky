"""Le dessin est une suite de calques, du fond au premier plan. Unités = pixels Conky."""

import base64
import copy
import json
import math
import re
import struct
import time

PURPLE, MINT, INK, RAIL = "AC90FF", "61E0CB", "141323", "37344F"
WHITE, MUTED, PINK = "F6F4FF", "AAA6C5", "FF93BA"
FACES = (
    "top_left",
    "top_middle",
    "top_right",
    "middle_left",
    "middle_middle",
    "middle_right",
    "bottom_left",
    "bottom_middle",
    "bottom_right",
)
ANCHORS = (
    "Haut gauche",
    "Haut centre",
    "Haut droite",
    "Milieu gauche",
    "Centre",
    "Milieu droite",
    "Bas gauche",
    "Bas centre",
    "Bas droite",
)
# Les expressions sont aussi les clés de l'aperçu. On n'interprète jamais le texte de l'utilisateur.
DATA = {
    "Processeur": "${cpu}",
    "Mémoire vive": "${memperc}",
    "Disque /": "${fs_used_perc /}",
    "Échange": "${swapperc}",
    "Batterie": "${battery_percent BAT0}",
    "Mémoire utilisée": "${mem}",
    "Mémoire totale": "${memmax}",
    "Disque libre": "${fs_free /}",
    "Fréquence CPU": "${freq_g}",
    "Charge (1 min)": "${loadavg 1}",
    "Processus": "${processes}",
    "Téléchargement": "${downspeedf eth0}",
    "Envoi": "${upspeedf eth0}",
    "Adresse IP": "${addr eth0}",
    "Heure": "${time %H:%M}",
    "Heure avec secondes": "${time %H:%M:%S}",
    "Date": "${time %A %d %B}",
    "Durée de marche": "${uptime_short}",
    "Nom de la machine": "${nodename}",
    "Noyau": "${kernel}",
    "Système": "${sysname}",
    "Jour": "${time %d}",
    "Secondes": "${time %S}",
}
LABELS = dict(
    dial="Jauge",
    text="Texte",
    ring="Anneau",
    bar="Barre",
    plot="Courbe",
    clock="Cadran",
    rect="Rectangle",
    ellipse="Ellipse",
    line="Trait",
    arc="Arc",
    polygon="Polygone",
    star="Étoile",
    path="Tracé libre",
    image="Image",
)
METERS = ("ring", "bar", "plot", "dial")
STATIC = ("rect", "ellipse", "line", "arc", "polygon", "star", "path", "image")
VECTOR = STATIC[:-1]
EFFECTS = {
    "none": "Forme fixe",
    "trace": "Tracé lumineux",
    "orbit": "Satellite",
    "ticks": "Graduations",
    "wave": "Historique",
    "water": "Niveau liquide",
    "bloom": "Rosace",
}
MOTION = dict(effect="none", minimum=0, reverse=False, steps=48, amplitude=14, twist=0, glow=6)
LIBRARY = {
    "Formes réactives": [
        ("trace", "Sillage"),
        ("orbit", "Satellite"),
        ("ticks", "Segments"),
        ("wave", "Onde"),
        ("water", "Marée"),
        ("bloom", "Rosace"),
    ],
    "Données": [
        ("dial", "Jauge"),
        ("ring", "Anneau"),
        ("bar", "Barre"),
        ("plot", "Courbe"),
        ("value", "Valeur"),
        ("time", "Heure"),
        ("date", "Date"),
        ("clock", "Cadran"),
        ("text", "Texte"),
        ("day", "Jour"),
    ],
    "Formes": [(k, LABELS[k]) for k in STATIC],
    "Modules": [("gauges", "Ressources"), ("network", "Réseau"), ("calendar", "Calendrier"), ("ram", "Mémoire")],
}
MAX_FILE = 24 * 1024 * 1024


def layer(kind, x=0, y=0, w=160, h=48, **kw):
    d = dict(
        kind=kind,
        name=LABELS[kind],
        x=x,
        y=y,
        w=w,
        h=h,
        locked=False,
        visible=True,
        color=PURPLE,
        second=MINT,
        rail=RAIL,
        gradient=False,
        opacity=100,
        rotation=0,
        stroke=6,
        radius=14,
        filled=True,
        sides=5,
        start=135,
        sweep=270,
        points=[],
        smooth=False,
        align="left",
        font="Sans",
        size=18,
        bold=False,
        text="",
        value="${cpu}",
        slot=-1,
        caption="CPU",
        unit="%",
        rounded=True,
        back=40,
        low=40,
        mid=60,
        high=80,
        critical=29,
        reserve=39,
        enough=50,
        low_color="FFD052",
        mid_color="FF922B",
        maximum=100,
        alarm=90,
        alert="FF785E",
        threshold=False,
        png="",
        **MOTION,
    )
    d.update(kw)
    return d


def text(s, x, y, w, h, size=16, color=WHITE, bold=False, align="left", name=None):
    return layer(
        "text",
        x,
        y,
        w,
        h,
        text=s,
        size=size,
        color=color,
        bold=bold,
        align=align,
        name=name or (s if "$" not in s else "Valeur"),
    )


def blank(title="Sans titre", w=400, h=560, lua=True):
    return dict(
        version=1,
        title=title,
        width=w,
        height=h,
        lua=lua,
        gap_x=32,
        gap_y=48,
        anchor="top_right",
        interval=1.0,
        items=[],
        source="",
        scripts={},
        linked="",
        note="",
    )


def module(key):
    if key in EFFECTS and key != "none":
        from .scenes import motif

        return [motif(key)]
    if key == "dial":
        return [layer("dial", w=104, h=104, start=-140, sweep=280, size=22, stroke=8)]
    if key == "day":
        return [text(DATA["Jour"], 0, 0, 72, 50, 36, WHITE, True, "center", "Jour")]
    if key == "gauges":
        a = []
        for i, (caption, expr, color) in enumerate(
            zip(("CPU", "RAM", "DISQUE"), list(DATA.values()), (PURPLE, MINT, PINK))
        ):
            x = i * 118
            a.extend(
                [
                    layer("ring", x, 0, 100, 100, name=caption, color=color, value=expr, stroke=8),
                    text(expr + "%", x, 22, 100, 40, 23, WHITE, True, "center", caption + " · valeur"),
                    text(caption, x, 64, 100, 20, 10, MUTED, True, "center"),
                ]
            )
        return a
    if key == "network":
        return [
            text("RÉCEPTION", 0, 0, 140, 24, 11, MINT, True),
            text("${downspeedf eth0} Kio/s", 135, 0, 200, 24, 14, WHITE, True, "right", "Débit"),
            layer("plot", 0, 30, 336, 66, color=MINT, value=DATA["Téléchargement"], maximum=1024, stroke=2),
        ]
    if key == "calendar":
        return [
            text(DATA["Heure"], 0, 0, 324, 76, 64, WHITE, True, name="Horloge"),
            text(DATA["Date"], 3, 80, 320, 27, 18, MUTED, name="Date"),
        ]
    if key == "ram":
        return [
            text("Mémoire vive", 0, 0, 160, 24, 15, WHITE, True),
            text("${mem} / ${memmax}", 142, 0, 194, 24, 13, MUTED, False, "right", "Mémoire"),
            layer("bar", 0, 34, 336, 9, value=DATA["Mémoire vive"], color=MINT),
        ]
    if key in ("text", "time", "date", "value"):
        s, size, w = dict(
            time=(DATA["Heure"], 48, 230),
            date=(DATA["Date"], 20, 290),
            text=("Mon texte", 20, 176),
            value=("${cpu}%", 28, 120),
        )[key]
        return [
            text(
                s,
                0,
                0,
                w,
                size + 12,
                size,
                bold=key in ("time", "value"),
                name=dict(time="Heure", date="Date", text="Texte", value="Processeur")[key],
            )
        ]
    w, h = dict(bar=(240, 14), line=(170, 12), plot=(260, 82), rect=(168, 92)).get(key, (124, 124))
    return [layer(key, 0, 0, w, h, stroke=3 if key in ("line", "plot", "clock") else 8)]


def offset(items, x, y):
    for o in items:
        o["x"] += x
        o["y"] += y
    return items


def template(key):
    if key in ("pulsar", "lagoon", "dahlia"):
        from .scenes import scene

        return scene(key)
    if key == "blank":
        return blank()
    if key == "dials":
        p = blank("Constellation", 348, 242)
        for i, (name, value, color) in enumerate(
            zip(
                ("CPU", "RAM", "SSD", "SWAP", "BAT", "SEC"),
                [*list(DATA.values())[:5], DATA["Secondes"]],
                [PURPLE, MINT, PINK] * 2,
            )
        ):
            p["items"].append(
                layer(
                    "dial",
                    24 + i % 3 * 108,
                    24 + i // 3 * 110,
                    84,
                    84,
                    name=name,
                    value=value,
                    caption=name,
                    start=-140,
                    sweep=280,
                    color=color,
                    size=17,
                    maximum=60 if name == "SEC" else 100,
                    unit=" s" if name == "SEC" else "%",
                )
            )
        return p
    if key == "native":
        p = blank("Tempo", 360, 244, False)
        p["items"] = [
            layer("rect", 0, 0, 360, 244, color=INK, opacity=92, radius=24),
            text("${time %H:%M:%S}", 24, 20, 320, 60, 48, WHITE, True, name="Heure"),
            text(DATA["Date"], 26, 82, 310, 25, 16, PURPLE, name="Date"),
        ]
        for i, (name, value, color) in enumerate(zip(("CPU", "RAM"), DATA.values(), (PURPLE, MINT))):
            y = 124 + i * 53
            p["items"] += [
                text(name + "    " + value + "%", 26, y, 305, 22, 14, WHITE, True, name=name),
                layer("bar", 26, y + 26, 306, 9, value=value, color=color),
            ]
        return p
    if key == "clock":
        p = blank("Équinoxe", 330, 388)
        p["items"] = [
            layer("ellipse", 10, 10, 310, 310, color=INK, opacity=94),
            layer("arc", 22, 22, 286, 286, color=PURPLE, gradient=True, start=-90, sweep=360, stroke=4),
            layer("clock", 38, 38, 254, 254, color=WHITE, second=MINT, stroke=4),
            text(DATA["Date"], 0, 336, 330, 36, 20, WHITE, True, "center", "Date"),
        ]
        return p
    if key == "wide":
        p = blank("Sillage", 690, 184)
        p["items"] = [layer("rect", 0, 0, 690, 184, radius=28, color="181930", second="292545", gradient=True)]
        p["items"] += offset(module("calendar"), 36, 35) + offset(module("gauges"), 320, 43)
        return p
    p = blank("Orbite", 400, 536)
    p["items"] = [
        layer(
            "rect",
            0,
            0,
            400,
            536,
            name="Fond",
            locked=True,
            radius=30,
            color="26243F",
            second="111222",
            gradient=True,
        ),
        layer("ellipse", 30, 32, 8, 8, name="Témoin", color=MINT),
        text("S Y S T È M E", 48, 24, 164, 24, 11, MINT, True),
        text("${nodename}", 216, 24, 154, 24, 12, MUTED, False, "right", "Machine"),
        text(DATA["Heure"], 26, 50, 328, 82, 70, WHITE, True, name="Heure"),
        text(DATA["Date"], 32, 133, 330, 24, 17, MUTED, name="Date"),
        layer("line", 32, 181, 336, 2, color="464461", stroke=1),
    ]
    p["items"] += offset(module("gauges"), 32, 205)
    p["items"] += offset(module("ram"), 32, 334)
    p["items"] += offset(module("network"), 32, 410)
    return p


def pattern(items, title):
    """Un motif est aussi un petit projet autonome, avec son propre repère."""
    if not items:
        raise ValueError("Aucun calque sélectionné")
    x, y, r, b = bounds(items)
    if r - x > 4096 or b - y > 4096:
        raise ValueError("Le motif dépasse 4 096 px")
    p = blank(title, max(48, r - x), max(48, b - y))
    p["items"] = offset(copy.deepcopy(items), (p["width"] - r + x) // 2 - x, (p["height"] - b + y) // 2 - y)
    for item in p["items"]:
        item.update(locked=False, visible=True, slot=-1)
    return p


def check_png(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        raise ValueError("Image PNG attendue")
    w, h = struct.unpack(">II", data[16:24])
    if not (0 < w <= 8192 and 0 < h <= 8192 and w * h <= 16777216):
        raise ValueError("Image trop grande ou invalide")
    return w, h


def upgrade(p):
    """Les projets de la première version ont des formes fixes, sans réglages de mouvement."""
    if isinstance(p, dict) and p.get("version") == 1 and isinstance(p.get("items"), list):
        for item in p["items"]:
            if isinstance(item, dict) and not MOTION.keys() & item.keys():
                item.update(MOTION)
    return p


def validate(p):
    def need(cond):
        if not cond:
            raise ValueError("Projet Monconky incomplet ou valeur hors limites")

    def fields(d, pattern):
        need(isinstance(d, dict) and d.keys() == pattern.keys())
        for k, v in pattern.items():
            n = d[k]
            if type(v) in (int, float):
                need(type(n) in (int, float) and -1000000 <= n <= 1000000000 and math.isfinite(n))
            else:
                need(isinstance(n, type(v)))
                if isinstance(n, str):
                    need("\0" not in n)

    fields(p, blank())
    need(len(p["scripts"]) <= 64)
    need(p["version"] == 1 and p["anchor"] in FACES and len(p["items"]) <= 512)
    need(0.1 <= p["interval"] <= 3600 and len(p["title"]) <= 100)
    for k in ("width", "height", "gap_x", "gap_y"):
        need(type(p[k]) is int and (48 if k in ("width", "height") else 0) <= p[k] <= 4096)
    need(not p["linked"] or p["linked"] in p["scripts"])
    for k, v in p["scripts"].items():
        need(re.fullmatch(r"[\w.-]+\.lua", k) and isinstance(v, str) and "\0" not in v)
    for o in p["items"]:
        fields(o, layer("text"))
        need(o["effect"] in EFFECTS and (o["effect"] == "none" or o["kind"] in VECTOR))
        need(o["effect"] != "water" or (o["kind"] != "line" and (o["kind"] != "path" or len(o["points"]) >= 3)))
        need(type(o["steps"]) is int and 2 <= o["steps"] <= 240)
        need(0 <= o["amplitude"] <= 400 and -180 <= o["twist"] <= 180 and 0 <= o["glow"] <= 40)
        need(o["effect"] == "none" or o["minimum"] < o["maximum"])
        need(o["kind"] in LABELS and o["align"] in ("left", "center", "right"))
        need(0 <= o["opacity"] <= 100 and o["maximum"] >= 1 and 3 <= o["sides"] <= 32)
        need(0 < o["stroke"] <= 400 and 0 <= o["radius"] <= 2048 and 2 <= o["size"] <= 600)
        need(-180 <= o["rotation"] <= 180 and abs(o["sweep"]) <= 360 and abs(o["start"]) <= 360)
        need(len(o["name"]) <= 128 and len(o["text"]) <= 4096 and len(o["value"]) <= 512)
        need(re.fullmatch(r"[\w .+-]{1,100}", o["font"]))
        need(
            type(o["slot"]) is int
            and o["slot"] >= -1
            and 0 <= o["back"] <= 100
            and len(o["caption"]) <= 64
            and len(o["unit"]) <= 16
        )
        for key in ("color", "second", "rail", "alert", "low_color", "mid_color"):
            need(re.fullmatch("[0-9A-Fa-f]{6}", o[key]))
        for key in ("x", "y", "w", "h", "sides", "size"):
            need(type(o[key]) is int and (-8192 <= o[key] <= 8192 if key in ("x", "y") else 1 <= o[key] <= 8192))
        if o["kind"] == "image":
            check_png(base64.b64decode(o["png"], validate=True))
        if o["kind"] == "path":
            need(2 <= len(o["points"]) <= 512)
            for pt in o["points"]:
                need(
                    isinstance(pt, list)
                    and len(pt) == 2
                    and all(type(v) in (int, float) and 0 <= v <= 1 for v in pt)
                )
    return p


def encode(p):
    raw = json.dumps(validate(p), ensure_ascii=False, indent=2, allow_nan=False)
    if len(raw.encode()) > MAX_FILE:
        raise ValueError("Projet trop grand (24 Mio maximum)")
    return raw


def bounds(items):
    return (
        min(o["x"] for o in items),
        min(o["y"] for o in items),
        max(o["x"] + o["w"] for o in items),
        max(o["y"] + o["h"] for o in items),
    )


class History:
    """Instantanés de modèles seulement. Les chaînes d'images et de sources restent partagées."""

    def __init__(self, p):
        self.p = p
        self.undo, self.redo = [], []
        self.merge = None
        self.saved = copy.deepcopy(p)

    def push(self, before, key=None):
        if self.p == before:
            return False
        now = time.monotonic()
        if not key or not self.merge or key != self.merge[0] or now - self.merge[1] > 0.8:
            self.undo.append(before)
            del self.undo[:-80]
        self.merge = (key, now)
        self.redo.clear()
        return True

    def travel(self, forward=False):
        a, b = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if a:
            b.append(self.p)
            self.p = a.pop()
            self.merge = None
