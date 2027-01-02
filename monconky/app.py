"""La fenêtre : le bureau en petit, les humeurs, Appliquer."""
import json
import os
import queue
import signal
import struct
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import APP_ID, checks, conkys, preview, skin, wallpaper  # noqa: E402

CSS = """
.mood { padding: 0; }
.mood:checked { outline: 3px solid @accent_color; outline-offset: 2px; }
.desk { border-radius: 12px; }
"""


def _state_path():
    return os.path.join(conkys.data_dir(), "humeurs.json")


def remembered():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(path, mood):
    data = remembered()
    data.pop(path or "", None)
    data[path or ""] = mood
    os.makedirs(conkys.data_dir(), exist_ok=True)
    conkys.write_safe(_state_path(), json.dumps(dict(list(data.items())[-200:])))


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Monconky", default_width=940, default_height=860)
        self.conkys, self.screen, self.pixbuf, self.path = [], None, None, None
        self.moods, self.mood, self.generation = [], None, 0
        self.ready = self.busy = self.closing = False
        # Un seul fil pour l'aperçu, et il vit autant que la fenêtre : Linux arrête l'écran invisible et ses Conky
        # quand le FIL qui les a lancés se termine (PR_SET_PDEATHSIG), pas seulement le programme.
        self.jobs = queue.SimpleQueue()
        self.worker = threading.Thread(target=self._work)
        self.worker.start()

        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        head = Adw.HeaderBar()
        again = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Relire le bureau")
        again.connect("clicked", lambda *_: self.reload())
        head.pack_end(again)
        studio = Gtk.Button(label="Atelier", css_classes=["suggested-action"],
                            tooltip_text="Créer un Conky ou modifier une copie")
        studio.connect("clicked", lambda *_: app.atelier())
        head.pack_start(studio)
        view.add_top_bar(head)
        self.set_content(view)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        view.set_content(self.stack)
        self.empty = Adw.StatusPage(icon_name="preferences-desktop-wallpaper-symbolic")
        self.stack.add_named(self.empty, "empty")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=12, margin_bottom=20, margin_start=20, margin_end=20)
        self.picture = Gtk.Picture(vexpand=True, css_classes=["desk"], overflow=Gtk.Overflow.HIDDEN,
                                   content_fit=Gtk.ContentFit.CONTAIN, alternative_text="Aperçu du bureau")
        click = Gtk.GestureClick()
        click.connect("released", self._on_click)
        self.picture.add_controller(click)
        self.zoom = None                            # la partie de l'écran montrée de près, sinon tout
        over = Gtk.Overlay(child=self.picture, vexpand=True)
        self.spinner = Gtk.Spinner(width_request=32, height_request=32, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        over.add_overlay(self.spinner)
        self.toasts.set_child(over)                 # sur l'aperçu seulement : les boutons restent libres
        box.append(self.toasts)
        self.info = Gtk.Label(css_classes=["dim-label"], ellipsize=Pango.EllipsizeMode.END)
        box.append(self.info)
        self.cards = Gtk.Box(spacing=12, homogeneous=True)
        box.append(self.cards)
        self.findings = Gtk.Expander(visible=False)
        self.findings_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8)
        self.findings.set_child(Gtk.ScrolledWindow(child=self.findings_list, max_content_height=150, propagate_natural_height=True,
                                                   hscrollbar_policy=Gtk.PolicyType.NEVER))
        box.append(self.findings)
        row = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        self.back = Gtk.Button(label="Revenir à mes Conky", css_classes=["pill"])
        self.back.connect("clicked", lambda *_: self.change(None))
        self.ok = Gtk.Button(label="Appliquer", css_classes=["pill", "suggested-action"])
        self.ok.connect("clicked", lambda *_: self.change(self.mood))
        row.append(self.back)
        row.append(self.ok)
        box.append(row)
        self.stack.add_named(box, "desk")

        self.connect("close-request", self._on_close)
        self._tick = GLib.timeout_add(1000, self._refresh)
        self._bg = wallpaper.settings()
        self._bg_ids = [self._bg.connect("changed::" + k, lambda *_: self._background_changed())
                        for k in ("picture-uri", "picture-uri-dark") if k in self._bg.list_keys()] if self._bg else []
        self._bg_timer = 0
        self.reload()

    # -- lecture du bureau ------------------------------------------------------------------------
    def _screen_size(self):
        if os.environ.get("MONCONKY_ECRAN"):
            return tuple(map(int, os.environ["MONCONKY_ECRAN"].split("x")))
        monitor = self.get_display().get_monitors().get_item(0)
        g, s = monitor.get_geometry(), monitor.get_scale_factor()
        return g.width * s, g.height * s

    def _background_changed(self):
        # GNOME change les deux adresses l'une après l'autre : une seule relecture
        if self._bg_timer:
            GLib.source_remove(self._bg_timer)
        self._bg_timer = GLib.timeout_add(600, self._background_settled)

    def _background_settled(self):
        self._bg_timer = 0
        self.reload()
        return False

    def reload(self):
        if self.busy:
            return
        missing = preview.missing()
        if missing:
            return self._say("Il manque un programme", "Dans un terminal :\nsudo apt install " + " ".join(missing))
        found = conkys.running()
        old = [c.name for c in found if not c.supported]
        self.conkys = [c for c in found if c.supported]
        if not self.conkys:
            self.generation += 1
            self.jobs.put(self._drop_screen)
            return self._say("Aucun Conky en marche", f"« {old[0]} » utilise l'ancienne syntaxe, que cette maquette ne sait pas lire."
                             if old else "Lance tes Conky comme d'habitude, puis relis le bureau.")
        self.path = wallpaper.current(self._bg)
        size = self._screen_size()
        try:
            self.pixbuf = wallpaper.load(self.path, *size)
        except GLib.Error as e:
            self.pixbuf = wallpaper.load(None, *size)
            self.toast("Fond d'écran illisible : " + e.message)
        self.stack.set_visible_child_name("desk")
        self.zoom = None
        self.moods = []
        self._show_cards()
        self._show_findings([])
        self._render(None, first=True)

    def _say(self, title, text):
        self.empty.set_title(title)
        self.empty.set_description(GLib.markup_escape_text(text))
        self.stack.set_visible_child_name("empty")

    def toast(self, text):
        t = Adw.Toast(title=text)
        t.set_use_markup(False)
        self.toasts.add_toast(t)

    def _work(self):
        while (job := self.jobs.get()) is not None:
            job()
        self._drop_screen()

    def _drop_screen(self):
        screen, self.screen = self.screen, None
        if screen:
            screen.close()

    # -- aperçu -----------------------------------------------------------------------------------
    def _render(self, mood, first=False):
        """Les vrais Conky, habillés par mood (None : tels quels), dans l'écran invisible."""
        self.generation += 1
        gen, items, pixbuf = self.generation, list(self.conkys), self.pixbuf
        self.mood, self.ready = mood, False
        self.spinner.start()
        self._sync()

        def stale():
            return gen != self.generation or self.closing

        def work():
            if stale():
                return
            notes, error = [], ""
            try:
                size = (pixbuf.get_width(), pixbuf.get_height())
                if self.screen and (self.screen.width, self.screen.height) != size:
                    self._drop_screen()
                if not self.screen:
                    self.screen = preview.Screen(*size)
                if first:
                    self.screen.set_background(wallpaper.bgrx(pixbuf))
                dresses = [skin.Dress(c.texts(), c.zone, mood) if mood else None for c in items]
                self.screen.show(items, dresses, stale)
                if stale():
                    return
                if first:
                    for c, b in zip(items, self.screen.boxes):
                        c.zone = skin.Zone(wallpaper.pixels(pixbuf, b))
                    notes = self._look(items)
            except (OSError, ValueError) as e:
                error = str(e)
            GLib.idle_add(self._rendered, gen, first, notes, error)
        self.jobs.put(work)

    @staticmethod
    def _look(items):
        installed = checks.fonts()
        return [(c.name, n) for c in items for n in checks.look(c, installed=installed)]

    def _rendered(self, gen, first, notes, error):
        if gen != self.generation or self.closing:
            return False
        self.spinner.stop()
        if error:
            self._say("L'aperçu n'a pas marché", error)
            return False
        self.ready = True
        if first:
            self.moods = skin.moods(skin.hues(wallpaper.pixels(self.pixbuf, side=90)))
            self._show_findings(notes)
            self._show_cards()
            # un fond déjà vu : l'humeur choisie ce jour-là revient d'elle-même dans l'aperçu
            known = next((m for m in self.moods if m.id == remembered().get(self.path or "")), None)
            if known:
                self._buttons[known.id].set_active(True)
        self._refresh()
        self._sync()
        return False

    def _refresh(self):
        screen = self.screen
        if screen and self.get_mapped():
            try:
                data, stride = screen.pixels()
                x0, y0, x1, y1 = self.zoom or (0, 0, screen.width, screen.height)
                if len(data) == stride * screen.height:
                    self.picture.set_paintable(Gdk.MemoryTexture.new(
                        x1 - x0, y1 - y0, Gdk.MemoryFormat.B8G8R8X8, GLib.Bytes.new(data[y0 * stride + x0 * 4:]), stride))
            except (OSError, struct.error):
                pass                                # l'écran invisible démarre ou s'arrête
        return True

    def _on_click(self, _gesture, _n, x, y):
        """Un clic sur un Conky : vu de près. Un autre : tout le bureau."""
        screen = self.screen
        if self.zoom or not screen:
            self.zoom = None
            return self._refresh() and None
        w, h = self.picture.get_width(), self.picture.get_height()
        scale = min(w / screen.width, h / screen.height)
        px, py = (x - (w - screen.width * scale) / 2) / scale, (y - (h - screen.height * scale) / 2) / scale
        for box in screen.boxes:
            if box and box[0] <= px <= box[2] and box[1] <= py <= box[3]:
                # même forme que l'aperçu : il ne change pas de taille sous la souris
                zw = min(screen.width, max(box[2] - box[0] + 60, (box[3] - box[1] + 60) * screen.width // screen.height))
                zh = zw * screen.height // screen.width
                x0 = max(0, min((box[0] + box[2] - zw) // 2, screen.width - zw))
                y0 = max(0, min((box[1] + box[3] - zh) // 2, screen.height - zh))
                self.zoom = (x0, y0, x0 + zw, y0 + zh)
                break
        self._refresh()

    def _sync(self):
        names = " et ".join(c.name for c in self.conkys)
        self.info.set_label(f"{names} · {self.mood.name if self.mood else 'tes couleurs'} · un clic sur un Conky le montre de près")
        self.ok.set_sensitive(self.ready and self.mood is not None and not self.busy)
        self.back.set_sensitive(not self.busy and conkys.dressed())
        self.cards.set_sensitive(not self.busy)

    # -- humeurs ----------------------------------------------------------------------------------
    def _show_cards(self):
        while self.cards.get_first_child():
            self.cards.remove(self.cards.get_first_child())
        self._buttons, group = {}, None
        for mood in ([None] + self.moods) if self.moods else []:
            button = Gtk.ToggleButton(css_classes=["mood", "card"], group=group, active=mood is None)
            group = group or button
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_bottom=8)
            area = Gtk.DrawingArea(content_height=92)
            area.set_draw_func(self._draw_card, mood)
            box.append(area)
            box.append(Gtk.Label(label=mood.name if mood else "Tes couleurs"))
            button.set_child(box)
            button.set_overflow(Gtk.Overflow.HIDDEN)
            button.connect("toggled", lambda b, m: b.get_active() and self.moods and self._render(m), mood)
            self._buttons[mood.id if mood else ""] = button
            self.cards.append(button)

    def _draw_card(self, _area, cr, w, h, mood):
        """Un bout du vrai fond, l'écriture et les couleurs que le Conky y prendrait."""
        c = self.conkys[0] if self.conkys else None
        if c is None or c.zone is None or self.pixbuf is None:
            return
        cr.set_source_rgb(*(x / 255 for x in c.zone.mean))
        cr.paint()
        if mood:
            dress = skin.Dress(c.texts(), c.zone, mood)
            text, rail, vivid = c.zone.text, dress((0x33, 0x33, 0x33)), dress.accents
        else:
            own = skin.colours(c.texts())
            vivid = list(dict.fromkeys(x for x in own if not skin.is_neutral(x))) or [skin.WHITE]
            text, rail = skin.WHITE, (0x33, 0x33, 0x33)
        for i, part in enumerate((.72, .45)):
            x = w * (.3 + .4 * i)
            cr.set_line_width(7)
            cr.set_line_cap(1)
            for colour, end in ((rail, 1), (vivid[i % len(vivid)], part)):
                cr.set_source_rgb(*(v / 255 for v in colour))
                cr.new_path()
                cr.arc(x, h / 2, h * .32, 2.27, 2.27 + 4.89 * end)
                cr.stroke()
            cr.set_source_rgb(*(v / 255 for v in text))
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(14)
            label = f"{part:.0%}".replace(" ", "")
            e = cr.text_extents(label)
            cr.move_to(x - e.width / 2 - e.x_bearing, h / 2 + 5)
            cr.show_text(label)

    def _show_findings(self, notes):
        while self.findings_list.get_first_child():
            self.findings_list.remove(self.findings_list.get_first_child())
        for name, note in notes:
            self.findings_list.append(Gtk.Label(label=f"{name} : {note}", xalign=0, wrap=True, selectable=True))
        self.findings.set_label(f"{len(notes)} choses à voir sur ta machine" if len(notes) > 1 else "Une chose à voir sur ta machine")
        self.findings.set_visible(bool(notes))

    # -- appliquer, revenir -----------------------------------------------------------------------
    def change(self, mood):
        if self.busy:
            return
        self.busy = True
        self._sync()
        items, path = list(self.conkys), self.path
        self.get_application().hold()

        def work():
            failed, error = [], ""
            try:
                failed = conkys.apply(items, mood) if mood else conkys.restore(items)
            except OSError as e:
                error = str(e)
            GLib.idle_add(done, failed, error)

        def done(failed, error):
            self.busy = False
            self.get_application().release()
            if error:
                text = "Ça n'a pas marché : " + error
            elif failed and not mood:
                text = f"{', '.join(failed)} n'a pas redémarré"
            elif failed:
                text = f"{', '.join(failed)} n'a pas voulu de cet habit : l'original tourne toujours."
            else:
                text = f"Humeur « {mood.name} » appliquée" if mood else "Tes Conky sont revenus, tels quels"
            if mood and not error and not failed:
                remember(path, mood.id)
            if not self.closing:
                self.toast(text)
                self._sync()
            return False
        threading.Thread(target=work, daemon=True).start()

    def _on_close(self, *_):
        self.closing = True
        self.generation += 1
        for source in (self._tick, self._bg_timer):
            if source:
                GLib.source_remove(source)
        for i in self._bg_ids:
            self._bg.disconnect(i)
        self._bg_ids, self._bg_timer = [], 0
        self.jobs.put(None)
        return False


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def atelier(self):
        from .atelier.window import Studio
        editor = next((w for w in self.get_windows() if isinstance(w, Studio)), None)
        if not editor:
            editor = Studio(self)
        editor.present()
        return editor

    def do_open(self, files, count, hint):
        from pathlib import Path
        editor = self.atelier()
        if count == 1 and files[0].get_path():
            editor.open_path(Path(files[0].get_path()))
        else:
            editor.toast("Choisis un seul fichier local.")

    def do_activate(self):
        if self.get_application_id().endswith(".Atelier"):
            self.atelier()
            return
        window = self.get_active_window()
        if window is None:
            css = Gtk.CssProvider()
            css.load_from_data(CSS, -1)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            window = Window(self)
            for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, lambda: window.close() or False)
        window.present()


def main():
    GLib.set_prgname(APP_ID)
    app = App()
    if "--atelier" in sys.argv:
        sys.argv.remove("--atelier")
        app.set_application_id(APP_ID + ".Atelier")
        app.set_flags(Gio.ApplicationFlags.HANDLES_OPEN)
    return app.run(sys.argv)
