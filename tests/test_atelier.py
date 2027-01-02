"""L'atelier n'ouvre que des exemples de ce dépôt ou des données synthétiques."""

import base64
import copy
import io
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import cairo

from monconky import preview
from monconky.atelier import document as doc
from monconky.atelier import render, rings, storage

EXAMPLES = Path(__file__).resolve().parents[1] / "exemples"

SCRIPT = """-- system_rings={faux}
local message = 'system_rings = { ... }'
local system_rings = {
    -- Indicateur de test
    {name='cpu', arg='cpu1', max=100, label='A', rounded=true,
     x=64, y=50, radius=30, thickness=6, start_angle=-130, end_angle=130,
     fg_color=0x70ABFF, bg_color=0x555555, fg_alpha=1.0, bg_alpha=0.35,
     threshold_low=50, threshold_middle=70, threshold_high=82,
     low_color=0xFFFF00, middle_color=0xEEBB20, high_color=0xFF0000,
     champ_libre='à conserver'},
}
function conky_tableau()
    error('Ce programme ne doit jamais être lancé par le lecteur')
end
"""


def shapes():
    p = doc.blank("Formes", 580, 490)
    png = io.BytesIO()
    im = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
    cr = cairo.Context(im)
    cr.set_source_rgb(1, 0.6, 0.4)
    cr.paint()
    im.write_to_png(png)
    for i, key in enumerate(doc.LABELS):
        o = doc.layer(
            key,
            16 + 140 * (i % 4),
            16 + 120 * (i // 4),
            96,
            86,
            text="Été",
            rotation=-8,
            gradient=True,
            smooth=True,
            points=[[0, 0], [1, 0.5], [0, 1]],
        )
        if key == "image":
            o["png"] = base64.b64encode(png.getvalue()).decode()
        p["items"].append(o)
    return p


class Atelier(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = self.root / "tableau.lua"
        self.script.write_text(SCRIPT)

    def test_import_sans_execution(self):
        p = storage.open_project(self.script)
        self.assertEqual(p["linked"], self.script.name)
        self.assertEqual(len(p["items"]), 1)
        self.assertFalse(storage.safe_preview(p))
        self.assertIn("lua_draw_hook_pre = 'tableau'", p["source"])
        self.assertEqual(storage.sources(p)[p["linked"]], SCRIPT)
        p["items"][0]["x"] += 10
        folder = storage.export(p, self.root)
        self.assertEqual((folder / self.script.name).read_text(), SCRIPT.replace("x=64", "x=74"))
        self.assertEqual(self.script.read_text(), SCRIPT)
        self.assertEqual(storage.open_project(folder / "conky.conf"), p)

    def test_editer_dupliquer_et_masquer(self):
        p = storage.open_project(self.script)
        o = p["items"][0]
        o.update(color="ADBCEF", high=78, caption="l'été", rounded=False, opacity=72)
        p["items"].append(dict(o, value="${battery_percent BAT1}", critical=25))
        p["items"].extend(doc.module("dial"))
        code = rings.rewrite(p)
        self.assertTrue(code.endswith(SCRIPT[SCRIPT.index("function conky") :]))
        a, b, c = [e.values for e in rings.scan(code)[2]]
        self.assertEqual(
            (a["fg_color"], a["threshold_high"], a["label"], a["rounded"], a["fg_alpha"]),
            ("ADBCEF", 78, "l'été", False, 0.72),
        )
        self.assertEqual((b["battery_critical"], b["arg"], b["champ_libre"]), (25, "BAT1", "à conserver"))
        self.assertEqual(c["name"], "cpu")
        o["visible"] = False
        self.assertEqual(len(rings.scan(rings.rewrite(p))[2]), 2)

    def test_expression_calculee_conservee(self):
        for other in ("x=2*32", "x=largeur", "x=abc(12)", "x=64, y=44"):
            source = SCRIPT.replace("x=64", other)
            self.script.write_text(source)
            p = storage.open_project(self.script)
            self.assertFalse(p["linked"])
            self.assertEqual(storage.sources(p)[self.script.name], source)

    def test_creer_script_de_jauges_autonome(self):
        p = doc.template("dials")
        folder = storage.export(p, self.root)
        other = self.root / "jauges.lua"
        shutil.copyfile(folder / "atelier.lua", other)
        q = storage.open_project(other)
        self.assertEqual(len(q["items"]), 6)
        for a, b in zip(p["items"], q["items"]):
            self.assertEqual(rings.fields(a), rings.fields(b))
        self.assertEqual(rings.rewrite(q), other.read_text())

    def test_garder_une_retouche_manuelle(self):
        folder = storage.export(doc.template("dials"), self.root)
        file = folder / "atelier.lua"
        source = file.read_text().replace("x = 66,", "x = 71,", 1)
        file.write_text(source)
        q = storage.open_project(folder / "conky.conf")
        self.assertEqual(q["items"][0]["x"], 29)
        self.assertEqual(rings.rewrite(q), source)

    def test_exemples(self):
        for name, count in (("heure", 3), ("anneaux", 12)):
            path = EXAMPLES / name / (name + ".conf")
            p = storage.open_project(path)
            q = storage.fragments(p)
            self.assertEqual(len(q["items"]), count)
            self.assertFalse(q["source"])
            self.assertEqual(p["source"], path.read_text())
            self.assertEqual(q["lua"], name == "anneaux")
            storage.export(q, self.root)

    def test_projets_et_images(self):
        for p in (shapes(), *(doc.template(t) for t in ("orbit", "native", "wide", "clock", "dials", "blank"))):
            with self.subTest(p["title"]):
                cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, p["width"], p["height"]))
                render.draw_all(cr, p, render.Demo())
                self.assertTrue(storage.safe_preview(p))
                path = self.root / "projet.monconky"
                storage.save(path, p)
                self.assertEqual(storage.open_project(path), p)
                folder = storage.export(p, self.root)
                self.assertEqual(storage.open_project(folder / "conky.conf"), p)
                if (folder / "atelier.lua").exists():
                    self.assertEqual(storage.open_project(folder / "atelier.lua"), p)
                self.assertNotEqual(storage.export(p, self.root), folder)
                if p["title"] == "Formes":
                    self.assertEqual(len(list(folder.glob("image-*.png"))), 1)

    def test_natif(self):
        p = doc.template("native")
        folder = storage.export(p, self.root)
        self.assertTrue((folder / "fond.png").exists())
        self.assertFalse(list(folder.glob("*.lua")))
        text = (folder / "conky.conf").read_text()
        self.assertIn("${cpubar ", text)
        self.assertNotIn("lua_load", text)
        p["items"].extend(doc.module("dial"))
        self.assertRaises(ValueError, storage.export, p, self.root)
        p["items"][-1]["visible"] = False
        self.assertFalse(storage.incompatible(p))

    def test_historique(self):
        h = doc.History(doc.blank())
        for i in range(10):
            before = copy.deepcopy(h.p)
            h.p["gap_x"] = i
            h.push(before, "gap")
        self.assertEqual(len(h.undo), 1)
        h.travel()
        self.assertEqual(h.saved, h.p)
        h.travel(True)
        self.assertEqual(h.p["gap_x"], 9)

    def test_inconnus_hors_execution(self):
        p = doc.blank()
        o = doc.module("text")[0]
        p["items"].append(o)
        for value in (
            "${exec exemple}",
            "${lua test}",
            "${if_existing /tmp}",
            "${cpu} ${autre}",
            "$exec",
            "${cpu ${exec test}}",
        ):
            o["text"] = value
            self.assertFalse(storage.safe_preview(p))
        o["text"] = "${cpu cpu2}%"
        self.assertTrue(storage.safe_preview(p))
        p["scripts"] = {"../fuite.lua": "invalide"}
        self.assertRaises(ValueError, storage.export, p, self.root)
        p["scripts"] = {}
        o["color"] = "?"
        self.assertRaises(ValueError, storage.export, p, self.root)

    def test_detacher_et_essayer_une_jauge(self):
        p = storage.open_project(self.script)
        p["items"][0]["value"] = "${exec exemple}"
        q = storage.detach(p)
        self.assertEqual(q["items"][0]["slot"], -1)
        self.assertFalse(q["scripts"])
        self.assertFalse(storage.safe_preview(q))
        demo = storage.rehearsal(p)
        self.assertTrue(storage.safe_preview(demo))
        self.assertEqual(demo["items"][0]["value"], "")
        self.assertNotIn("exemple", storage.sources(demo)["atelier.lua"])
        self.assertEqual(p["items"][0]["value"], "${exec exemple}")
        self.assertEqual(p["scripts"][p["linked"]], SCRIPT)

    def test_relecture_et_calques_ajoutes(self):
        p = storage.open_project(self.script)
        p["items"].extend(doc.module("time"))
        files = storage.sources(p)
        self.assertEqual(files[self.script.name], SCRIPT)
        self.assertIn("./tableau.lua ./atelier.lua", files["conky.conf"])
        self.assertIn("lua_draw_hook_post", files["conky.conf"])
        self.assertIn("${time %H:%M}", files["atelier.lua"])
        self.assertNotIn("champ_libre", files["atelier.lua"])

    def test_natif_courbe_inconnue(self):
        p = doc.blank(lua=False)
        o = doc.layer("plot", value="${swapperc}")
        p["items"].append(o)
        self.assertTrue(storage.incompatible(p))
        o.update(value="${cpu cpu1}")
        self.assertIn("cpugraph cpu1", storage.sources(p)["conky.conf"])

    def test_import_barres_sans_lua(self):
        p = doc.blank(lua=False)
        p["source"] = """conky.config = {}
conky.text = [[
${cpubar cpu1 12,256}
${membar 14,180}
${cpugraph cpu1 42,240}
]]"""
        q = storage.fragments(p)
        self.assertEqual([o["value"] for o in q["items"]], ["${cpu cpu1}", "${memperc}", "${cpu cpu1}"])
        self.assertEqual([o["kind"] for o in q["items"]], ["bar", "bar", "plot"])
        self.assertTrue(storage.safe_preview(q))
        self.assertIn("${cpubar cpu1 12,256}", storage.sources(q)["conky.conf"])

    @unittest.skipIf(preview.missing(), "conky-all et xvfb requis")
    def test_rendu_x11(self):
        screen = preview.Screen(800, 650)
        self.addCleanup(screen.close)
        for p in [shapes(), *(doc.template(t) for t in ("dials", "native", "orbit", "pulsar", "lagoon", "dahlia"))]:
            with self.subTest(p["title"]):
                self.assertTrue(storage.safe_preview(p))
                folder = storage.export(p, self.root)
                with (folder / "conky.conf").open("a") as out:
                    out.write("\nconky.config.own_window_argb_visual=false\n")
                screen.set_background(bytes(800 * 650 * 4))
                proc = subprocess.Popen(
                    [
                        *([shutil.which("stdbuf"), "-oL"] if shutil.which("stdbuf") else []),
                        "conky",
                        "-c",
                        "./conky.conf",
                    ],
                    cwd=folder,
                    env={**os.environ, "DISPLAY": screen.name},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                try:
                    for _ in range(40):
                        if proc.poll() is not None or len(set(screen.pixels()[0])) > 16:
                            break
                        time.sleep(0.1)
                    self.assertIsNone(proc.poll())
                    self.assertTrue(screen._windows())
                    self.assertGreater(len(set(screen.pixels()[0])), 16)
                finally:
                    proc.terminate()
                    log = proc.communicate(timeout=5)[0].decode(errors="replace")
                self.assertNotRegex(
                    log, r"(?i)lua error|lua_load:|Monconky\s+\d+|attempt to |syntax error|unknown variable"
                )
