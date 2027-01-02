"""Propriétés de la surface et des calques, exprimées dans les unités du fichier final."""

import copy
import re

from gi.repository import Gdk, GLib, Gtk

from . import document as doc
from .render import paint
from .widgets import box, button, clear, dropdown, ell, row, title


class Inspector(Gtk.Box):
    def __init__(self, editor):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=9,
            margin_top=16,
            margin_bottom=18,
            margin_start=15,
            margin_end=15,
        )
        self.ed = editor
        self.building = False

    def change(self, key, value, refresh=False):
        if self.building:
            return
        before = copy.deepcopy(self.ed.p)
        if self.obj.get("effect", "none") != "none":
            if key == "minimum":
                value = min(value, self.obj["maximum"] - 1)
            elif key == "maximum":
                value = max(value, self.obj["minimum"] + 1)
        if key == "effect" and value != "none" and self.obj["minimum"] >= self.obj["maximum"]:
            self.obj["minimum"] = 0
        if self.obj.get("kind") == "dial":
            o = self.obj
            if key == "cx":
                key, value = "x", round(value - o["w"] / 2)
            elif key == "cy":
                key, value = "y", round(value - o["h"] / 2)
            elif key == "r":
                o["x"] += round(o["w"] / 2) - value
                o["y"] += round(o["h"] / 2) - value
                key, value = "w", value * 2
                o["h"] = value
            elif key == "end":
                key, value = "sweep", min(360, max(-360, value - o["start"]))
            elif key == "start":
                o["sweep"] = min(360, max(-360, o["start"] + o["sweep"] - value))
            elif key == "value" and value.endswith("}"):
                refresh = value.startswith("${battery_percent") != self.battery
        self.obj[key] = value
        self.ed.changed(before, (tuple(self.ed.ids), key), rebuild=False)
        if refresh:
            GLib.idle_add(self.ed.refresh)

    def toggle(self, name, key, refresh=False):
        s = Gtk.Switch(active=self.obj[key], valign=Gtk.Align.CENTER)
        s.connect("notify::active", lambda *_: self.change(key, s.get_active(), refresh))
        self.append(row(ell(name), s))

    def pair(self, *pairs):
        b = box(homogeneous=True)
        for label, key, low, high in pairs:
            s = Gtk.SpinButton.new_with_range(low, high, 0.1 if key == "interval" else 1)
            s.set_width_chars(3)
            s.set_hexpand(True)
            o = self.obj
            virtual = (
                dict(
                    cx=o["x"] + o["w"] / 2,
                    cy=o["y"] + o["h"] / 2,
                    r=min(o["w"], o["h"]) / 2,
                    end=o["start"] + o["sweep"],
                )
                if o.get("kind") == "dial"
                else {}
            )
            s.set_value(virtual[key] if key in virtual else o[key])

            def commit(w, k=key):
                requested = round(w.get_value(), 1) if k == "interval" else w.get_value_as_int()
                self.change(k, requested)
                if not self.building and k in ("minimum", "maximum") and self.obj.get(k, requested) != requested:
                    w.set_value(self.obj[k])

            s.connect(
                "value-changed",
                commit,
            )
            b.append(row(title(label), s, space=3, css_classes=["field"]))
        self.append(b)

    def entry(self, key, ghost="", limit=100):
        e = Gtk.Entry(text=self.obj[key], placeholder_text=ghost, max_length=limit, hexpand=True)
        e.connect("changed", lambda w: self.change(key, w.get_text()))
        self.append(e)
        return e

    def heading(self, text):
        self.append(title(text, "mini"))

    def palette(self, name, key):
        e = Gtk.Entry(width_chars=7, max_length=7, text="#" + self.obj[key], xalign=0.5)
        rgba = Gdk.RGBA()
        rgba.parse(e.get_text())
        chooser = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False, title=name), rgba=rgba)

        def typed(w):
            value = w.get_text().strip().lstrip("#").upper()
            if re.fullmatch(r"[A-F0-9]{6}", value):
                self.change(key, value)
                if value != code():
                    rgba.parse("#" + value)
                    chooser.set_rgba(rgba)

        def code():
            c = chooser.get_rgba()
            return "%02X%02X%02X" % tuple(round(255 * x) for x in (c.red, c.green, c.blue))

        e.connect("changed", typed)
        chooser.connect("notify::rgba", lambda *_: e.set_text("#" + code()) if code() != self.obj[key] else None)
        self.append(row(ell(name), e, chooser))
        if key == "color":
            colors = box(homogeneous=True, space=4)
            for color in ("FFFFFF", "AAA6C5", "37344F", "AC90FF", "70ABFF", "61E0CB", "FFC778", "FF93BA"):
                dot = Gtk.DrawingArea(content_width=20, content_height=20)

                def circle(_, cr, w, h, color=color):
                    paint(cr, color)
                    cr.arc(w / 2, h / 2, min(w, h) / 2 - 2, 0, 6.29)
                    cr.fill()

                dot.set_draw_func(circle)
                b = button(None, "#" + color, lambda c=color: e.set_text("#" + c), style="swatch")
                b.set_child(dot)
                colors.append(b)
            self.append(colors)

    def render(self):
        self.building = True
        clear(self)
        self.obj = self.ed.selected[0] if self.ed.selected else self.ed.p
        if not self.ed.selected:
            self.surface()
        elif len(self.ed.ids) > 1:
            self.append(title(f"{len(self.ed.ids)} calques", "section"))
            self.alignment()
            self.append(
                title("Déplace ou redimensionne la sélection en bloc. Maj garde les proportions.", "tip", wrap=True)
            )
        else:
            self.layer()
        self.building = False

    def alignment(self):
        self.heading("ALIGNEMENT")
        for names, actions in [
            (("Gauche", "Centre", "Droite"), ("left", "center", "right")),
            (("Haut", "Milieu", "Bas"), ("top", "middle", "bottom")),
        ]:
            self.append(
                row(
                    *(
                        button(None, label, lambda a=action: self.ed.align(a), style="")
                        for label, action in zip(names, actions)
                    ),
                    homogeneous=True,
                    space=4,
                )
            )
        if len(self.ed.ids) > 2:
            self.append(
                row(
                    button(None, "Espacer en X", lambda: self.ed.align("x"), style=""),
                    button(None, "Espacer en Y", lambda: self.ed.align("y"), style=""),
                    homogeneous=True,
                )
            )

    def surface(self):
        p = self.obj
        self.append(title("Surface", "section"))
        self.entry("title", "Nom du projet")
        self.pair(("L", "width", 48, 4096), ("H", "height", 48, 4096))
        self.heading("RENDU")
        self.append(
            dropdown(
                ["Lua · Cairo", "Natif · sans script"],
                "Lua · Cairo" if p["lua"] else "Natif · sans script",
                lambda s: self.change("lua", s.startswith("Lua"), True),
            )
        )
        if not p["lua"]:
            self.append(
                title(
                    "Les décors fixes forment le fond PNG. Les textes, barres et courbes utilisent le rendu de Conky.",
                    "subtle",
                    wrap=True,
                )
            )
        self.heading("SUR LE BUREAU")
        self.append(
            dropdown(
                doc.ANCHORS,
                doc.ANCHORS[doc.FACES.index(p["anchor"])],
                lambda s: self.change("anchor", doc.FACES[doc.ANCHORS.index(s)]),
            )
        )
        self.pair(("X", "gap_x", 0, 4096), ("Y", "gap_y", 0, 4096))
        self.pair(("Intervalle (s)", "interval", 0.1, 3600))
        self.heading("REPÈRES")
        step = Gtk.SpinButton.new_with_range(2, 100, 1)
        step.set_value(self.ed.canvas.step)
        step.connect("value-changed", self.ed.grid_step)
        self.append(row(ell("Pas de grille"), step))
        if p["source"]:
            self.append(title(p["note"], "notice", wrap=True))
            self.append(
                button("document-edit-symbolic", "Sources", self.ed.source_dialog, "Modifier les sources", "")
            )
            if p["linked"]:
                self.append(
                    button(
                        "edit-unlink-symbolic",
                        "Créer à partir des jauges",
                        self.ed.detach,
                        "Détacher les jauges",
                        "",
                    )
                )
        self.heading("PALETTE DU PROJET")
        self.append(title("Recolore les indicateurs et les formes en conservant les alertes.", "subtle", wrap=True))
        for name, colors in [
            ("Aurore", (doc.PURPLE, doc.MINT, doc.PINK)),
            ("Lagune", ("43C5FF", "4DE5CA", "96B2FF")),
            ("Pivoine", ("FF95C3", "BB94FF", "FCAC78")),
        ]:
            b = button(None, name, lambda c=colors: self.ed.tint(c), style="")
            swatches = Gtk.DrawingArea(content_width=72, content_height=20)

            def dots(_, cr, w, h, colors=colors):
                for i, code in enumerate(colors):
                    paint(cr, code)
                    cr.arc(12 + 24 * i, h / 2, 7, 0, 6.29)
                    cr.fill()

            swatches.set_draw_func(dots)
            b.set_child(row(ell(name), swatches))
            self.append(b)

    def binding(self, key):
        o = self.obj
        options = dict(doc.DATA)
        # Les noms sont ceux de la machine, sans modifier la formule d'un fichier importé.
        for variable in self.ed.sensors.values:
            for prefix, caption in (
                ("downspeedf ", "Réception"),
                ("upspeedf ", "Envoi"),
                ("battery_percent ", "Batterie"),
                ("cpu cpu", "Processeur"),
            ):
                if variable.startswith(prefix):
                    arg = variable[len(prefix) :]
                    options[caption + " · " + arg] = "${" + variable + "}"
        if key == "value":
            options = {
                name: expr
                for name, expr in options.items()
                if expr.split()[0].rstrip("}")
                in (
                    "${cpu",
                    "${memperc",
                    "${swapperc",
                    "${freq_g",
                    "${fs_used_perc",
                    "${battery_percent",
                    "${loadavg",
                    "${processes",
                    "${downspeedf",
                    "${upspeedf",
                )
                or expr in ("${time %S}", "${time %d}")
            }
        labels = ["Personnalisé", *options]
        initial = next((name for name, expr in options.items() if expr == o[key]), labels[0])
        entry = self.entry(key, "Expression Conky ou texte", 4096 if key == "text" else 512)

        def use(name):
            if name in options:
                entry.set_text(options[name])
            entry.grab_focus()

        select = dropdown(labels, initial, use)
        self.insert_child_after(select, entry.get_prev_sibling())
        self.append(
            title(
                "Ex. CPU  ${cpu}%   ·   ${time %H:%M}"
                if key == "text"
                else "Variable numérique, par ex. ${cpu cpu1}. Remplace eth0 par ton interface réseau.",
                "subtle",
                wrap=True,
            )
        )
        if key == "text":

            def add(name):
                if name in options:
                    entry.set_text(entry.get_text() + options[name])

            self.append(dropdown(["Ajouter une donnée…", *options], "Ajouter une donnée…", add))

    def instrument(self):
        o = self.obj
        self.battery = o["value"].startswith("${battery_percent")
        if self.ed.p["linked"]:
            self.append(title("Jauge liée au script · les fonctions Lua restent intactes.", "tip", wrap=True))
        self.heading("CENTRE ET RAYON")
        self.pair(("X", "cx", -4096, 4096), ("Y", "cy", -4096, 4096))
        self.pair(("R", "r", 1, 2048), ("Trait", "stroke", 1, 400))
        self.pair(("De °", "start", -360, 360), ("À °", "end", -360, 360))
        self.toggle("Bouts arrondis", "rounded")
        self.heading("DONNÉE")
        self.binding("value")
        self.pair(("Maximum", "maximum", 1, 1000000000))
        self.heading("LIBELLÉ OU ICÔNE")
        self.entry("caption", "Texte ou symbole", 64)
        linked = self.ed.p["linked"]
        if not linked or "mc_size" in self.ed.p["scripts"][linked]:
            self.entry("unit", "Unité après la valeur", 16)
            self.pair(("Corps (px)", "size", 2, 600))
            self.font(o)
        elif o["font"] not in [f.get_name() for f in self.get_pango_context().list_families()]:
            self.append(
                title("Police absente ici · " + o["font"] + ". Les symboles sont conservés.", "notice", wrap=True)
            )
        self.heading("COULEURS ET OPACITÉS")
        battery = o["value"].startswith("${battery_percent")
        if battery and self.ed.p["linked"]:
            self.append(
                title(
                    "Le script peut imposer ses couleurs de batterie dans les fonctions de dessin.",
                    "notice",
                    wrap=True,
                )
            )
        self.palette("Valeur", "color")
        self.palette("Piste", "rail")
        self.pair(("Val. %", "opacity", 0, 100), ("Fond %", "back", 0, 100))
        self.heading("SEUILS DE BATTERIE" if battery else "SEUILS DE COULEUR")
        levels = (
            [
                ("Critique ≤", "critical", "alert"),
                ("Faible ≤", "reserve", "mid_color"),
                ("Moyenne <", "enough", "low_color"),
            ]
            if battery
            else [("Bas ≥", "low", "low_color"), ("Moyen ≥", "mid", "mid_color"), ("Haut ≥", "high", "alert")]
        )
        for name, key, color in levels:
            self.pair((name, key, 0, 1000000))
            if not (battery and self.ed.p["linked"]):
                self.palette("Couleur", color)
        self.alignment()

    def font(self, o):
        fonts = sorted(
            {f.get_name() for f in self.get_pango_context().list_families()} | {o["font"], "Sans", "Monospace"}
        )
        self.append(
            dropdown(
                [f for f in fonts if re.fullmatch(r"[\w .+-]{1,100}", f)],
                o["font"],
                lambda v: self.change("font", v),
            )
        )

    def effect(self, o):
        labels = {label: key for key, label in doc.EFFECTS.items()}
        k = o["effect"]
        if o["kind"] == "line" or (o["kind"] == "path" and len(o["points"]) < 3):
            labels.pop(doc.EFFECTS["water"])
        self.heading("RÉACTION AUX DONNÉES")
        self.append(dropdown(labels, doc.EFFECTS[k], lambda name: self.change("effect", labels[name], True)))
        if k == "none":
            return
        tips = {
            "bloom": "Ton motif se répète autour du centre. La mesure règle l’ouverture des pétales.",
            "wave": "Chaque trait représente un relevé. Les nouveaux arrivent à la fin du tracé.",
            "ticks": "La valeur allume les graduations le long du contour.",
            "trace": "La valeur détermine la longueur du trait lumineux.",
            "orbit": "Le point parcourt la forme, du début à la fin.",
            "water": "Le niveau monte avec la mesure. La forme délimite le liquide.",
        }
        self.append(title(tips[k], "subtle", wrap=True))
        self.binding("value")
        self.pair(("Min.", "minimum", -1000000, 999999999), ("Max.", "maximum", 1, 1000000000))
        self.toggle("Inverser la progression", "reverse")
        if k in ("bloom", "ticks", "wave"):
            self.pair(("Nombre", "steps", 2, 240), ("Largeur" if k == "bloom" else "Hauteur", "amplitude", 0, 400))
            if k == "bloom":
                self.pair(("Inclinaison °", "twist", -180, 180))
        elif k in ("trace", "orbit"):
            self.pair(("Point", "amplitude", 0, 400), ("Halo", "glow", 0, 40))
        else:
            self.pair(("Amplitude", "amplitude", 0, 400))
        if k != "bloom":
            self.pair(("Opacité de piste (%)", "back", 0, 100))
        self.toggle("Alerte au seuil", "threshold", True)
        if o["threshold"]:
            self.pair(("Seuil (%)", "alarm", 0, 100))
            self.palette("Alerte", "alert")

    def layer(self):
        o = self.obj
        k = o["kind"]
        self.append(
            row(
                ell(doc.LABELS[k], "section"),
                button("edit-copy-symbolic", "Dupliquer · Ctrl+D", self.ed.duplicate),
                button("user-trash-symbolic", "Supprimer · Suppr", self.ed.delete),
            )
        )
        self.entry("name", "Nom du calque", 128)
        if k == "dial":
            self.instrument()
            return
        if k in doc.VECTOR:
            self.effect(o)
        self.heading("POSITION ET TAILLE")
        self.pair(("X", "x", -8192, 8192), ("Y", "y", -8192, 8192))
        self.pair(("L", "w", 1, 8192), ("H", "h", 1, 8192))
        if k in doc.METERS:
            self.heading("DONNÉE")
            self.binding("value")
            self.pair(("Maximum", "maximum", 1, 1000000000))
            self.toggle("Alerte au seuil", "threshold", True)
            if o["threshold"]:
                self.pair(("Seuil (%)", "alarm", 0, 100))
                self.palette("Alerte", "alert")
        if k == "text":
            self.heading("CONTENU")
            self.binding("text")
            self.heading("TYPOGRAPHIE")
            self.font(o)
            self.pair(("Corps (px)", "size", 2, 600))
            self.toggle("Gras", "bold")
            aligns = {"Gauche": "left", "Centré": "center", "Droite": "right"}
            self.append(
                dropdown(
                    aligns,
                    next(k for k, v in aligns.items() if v == o["align"]),
                    lambda v: self.change("align", aligns[v]),
                )
            )
        self.heading("APPARENCE")
        if not self.ed.p["lua"] and k not in doc.STATIC:
            self.append(
                title(
                    "En natif, Conky choisit le style des jauges. Opacité, rotation et dégradés des textes ou jauges nécessitent Lua.",
                    "subtle",
                    wrap=True,
                )
            )
        if k != "image":
            self.palette("Couleur", "color")
            if k in ("ring", "bar") or o["effect"] not in ("none", "bloom"):
                self.palette("Piste", "rail")
            if k != "clock":
                self.toggle("Dégradé", "gradient", True)
            if k == "clock" or o["gradient"] or k == "plot":
                self.palette("Seconde", "second")
        self.pair(("Angle °", "rotation", -180, 180), ("α %", "opacity", 0, 100))
        if k == "path":
            self.toggle("Lisser les courbes", "smooth")
            n = Gtk.Switch(active=self.ed.canvas.nodes, valign=Gtk.Align.CENTER)

            def edit_points(*_):
                self.ed.canvas.nodes = n.get_active()
                self.ed.canvas.queue_draw()

            n.connect("notify::active", edit_points)
            self.append(row(ell("Modifier les sommets"), n))
        if k in ("rect", "ellipse", "star", "polygon", "path"):
            self.toggle("Forme pleine", "filled", True)
        if (
            k in ("line", "ring", "arc", "clock", "plot")
            or not o["filled"]
            or o["effect"] in ("trace", "orbit", "wave", "ticks")
        ):
            self.pair(("Trait (px)", "stroke", 1, 400))
        if k in ("rect", "bar"):
            self.pair(("Arrondi", "radius", 0, 2048))
        if k in ("ring", "arc"):
            self.pair(("Départ", "start", -360, 360), ("Arc", "sweep", -360, 360))
        if k in ("polygon", "star"):
            self.pair(("Sommets", "sides", 3, 32))
        self.alignment()
