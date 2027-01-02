"""Fenêtre de l'atelier. Une session, un projet et un historique indépendants des humeurs."""

import copy

from gi.repository import Adw, Gdk, GLib, Gtk

from . import document as doc
from . import storage
from .canvas import Canvas
from .dialogs import Dialogs
from .inspector import Inspector
from .render import Demo, Sensors, draw
from .widgets import CSS, box, button, clear, ell, row, scroll, tile, title


class Studio(Adw.ApplicationWindow, Dialogs):
    def __init__(self, app):
        super().__init__(application=app, title="Atelier · Monconky", default_width=1290, default_height=850)
        self.add_css_class("mc")
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(self.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hist = doc.History(doc.template("orbit"))
        self.ids, self.clip = [], []
        self.path = self.popover = None
        self.allow_close = False
        self.data = Demo()
        self.sensors = Sensors()
        self.canvas = Canvas(self)
        self.inspector = Inspector(self)
        self.layers = box(True, 3)
        self.overlay = Adw.ToastOverlay()
        self.set_content(self.overlay)
        shell = Adw.ToolbarView()
        self.overlay.set_child(shell)
        shell.add_top_bar(self.header())
        self.sidebar = self.library()
        self.sidebar.set_hexpand(False)
        self.inscroll = scroll(self.inspector)
        self.right = box(True, 0, width_request=287, css_classes=["side"])
        self.right.append(self.inscroll)
        self.right.set_hexpand(False)
        center = box(True, 0, hexpand=True)
        center.append(self.tools())
        center.append(self.canvas)
        self.info = ell("", "subtle")
        self.count = title("", "subtle")
        center.append(row(self.info, self.count, css_classes=["foot"]))
        shell.set_content(
            row(
                self.sidebar,
                Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
                center,
                Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
                self.right,
                space=0,
            )
        )
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key)
        self.add_controller(keys)
        self.tick = GLib.timeout_add(1000, self.update)
        self.connect("close-request", self.close_request)
        self.refresh()
        self.canvas.grab_focus()

    @property
    def p(self):
        return self.hist.p

    @property
    def items(self):
        return self.p["items"]

    @property
    def selected(self):
        return [self.items[i] for i in self.ids]

    def toast(self, text):
        t = Adw.Toast(title=str(text), timeout=4)
        t.set_use_markup(False)
        self.overlay.add_toast(t)

    def update(self):
        if self.get_mapped() and self.data is self.sensors:
            self.data.sample()
            self.canvas.queue_draw()
        return True

    def header(self):
        head = Adw.HeaderBar()
        head.add_css_class("flat")
        head.pack_start(title("  Monconky", "logo"))
        head.pack_start(title("ATELIER", "mode"))
        head.pack_start(button("document-new-symbolic", "Nouveau ou modèle · Ctrl+N", self.templates, "Modèles"))
        head.pack_start(button("document-open-symbolic", "Ouvrir · Ctrl+O", self.open_dialog))
        head.pack_start(button("document-save-symbolic", "Enregistrer le projet · Ctrl+S", self.save_dialog))
        self.name = title("", "title")
        head.set_title_widget(self.name)
        head.pack_end(
            button("document-send-symbolic", "Exporter une copie", self.export_dialog, "Exporter", "export")
        )
        head.pack_end(button("media-playback-start-symbolic", "Tester dans un vrai Conky", self.preview, "Essayer"))
        head.pack_end(
            button("text-x-generic-symbolic", "Voir le code ou modifier les sources", self.source_dialog, "Sources")
        )
        head.pack_end(button("help-about-symbolic", "Aide et raccourcis", self.help))
        return head

    def tools(self):
        self.undo = button("edit-undo-symbolic", "Annuler · Ctrl+Z", self.travel)
        self.redo = button("edit-redo-symbolic", "Rétablir · Ctrl+Maj+Z", lambda: self.travel(True))

        def toggle(icon, hint, active, fn):
            b = Gtk.ToggleButton(icon_name=icon, active=active, tooltip_text=hint, css_classes=["flat"])
            b.connect("toggled", lambda w: fn(w.get_active()))
            return b

        def display(key, active):
            setattr(self.canvas, key, active)
            self.canvas.queue_draw()

        def live(on):
            self.data = self.sensors if on else Demo()
            self.live.set_label("Direct" if on else "Démo")
            self.canvas.queue_draw()

        self.live = Gtk.ToggleButton(
            label="Démo", tooltip_text="Alterner valeurs d’exemple et mesures locales", css_classes=["flat"]
        )
        self.live.connect("toggled", lambda w: live(w.get_active()))
        self.mode = button(None, "Surface, format et emplacement", lambda: self.select([]), "Lua", "mode")
        self.zoomlabel = button(None, "Ajuster à la fenêtre · 0", lambda: self.canvas.magnify(0), "Ajuster")

        def zoom(factor):
            self.canvas.magnify(factor)

        return row(
            self.undo,
            self.redo,
            Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
            toggle("view-grid-symbolic", "Quadrillage", False, lambda v: display("grid", v)),
            toggle(
                "insert-link-symbolic",
                "Aimantation · Alt pour déplacer librement",
                True,
                lambda v: display("snap", v),
            ),
            self.mode,
            box(hexpand=True),
            self.live,
            button("zoom-out-symbolic", "Réduire", lambda: zoom(0.8)),
            self.zoomlabel,
            button("zoom-in-symbolic", "Agrandir", lambda: zoom(1.25)),
            space=3,
            css_classes=["tools"],
        )

    def grid_step(self, widget):
        self.canvas.step = widget.get_value_as_int()
        self.canvas.queue_draw()

    def library(self):
        outer = box(True, 9, width_request=242, css_classes=["side"])
        pages = Gtk.Stack(vexpand=True)
        objects = box(True, 5, margin=12)
        search = Gtk.SearchEntry(placeholder_text="Rechercher un objet")
        objects.append(search)
        grid = box(True, 6)
        objects.append(grid)

        def filter_objects(*_):
            clear(grid)
            query = search.get_text().strip().casefold()
            for group, keys in doc.LIBRARY.items():
                keys = [(k, n) for k, n in keys if query in (n + " " + group).casefold()]
                if not keys:
                    continue
                grid.append(title(group.upper(), "mini"))
                for i in range(0, len(keys), 2):
                    b = box(homogeneous=True, space=8)
                    for key, name in keys[i : i + 2]:
                        b.append(tile(key, name, lambda k=key: self.add(k)))
                    if len(keys[i : i + 2]) == 1:
                        b.append(box())
                    grid.append(b)

        search.connect("search-changed", filter_objects)
        filter_objects()
        pages.add_titled(scroll(objects), "objects", "Objets")
        layers = box(True, 7, margin=9)
        layers.append(
            button("transform-move-symbolic", "Régler la surface", lambda: self.select([]), "Surface", "")
        )
        layers.append(self.layers)
        pages.add_titled(scroll(layers), "layers", "Calques")
        switch = Gtk.StackSwitcher(
            stack=pages, margin_top=15, margin_start=12, margin_end=12, halign=Gtk.Align.FILL
        )
        outer.append(switch)
        outer.append(pages)
        self.pages = pages
        return outer

    def show_layers(self):
        clear(self.layers)
        for i in reversed(range(len(self.items))):
            obj = self.items[i]
            name = ell(obj["name"] or doc.LABELS[obj["kind"]])
            art = Gtk.DrawingArea(content_width=24, content_height=24)

            def paint_icon(_, cr, w, h, o=obj):
                scale = min(23 / o["w"], 23 / o["h"])
                cr.translate((w - scale * o["w"]) / 2, (h - scale * o["h"]) / 2)
                cr.scale(scale, scale)
                draw(cr, dict(o, x=0, y=0, visible=True), Demo())

            art.set_draw_func(paint_icon)
            b = button(None, obj["name"], lambda n=i: self.layer_select(n))
            b.set_child(row(art, name))
            b.set_hexpand(True)
            eye = button(
                "view-reveal-symbolic" if obj["visible"] else "view-conceal-symbolic",
                "Afficher ou masquer",
                lambda n=i: self.flip(n, "visible"),
            )
            lock = button(
                "changes-prevent-symbolic" if obj["locked"] else "changes-allow-symbolic",
                "Verrouiller ou déverrouiller",
                lambda n=i: self.flip(n, "locked"),
            )
            self.layers.append(
                row(b, eye, lock, space=2, css_classes=["layer"] + (["chosen"] if i in self.ids else []))
            )
        if self.p["source"]:
            self.layers.append(
                button("text-x-generic-symbolic", "Source", self.source_dialog, "Source importée", "")
            )
        if self.ids:
            self.layers.prepend(
                row(
                    button("go-up-symbolic", "Avancer", lambda: self.order(1)),
                    button("go-down-symbolic", "Reculer", lambda: self.order(-1)),
                    button("edit-copy-symbolic", "Dupliquer", self.duplicate),
                    button("user-trash-symbolic", "Supprimer", self.delete),
                    homogeneous=True,
                )
            )

    def layer_select(self, n):
        if self.items[n]["locked"]:
            return self.toast("Déverrouille le calque pour le modifier")
        if not self.items[n]["visible"]:
            self.flip(n, "visible")
        self.select([n])
        self.canvas.grab_focus()

    def flip(self, n, key):
        before = copy.deepcopy(self.p)
        self.items[n][key] = not self.items[n][key]
        self.ids = [i for i in self.ids if i != n]
        self.changed(before)

    def select(self, ids):
        self.canvas.nodes = False
        self.ids = list(ids)
        self.inscroll.get_vadjustment().set_value(0)
        self.refresh()

    def refresh(self):
        self.inspector.render()
        self.show_layers()
        self.sync()

    def hint(self):
        bad = storage.incompatible(self.p)
        if self.canvas.points is not None:
            hint = "Clics ou glisser · Entrée ferme · clic droit termine ouvert · Échap annule"
        elif bad:
            hint = "Lua requis pour " + ", ".join(bad)
        elif self.ids:
            x, y, r, b = doc.bounds(self.selected)
            hint = f"X {x}   Y {y}     ·     {r - x} × {b - y} px     ·     Maj pour sélectionner plusieurs objets"
        elif self.p["source"]:
            hint = self.p["note"]
        else:
            hint = "Glisser pour placer   ·   Molette pour zoomer   ·   Clic milieu pour déplacer"
        self.info.set_label(hint)
        self.info.set_tooltip_text(hint)
        self.count.set_label(f"{len(self.items)} calque" + ("s" if len(self.items) != 1 else ""))

    def sync(self):
        self.canvas.queue_draw()
        self.undo.set_sensitive(bool(self.hist.undo))
        self.redo.set_sensitive(bool(self.hist.redo))
        self.name.set_label(("• " if self.hist.saved != self.p else "") + (self.p["title"] or "Sans titre")[:28])
        self.mode.set_label("Surface · Lua" if self.p["lua"] else "Surface · Natif")
        self.hint()

    def changed(self, before, key=None, rebuild=True):
        self.hist.push(before, key)
        if rebuild:
            self.refresh()
        else:
            self.sync()
            if key and key[-1] == "name":
                self.show_layers()

    def travel(self, forward=False):
        self.hist.travel(forward)
        self.canvas.points = self.canvas.action = None
        self.select([])

    def detach(self):
        def detach():
            before = self.p
            self.hist.p = storage.detach(before)
            self.changed(before)
            self.toast("Jauges indépendantes · Ctrl+Z pour rétablir les sources")

        self.question(
            "Utiliser les jauges comme modèle ?",
            "Le projet gardera le dessin et les expressions. Les fonctions Lua et la configuration "
            "importée seront remplacées par le moteur de l’atelier. L’original restera intact.",
            "Détacher les jauges",
            detach,
        )

    def replace(self, p, path=None):
        self.hist, self.path = doc.History(p), path
        # Une jauge copiée depuis un autre projet n'a aucun lien avec les lignes du nouveau fichier.
        for item in self.clip:
            item["slot"] = -1
        self.canvas.points = self.canvas.action = None
        self.canvas.magnify(0)
        self.select([])
        self.canvas.grab_focus()

    def add(self, key, pos=None):
        if key == "path":
            self.canvas.start_path()
            return
        if key == "image":
            self.image_dialog(pos)
            return
        self.insert(doc.module(key), pos or (self.p["width"] // 2, self.p["height"] // 2))

    def insert(self, objects, pos=None):
        if len(objects) + len(self.items) > 512:
            return self.toast("Maximum de 512 calques")
        before = copy.deepcopy(self.p)
        if pos:
            x, y, r, b = doc.bounds(objects)
            dx = max(0, min(self.p["width"] - (r - x), round(pos[0] - (r - x) / 2)))
            dy = max(0, min(self.p["height"] - (b - y), round(pos[1] - (b - y) / 2)))
            doc.offset(objects, dx - x, dy - y)
        self.canvas.points = None
        self.ids = list(range(len(self.items), len(self.items) + len(objects)))
        self.items.extend(objects)
        self.inscroll.get_vadjustment().set_value(0)
        self.changed(before)
        self.canvas.grab_focus()

    def duplicate(self):
        if self.ids:
            self.insert(doc.offset(copy.deepcopy(self.selected), 12, 12))

    def delete(self):
        if self.ids:
            before = copy.deepcopy(self.p)
            for i in sorted(self.ids, reverse=True):
                del self.items[i]
            self.ids = []
            self.changed(before)

    def order(self, direction):
        before = copy.deepcopy(self.p)
        ids = set(self.ids)
        for i in sorted(ids, reverse=direction > 0):
            j = i + direction
            if j not in ids and 0 <= j < len(self.items):
                self.items[i], self.items[j] = self.items[j], self.items[i]
                ids.remove(i)
                ids.add(j)
        self.ids = sorted(ids)
        self.changed(before)

    def align(self, action):
        before = copy.deepcopy(self.p)
        axis = "x" if action in ("left", "right", "center", "x") else "y"
        size = "w" if axis == "x" else "h"
        objects = sorted(self.selected, key=lambda x: x[axis])
        a = min(o[axis] for o in objects) if len(objects) > 1 else 0
        b = (
            max(o[axis] + o[size] for o in objects)
            if len(objects) > 1
            else self.p["width" if axis == "x" else "height"]
        )
        if action in ("x", "y"):
            gap = (b - a - sum(o[size] for o in objects)) / (len(objects) - 1)
            for o in objects:
                o[axis] = round(a)
                a += o[size] + gap
        else:
            f = 0 if action in ("left", "top") else 1 if action in ("right", "bottom") else 0.5
            for o in objects:
                o[axis] = round(a + (b - a - o[size]) * f)
        self.changed(before)

    def tint(self, colors):
        before = copy.deepcopy(self.p)
        mapping = {}
        for o in self.items:
            if o["locked"]:
                continue
            for key in ("color", "second"):
                value = o[key]
                if value not in (doc.WHITE, doc.MUTED, doc.RAIL, doc.INK, "FFFFFF", "000000"):
                    o[key] = mapping.setdefault(value, colors[len(mapping) % len(colors)])
        self.changed(before)

    def popup(self, x, y):
        if self.popover:
            self.popover.unparent()
        pop = self.popover = Gtk.Popover(parent=self.canvas)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = x, y, 1, 1
        pop.set_pointing_to(rect)
        b = box(True, 3)
        entries = [("Surface", lambda: self.select([]))]
        if self.ids:
            entries += [
                ("Dupliquer", self.duplicate),
                ("Avancer", lambda: self.order(1)),
                ("Reculer", lambda: self.order(-1)),
                ("Supprimer", self.delete),
            ]
        if self.clip:
            entries += [("Coller ici", lambda: self.insert(copy.deepcopy(self.clip), self.canvas.local(x, y)))]
        for name, fn in entries:
            b.append(button(None, name, lambda cb=fn: (pop.popdown(), cb())))
        pop.set_child(b)
        pop.popup()

    def key(self, ctrl, key, code, state):
        mod = Gdk.ModifierType
        shift = bool(state & mod.SHIFT_MASK)
        control = bool(state & mod.CONTROL_MASK)
        name = (Gdk.keyval_name(key) or "").lower()
        if control and name in ("s", "o", "n", "e"):
            {
                "s": lambda: self.save_dialog(shift),
                "o": self.open_dialog,
                "n": self.templates,
                "e": self.export_dialog,
            }[name]()
            return True
        if isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Editable)):
            return False
        if self.canvas.points is not None:
            if name in ("escape", "return", "kp_enter"):
                if name == "escape":
                    self.canvas.points.clear()
                self.canvas.finish()
            elif name == "backspace" and self.canvas.points:
                self.canvas.points.pop()
                self.canvas.queue_draw()
            return True
        if control:
            if name in ("z", "y"):
                self.travel(shift or name == "y")
            elif name == "d":
                self.duplicate()
            elif name == "a":
                self.select([i for i, o in enumerate(self.items) if o["visible"] and not o["locked"]])
            elif name in ("c", "x"):
                self.clip = copy.deepcopy(self.selected)
                if name == "x":
                    self.delete()
            elif name == "v" and self.clip:
                self.insert(doc.offset(copy.deepcopy(self.clip), 12, 12))
            else:
                return False
        elif name == "escape":
            self.select([])
        elif name == "0":
            self.canvas.magnify(0)
        elif name in ("delete", "backspace"):
            self.delete()
        elif name in ("page_up", "page_down"):
            self.order(1 if name == "page_up" else -1)
        elif self.ids and name in ("up", "down", "left", "right"):
            step = 10 if shift else 1
            before = copy.deepcopy(self.p)
            doc.offset(
                self.selected,
                step * ((name == "right") - (name == "left")),
                step * ((name == "down") - (name == "up")),
            )
            self.changed(before, (tuple(self.ids), "move"))
        else:
            return False
        return True
