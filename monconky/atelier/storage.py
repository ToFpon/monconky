"""Projets autonomes, lecture statique et export dans un nouveau dossier privé."""

import base64
import json
import os
import re
import tempfile
from pathlib import Path

import cairo

from . import document as doc
from . import rings
from .render import Demo, draw_all, surface

HEADER = "-- Monconky Atelier · projet.monconky\n"
CONFIG = """conky.config = {
    own_window = true, own_window_type = 'desktop', own_window_class = 'Conky',
    own_window_transparent = true, own_window_argb_visual = true,
    own_window_hints = 'undecorated,below,sticky,skip_taskbar,skip_pager',
    use_xft = true, font = 'Sans:pixelsize=10', draw_shades = false,
    border_inner_margin = 0, border_outer_margin = 0, double_buffer = true,
    default_color = 'FFFFFF', text_buffer_size = 16384, max_user_text = 65536,
}
conky.text = [[ ]]"""
TEXT = re.compile(r"conky\.text\s*=\s*\[(=*)\[(.*?)\]\1\]", re.S)
LOAD = re.compile(r"\blua_load\s*=\s*['\"]([^'\"]+)['\"]")
BARS = {
    "${cpu}": "cpubar",
    "${memperc}": "membar",
    "${swapperc}": "swapbar",
    "${fs_used_perc /}": "fs_bar",
    "${battery_percent BAT0}": "battery_bar",
}
PLOTS = {"${cpu}": "cpugraph", "${memperc}": "memgraph"}


def read(path):
    if not path.is_file() or path.stat().st_size > doc.MAX_FILE:
        raise ValueError("Fichier absent ou trop grand")
    return path.read_bytes().decode("utf-8-sig")


def save(path, p):
    data = doc.encode(p)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as out:
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def open_project(path):
    text = read(path)
    if path.suffix == ".monconky":
        p = doc.validate(doc.upgrade(json.loads(text)))
        for o in p["items"]:
            if o["kind"] == "image":
                surface(o["png"])
        return p
    sibling = path.with_name("projet.monconky")
    if text.startswith(HEADER) and sibling.is_file() and not sibling.is_symlink():
        # Si un fichier a été repris à la main, lire sa version actuelle.
        project = open_project(sibling)
        expected = sources(project)
        if expected.get(path.name) == text and all(
            (path.parent / k).is_file() and not (path.parent / k).is_symlink() and read(path.parent / k) == s
            for k, s in expected.items()
        ):
            return project
    p = doc.blank(path.stem[:100])
    if path.suffix == ".lua" and "conky.config" not in text:
        hook = re.search(r"\bfunction\s+conky_(\w+)\s*\(", text)
        name = path.name if re.fullmatch(r"[\w.-]+\.lua", path.name) else "original.lua"
        p["scripts"] = {name: text}
        p["source"] = (
            CONFIG
            + "\nconky.config.lua_load = './"
            + name
            + "'\n"
            + "conky.config.lua_draw_hook_pre = '"
            + (hook[1] if hook else "dessin")
            + "'\n"
        )
    else:
        if "conky.config" not in text:
            raise ValueError("Attendu : projet .monconky, Lua ou configuration Conky 1.10 et plus")
        p["source"] = text
        p["lua"] = bool(re.search(r"\blua_(?:load|draw_hook)", text))
        for name, field in (
            ("minimum_width", "width"),
            ("minimum_height", "height"),
            ("gap_x", "gap_x"),
            ("gap_y", "gap_y"),
        ):
            m = re.search(r"\b" + name + r"\s*=\s*(\d{1,5})\b", text)
            if m:
                p[field] = min(4096, max(0 if name.startswith("gap") else 48, int(m[1])))
        pos = re.search(r"""\balignment\s*=\s*['"](\w+)""", text)
        if pos and pos[1] in doc.FACES:
            p["anchor"] = pos[1]
        interval = re.search(r"\bupdate_interval\s*=\s*(\d+(?:\.\d+)?)", text)
        if interval:
            p["interval"] = min(3600, max(0.1, float(interval[1])))
        m = LOAD.search(text)
        if m:
            for file in m[1].split():
                if not re.fullmatch(r"(?:\./)?[\w.-]+\.lua", file):
                    continue
                other = path.parent / file
                if other.is_file() and not other.is_symlink():
                    p["scripts"][other.name] = read(other)
    p["note"] = "Source conservée, jamais exécutée. Ouvre « Sources » pour la modifier ou récupérer ses objets."
    rings.load(p)
    doc.encode(p)
    return p


def fragments(p):
    """Proposition de conversion, jamais automatique. Le calque d'origine reste disponible jusqu'à confirmation."""
    result = []
    conf = p["source"]
    colors = dict(re.findall(r"""\b(color\d+)\s*=\s*['"]#?([a-fA-F0-9]{6})['"]""", conf))
    default = re.search(r"""\bfont\s*=\s*['"]([^'"]+)""", conf)
    normal = default[1] if default else "Sans:size=11"
    font, color, y = normal, doc.WHITE, 0
    body = TEXT.search(conf)
    lines = body[2].strip("\n").splitlines() if body else []
    for line in lines:
        x, h, align = 0, 0, "left"
        for part in re.split(r"(\$\{(?:voffset|offset|goto|alignr|alignc|font|color\d*)\b[^}]*\})", line):
            if not part:
                continue
            if re.fullmatch(r"\$\{(?:voffset|offset|goto|alignr|alignc|font|color\d*)\b[^}]*\}", part):
                name, _, arg = part[2:-1].partition(" ")
                n = int(arg) if re.fullmatch(r"-?\d{1,4}", arg) else 0
                if name == "font":
                    font = arg or normal
                elif name.startswith("color"):
                    col = arg.lstrip("#") or colors.get(name, doc.WHITE)
                    color = col if re.fullmatch("[a-fA-F0-9]{6}", col) else doc.WHITE
                elif name == "voffset":
                    y += n
                elif name == "offset":
                    x += n
                elif name == "goto":
                    x = n
                else:
                    align = "right" if name == "alignr" else "center"
                    x = n
                continue
            m = re.search(r"(pixelsize|size)=(\d{1,3})", font)
            size = max(4, min(300, round(int(m[2]) * (1 if m[1] == "pixelsize" else 4 / 3)))) if m else 15
            face = font.split(":")[0]
            w = max(10, p["width"] - x)
            bar = re.fullmatch(
                r"\$\{(cpubar|membar|swapbar|fs_bar|battery_bar)\s+(?:(cpu\d+)\s+)?(\d+),(\d+)(?:\s+([^}]+))?\}",
                part,
            )
            graph = re.fullmatch(r"\$\{(downspeed|upspeed|cpu|mem)graph\s+(?:(\S+)\s+)?(\d+),(\d+)[^}]*\}", part)
            if bar:
                kind, cpu, gh, gw, arg = bar.groups()
                value = next(expr for expr, option in BARS.items() if option == kind)
                if cpu and kind == "cpubar":
                    value = "${cpu " + cpu + "}"
                if arg and kind in ("battery_bar", "fs_bar"):
                    value = "${" + ("battery_percent " if kind == "battery_bar" else "fs_used_perc ") + arg + "}"
                item = doc.layer(
                    "bar",
                    p["width"] - x - int(gw) if align == "right" else x,
                    y,
                    int(gw),
                    int(gh),
                    color=color,
                    value=value,
                )
            elif graph:
                kind, dev, gh, gw = graph.groups()
                network = kind in ("downspeed", "upspeed")
                if network:
                    value = "${" + kind + "f " + (dev or "eth0") + "}"
                elif kind == "cpu" and dev:
                    value = "${cpu " + dev + "}"
                else:
                    value = doc.DATA["Processeur" if kind == "cpu" else "Mémoire vive"]
                item = doc.layer(
                    "plot",
                    p["width"] - x - int(gw) if align == "right" else x,
                    y,
                    int(gw),
                    int(gh),
                    value=value,
                    maximum=1024 if network else 100,
                    stroke=2,
                )
            else:
                item = doc.text(
                    part,
                    0 if align == "right" else x,
                    y,
                    w,
                    size + 5,
                    size,
                    color,
                    "bold" in font.lower(),
                    align,
                    part[:32],
                )
                if re.fullmatch(r"[\w .+-]{1,100}", face):
                    item["font"] = face
            result.append(item)
            if len(result) > 512:
                raise ValueError("Plus de 512 objets. Conserve plutôt la source.")
            h = max(h, item["h"])
            x += round(size * 0.6 * len(part))
        y += h or 16
    # Tables à une ligne des anneaux de Monconky et des rings Conky classiques.
    for source in p["scripts"].values():
        for line in source.splitlines():
            fields = {
                m[1]: (m[2] if m[2] is not None else m[3])
                for m in re.finditer(r"""(\w+)\s*=\s*(?:['"]([^'"]*)['"]|(0x[\da-fA-F]+|-?\d+(?:\.\d+)?))""", line)
            }
            r = fields.get("rayon", fields.get("radius"))
            if not (r and "x" in fields and "y" in fields and ("valeur" in fields or "name" in fields)):
                continue
            expr = fields.get("valeur") or "${" + (fields["name"] + " " + fields.get("arg", "")).strip() + "}"
            stroke = int(float(fields.get("epaisseur", fields.get("thickness", 6))))
            diameter = int(float(r) * 2) + stroke
            x, y = (round(float(fields[k]) - diameter / 2) for k in ("x", "y"))
            start = float(fields.get("start_angle", 130))
            result += [
                doc.layer(
                    "ring",
                    x,
                    y,
                    diameter,
                    diameter,
                    value=expr,
                    stroke=stroke,
                    maximum=float(fields.get("max", 100)),
                    start=start,
                    sweep=float(fields.get("end_angle", 410)) - start,
                    color=fields.get("couleur", fields.get("fg_colour", doc.PURPLE))[-6:],
                    rail=fields.get("rail", fields.get("bg_colour", doc.RAIL))[-6:],
                ),
                doc.text(expr + "%", x, y, diameter, diameter, 14, doc.WHITE, True, "center"),
            ]
    if not result:
        raise ValueError(
            "Aucune ligne ou table d’anneaux reconnue. Tu peux conserver la source et ajouter des objets."
        )
    q = dict(p, items=result + p["items"], source="", scripts={}, note="", linked="")
    q["height"] = min(4096, max(p["height"], doc.bounds(q["items"])[3]))
    return doc.validate(q)


def native_meter(o):
    key = o["value"]
    size = f"{o['h']},{o['w']}"
    if o["kind"] == "bar" and key in BARS:
        extra = {"battery_bar": " BAT0", "fs_bar": " /"}.get(BARS[key], "")
        return "${" + BARS[key] + " " + size + extra + "}"
    if o["kind"] == "bar":
        cpu = re.fullmatch(r"\$\{cpu (cpu\d+)\}", key)
        if cpu:
            return "${cpubar " + cpu[1] + " " + size + "}"
        bat = re.fullmatch(r"\$\{battery_percent (BAT\d+)\}", key)
        if bat:
            return "${battery_bar " + size + " " + bat[1] + "}"
    if o["kind"] == "plot":
        what = PLOTS.get(key)
        cpu = re.fullmatch(r"\$\{cpu (cpu\d+)\}", key)
        if cpu:
            what = "cpugraph " + cpu[1]
        dev = re.fullmatch(r"\$\{(up|down)speedf ([\w.-]+)\}", key)
        if dev:
            what = dev[1] + "speedgraph " + dev[2]
        if what:
            return "${" + what + " " + size + " " + o["color"] + " " + o["second"] + "}"
    return None


def incompatible(p):
    """Aucune perte silencieuse au passage en natif."""
    if p["lua"]:
        return []
    bad = []
    if p["scripts"] or "lua_load" in p["source"]:
        bad.append("Source Lua")
    for o in p["items"]:
        if o["visible"] and o["effect"] != "none":
            bad.append(o["name"])
        if not o["visible"] or o["kind"] in doc.STATIC:
            continue
        if (o["kind"] != "text" and not native_meter(o)) or o["rotation"] or o["threshold"]:
            bad.append(o["name"])
    return bad


KNOWN = re.compile(
    "|".join(map(re.escape, doc.DATA.values()))
    + r"|\$\{(?:time %A %-d %B|cpu cpu[0-9]{1,3}|battery_percent BAT[0-9]{1,2}|(?:up|down)speedf? [\w.-]{1,15})\}"
)


def allowed(s):
    # Un seul passage, pour ne jamais accepter des variables imbriquées par substitution.
    rest = KNOWN.sub("", s)
    return not any(ch in rest for ch in "$\\\r\n#") and "]]" not in rest


def safe_preview(p):
    return (
        not p["source"]
        and not p["scripts"]
        and not incompatible(p)
        and all(allowed(o["text"]) and allowed(o["value"]) for o in p["items"])
    )


def detach(p):
    """Copie graphique indépendante, sans les fonctions ni les autres sources importées."""
    return dict(
        p, items=[dict(o, slot=-1) for o in p["items"]], scripts={}, linked="", source="", note="", lua=True
    )


def rehearsal(p):
    """Recréer les jauges en n'utilisant que notre moteur et les capteurs autorisés."""
    doc.validate(p)
    if not p["linked"]:
        return p
    result = detach(p)
    for o in result["items"]:
        if o["kind"] == "dial" and not allowed(o["value"]):
            o["value"] = ""
    return result


def lua_string(value):
    return '"' + "".join(("\\%03d" % ord(c) if ord(c) < 32 else "\\" + c if c in '"\\' else c) for c in value) + '"'


def lua_data(o, index):
    parts = []
    for key, v in o.items():
        if key in doc.MOTION and o["effect"] == "none":
            continue
        if key in ("name", "locked", "visible", "png"):
            continue
        if key in ("color", "second", "rail", "alert", "mid_color", "low_color"):
            value = "0x" + v
        elif key == "points":
            value = "{" + ",".join("{%s,%s}" % tuple(pair) for pair in v) + "}"
        elif isinstance(v, str):
            value = lua_string(v)
        else:
            value = json.dumps(v)
        parts.append(key + "=" + value)
    if o["kind"] == "image":
        parts.append('file="./image-%d.png"' % index)
    if o["effect"] != "none":
        from .motion import track

        points = ",".join("{%.4f,%.4f,%.9g}" % pt for pt in track(o))
        parts.append("track={" + points + "}")
    return "    {" + ", ".join(parts) + "},"


def native(p, items):
    """Une seule ligne logique : les voffset s'additionnent, goto fixe l'abscisse."""
    chunks = ["${image ./fond.png -p 0,0 -n}"] if any(o["kind"] in doc.STATIC for o in items) else []
    cursor = 0
    # Xft aligne la ligne entière sur le plus grand ascendant, même après un goto.
    biggest = max([10] + [o["size"] for o in items if o["kind"] == "text"])
    for o in sorted(items, key=lambda a: a["y"]):
        if o["kind"] in doc.STATIC:
            continue
        x, y = o["x"], o["y"]
        prefix = "${color " + o["color"] + "}"
        if o["kind"] == "text":
            s = o["size"]
            prefix += "${font " + o["font"] + (":bold" if o["bold"] else "") + ":pixelsize=%d}" % s
            y += round((o["h"] + s) / 2 - biggest)
            at = {
                "left": "${goto %d}" % x,
                "right": "${alignr %d}" % (p["width"] - x - o["w"]),
                "center": "${alignc %d}" % (x + o["w"] // 2 - p["width"] // 2),
            }[o["align"]]
            value = o["text"]
        else:
            y -= biggest - 10
            at = "${goto %d}" % x
            value = native_meter(o)
        chunks.append("${voffset %d}" % (y - cursor) + prefix + at + value + "${font}${color}")
        cursor = y
    return "".join(chunks) or " "


def sources(p):
    doc.validate(p)
    if incompatible(p):
        raise ValueError("Passe en Lua ou masque ces calques : " + ", ".join(incompatible(p)))
    items = [o for o in p["items"] if o["visible"]]
    result = dict(p["scripts"])
    if p["linked"]:
        result[p["linked"]] = rings.rewrite(p)
        items = [o for o in items if o["kind"] != "dial"]
    config = p["source"] or CONFIG
    settings = dict(
        minimum_width=p["width"],
        maximum_width=p["width"],
        minimum_height=p["height"],
        alignment=p["anchor"],
        gap_x=p["gap_x"],
        gap_y=p["gap_y"],
        update_interval=p["interval"],
    )
    if p["lua"] and items:
        name = "atelier.lua"
        while name in result:
            name = "mc-" + name
        code = Path(__file__).with_name("dessin.lua").read_text(encoding="utf-8")
        if any(o["effect"] != "none" for o in items):
            code += "\n" + Path(__file__).with_name("effets.lua").read_text(encoding="utf-8")
        if all(o["kind"] == "dial" and o["value"] for o in items):
            data = rings.standalone(items)
        else:
            rows = [lua_data(o, i) for i, o in enumerate(items)]
            data = "local calques = {\n" + "\n".join(rows) + "\n}\n"
        result[name] = HEADER + data + code
        original = LOAD.search(p["source"])
        settings["lua_load"] = ((original[1] + " ") if original else "") + "./" + name
        hook = "lua_draw_hook_post" if "lua_draw_hook_pre" in p["source"] else "lua_draw_hook_pre"
        if hook in p["source"]:
            raise ValueError("Les deux hooks de dessin sont occupés. Libère un hook dans Sources.")
        settings[hook] = "monconky_atelier"
    elif not p["lua"] and items:
        content = lua_string(native(p, items))
        if p["source"]:
            config += "\nconky.text = " + content + " .. '\\n' .. (conky.text or '')"
        else:
            config = config.replace("conky.text = [[ ]]", "conky.text = " + content)
    config += "\n\n-- Dimensions et placement de l’atelier\n"
    for k, v in settings.items():
        config += "conky.config.%s = %s\n" % (k, json.dumps(v, ensure_ascii=False))
    result["conky.conf"] = HEADER + config
    return result


def export(p, parent):
    """Jamais de réutilisation d'un export, même si deux projets portent le même nom."""
    files = sources(p)
    data = doc.encode(p)
    stem = re.sub(r"[^\w-]+", "-", p["title"].lower()).strip("-")[:48] or "conky"
    folder = Path(tempfile.mkdtemp(prefix=stem + "-", dir=parent))
    for name, source in files.items():
        (folder / name).write_text(source, encoding="utf-8")
    (folder / "projet.monconky").write_text(data, encoding="utf-8")
    items = [o for o in p["items"] if o["visible"] and not (p["linked"] and o["kind"] == "dial")]
    if p["lua"]:
        for i, o in enumerate(items):
            if o["kind"] == "image":
                (folder / f"image-{i}.png").write_bytes(base64.b64decode(o["png"]))
    elif any(o["kind"] in doc.STATIC for o in items):
        bg = cairo.ImageSurface(cairo.FORMAT_ARGB32, p["width"], p["height"])
        draw_all(cairo.Context(bg), p, Demo(), fixed=True)
        bg.write_to_png(str(folder / "fond.png"))
    return folder
