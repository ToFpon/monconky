"""Bibliothèque personnelle de motifs. Les scripts ne suivent jamais les calques copiés."""

import copy
import tempfile
from pathlib import Path

from gi.repository import Gdk, Gio, Gtk

from ..conkys import data_dir
from . import document as doc
from . import storage
from .dialogs import ERRORS
from .widgets import box, button, clear, ell, row, scroll, thumbnail, title


class Patterns:
    def collection(self):
        self.patterns = {}
        page = box(True, 10, margin=12)
        self.cards = box(True, 8)
        page.append(
            button(
                "list-add-symbolic",
                "Créer un motif à partir des calques sélectionnés",
                self.pin_pattern,
                "Garder la sélection",
                "",
            )
        )
        page.append(
            row(
                ell("MES MOTIFS", "mini"),
                button("view-refresh-symbolic", "Actualiser", self.list_patterns),
                button("folder-open-symbolic", "Ouvrir le dossier des motifs", self.open_patterns),
            )
        )
        page.append(self.cards)
        self.cards.connect("map", lambda *_: self.list_patterns())
        return scroll(page)

    def pin_pattern(self):
        if not self.selected:
            return self.toast("Sélectionne un ou plusieurs calques sur le dessin")
        win, b = self.dialog("Garder un motif", 390, 240)
        value = self.selected[0]["name"] if len(self.selected) == 1 else "Mon motif"
        name = Gtk.Entry(text=value[:80], max_length=80, activates_default=True)
        b.append(title("Nom du motif", "section"))
        b.append(name)
        b.append(
            title(
                "La copie locale comprend les formes, leurs expressions et leurs images. Les scripts restent dans le projet d’origine.",
                "subtle",
                wrap=True,
            )
        )

        def keep():
            try:
                directory = Path(data_dir()) / "motifs"
                directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                p = doc.pattern([self.items[i] for i in sorted(self.ids)], name.get_text().strip() or "Motif")
                data = doc.encode(p)
                with tempfile.NamedTemporaryFile(
                    "w", dir=directory, encoding="utf-8", suffix=".monconky", prefix="motif-", delete=False
                ) as out:
                    out.write(data)
            except ERRORS as ex:
                return self.toast(ex)
            win.close()
            self.list_patterns()
            self.toast("Motif ajouté · glisse-le dans un autre dessin")

        ok = button(None, "Enregistrer le motif", keep, style="export")
        win.set_default_widget(ok)
        b.append(ok)
        win.present()
        name.grab_focus()
        name.select_region(0, -1)

    def open_patterns(self):
        try:
            directory = Path(data_dir()) / "motifs"
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            Gio.AppInfo.launch_default_for_uri(directory.as_uri(), None)
        except ERRORS as ex:
            self.toast(ex)

    def list_patterns(self):
        clear(self.cards)
        self.patterns = {}
        directory = Path(data_dir()) / "motifs"
        if not directory.is_dir():
            paths = []
        else:
            paths = sorted(directory.glob("*.monconky"), key=lambda path: path.name)
        for path in paths:
            if path.is_symlink():
                continue
            try:
                p = storage.open_project(path)
                if p["items"] and not p["source"] and not p["scripts"]:
                    self.card(p, path.name)
                else:
                    self.cards.append(ell("Source ignorée · " + path.name, "subtle"))
            except ERRORS:
                self.cards.append(ell("Illisible · " + path.name, "notice"))
        if not paths:
            self.cards.append(
                title(
                    "Sélectionne les calques d’un dessin puis clique sur « Garder la sélection ». Tu pourras les déposer ensemble dans tes autres projets.",
                    "tip",
                    wrap=True,
                )
            )

    def card(self, p, name):
        key = "motif:" + name
        self.patterns[key] = p
        b = button(None, "Déposer " + p["title"], lambda: self.place_pattern(key), style="tool")
        art = thumbnail(None, p)
        b.set_child(row(art, ell(p["title"], "section"), vertical=True, margin=4))
        drag = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value(key))
        drag.connect("drag-begin", lambda *_: drag.set_icon(Gtk.WidgetPaintable.new(art), art.get_width() // 2, 40))
        b.add_controller(drag)
        self.cards.append(b)

    def place_pattern(self, key, pos=None):
        items = copy.deepcopy(self.patterns[key]["items"])
        for item in items:
            item.update(locked=False, visible=True, slot=-1)
        try:
            doc.encode(dict(self.p, items=self.items + items))
        except ERRORS as ex:
            return self.toast(ex)
        self.insert(items, pos or (self.p["width"] // 2, self.p["height"] // 2))
