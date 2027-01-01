"""Les couleurs : lire celles du fond, trouver celles d'un Conky, les remplacer. Sans GTK ni fichier."""
import colorsys
import re

WHITE, INK = (255, 255, 255), (22, 20, 28)
NAMES = {"white": WHITE, "black": (0, 0, 0), "grey": (190, 190, 190), "gray": (190, 190, 190), "red": (255, 0, 0),
         "green": (0, 255, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0), "orange": (255, 165, 0), "cyan": (0, 255, 255),
         "magenta": (255, 0, 255), "lightgrey": (211, 211, 211), "lightgray": (211, 211, 211), "darkgrey": (169, 169, 169),
         "darkgray": (169, 169, 169), "purple": (160, 32, 240), "pink": (255, 192, 203), "brown": (165, 42, 42)}


def hex_of(c):
    return "%02X%02X%02X" % tuple(c)


def parse(text):
    """« FF7400 », « #FF7400 », « white » → (r, v, b), sinon None."""
    text = text.lstrip("#")
    if re.fullmatch(r"[0-9A-Fa-f]{6}", text):
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    return NAMES.get(text.lower())


def luminance(c):
    r, g, b = (x / 3294.6 if x <= 10 else ((x / 255 + .055) / 1.055) ** 2.4 for x in c)
    return .2126 * r + .7152 * g + .0722 * b


def ratio(a, b):
    """Contraste entre deux luminances, comme pour les pages Web : 1 (invisible) à 21."""
    return (max(a, b) + .05) / (min(a, b) + .05)


def hls(c):
    h, l, s = colorsys.rgb_to_hls(*(x / 255 for x in c))
    return h * 360, l, s


def rgb(h, l, s):
    return tuple(round(255 * x) for x in colorsys.hls_to_rgb(h % 360 / 360, l, s))


def is_neutral(c):
    return max(c) - min(c) < 32


def is_alert(hue):
    """Rouge, orange, jaune : dans un Conky, ils disent « attention ». Ils le restent."""
    return hue <= 75 or hue >= 335


class Zone:
    """Ce qu'il y a derrière un Conky : pixels = [(r, v, b), …]."""

    def __init__(self, pixels):
        lums = sorted(map(luminance, pixels))
        n = len(lums)
        self.dark, self.mid, self.light = lums[n * 8 // 100], lums[n // 2], lums[min(n - 1, n * 92 // 100)]
        self.mean = tuple(round(sum(p[i] for p in pixels) / n) for i in range(3))
        on_white, on_ink = ratio(1, self.light), ratio(luminance(INK), self.dark)
        # le blanc d'abord : c'est l'écriture habituelle d'un Conky, et le foncé gagne seulement sur un fond vraiment clair
        self.text = WHITE if on_white * 1.6 >= on_ink else INK
        self.contrast = on_white if self.text == WHITE else on_ink

    @property
    def hard(self):
        """Fond mouvementé, petit texte difficile à lire : il lui faut une ombre."""
        return self.contrast < 4.5


def hues(pixels, count=4):
    """Les teintes qui comptent dans une image, la plus présente d'abord (degrés)."""
    bins = [0.0] * 36
    for p in pixels:
        h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in p))
        bins[int(h * 36) % 36] += s ** 1.5 * v
    smooth = [bins[i - 1] / 2 + bins[i] + bins[(i + 1) % 36] / 2 for i in range(36)]
    if max(smooth) < len(pixels) * .004:
        return []                                   # image grise
    found = []
    for i in sorted(range(36), key=lambda i: -smooth[i]):
        if all(min(abs(i - j), 36 - abs(i - j)) >= 5 for j in found) and smooth[i] > 0:
            found.append(i)
    return [i * 10 + 5 for i in found[:count]]


def fit(hue, sat, zone, want):
    """Cette teinte, assez claire ou assez foncée pour se voir sur cette zone."""
    best = None
    for step in range(20, 90):
        c = rgb(hue, step / 100, sat)
        if ratio(luminance(c), zone.mid) >= want and (best is None or abs(step - 58) < best[0]):
            best = (abs(step - 58), c)
    return best[1] if best else zone.text


class Mood:
    """Une humeur : deux teintes et leur force. hues vide = l'écriture sert de couleur."""

    def __init__(self, id, name, hues, sat):
        self.id, self.name, self.hues, self.sat = id, name, hues, sat

    def accents(self, zone, calm):
        """Les couleurs vives sur cette zone. calm : pas de teinte d'alerte (ce Conky en a déjà)."""
        pool = [h for h in self.hues if not (calm and is_alert(h))]
        if self.hues and not pool:
            pool = [200]
        return [fit(h, self.sat, zone, 2.6) for h in pool] or [zone.text]


def moods(image_hues):
    base = image_hues or [215]
    return [Mood("accord", "Accordée", base, .75),
            Mood("contraste", "Contrastée", [(h + 180) % 360 for h in base], .8),
            Mood("douce", "Douce", base, .32),
            Mood("sobre", "Sobre", [], 0)]


# -- où sont les couleurs dans un Conky ---------------------------------------------------------------
_HEX = r"[0-9A-Fa-f]{6}"
_CONFIG = re.compile(r"(\b(?:default_color|color\d)\s*=\s*)(['\"])(#?\w+)\2")
_INLINE = re.compile(r"(\$\{color\s+)(#?\w+)(\s*\})")
_GRAPH = re.compile(r"(\$\{\w*graph\b[^}]*?)\b(%s)(\s+)(%s)\b" % (_HEX, _HEX))
_LUA_HEX = re.compile(r"\b0x(%s)\b" % _HEX)
_LUA_RGB = re.compile(r"(cairo_set_source_rgba?\s*\(\s*\w+\s*,\s*)([\d.]+)(\s*,\s*)([\d.]+)(\s*,\s*)([\d.]+)")


def swap(text, change):
    """Le texte d'un .conf ou d'un .lua, chaque couleur remplacée par change(couleur). Le reste est gardé à la lettre."""
    def one(c):
        return hex_of(change(c))

    def named(m):
        c = parse(m[3])
        return m[0] if c is None else f"{m[1]}{m[2]}{one(c)}{m[2]}"

    def inline(m):
        c = parse(m[2])
        return m[0] if c is None else f"{m[1]}{one(c)}{m[3]}"

    def rgba(m):
        values = [float(m[i]) for i in (2, 4, 6)]
        if max(values) > 1:
            return m[0]
        r, g, b = (f"{x / 255:.3f}" for x in change(tuple(round(v * 255) for v in values)))
        return f"{m[1]}{r}{m[3]}{g}{m[5]}{b}"

    text = _CONFIG.sub(named, text)
    text = _INLINE.sub(inline, text)
    text = _GRAPH.sub(lambda m: f"{m[1]}{one(parse(m[2]))}{m[3]}{one(parse(m[4]))}", text)
    text = _LUA_HEX.sub(lambda m: "0x" + one(parse(m[1])), text)
    return _LUA_RGB.sub(rgba, text)


def colours(texts):
    """Toutes les couleurs trouvées, dans l'ordre, répétitions comprises."""
    found = []
    for text in texts:
        swap(text, lambda c: found.append(c) or c)
    return found


class Dress:
    """L'habit d'un Conky : chaque couleur d'origine → la nouvelle, selon son rôle."""

    def __init__(self, texts, zone, mood):
        self.zone = zone
        vivid = [c for c in colours(texts) if not is_neutral(c)]
        groups = []                                 # teintes voisines = une même couleur vive
        for c in sorted(set(vivid), key=lambda c: -vivid.count(c)):
            h = hls(c)[0]
            if not is_alert(h) and not any(min(abs(h - g), 360 - abs(h - g)) < 30 for g in groups):
                groups.append(h)
        self.main = None
        if not groups and vivid:                    # thème tout orange : sa couleur principale n'est pas une alerte
            self.main = max(set(vivid), key=vivid.count)
        self.groups = groups
        has_alerts = any(is_alert(hls(c)[0]) and c != self.main for c in vivid)
        self.accents = mood.accents(zone, has_alerts)

    def __call__(self, c):
        zone = self.zone
        if is_neutral(c):
            if luminance(c) > .35:
                return zone.text
            return tuple(round(t * .45 + b * .55) for t, b in zip(zone.text, zone.mean))    # rail d'une jauge, cadre
        h, _l, s = hls(c)
        if c == self.main:
            return self.accents[0]
        if is_alert(h):
            return c if ratio(luminance(c), zone.mid) >= 2 else fit(h, max(s, .8), zone, 2.2)
        index = min(range(len(self.groups)), key=lambda i: min(abs(h - self.groups[i]), 360 - abs(h - self.groups[i])))
        return self.accents[index % len(self.accents)]
