"""Composants de l'atelier compatibles GTK 4.14."""

from gi.repository import Gdk, Gtk, Pango

from . import document as doc
from .render import Demo, draw, draw_all, label, paint, rounded

CSS = """
window.mc { background: #1d1e28; color: #f1f0fa; }
.mc headerbar { background: #23242f; color: #f8f6ff; box-shadow: none; }
.mc .side { background: #20212b; }
.mc stackswitcher button { min-width: 48px; padding: 3px 8px; }
.mc scale highlight { background: #B599FF; }
.mc .tools { background: #272833; padding: 6px 12px; }
.mc .foot { background: #252631; padding: 7px 14px; font-size: 12px; color: #c3c0d3; }
.mc .subtle { color: #b7b5ca; font-size: 12px; }
.mc .mini { font-size: 11px; font-weight: bold; color: #bebbd4; letter-spacing: 1.3px; margin: 10px 0 3px; }
.mc .section { font-size: 15px; font-weight: bold; }
.mc .accent { color: #c7acff; }
.mc .export { background: #b79afa; color: #211436; font-weight: bold; padding: 5px 16px; }
.mc .export:hover { background:#cfbaff; }
.mc .tool { background: #2b2d3b; box-shadow:none; border: 1px solid #383a49; border-radius: 12px; padding: 6px 5px; }
.mc .tool label { font-size: 12px; font-weight: 500; color: #efeffb; }
.mc .tool:hover { background: #39344e; border-color:#ad8dff; }
.mc .layer { border-radius: 8px; padding: 2px; }
.mc .chosen { background: #473867; }
.mc button:checked { background: #594581; color:#f1eaff; }
.mc .layer button, .mc .tools button { padding: 3px 6px; min-height: 26px; min-width: 22px; }
.mc .mode { background:#39314f; color:#d5c1ff; border-radius: 7px; padding: 4px 10px; font-size: 12px; font-weight: bold; }
.mc entry, .mc dropdown > button, .mc spinbutton, .mc .field { background:#30313e; border-radius:8px; box-shadow:none; }
.mc .field { padding: 3px 8px; }
.mc .field spinbutton button { padding: 0 3px; min-width:14px; }
.mc .field spinbutton text { min-width:24px; padding: 0; }
.mc .field label { color:#bdbace; font-size:12px; }
.mc .swatch { padding: 0; min-height:24px; min-width:24px; border-radius: 16px; }
.mc separator { background: #363744; }
.mc .title { font-weight: bold; }
.mc .notice { color:#ffd5a1; font-size:12px; }
.mc .tool:disabled { opacity:.5; }
.mc .logo { font-size: 17px; font-weight:bold; }
.mc .tip { padding:12px; border-radius:12px; background:#302940; color: #d7c5ff; font-size: 12px; }
"""


def box(vertical=False, space=6, margin=0, **kw):
    return Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
        spacing=space,
        margin_start=margin,
        margin_end=margin,
        margin_top=margin,
        margin_bottom=margin,
        **kw,
    )


def row(*children, **kw):
    b = box(**kw)
    for child in children:
        b.append(child)
    return b


def title(s, style="", **kw):
    return Gtk.Label(label=s, xalign=0, css_classes=[style] if style else [], **kw)


def ell(s, style=""):
    return title(s, style, ellipsize=Pango.EllipsizeMode.END, hexpand=True)


def button(icon, hint, fn, label=None, style="flat"):
    b = Gtk.Button(tooltip_text=hint, css_classes=[style] if style else [])
    if icon and label:
        b.set_child(row(Gtk.Image(icon_name=icon), title(label)))
    elif icon:
        b.set_icon_name(icon)
    else:
        b.set_label(label or hint)
    b.connect("clicked", lambda *_: fn())
    return b


def scroll(child):
    return Gtk.ScrolledWindow(child=child, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


def clear(container):
    while child := container.get_first_child():
        container.remove(child)


def dropdown(names, current, on_change):
    names = list(names)
    d = Gtk.DropDown.new_from_strings(names)
    d.set_enable_search(len(names) > 10)
    d.set_selected(names.index(current) if current in names else 0)
    d.set_hexpand(True)
    d.connect("notify::selected", lambda *_: on_change(names[d.get_selected()]))
    return d


def symbol(key, c, w, h):
    c.save()
    c.translate(w / 2 - 27, h / 2 - 16)
    if key in doc.EFFECTS:
        o = doc.module(key)[0]
        scale = min(50 / o["w"], 34 / o["h"])
        c.translate((54 - o["w"] * scale) / 2, (32 - o["h"] * scale) / 2)
        c.scale(scale, scale)
        draw(c, dict(o, steps=22, stroke=max(1 / scale, o["stroke"]), twist=35), Demo())
    elif key in ("time", "date", "text", "value", "day"):
        paint(c, doc.PURPLE if key in ("time", "text") else doc.MINT)
        label(
            c,
            {"day": "01", "time": "10:28", "date": "01 JAN", "text": "Aa", "value": "68%"}[key],
            54,
            32,
            "Sans",
            25 if key == "text" else 15,
            True,
            "center",
        )
    elif key in ("image", "path"):
        paint(c, doc.MINT)
        c.set_line_width(2.2)
        if key == "image":
            rounded(c, 9, 3, 36, 26, 4)
            c.stroke()
            c.arc(19, 11, 3, 0, 6.29)
            c.fill()
            c.move_to(10, 24)
            for x, y in [(21, 17), (26, 21), (33, 13), (44, 24)]:
                c.line_to(x, y)
            c.stroke()
        else:
            c.move_to(6, 24)
            c.curve_to(21, -28, 27, 61, 48, 7)
            c.stroke()
            for x, y in [(6, 24), (48, 7)]:
                c.arc(x, y, 3, 0, 6.29)
                c.fill()
    elif key in ("gauges", "network", "calendar", "ram"):
        c.scale(0.16, 0.21)
        c.translate(0, 27)
        for obj in doc.module(key):
            draw(c, obj, Demo())
    else:
        sw, sh = dict(bar=(46, 9), rect=(38, 24), plot=(50, 30), line=(38, 10), ellipse=(34, 26)).get(key, (29, 29))
        draw(
            c,
            doc.layer(
                key,
                (54 - sw) / 2,
                (32 - sh) / 2,
                sw,
                sh,
                size=9,
                caption="",
                start=-140 if key == "dial" else 135,
                stroke=4 if key in ("ring", "dial") else 2,
                color=doc.MINT if key in ("bar", "ellipse", "arc", "star") else doc.PURPLE,
                rail="595678",
                back=100,
                radius=6,
                filled=key in ("star", "rect"),
                rotation=-28 if key == "line" else 0,
            ),
            Demo(),
        )
    c.restore()


def tile(key, name, fn):
    art = Gtk.DrawingArea(content_height=37)
    art.set_draw_func(lambda _, c, w, h: symbol(key, c, w, h))
    b = button(None, "Glisser ou cliquer pour ajouter · " + name, fn, style="tool")
    b.set_child(row(art, Gtk.Label(label=name), vertical=True, space=2))
    drag = Gtk.DragSource(actions=Gdk.DragAction.COPY)
    drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value(key))
    drag.connect("drag-begin", lambda *_: drag.set_icon(Gtk.WidgetPaintable.new(art), art.get_width() // 2, 18))
    b.add_controller(drag)
    return b


def thumbnail(key, project=None):
    if project is None:
        project = doc.template(key)

    def render(_, c, w, h):
        paint(c, "151621")
        rounded(c, 0, 0, w, h, 9)
        c.fill()
        if key == "blank":
            paint(c, doc.MUTED)
            c.set_dash([5, 5])
            rounded(c, w / 2 - 54, h / 2 - 63, 108, 126, 16)
            c.stroke()
            label(c, "+", w, h, "Sans", 34, False, "center")
            return
        s = min((w - 18) / project["width"], (h - 18) / project["height"])
        c.translate((w - project["width"] * s) / 2, (h - project["height"] * s) / 2)
        c.scale(s, s)
        draw_all(c, project, Demo())

    art = Gtk.DrawingArea(content_width=170, content_height=158)
    art.set_draw_func(render)
    return art
