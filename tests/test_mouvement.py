"""Les formes réactives doivent aussi rester éditables après export."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

import cairo

from monconky.atelier import document as doc
from monconky.atelier import motion, render, storage


class Mouvement(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_longueur_et_non_nombre_de_points(self):
        o = doc.layer("path", w=100, h=100, points=[[0, 0], [0.1, 0], [1, 0], [1, 1]], filled=False)
        pts = motion.track(o)
        self.assertEqual(motion.locate(pts, 0)[:2], (0, 0))
        self.assertEqual(motion.locate(pts, 0.25)[:2], (50, 0))
        self.assertEqual(motion.locate(pts, 0.75)[:2], (100, 50))
        self.assertEqual(motion.locate(pts, 1)[:2], (100, 100))
        o["points"] = [[0.5, 0.5], [0.5, 0.5]]
        self.assertEqual(motion.locate(motion.track(o), 0.9)[:2], (50, 50))

    def test_inversion_et_bornes(self):
        o = doc.layer("ellipse", effect="ticks", minimum=-10, maximum=30)
        for value, want in [(-40, 0), (-10, 0), (0, 0.25), (30, 1), (40, 1)]:
            for back in (False, True):
                o["reverse"] = back
                self.assertAlmostEqual(motion.fraction(o, value), 1 - want if back else want)

    def test_six_effets_reagissent(self):
        for key in doc.EFFECTS.keys() - {"none"}:
            with self.subTest(key):
                o = doc.module(key)[0]
                o["x"] = o["y"] = 30
                saved = copy.deepcopy(o)
                outputs = []
                for value in (0, o["maximum"]):
                    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 400)
                    data = render.Simulation(render.Demo(), {o["value"]: str(value)})
                    render.draw(cairo.Context(image), o, data)
                    outputs.append(bytes(image.get_data()))
                self.assertNotEqual(*outputs)
                self.assertEqual(o, saved)

    def test_tous_les_contours(self):
        for key in doc.VECTOR:
            o = doc.layer(key, 10, 10, 180, 180, effect="trace", smooth=True, points=[[0, 0], [1, 0], [0.5, 1]])
            with self.subTest(key):
                p = doc.blank()
                p["items"] = [o]
                self.assertIn("track={{", storage.sources(p)["atelier.lua"])
                self.assertEqual(motion.track(o)[-1][-1], 1)
                o["w"] = 310
                self.assertNotEqual(motion.track(o), motion.track(dict(o, w=180)))

    def test_anciens_projets(self):
        p = doc.template("orbit")
        file = self.root / "ancien.monconky"
        old = copy.deepcopy(p)
        for o in old["items"]:
            for key in doc.MOTION:
                o.pop(key)
        file.write_text(json.dumps(old))
        self.assertEqual(storage.open_project(file), p)
        self.assertNotIn("track=", storage.sources(p)["atelier.lua"])
        self.assertNotIn("reactive(", storage.sources(p)["atelier.lua"])

    def test_modeles(self):
        for name in ("pulsar", "lagoon", "dahlia"):
            with self.subTest(name):
                p = doc.template(name)
                self.assertTrue(storage.safe_preview(p))
                folder = storage.export(p, self.root)
                self.assertEqual(storage.open_project(folder / "conky.conf"), p)
                self.assertEqual(storage.open_project(folder / "atelier.lua"), p)
                self.assertIn("local function reactive(", (folder / "atelier.lua").read_text())

    def test_motif_isole(self):
        items = [doc.layer("dial", x=85, y=63, slot=3), doc.layer("rect", x=100, y=70, effect="water")]
        saved = copy.deepcopy(items)
        p = doc.pattern(items, "Bulle")
        self.assertEqual(p["items"][0]["slot"], -1)
        self.assertEqual(p["items"][1]["x"], 15)
        self.assertEqual(p["items"][1]["effect"], "water")
        self.assertFalse(p["source"] or p["linked"] or p["scripts"])
        p["items"][1]["points"].append([0.5, 0.5])
        self.assertEqual(items, saved)

    def test_natif_explicite(self):
        p = doc.blank(lua=False)
        p["items"] = doc.module("water")
        self.assertRaises(ValueError, storage.export, p, self.root)
        p["items"][0]["effect"] = "none"
        folder = storage.export(p, self.root)
        self.assertTrue((folder / "fond.png").exists())
        self.assertFalse(list(folder.glob("*.lua")))

    def test_valeurs_invalides(self):
        p = doc.template("pulsar")
        for edit in (
            dict(steps=1),
            dict(steps=401),
            dict(steps=3.5),
            dict(effect="inconnu"),
            dict(effect="wave", maximum=20, minimum=20),
            dict(amplitude=-1),
            dict(reverse=1),
        ):
            with self.subTest(edit):
                q = copy.deepcopy(p)
                q["items"][0].update(edit)
                self.assertRaises(ValueError, doc.validate, q)

    def test_simulation_separee(self):
        p = doc.template("dahlia")
        before = storage.sources(p)
        data = render.Simulation(render.Demo(), {"${cpu}": "97"})
        self.assertEqual(data.resolve("${cpu}% / ${memperc}%"), "97% / 62%")
        render.draw_all(cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 448, 500)), p, data)
        self.assertEqual(before, storage.sources(p))
