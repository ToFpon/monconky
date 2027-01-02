"""Éditer les tables Lua de jauges littérales sans exécuter ni reformater leur programme."""

import re
from dataclasses import dataclass

from . import document as doc

TOKEN = re.compile(
    r"""--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"""
    r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|[a-zA-Z_]\w*|0[xX][0-9a-fA-F]+|-?\d+(?:\.\d+)?|\S""",
    re.S,
)
NAMES = {
    "fg_color": "color",
    "bg_color": "rail",
    "high_color": "alert",
    "middle_color": "mid_color",
    "low_color": "low_color",
    "threshold_high": "high",
    "threshold_middle": "mid",
    "threshold_low": "low",
    "battery_critical": "critical",
    "battery_low": "reserve",
    "battery_middle": "enough",
    "rounded": "rounded",
    "label": "caption",
    "max": "maximum",
    "thickness": "stroke",
}
REQUIRED = {
    "x",
    "y",
    "radius",
    "thickness",
    "max",
    "name",
    "arg",
    "start_angle",
    "end_angle",
    "bg_color",
    "fg_color",
    "fg_alpha",
    "bg_alpha",
}


@dataclass
class Entry:
    start: int
    end: int
    values: dict
    spans: dict


def literal(s):
    if s in ("true", "false"):
        return s == "true"
    if s.startswith(("0x", "0X")):
        return "%06X" % int(s, 16)
    if s[0] in ("'", '"'):
        if re.search(r"""\\[^'"\\]""", s):
            raise ValueError("Échappement Lua complexe")
        return re.sub(r"""\\(['"\\])""", r"\1", s[1:-1])
    return float(s) if "." in s else int(s)


def scan(source):
    """N'accepte qu'une suite de tables littérales. En cas de doute, garder la source opaque."""
    tokens = (m for m in TOKEN.finditer(source) if not m[0].startswith("--"))

    def get():
        return next(tokens)

    def expect(word):
        token = get()
        if token[0] != word:
            raise ValueError("Table Lua non littérale")
        return token

    for name in tokens:
        if name[0] == "system_rings":
            break
    else:
        raise ValueError("Table non reconnue")
    expect("=")
    start = expect("{").end()
    entries = []
    token = get()
    while token[0] == "{":
        left, values, spans = token.start(), {}, {}
        token = get()
        while token[0] != "}":
            k = token[0]
            if not k.isidentifier() or k in values:
                raise ValueError("Champ non reconnu")
            expect("=")
            v = get()
            values[k] = literal(v[0])
            spans[k] = v.span()
            token = get()
            if token[0] in (",", ";"):
                token = get()
            elif token[0] != "}":
                raise ValueError("Expression calculée")
        if not REQUIRED <= values.keys():
            raise ValueError("Jauge incomplète")
        entries.append(Entry(left, token.end(), values, spans))
        token = get()
        if token[0] in (",", ";"):
            token = get()
        elif token[0] != "}":
            raise ValueError("Séparateur manquant")
    if token[0] != "}" or not entries or len(entries) > 512:
        raise ValueError("Table vide ou trop grande")
    return start, token.start(), entries


def load(p):
    for name, lua in p["scripts"].items():
        try:
            _, _, entries = scan(lua)
            items = []
            font = re.search(r"""cairo_select_font_face\s*\(\s*\w+\s*,\s*['"]([\w .+-]+)['"]""", lua)
            for i, entry in enumerate(entries):
                v = entry.values
                radius = v["radius"]
                if not all(isinstance(v[k], str) for k in ("name", "arg")):
                    raise ValueError("Nom de jauge non littéral")
                o = doc.layer(
                    "dial",
                    round(v["x"] - radius),
                    round(v["y"] - radius),
                    round(radius * 2),
                    round(radius * 2),
                    name=v["name"][:100],
                    slot=i,
                    start=v["start_angle"],
                    sweep=v["end_angle"] - v["start_angle"],
                    value="${" + (v["name"] + " " + v["arg"]).strip() + "}",
                    caption="",
                    rounded=False,
                    size=v.get("mc_size", 16),
                    font=v.get("mc_font", font[1] if font else "Sans"),
                    unit=v.get("mc_unit", "%"),
                    back=100 * v["bg_alpha"],
                    opacity=100 * v["fg_alpha"],
                )
                o.update({field: v[k] for k, field in NAMES.items() if k in v})
                items.append(o)
            q = dict(p, linked=name, items=items, lua=True)
            _, _, x, y = doc.bounds(items)
            if "minimum_width" not in p["source"]:
                q["width"] = min(4096, max(48, x + 18))
            if "minimum_height" not in p["source"]:
                q["height"] = min(4096, max(48, y + 18))
            q["note"] = (
                "Jauges liées au Lua · les fonctions sont conservées. Les effets externes ne tournent pas dans l’atelier."
            )
            doc.validate(q)
            p.update(q)
            return True
        except (ValueError, StopIteration, KeyError, TypeError, OverflowError):
            continue
    return False


def fields(o):
    m = re.fullmatch(r"\$\{([a-zA-Z_]\w*)(?: ([^{}\r\n]*))?\}", o["value"].strip())
    if not m:
        raise ValueError("Une jauge liée attend une variable, par exemple ${cpu cpu1}")
    d = {k: o[field] for k, field in NAMES.items()}
    d.update(
        name=m[1],
        arg=m[2] or "",
        x=o["x"] + o["w"] / 2,
        y=o["y"] + o["h"] / 2,
        radius=min(o["w"], o["h"]) / 2,
        start_angle=o["start"],
        end_angle=o["start"] + o["sweep"],
        bg_alpha=o["back"] / 100,
        fg_alpha=o["opacity"] / 100,
        mc_font=o["font"],
        mc_size=o["size"],
        mc_unit=o["unit"],
    )
    return d


def code(k, v):
    if k.endswith("_color"):
        return "0x" + v
    if isinstance(v, str):
        return "'" + v.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r") + "'"
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(int(v)) if int(v) == v else str(round(v, 12))


def format_block(d):
    return "{\n        " + ",\n        ".join(k + " = " + code(k, v) for k, v in d.items()) + ",\n    }"


def standalone(items):
    """Un script de jauges créé de zéro reste éditable même séparé du projet."""
    data = ",\n    ".join(format_block(fields(o)) for o in items)
    return (
        "local system_rings = {\n    "
        + data
        + "\n}\n"
        + """
local calques = {}
for i, r in ipairs(system_rings) do
    local arg = r.arg ~= '' and (' ' .. r.arg) or ''
    calques[i] = {
        kind='dial', x=r.x-r.radius, y=r.y-r.radius, w=r.radius*2, h=r.radius*2,
        rotation=0, opacity=r.fg_alpha*100, back=r.bg_alpha*100, stroke=r.thickness,
        start=r.start_angle, sweep=r.end_angle-r.start_angle, rounded=r.rounded,
        color=r.fg_color, rail=r.bg_color, alert=r.high_color, mid_color=r.middle_color, low_color=r.low_color,
        high=r.threshold_high, mid=r.threshold_middle, low=r.threshold_low, maximum=r.max,
        critical=r.battery_critical, reserve=r.battery_low, enough=r.battery_middle,
        font=r.mc_font, size=r.mc_size, caption=r.label, unit=r.mc_unit,
        value='${' .. r.name .. arg .. '}'
    }
end
"""
    )


def rewrite(p):
    """Ne toucher qu'aux valeurs modifiées. Les champs privés et les fonctions survivent à la copie."""
    s = p["scripts"][p["linked"]]
    try:
        start, end, rows = scan(s)
    except (ValueError, StopIteration) as e:
        raise ValueError("Table de jauges illisible") from e
    layers = [o for o in p["items"] if o["kind"] == "dial" and o["visible"]]
    blocks = []
    for o in layers:
        d = fields(o)
        if o["slot"] == -1:
            blocks.append(format_block(d))
            continue
        if o["slot"] >= len(rows):
            raise ValueError("Jauge sans modèle")
        entry = rows[o["slot"]]
        block = s[entry.start : entry.end]
        changes = []
        for k, (a, b) in entry.spans.items():
            if k in d and d[k] != entry.values[k]:
                if k in ("bg_alpha", "fg_alpha") and abs(d[k] - entry.values[k]) < 1e-12:
                    continue
                changes.append((a - entry.start, b - entry.start, code(k, d[k])))
        for a, b, value in sorted(changes, reverse=True):
            block = block[:a] + value + block[b:]
        # Un changement de type (batterie → processeur, par exemple) peut requérir des clés nouvelles.
        needed = (
            {"battery_critical", "battery_low", "battery_middle"}
            if d["name"] == "battery_percent"
            else {"threshold_high", "threshold_middle", "threshold_low", "high_color", "middle_color", "low_color"}
        )
        defaults = doc.layer("dial", caption="", rounded=False)
        missing = sorted(
            k
            for k in (needed | {"label", "rounded"}) - entry.values.keys()
            if d[k] != defaults[NAMES[k]] or d["name"] != entry.values["name"]
        )
        if missing:
            block = "{ " + " ".join(k + " = " + code(k, d[k]) + "," for k in missing) + block[1:]
        blocks.append(block)
    if len(blocks) == len(rows):
        for r, block in reversed(list(zip(rows, blocks))):
            s = s[: r.start] + block + s[r.end :]
        return s
    return s[:start] + "\n    " + ",\n    ".join(blocks) + "\n" + s[end:]
