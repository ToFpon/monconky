"""Ouverture sans exécution, galerie, code, test isolé et export."""

import base64
import copy
import shlex
import tempfile
import threading
from pathlib import Path

import cairo
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .. import conkys, preview
from . import document as doc
from . import rings, storage
from .widgets import box, button, dropdown, row, thumbnail, title

ERRORS = (ValueError, KeyError, TypeError, RecursionError, OverflowError, OSError, cairo.Error, GLib.Error)


class Dialogs:
    def dialog(self, name, w, h):
        win = Adw.Window(
            title=name, transient_for=self, modal=True, default_width=w, default_height=h, destroy_with_parent=True
        )
        win.add_css_class("mc")
        shell = Adw.ToolbarView()
        win.set_content(shell)
        shell.add_top_bar(Adw.HeaderBar(title_widget=title(name, "section")))
        body = box(True, 12, margin=18)
        shell.set_content(body)
        return win, body

    def question(self, name, msg, action, fn):
        d = Adw.MessageDialog(transient_for=self, heading=name, body=msg)
        d.add_response("no", "Annuler")
        d.add_response("yes", action)
        d.set_default_response("no")
        d.set_close_response("no")
        d.connect("response", lambda _, r: fn() if r == "yes" else None)
        d.present()

    def guard(self, callback):
        if self.hist.saved == self.p:
            return callback()
        d = Adw.MessageDialog(
            transient_for=self,
            heading="Enregistrer les modifications ?",
            body="Le projet actuel contient des modifications non enregistrées.",
        )
        for k, s in (("cancel", "Annuler"), ("drop", "Abandonner"), ("save", "Enregistrer")):
            d.add_response(k, s)
        d.set_response_appearance("drop", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("save")
        d.set_close_response("cancel")

        def respond(_, answer):
            if answer == "drop":
                callback()
            elif answer == "save":
                self.save_dialog(done=callback)

        d.connect("response", respond)
        d.present()

    def close_request(self, *_):
        def leave():
            self.allow_close = True
            self.close()

        if not self.allow_close and self.hist.saved != self.p:
            self.guard(leave)
            return True
        if self.tick:
            GLib.source_remove(self.tick)
            self.tick = 0
        self.stop_simulation()
        if self.popover:
            self.popover.unparent()
            self.popover = None
        return False

    def pick_file(self, label, action, callback, proposed=None, patterns=None):
        d = Gtk.FileChooserNative(title=label, transient_for=self, modal=True, action=action)
        if proposed:
            d.set_current_name(proposed)
        if patterns:
            allowed = Gtk.FileFilter(name=label)
            for pattern in patterns:
                allowed.add_pattern(pattern)
            d.add_filter(allowed)
            all_files = Gtk.FileFilter(name="Tous les fichiers")
            all_files.add_pattern("*")
            d.add_filter(all_files)

        def response(_, answer):
            file = d.get_file()
            d.destroy()
            if answer == Gtk.ResponseType.ACCEPT and file:
                try:
                    path = file.get_path()
                    if not path:
                        raise ValueError("Choisis un dossier local")
                    callback(Path(path))
                except ERRORS as ex:
                    self.toast(str(ex) or "Fichier illisible")

        d.connect("response", response)
        self.chooser = d
        d.show()

    def save_dialog(self, new=False, done=None):
        def store(path):
            if path.suffix != ".monconky":
                path = Path(str(path) + ".monconky")
                if path.exists():
                    return self.toast("Ce projet existe déjà. Choisis un autre nom.")
            storage.save(path, self.p)
            self.path = path
            self.hist.saved = copy.deepcopy(self.p)
            self.hist.merge = None
            self.sync()
            self.toast("Projet enregistré · " + path.name)
            if done:
                done()

        if not new and self.path:
            try:
                store(self.path)
            except ERRORS as e:
                self.toast(e)
        else:
            name = self.p["title"].replace("/", "-") or "Projet"
            self.pick_file("Enregistrer le projet", Gtk.FileChooserAction.SAVE, store, name + ".monconky")

    def open_path(self, path):
        try:
            p = storage.open_project(path)
        except ERRORS as ex:
            return self.toast(str(ex) or "Fichier illisible")

        def show():
            self.replace(p, path if path.suffix == ".monconky" else None)
            if p["linked"]:
                n = sum(o["kind"] == "dial" for o in p["items"])
                count = f"{n} jauges liées" if n != 1 else "Une jauge liée"
                self.toast(count + " · clique sur une jauge pour la modifier")
            elif p["source"]:
                self.source_dialog()

        self.guard(show)

    def open_dialog(self):
        self.pick_file(
            "Ouvrir un projet ou un Conky",
            Gtk.FileChooserAction.OPEN,
            self.open_path,
            patterns=["*.monconky", "*.conf", "*.lua", "*.conkyrc", "conkyrc"],
        )

    def drop_files(self, files, pos):
        if len(files) != 1 or not files[0].get_path():
            self.toast("Dépose un seul fichier local.")
            return False
        path = Path(files[0].get_path())
        try:
            if path.suffix.lower() == ".png":
                self.add_image(path, pos)
            else:
                self.open_path(path)
        except ERRORS as ex:
            self.toast(ex)
            return False
        return True

    def add_image(self, path, pos):
        raw = path.read_bytes() if path.is_file() and path.stat().st_size <= 12 * 1024 * 1024 else b""
        w, h = doc.check_png(raw)
        scale = min(1, self.p["width"] / w, self.p["height"] / h)
        png = base64.b64encode(raw).decode()
        storage.surface(png)
        item = doc.layer(
            "image", w=max(1, round(w * scale)), h=max(1, round(h * scale)), png=png, name=path.name[:100]
        )
        doc.encode(dict(self.p, items=self.items + [item]))
        self.insert([item], pos or (self.p["width"] // 2, self.p["height"] // 2))

    def image_dialog(self, pos):
        self.pick_file(
            "Image PNG · 12 Mio maximum",
            Gtk.FileChooserAction.OPEN,
            lambda path: self.add_image(path, pos),
            patterns=["*.png", "*.PNG"],
        )

    def templates(self):
        win, b = self.dialog("Nouveau projet", 760, 680)
        grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
        b.append(Gtk.ScrolledWindow(child=grid, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        def choose(key):
            win.close()
            self.guard(lambda: self.replace(doc.template(key)))

        for i, (key, name, desc) in enumerate(
            [
                ("pulsar", "Pulsar", "Horloge orbitale · Lua"),
                ("dahlia", "Dahlia", "Rosaces · Lua"),
                ("lagoon", "Lagune", "Paysage · Lua"),
                ("blank", "Surface vierge", "Dimensions libres"),
                ("orbit", "Orbite", "Système · Lua"),
                ("native", "Tempo", "Sans script Lua"),
                ("clock", "Équinoxe", "Analogique · Lua"),
                ("wide", "Sillage", "Bandeau · Lua"),
                ("dials", "Constellation", "Jauges · Lua"),
            ]
        ):
            card = button(None, name, lambda k=key: choose(k), style="tool")
            card.set_child(
                row(thumbnail(key), title(name, "section"), title(desc, "subtle"), vertical=True, margin=4)
            )
            grid.attach(card, i % 3, i // 3, 1, 1)
        b.append(
            button(
                "document-open-symbolic",
                "Ouvrir",
                lambda: (win.close(), self.open_dialog()),
                "Ouvrir un projet, un .conf ou un script Lua",
                "",
            )
        )
        b.append(title("Choisis un modèle, puis clique sur Surface pour adapter ses dimensions.", "subtle"))
        win.present()

    def source_dialog(self):
        editable = bool(self.p["source"])
        try:
            files = {"conky.conf": self.p["source"], **self.p["scripts"]} if editable else storage.sources(self.p)
            if self.p["linked"]:
                files[self.p["linked"]] = rings.rewrite(self.p)
        except ERRORS as e:
            return self.toast(e)
        win, b = self.dialog("Sources importées" if editable else "Code généré", 850, 620)
        if editable:
            b.append(
                title(
                    "Ces fichiers sont copiés dans ton projet. Ils ne sont jamais lancés ici. "
                    "Conserve la source et ajoute tes calques par-dessus, ou convertis les éléments reconnus.",
                    "tip",
                    wrap=True,
                )
            )
        else:
            b.append(title("Le code suit tes calques. Utilise Exporter pour obtenir les fichiers.", "subtle"))
        stack = Gtk.Stack(vexpand=True)
        buffers = {}
        for file in sorted(files, key=lambda x: x != "conky.conf"):
            view = Gtk.TextView(
                monospace=True,
                editable=editable,
                left_margin=12,
                top_margin=12,
                right_margin=12,
                bottom_margin=12,
                wrap_mode=Gtk.WrapMode.NONE,
            )
            buffers[file] = buf = view.get_buffer()
            buf.set_text(files[file])
            stack.add_named(Gtk.ScrolledWindow(child=view), file)
        b.append(
            dropdown(sorted(files, key=lambda x: x != "conky.conf"), "conky.conf", stack.set_visible_child_name)
        )
        b.append(stack)
        status = title("", "notice", wrap=True)
        b.append(status)

        def content(buf):
            return buf.get_text(*buf.get_bounds(), True)

        def apply(convert):
            try:
                new = copy.deepcopy(self.p)
                new["source"] = content(buffers["conky.conf"])
                new["scripts"] = {name: content(buf) for name, buf in buffers.items() if name != "conky.conf"}
                if not new["source"].strip():
                    raise ValueError("Configuration vide")
                if new["linked"]:
                    linked = new["linked"]
                    if new["scripts"][linked] == files[linked]:
                        new["scripts"][linked] = self.p["scripts"][linked]
                    else:
                        others = [o for o in new["items"] if o["kind"] != "dial"]
                        w, h = new["width"], new["height"]
                        if not rings.load(new):
                            raise ValueError("Garde une table de jauges littérale pour préserver la liaison.")
                        new.update(width=w, height=h)
                        new["items"].extend(others)
                elif convert:
                    new = storage.fragments(new)
                doc.encode(new)
            except ERRORS as ex:
                status.set_label(str(ex))
                return

            def take():
                before = self.p
                self.hist.p = new
                self.ids = []
                self.changed(before)
                win.close()

            if not convert:
                take()
            else:
                count = len(new["items"]) - len(self.items)
                ask = Adw.MessageDialog(
                    transient_for=win,
                    heading=f"Récupérer {count} objets ?",
                    body="Conversion approximative. Le projet graphique remplacera la source importée. "
                    "Les réglages, scripts et effets non reconnus seront absents. Ctrl+Z restaure la source. "
                    "Tes fichiers d’origine resteront intacts.",
                )
                ask.add_response("no", "Annuler")
                ask.add_response("yes", "Convertir")
                ask.set_close_response("no")
                ask.connect("response", lambda _, r: take() if r == "yes" else win.set_modal(True))
                ask.present()

        buttons = row(
            button(
                "edit-copy-symbolic",
                "Copier le texte",
                lambda: self.get_clipboard().set(content(buffers[stack.get_visible_child_name()])),
                "Copier",
            ),
            box(hexpand=True),
        )
        if editable:
            if not self.p["linked"]:
                buttons.append(button(None, "Récupérer les objets", lambda: apply(True), style=""))
            buttons.append(button(None, "Garder la source", lambda: apply(False), style="export"))
        b.append(buttons)
        win.present()

    def export_dialog(self):
        def create(parent):
            p = copy.deepcopy(self.p)
            directory = storage.export(p, parent)
            win, b = self.dialog("Conky exporté", 530, 285)
            b.append(title("Ta copie est prête", "section"))
            b.append(title(str(directory), "subtle", wrap=True, selectable=True))
            command = "cd -- " + shlex.quote(str(directory)) + " && conky -c ./conky.conf"
            b.append(title(command, "tip", wrap=True, selectable=True))
            if not storage.safe_preview(p):
                b.append(
                    title(
                        "Vérifie les scripts, les expressions et les chemins externes avant tout lancement manuel.",
                        "notice",
                        wrap=True,
                    )
                )
            b.append(
                row(
                    button(
                        "folder-open-symbolic",
                        "Ouvrir le dossier",
                        lambda: Gio.AppInfo.launch_default_for_uri(directory.as_uri(), None),
                        "Dossier",
                        "",
                    ),
                    button(
                        "edit-copy-symbolic",
                        "Copier la commande",
                        lambda: self.get_clipboard().set(command),
                        "Copier la commande",
                        "export",
                    ),
                    halign=Gtk.Align.END,
                )
            )
            win.present()

        try:
            storage.sources(self.p)
        except ERRORS as e:
            return self.toast(e)
        self.pick_file("Créer un nouveau dossier dans…", Gtk.FileChooserAction.SELECT_FOLDER, create)

    def preview(self):
        try:
            p = storage.rehearsal(copy.deepcopy(self.p))
        except ERRORS as ex:
            return self.toast(ex)
        if not storage.safe_preview(p):
            return self.toast(
                "Essai réservé aux objets et expressions intégrés compatibles. Les sources libres restent hors exécution."
            )
        if preview.missing():
            return self.toast("Installe conky-all et xvfb pour cet essai")
        win, b = self.dialog("Essai dans Conky", min(950, p["width"] + 90), min(760, p["height"] + 168))
        if self.p["linked"]:
            b.append(
                title(
                    "Reconstitution des jauges sans le script importé. Les effets personnels sont absents. "
                    "Un tiret remplace les expressions inconnues.",
                    "notice",
                    wrap=True,
                )
            )
        status = title("Démarrage sur un écran X11 temporaire…", "subtle", wrap=True)
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, vexpand=True, hexpand=True)
        b.append(picture)
        b.append(status)
        stop = threading.Event()
        win.connect("close-request", lambda *_: stop.set() or False)

        def display(pixels, stride, w, h):
            if not stop.is_set():
                picture.set_paintable(
                    Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.B8G8R8X8, GLib.Bytes.new(pixels), stride)
                )
                status.set_label("Conky · valeurs réelles · ferme cette fenêtre pour arrêter l’essai.")

        def run():
            screen = None
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    p.update(anchor="top_left", gap_x=12, gap_y=12)
                    folder = storage.export(p, tmp)
                    w, h = p["width"] + 60, p["height"] + 60
                    screen = preview.Screen(w, h)
                    screen.set_background(bytes((47, 36, 32, 0)) * (w * h))
                    screen.show([conkys.Conky(str(folder / "conky.conf"), str(folder))], [None], stop.is_set)
                    if not stop.is_set() and not any(screen.boxes):
                        raise ValueError("Conky n’a pas ouvert de fenêtre.")
                    while not stop.is_set():
                        if screen.procs[0].poll() is not None:
                            raise ValueError("Conky s’est arrêté.")
                        GLib.idle_add(display, *screen.pixels(), w, h)
                        stop.wait(1)
            except Exception as e:
                GLib.idle_add(status.set_label, "Essai impossible · " + str(e))
            finally:
                if screen:
                    screen.close()

        threading.Thread(target=run, daemon=True).start()
        win.present()

    def help(self):
        win, b = self.dialog("Repères de l’atelier", 510, 490)
        for group, info in [
            (
                "Dessiner",
                "Clique ou glisse depuis la bibliothèque. Maj ajoute à la sélection. Glisse sur le vide pour encadrer. "
                "Maj garde les proportions, Alt ignore les repères. Molette pour zoomer, clic milieu pour déplacer, 0 pour cadrer.",
            ),
            (
                "Tracé libre",
                "Clique pour poser des sommets ou dessine à main levée. Entrée ferme le tracé, clic droit le laisse ouvert. "
                "Retour arrière enlève un sommet. Échap annule.",
            ),
            (
                "Raccourcis",
                "Flèches · 1 px, Maj · 10 px. Page haut / bas pour l’ordre. Ctrl + A, C, X, V, D, Z, Maj+Z. "
                "Ctrl+S enregistre, Ctrl+Maj+S enregistre sous, Ctrl+E exporte.",
            ),
            (
                "Données",
                "Démo utilise des valeurs fictives. Direct lit les mesures locales disponibles. Un tiret indique une valeur "
                "inconnue. Essayer lance un vrai Conky isolé, uniquement avec les expressions intégrées.",
            ),
            (
                "Fichiers",
                "Ouvre un projet, un .conf ou un script Lua avec Ctrl+O. Les originaux restent intacts. "
                "Le damier indique la transparence. En natif, les décors restent sous les données et Conky gère la typographie.",
            ),
        ]:
            b.append(title(group, "section"))
            b.append(title(info, "subtle", wrap=True))
        win.present()
