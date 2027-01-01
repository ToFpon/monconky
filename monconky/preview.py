"""L'aperçu : un écran invisible de la taille du vrai, le fond d'écran dedans, et les Conky eux-mêmes qui y dessinent."""
import ctypes
import fcntl
import glob
import os
import shutil
import signal
import struct
import subprocess
import tempfile
import time

X11 = None


def _x11():
    global X11
    if X11 is None:
        X11 = ctypes.CDLL("libX11.so.6")
        P, L, I = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
        for name, res, args in (
                ("XOpenDisplay", P, [ctypes.c_char_p]), ("XDefaultRootWindow", L, [P]), ("XDefaultVisual", P, [P, I]),
                ("XDefaultGC", P, [P, I]), ("XCreatePixmap", L, [P, L, I, I, I]),
                ("XCreateImage", P, [P, P, I, I, I, P, I, I, I, I]),
                ("XPutImage", I, [P, L, P, P, I, I, I, I, I, I]), ("XSetWindowBackgroundPixmap", I, [P, L, L]),
                ("XClearWindow", I, [P, L]), ("XInternAtom", L, [P, ctypes.c_char_p, I]),
                ("XChangeProperty", I, [P, L, L, L, I, I, P, I]), ("XSync", I, [P, I]), ("XFree", I, [P]),
                ("XCloseDisplay", I, [P]), ("XQueryTree", I, [P, L, P, P, P, P]),
                ("XGetGeometry", I, [P, L, P, P, P, P, P, P, P])):
            f = getattr(X11, name)
            f.restype, f.argtypes = res, args
    return X11


def _with_parent():
    """L'aperçu s'arrête avec nous, même si Monconky est tué net."""
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)


def missing():
    """Les programmes sans lesquels rien n'est possible."""
    return [p for p, c in (("conky-all", "conky"), ("xvfb", "Xvfb")) if not shutil.which(c)]


def _sweep():
    """Les dossiers d'un Monconky tué net : ceux dont plus personne ne tient le verrou."""
    for folder in glob.glob(os.path.join(tempfile.gettempdir(), "monconky-*")):
        try:
            with open(os.path.join(folder, "essai")) as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if os.stat(folder).st_uid == os.getuid():
                    shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            pass


class Screen:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.dir = tempfile.mkdtemp(prefix="monconky-")
        self.held = open(os.path.join(self.dir, "essai"), "w")
        fcntl.flock(self.held, fcntl.LOCK_EX)       # lâché tout seul si nous sommes tués
        _sweep()
        self.procs, self.boxes, self.display, self._root = [], [], None, None
        r, w = os.pipe()
        self.server = subprocess.Popen(
            ["Xvfb", "-displayfd", str(w), "-screen", "0", f"{width}x{height}x24", "-fbdir", self.dir, "-nolisten", "tcp", "-noreset"],
            pass_fds=(w,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=_with_parent)
        os.close(w)
        with os.fdopen(r) as f:
            number = f.readline().strip()
        if not number:
            self.close()
            raise OSError("L'écran de l'aperçu n'a pas démarré.")
        self.name = ":" + number
        self.x = _x11()
        self.display = self.x.XOpenDisplay(self.name.encode())
        if not self.display:
            self.close()
            raise OSError("L'écran de l'aperçu ne répond pas.")
        self._root = self.x.XDefaultRootWindow(self.display)

    def set_background(self, bgrx):
        """Le fond d'écran : width × height pixels B, V, R, x."""
        x, d = self.x, self.display
        data = ctypes.create_string_buffer(bgrx, len(bgrx))
        pix = x.XCreatePixmap(d, self._root, self.width, self.height, 24)
        image = x.XCreateImage(d, x.XDefaultVisual(d, 0), 24, 2, 0, ctypes.cast(data, ctypes.c_void_p), self.width, self.height, 32, 0)
        x.XPutImage(d, pix, x.XDefaultGC(d, 0), image, 0, 0, 0, 0, self.width, self.height)
        x.XFree(image)
        x.XSetWindowBackgroundPixmap(d, self._root, pix)
        value = ctypes.c_ulong(pix)
        for prop in (b"_XROOTPMAP_ID", b"ESETROOT_PMAP_ID"):
            x.XChangeProperty(d, self._root, x.XInternAtom(d, prop, 0), 20, 32, 0, ctypes.byref(value), 1)
        x.XClearWindow(d, self._root)
        x.XSync(d, 0)

    def _windows(self):
        root, parent, kids, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
        self.x.XQueryTree(self.display, self._root, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n))
        found = {}
        for i in range(n.value):
            x, y, w, h = ctypes.c_int(), ctypes.c_int(), ctypes.c_uint(), ctypes.c_uint()
            b, depth = ctypes.c_uint(), ctypes.c_uint()
            self.x.XGetGeometry(self.display, kids[i], ctypes.byref(root), ctypes.byref(x), ctypes.byref(y), ctypes.byref(w),
                                ctypes.byref(h), ctypes.byref(b), ctypes.byref(depth))
            if w.value > 10 and h.value > 10:
                found[kids[i]] = (x.value, y.value, x.value + w.value, y.value + h.value)
        if kids:
            self.x.XFree(ctypes.cast(kids, ctypes.c_void_p))
        return found

    def show(self, conkys, dresses, cancelled=lambda: False):
        """Lance des copies de ces Conky ici. self.boxes : où chacun s'est posé (None : pas de fenêtre)."""
        self.clear()
        windows = []
        for i, (c, dress) in enumerate(zip(conkys, dresses)):
            if cancelled():
                return
            folder = os.path.join(self.dir, str(i))
            os.makedirs(folder, exist_ok=True)
            open(os.path.join(folder, "essai"), "w").close()
            # pas de transparence réelle ici (personne pour mélanger) : Conky prend le fond qu'il a derrière lui
            conf = c.write_copy(folder, dress, own_window=True, own_window_argb_visual=False, update_interval=1.0,
                                out_to_wayland=False, background=False)
            before = set(self._windows())
            env = {k: v for k, v in os.environ.items() if k != "WAYLAND_DISPLAY"}
            self.procs.append(subprocess.Popen(
                ["conky", *c.args, "-c", conf], cwd=c.cwd if os.path.isdir(c.cwd) else None, env={**env, "DISPLAY": self.name},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                preexec_fn=_with_parent))
            window = None
            for _ in range(40):
                new = [w for w in self._windows() if w not in before]
                if new or cancelled() or self.procs[-1].poll() is not None:
                    window = new[0] if new else None
                    break
                time.sleep(.1)
            windows.append(window)
        for _ in range(40):                         # plusieurs Conky ne dessinent qu'à la troisième seconde
            if cancelled():
                return
            time.sleep(.1)
        now = self._windows()
        self.boxes = [now.get(w) for w in windows]

    def pixels(self):
        """(octets B V R x, octets par ligne) de l'écran, tel qu'il est à l'instant."""
        with open(os.path.join(self.dir, "Xvfb_screen0"), "rb") as f:
            raw = f.read()
        head = struct.unpack(">25I", raw[:100])
        stride, start = head[12], head[0] + head[19] * 12
        return raw[start:start + stride * self.height], stride

    def clear(self):
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        for p in self.procs:
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        self.procs = []

    def close(self):
        self.clear()
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None
        if self.server.poll() is None:
            self.server.terminate()
            self.server.wait()
        shutil.rmtree(self.dir, ignore_errors=True)
        self.held.close()
