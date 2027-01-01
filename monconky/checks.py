"""Ce qui cloche entre un Conky et cette machine. On le dit, on ne corrige rien."""
import os
import re
import subprocess

_NET = re.compile(r"\$\{(?:if_up|downspeed\w*|upspeed\w*|totaldown|totalup|addrs?|wireless_\w+)\s+([\w.:-]+)")
_BATTERY = re.compile(r"\b(BAT\d+)\b")
_FONT = re.compile(r"\$\{font\s+([^:}]+)")
_LUA_FONT = re.compile(r"(?:cairo_select_font_face\s*\(\s*\w+\s*,\s*|font_name\s*=\s*)[\"']([^\"']+)[\"']")
_PATH = re.compile(r"(?:~|/home/[\w.-]+)/[\w./+-]+\.(?:sh|py|lua|png|jpe?g|svg)\b")
_KEY = re.compile(r"\b(?:api_?key|appid|token)\s*=\s*[\"']?[0-9A-Za-z]{20,}", re.I)


def interfaces(root="/sys/class/net"):
    """Cartes réseau de la machine, celle qui sert d'abord."""
    def rank(n):
        try:
            with open(f"{root}/{n}/operstate") as f:
                up = f.read().strip() == "up"
        except OSError:
            up = False
        return not up, n
    return sorted((n for n in os.listdir(root) if n != "lo"), key=rank) if os.path.isdir(root) else []


def fonts():
    try:
        out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, errors="replace", timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {n.strip().lower() for line in out.splitlines() for n in line.split(",")}


def look(conky, nets=None, batteries=None, installed=None):
    """Des phrases, [] si tout va bien."""
    text = "\n".join(conky.texts())
    nets = interfaces() if nets is None else nets
    if batteries is None:
        base = "/sys/class/power_supply"
        batteries = [n for n in (os.listdir(base) if os.path.isdir(base) else []) if n.startswith("BAT")]
    installed = fonts() if installed is None else installed
    found = []
    real = [n for n in nets if re.match(r"(wl|en|eth|ww)", n)]
    for name in sorted(set(_NET.findall(text))):
        # une carte absente, pas un VPN coupé : celui-là revient
        if name not in nets and re.match(r"(wl|en|eth|ww)", name):
            hint = f" Ici, c'est « {real[0]} »." if real else ""
            found.append(f"Carte réseau « {name} » introuvable : le débit reste à zéro.{hint}")
    for name in sorted(set(_BATTERY.findall(text)) - set(batteries)):
        found.append(f"Batterie « {name} » introuvable." + (f" Ici, c'est « {batteries[0]} »." if batteries else ""))
    if installed is not None:
        for name in sorted({n.strip() for n in _FONT.findall(text) + _LUA_FONT.findall(text)}):
            if name and name.lower() not in installed:
                found.append(f"Police « {name} » pas installée : une autre la remplace.")
    for path in sorted(set(_PATH.findall(text))):
        full = os.path.expanduser(path)
        if not os.path.exists(full):
            found.append(f"Fichier absent : {path}")
        elif full.endswith((".sh", ".py")):
            try:
                with open(full, errors="replace") as f:
                    if _KEY.search(f.read(200_000)):
                        found.append(f"{os.path.basename(path)} contient une clé personnelle : à retirer avant de partager ce Conky.")
            except OSError:
                pass
    return found
