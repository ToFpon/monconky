"""Le moteur, avec de vrais Conky sur un écran invisible."""
import hashlib
import os
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

from monconky import checks, conkys, preview, skin

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NIGHT, SNOW = [(30, 20, 50)] * 50, [(240, 240, 245)] * 50


def plain(c):
    return (1, 2, 3)


class SkinTest(unittest.TestCase):
    def test_swap_touches_colours_only(self):
        text = ("default_color = 'white', color1 = \"#FF7400\", font = 'Sans:size=10'\n"
                "${color 00ff00}a${color}b${color1}c ${upspeedgraph wlan0 30,110 00FF00 FF0000} deadbe 123456\n"
                "fg=0xABCDEF, n=0x12 cairo_set_source_rgba(cr, 1, 0.5, 0, 0.8) cairo_set_source_rgba(cr, r, g, b, 1)")
        out = skin.swap(text, plain)
        self.assertEqual(out, (
            "default_color = '010203', color1 = \"010203\", font = 'Sans:size=10'\n"
            "${color 010203}a${color}b${color1}c ${upspeedgraph wlan0 30,110 010203 010203} deadbe 123456\n"
            "fg=0x010203, n=0x12 cairo_set_source_rgba(cr, 0.004, 0.008, 0.012, 0.8) cairo_set_source_rgba(cr, r, g, b, 1)"))
        self.assertEqual(skin.swap(out, lambda c: c), out)

    def test_text_follows_the_background(self):
        self.assertEqual(skin.Zone(NIGHT).text, skin.WHITE)
        self.assertEqual(skin.Zone(SNOW).text, skin.INK)

    def test_every_mood_can_be_read(self):
        for pixels in (NIGHT, SNOW, [(120, 110, 130)] * 50, [(200, 60, 40)] * 50):
            zone = skin.Zone(pixels)
            self.assertGreaterEqual(skin.ratio(skin.luminance(zone.text), zone.mid), 3)
            for mood in skin.moods(skin.hues(pixels)):
                for accent in mood.accents(zone, True):
                    self.assertGreaterEqual(skin.ratio(skin.luminance(accent), zone.mid), 2.5, mood.id)

    def test_alert_stays_an_alert(self):
        """Fond rouge : les jauges ne deviennent pas rouges, l'alerte le reste."""
        texts = ["fg=0x7BF149 alerte=0xFF0000"]
        for mood in skin.moods([5, 45])[:3]:
            dress = skin.Dress(texts, skin.Zone(NIGHT), mood)
            self.assertFalse(skin.is_alert(skin.hls(dress((0x7B, 0xF1, 0x49)))[0]), mood.id)
            self.assertTrue(skin.is_alert(skin.hls(dress((255, 0, 0)))[0]), mood.id)

    def test_orange_theme_changes_too(self):
        dress = skin.Dress(["color1 = 'FF7400'"], skin.Zone(NIGHT), skin.moods([215])[0])
        self.assertFalse(skin.is_alert(skin.hls(dress((0xFF, 0x74, 0)))[0]))

    def test_grey_picture(self):
        self.assertEqual(skin.hues([(90, 90, 90)] * 100), [])
        self.assertEqual(len(skin.moods([])), 4)


class ChecksTest(unittest.TestCase):
    def test_findings(self):
        c = mock.Mock(texts=lambda: ["${downspeed wlp7s0} ${addr tun0} ${battery_percent BAT1}${font Nulle Part:size=3}"])
        found = checks.look(c, ["wlp2s0"], ["BAT0"], {"sans"})
        self.assertEqual(len(found), 3)
        self.assertIn("wlp2s0", found[0])           # tun0, un VPN coupé, n'est pas une erreur
        self.assertIn("BAT0", found[1])
        self.assertIn("Nulle Part", found[2])


class CommandLineTest(unittest.TestCase):
    def test_config(self):
        with tempfile.TemporaryDirectory() as d:
            conf = os.path.join(d, "a.conf")
            open(conf, "w").close()
            for argv in (["-c", "a.conf"], ["--config=" + conf], ["-ca.conf"], ["-p", "5", "-d", "-c", conf]):
                self.assertEqual(conkys._config_of(["conky", *argv, "-q"], d), (conf, ["-q"]), argv)


@unittest.skipIf(preview.missing(), "conky ou Xvfb manque")
class RealConkyTest(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        shutil.copytree(os.path.join(HERE, "exemples", "anneaux"), os.path.join(self.dir, "é t"))
        self.cwd = os.path.join(self.dir, "é t")
        self.conf = os.path.join(self.cwd, "anneaux.conf")
        self.screen = preview.Screen(800, 600)
        self.addCleanup(self.screen.close)
        self.screen.set_background(bytes((50, 20, 30, 0)) * 480000)
        patch = mock.patch.dict(os.environ, DISPLAY=self.screen.name, XDG_DATA_HOME=os.path.join(self.dir, "data"))
        patch.start()
        self.addCleanup(patch.stop)

    def mine(self):
        return [c for c in conkys.running() if c.conf == self.conf]

    def sums(self):
        return {n: hashlib.sha1(conkys.read(os.path.join(self.cwd, n)).encode()).hexdigest() for n in os.listdir(self.cwd)}

    def launch(self, edit=None):
        if edit:
            text = conkys.read(self.conf)
            conkys.write_safe(self.conf, text.replace(*edit))
        conkys.launch("anneaux.conf", self.cwd, [])
        time.sleep(1)
        self.addCleanup(lambda: [conkys._stop(c.pid) for c in self.mine()])
        return self.mine()

    def round_trip(self, found):
        before = self.sums()
        self.assertEqual(len(found), 1)
        found[0].zone = skin.Zone(NIGHT)
        for index in (0, 1):                        # deux humeurs de suite : toujours un seul Conky
            self.assertEqual(conkys.apply(found, skin.moods([215])[index]), [])
            self.assertTrue(conkys.dressed())
            again = self.mine()
            self.assertEqual([c.pid for c in again], [found[0].pid])
            self.assertEqual(len(os.listdir(os.path.join(self.dir, "data/monconky/habits"))), 1)
        self.assertEqual(conkys.restore(found), [])
        self.assertFalse(conkys.dressed())
        self.assertEqual(len(self.mine()), 1)
        self.assertEqual(os.listdir(os.path.join(self.dir, "data/monconky/habits")), [])
        self.assertEqual(self.sums(), before)       # les fichiers de l'utilisateur n'ont pas bougé

    def test_there_and_back(self):
        self.round_trip(self.launch())

    def test_there_and_back_in_the_background(self):
        self.round_trip(self.launch(("double_buffer = true", "double_buffer = true, background = true")))

    def test_refused_dress_gives_the_original_back(self):
        found = self.launch()
        found[0].zone = skin.Zone(NIGHT)
        write = conkys.Conky.write_copy

        def broken(c, folder, *a, **k):
            conf = write(c, folder, *a, **k)
            conkys.write_safe(conf, "pas du lua {{{")
            return conf
        with mock.patch.object(conkys.Conky, "write_copy", broken):
            self.assertEqual(conkys.apply(found, skin.moods([215])[0]), ["anneaux"])
        self.assertFalse(conkys.dressed())
        self.assertEqual(len(self.mine()), 1)

    def test_another_monconky_is_left_alone(self):
        folder = self.screen.dir
        other = preview.Screen(320, 200)
        self.assertTrue(os.path.isdir(folder))
        self.screen.held.close()                    # celui-là est mort
        preview._sweep()
        self.assertFalse(os.path.isdir(folder))
        self.assertTrue(os.path.isdir(other.dir))
        other.close()

    def test_no_black_shadow_under_dark_text(self):
        c = conkys.Conky(self.conf, self.cwd)
        folder = os.path.join(self.dir, "copie")
        conf = c.write_copy(folder, skin.Dress(c.texts(), skin.Zone(SNOW), skin.moods([215])[0]))
        self.assertIn("conky.config.draw_shades = false", conkys.read(conf))

    def test_preview_shows_the_dress(self):
        c = conkys.Conky(self.conf, self.cwd)
        c.zone = skin.Zone(NIGHT)
        seen = []
        for mood in (None, skin.moods([215])[1]):
            dress = skin.Dress(c.texts(), c.zone, mood) if mood else None
            self.screen.show([c], [dress])
            self.assertTrue(self.screen.boxes[0])
            data, _stride = self.screen.pixels()
            want = dress((0x7B, 0xF1, 0x49)) if dress else (0x7B, 0xF1, 0x49)
            seen.append(len(re.findall(re.escape(bytes(reversed(want))), data)))
        self.assertGreater(min(seen), 20)
        self.assertEqual(self.mine(), [])           # l'aperçu n'est pas pris pour un Conky du bureau


if __name__ == "__main__":
    unittest.main()
