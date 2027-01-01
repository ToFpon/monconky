"""Les Conky en marche : les trouver, en faire une copie habillée, les remplacer, les rendre."""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import time

from . import skin


def data_dir():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "monconky")


def write_safe(path, text):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read(path):
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


class Conky:
    """Un Conky de l'utilisateur. Ses fichiers sont lus, jamais écrits."""

    def __init__(self, conf, cwd, pid=0, args=()):
        self.conf, self.cwd, self.pid, self.args = conf, cwd, pid, list(args)
        self.text = read(conf)
        self.zone = None
        self.luas = []
        m = re.search(r"\blua_load\s*=\s*(['\"])(.*?)\1", self.text, re.S)
        for part in (shlex.split(m[2]) if m else []):
            path = os.path.join(cwd, os.path.expandvars(os.path.expanduser(part)))
            if os.path.isfile(path):
                self.luas.append((path, read(path)))

    @property
    def name(self):
        return os.path.splitext(os.path.basename(self.conf))[0]

    @property
    def supported(self):
        """Syntaxe d'aujourd'hui (Conky 1.10 et après)."""
        return "conky.config" in self.text

    def texts(self):
        return [self.text] + [t for _p, t in self.luas]

    def write_copy(self, folder, dress=None, **settings):
        """Une copie dans folder, habillée par dress, avec ces réglages en plus. Rend le chemin du .conf."""
        os.makedirs(folder, exist_ok=True)
        change = (lambda t: skin.swap(t, dress)) if dress else (lambda t: t)
        names = []
        for i, (path, text) in enumerate(self.luas):
            copy = os.path.join(folder, f"{i}-{os.path.basename(path)}")
            write_safe(copy, change(text))
            names.append(copy)
        if names:
            settings["lua_load"] = " ".join(names)
        if dress and (dress.zone.hard or dress.zone.text == skin.INK):
            # l'ombre de Conky est noire d'office : sous une écriture foncée, elle bave
            under = skin.hex_of(skin.INK if dress.zone.text == skin.WHITE else skin.WHITE)
            settings.update(draw_shades=dress.zone.hard, default_shade_color=under, default_outline_color=under)
        # un .conf est du Lua : un réglage ajouté à la fin remplace celui du début, sans toucher au reste
        extra = "".join(f"\nconky.config.{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in settings.items())
        conf = os.path.join(folder, os.path.basename(self.conf))
        write_safe(conf, change(self.text) + "\n" + extra + "\n")
        return conf

    def key(self):
        return [self.conf, self.cwd, self.args]


def _config_of(argv, cwd):
    """(.conf, autres options) d'après la ligne de commande."""
    conf, rest, i = None, [], 1
    while i < len(argv):
        a = argv[i]
        if a in ("-c", "--config", "-p", "--pause") and i + 1 < len(argv):
            if a in ("-c", "--config"):
                conf = argv[i + 1]
            i += 1
        elif a.startswith("--config="):
            conf = a.split("=", 1)[1]
        elif a.startswith("-c") and not a.startswith("--"):
            conf = a[2:]
        elif a.startswith(("-p", "--pause=")) or a in ("-d", "--daemonize"):
            pass                                    # attente et arrière-plan : nous nous en chargeons
        else:
            rest.append(a)
        i += 1
    for path in ([conf] if conf else ["~/.config/conky/conky.conf", "~/.conkyrc"]):
        path = os.path.join(cwd, os.path.expanduser(path))
        if os.path.isfile(path):
            return os.path.normpath(path), rest
    return None, rest


def _process(pid):
    """(ligne de commande, dossier) d'un de nos processus conky, sinon None."""
    try:
        if os.stat(f"/proc/{pid}").st_uid != os.getuid():
            return None
        with open(f"/proc/{pid}/comm") as f:
            if f.read().strip() != "conky":
                return None
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            argv = [os.fsdecode(a) for a in f.read().split(b"\0")[:-1]]
        return argv, os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None


def running():
    """Les Conky de l'utilisateur en marche ; un Conky habillé par nous rend celui d'origine."""
    found, seen = [], set()
    for pid in sorted(int(p) for p in os.listdir("/proc") if p.isdigit()):
        proc = _process(pid)
        if not proc:
            continue
        conf, args = _config_of(*proc)
        if conf is None:
            continue
        folder, cwd = os.path.dirname(conf), proc[1]
        if os.path.exists(os.path.join(folder, "essai")):
            continue                                # un aperçu
        try:
            with open(os.path.join(folder, "origine.json")) as f:
                conf, cwd, args = json.load(f)
        except (OSError, ValueError):
            pass
        if conf in seen:
            continue
        seen.add(conf)
        try:
            found.append(Conky(conf, cwd, pid, args))
        except OSError:
            continue                                # fichier d'origine parti
    return found


def _stop(pid):
    if not pid or not _process(pid):                # le numéro a pu être donné à un autre programme
        return
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not _process(pid):
                return
            time.sleep(.1)
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def launch(conf, cwd, args, **env):
    return subprocess.Popen(["conky", *args, "-c", conf], cwd=cwd if os.path.isdir(cwd) else None, start_new_session=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env={**os.environ, **env})


def _start(c, conf):
    """Lance ce .conf à la place de c. Faux s'il ne tient pas debout."""
    launch(conf, c.cwd, c.args)
    time.sleep(1.2)
    c.pid = _pid_of(conf)                           # pas celui du lancement : « background = true » change de numéro
    return bool(c.pid)


def _pid_of(conf):
    for pid in sorted((int(p) for p in os.listdir("/proc") if p.isdigit()), reverse=True):
        proc = _process(pid)
        if proc and _config_of(*proc)[0] == conf:
            return pid
    return 0


def apply(conkys, mood):
    """Remplace chaque Conky par sa copie habillée. Rend les noms de ceux qui n'ont pas voulu : l'original y est remis."""
    failed = []
    for i, c in enumerate(conkys):
        folder = os.path.join(data_dir(), "habits", f"{i}-{c.name}-{os.getpid()}-{time.monotonic_ns()}")
        conf = c.write_copy(folder, skin.Dress(c.texts(), c.zone, mood))
        write_safe(os.path.join(folder, "origine.json"), json.dumps(c.key()))
        _stop(c.pid)
        if not _start(c, conf):
            failed.append(c.name)
            _start(c, c.conf)
    _sweep()
    return failed


def restore(conkys):
    """Les Conky d'origine, avec leurs propres fichiers. Rend les noms de ceux qui ne démarrent pas."""
    failed = []
    for c in conkys:
        _stop(c.pid)
        if not _start(c, c.conf):
            failed.append(c.name)
    _sweep()
    return failed


def dressed():
    """Vrai si un Conky en marche porte un de nos habits."""
    return bool(_used())


def _used():
    base, used = os.path.join(data_dir(), "habits"), set()
    for pid in (p for p in os.listdir("/proc") if p.isdigit()):
        proc = _process(pid)
        conf = proc and _config_of(*proc)[0]
        if conf and os.path.dirname(os.path.dirname(conf)) == base:
            used.add(os.path.basename(os.path.dirname(conf)))
    return used


def _sweep():
    """Les habits que plus aucun Conky ne porte. Ce sont nos copies, jamais un fichier de l'utilisateur."""
    base, used = os.path.join(data_dir(), "habits"), _used()
    for name in (os.listdir(base) if os.path.isdir(base) else []):
        folder = os.path.join(base, name)
        if name not in used and os.path.isfile(os.path.join(folder, "origine.json")):
            shutil.rmtree(folder, ignore_errors=True)
