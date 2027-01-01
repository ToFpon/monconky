"""Le fond d'écran de GNOME, à la taille de l'écran."""
import os
import re

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio  # noqa: E402

SCHEMA = "org.gnome.desktop.background"


def settings():
    source = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new(SCHEMA) if source and source.lookup(SCHEMA, True) else None


def current(gs=None):
    """Chemin du fond affiché, sinon None."""
    if os.environ.get("MONCONKY_FOND"):
        return os.environ["MONCONKY_FOND"]
    gs = gs or settings()
    if gs is None:
        return None
    key = "picture-uri"
    source = Gio.SettingsSchemaSource.get_default().lookup("org.gnome.desktop.interface", True)
    if source and source.has_key("color-scheme") and "picture-uri-dark" in gs.list_keys() and \
            Gio.Settings.new("org.gnome.desktop.interface").get_string("color-scheme") == "prefer-dark":
        key = "picture-uri-dark"
    path = Gio.File.new_for_uri(gs.get_string(key) or gs.get_string("picture-uri")).get_path()
    if path and path.endswith(".xml"):              # fond qui change dans la journée : la première image
        try:
            with open(path, errors="replace") as f:
                m = re.search(r">\s*(/[^<>]+\.(?:jpe?g|png|webp|jxl|svg))\s*<", f.read(), re.I)
            path = m[1] if m else None
        except OSError:
            path = None
    return path if path and os.path.isfile(path) else None


def load(path, width, height):
    """L'image remplit l'écran, le surplus est coupé (réglage « Zoom » de GNOME)."""
    if path is None:
        p = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
        p.fill(0x30343cff)
        return p
    p = GdkPixbuf.Pixbuf.new_from_file(path).apply_embedded_orientation()
    scale = max(width / p.get_width(), height / p.get_height())
    w, h = max(width, round(p.get_width() * scale)), max(height, round(p.get_height() * scale))
    p = p.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    p = p.new_subpixbuf((w - width) // 2, (h - height) // 2, width, height).copy()
    if p.get_has_alpha():
        flat = load(None, width, height)
        p.composite(flat, 0, 0, width, height, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
        p = flat
    return p


def bgrx(pixbuf):
    src = pixbuf.add_alpha(False, 0, 0, 0)
    data, n = src.get_pixels(), src.get_width() * src.get_height() * 4
    out = bytearray(n)
    out[0::4], out[1::4], out[2::4] = data[2:n:4], data[1:n:4], data[0:n:4]
    return bytes(out)


def pixels(pixbuf, box=None, side=56):
    """[(r, v, b), …] d'une partie de l'image, réduite."""
    if box:
        x0, y0 = max(0, box[0]), max(0, box[1])
        x1, y1 = min(pixbuf.get_width(), box[2]), min(pixbuf.get_height(), box[3])
        if x1 - x0 < 2 or y1 - y0 < 2:
            return pixels(pixbuf, None, side)
        pixbuf = pixbuf.new_subpixbuf(x0, y0, x1 - x0, y1 - y0)
    small = pixbuf.scale_simple(side, side, GdkPixbuf.InterpType.BILINEAR).add_alpha(False, 0, 0, 0)
    data = small.get_pixels()
    return [tuple(data[i:i + 3]) for i in range(0, side * side * 4, 4)]
