import importlib.util
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"examples"))
NUMPY = importlib.util.find_spec("numpy") is not None
BPY = NUMPY and importlib.util.find_spec("bpy") is not None


@unittest.skipUnless(NUMPY, "NumPy fehlt")
class Rechnen(unittest.TestCase):
    def test_strahl_trifft_kugel_und_meldet_fehlschuss(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        kugel = F.ellipsoid((0, 0, 0), (10, 10, 10))
        p = P.strahlen(kugel, (0, 0, 0), [(1, 0, 0), (0, 3, 4)])
        np.testing.assert_allclose(np.linalg.norm(p, axis=1), 10, atol=.02)
        self.assertIsNone(P.strahl(kugel, (0, 0, 50), (0, 0, 1)))

    def test_platte_liegt_auf_der_form(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        kugel = F.ellipsoid((0, 0, 0), (50, 50, 50))
        s = P.Sammler()
        P.platte(s, kugel, (0, 0, 50), (0, 1, 0), 20, 22, 4)
        r = np.linalg.norm(np.array(s.punkte), axis=1)
        self.assertGreater(r.min(), 50-4.5)
        self.assertLess(r.max(), 50+5)
        self.assertGreater(np.array(s.punkte)[r.argmax()][1], 0, "Die freie Kante steht höher als die Wurzel")

    def test_glatte_auflage_knittert_nicht_am_knick(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        # Ein Bein (Kugel) stößt an einen flachen Bauch, die Platte liegt über dem Knick.
        knick = F.verbinden(F.ellipsoid((0, 0, -400), (900, 900, 400)), F.ellipsoid((30, 6, 0), (24, 24, 24)))
        flach = F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5))

        def umriss(form, **k):
            s = P.Sammler()
            P.platte(s, form, (0, 0, 0), (0, 1, 0), 40, 40, 3, streuung=0, **k)
            p = np.array(s.punkte)[18:27]
            return np.linalg.norm((np.roll(p, -1, 0)-p)[:, :2], axis=1)
        soll = umriss(flach)

        def knittern(**k):
            return np.abs(umriss(knick, **k)/soll-1).max()
        self.assertGreater(knittern(), .25)
        self.assertLess(knittern(glatt=True), .5*knittern())
        s = P.Sammler()
        # Eine schmale Kuppe unter der Platte lässt sich nicht glätten. Dann entfällt die Platte.
        kuppe = F.verbinden(F.ellipsoid((0, 0, -400), (900, 900, 400)), F.ellipsoid((8, 14, -4), (12, 12, 12)))
        self.assertIsNone(P.platte(s, kuppe, (0, 0, 0), (0, 1, 0), 40, 40, 3, glatt=True, hoechstrest=.5))
        self.assertEqual(len(s.punkte), 0)

    def test_schale_bleibt_ueber_dem_wulst(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        linie, radien = [(30, 0, 0), (42, 5, 9), (55, 16, 17), (66, 36, 20), (75, 60, 17)], [5, 8, 10, 10, 8]
        s = P.Sammler()
        P.schale(s, linie, radien, 5, 50, (-48, 74), (1, 5), zacke=6)
        p = np.array(s.punkte)
        oben = p[:30]
        self.assertEqual(len(s.anker), 2)
        self.assertGreater(F.kette(linie, radien)(*oben.T).min(), 0)
        np.testing.assert_allclose(p[:len(p)//2]*[-1, 1, 1], p[len(p)//2:])

    def test_lidring_ist_geschlossen_und_liegt_auf_dem_augapfel(self):
        import numpy as np
        from bausteine.auge import Auge
        a = Auge((50, -20, 30), 15, (.85, -.53, .02))
        p, reihen, anteil = a.lidringe(24)
        self.assertEqual((len(p), len(anteil)), (24*reihen, reihen))
        r = np.linalg.norm(p-a.mitte, axis=1).reshape(reihen, 24)
        self.assertLess(r[0].max(), 15)
        self.assertGreater(r[1:4].min(), 15)
        innen = p[24:48]
        schritt = np.linalg.norm(np.roll(innen, -1, 0)-innen, axis=1)
        self.assertLess(schritt.max(), 2*schritt.min())

    def test_fussweg_ist_geschlossen_und_im_stand_gleichmaessig(self):
        from bausteine import bewegung as W
        a, b = W.fussweg(0, .6, .4, .1), W.fussweg(.999999, .6, .4, .1)
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, places=3)
        weg = [W.fussweg(p/100, .6, .4, .1)[0] for p in range(0, 60)]
        schritte = [y-x for x, y in zip(weg, weg[1:])]
        self.assertAlmostEqual(min(schritte), max(schritte), places=9)
        self.assertTrue(all(W.fussweg(p/100, .6, .4, .1)[1] == 0 for p in range(0, 60)))

    def test_drehung_nick_senkt_die_nase(self):
        import numpy as np
        from bausteine import bewegung as W
        nase = W.drehung(nick=30) @ np.array([0, -1, 0])
        self.assertAlmostEqual(nase[2], -math.sin(math.radians(30)))

    def test_fuss_taucht_beim_abrollen_nicht_ein(self):
        import numpy as np
        from bausteine import bewegung as W
        sohle = np.array([(0, .02, -.1), (0, -.08, -.1), (0, -.14, -.09)])
        knoechel, zehe = np.array([0, 0, .1]), np.array([0, -.08, 0])
        ohne, r = W.abgerollt(knoechel, zehe, 25)
        self.assertLess((ohne+sohle @ r.T)[:, 2].min(), -.01)
        mit, r = W.abgerollt(knoechel, zehe, 25, sohle)
        self.assertAlmostEqual((mit+sohle @ r.T)[:, 2].min(), 0)

    def test_umgeklappte_flaeche_wird_erkannt(self):
        import numpy as np
        from bausteine import form as F
        p = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0)], float)
        ecken = F._ecken([(0, 1, 2, 3), (1, 4, 5, 2)])
        self.assertFalse(F.gefaltet(p, ecken).any())
        p[[4, 5], 0] = .2
        self.assertTrue(F.gefaltet(p, ecken).all())

    def test_gewichtskette_summe_eins(self):
        import numpy as np
        from bausteine import skelett as K
        w = K.kette(np.linspace(-5, 25, 200), (0, 10, 20), ["a", "b", "c", "d"], 3)
        np.testing.assert_allclose(sum(w.values()), 1)
        self.assertEqual(w["a"][0], 1)
        self.assertEqual(w["d"][-1], 1)

    def test_sheetfarbe_wird_linear(self):
        spec = importlib.util.find_spec("bpy")
        if spec is None:
            self.skipTest("bpy fehlt")
        from bausteine import stein as T
        self.assertAlmostEqual(T.linear((128, 0, 255))[0], .2158, places=3)


@unittest.skipUnless(BPY, "bpy fehlt")
class Backrand(unittest.TestCase):
    def test_selbstdurchdringung_wird_erkannt(self):
        from bausteine import platten as P
        s = P.Sammler()
        gut = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        s.dazu(gut, [(0, 1, 2, 3)], gut, [0]*4, [0]*4, (0, 0, 0))
        kreuz = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (.2, .2, -1), (.2, .2, 1), (.4, .2, 0)]
        s.dazu([(x+5, y, z) for x, y, z in kreuz], [(0, 1, 2), (3, 4, 5)], [q[:2] for q in kreuz], [0]*6, [0]*6, (5, 0, 0))
        self.assertEqual(P.selbst_durchdrungen(s.objekt("Pruefteile")), [1])

    def test_schwebender_zahn_wird_erkannt(self):
        import bpy
        from bausteine import platten as P
        bpy.ops.mesh.primitive_cube_add(size=20)
        kiefer = bpy.context.object
        s = P.Sammler()
        for x, fuss in ((-5, 6), (5, 13)):
            P.horn(s, [(x, 0, fuss), (x, 0, fuss+6), (x, 0, fuss+10)], [4, 3], [4, 3], auf=(0, -1, 0))
        frei = P.freie_wurzeln(s.objekt("Pruefzaehne"), kiefer)
        self.assertEqual(list(frei), [1])
        self.assertAlmostEqual(frei[1], 3, places=4)

    def test_nachbarinsel_wird_nicht_ueberschrieben(self):
        import bpy
        import numpy as np
        from bausteine import stein as T
        b = T.bild("Randprobe", 32, "Non-Color", (0, 0, 0, 0))
        p = np.zeros((32, 32, 4), np.float32)
        p[8:24, 4:14] = (1, 0, 0, 1)
        p[8:24, 16:28] = (0, 1, 0, 1)
        b.pixels.foreach_set(p.ravel())
        T.rand_fuellen(b, 4)
        q = np.empty(32*32*4, np.float32)
        b.pixels.foreach_get(q)
        q = q.reshape(32, 32, 4)
        np.testing.assert_array_equal(q[8:24, 4:14, :3], p[8:24, 4:14, :3])
        np.testing.assert_array_equal(q[8:24, 16:28, :3], p[8:24, 16:28, :3])
        self.assertGreater(q[..., :3].sum(-1).min(), .5, "Kein Schwarz zwischen den Inseln")
        self.assertEqual(q[..., 3].min(), 1)


@unittest.skipUnless(BPY, "bpy fehlt")
class Steinechse(unittest.TestCase):
    """Baut das Beispiel ohne Texturen und prüft genau die Punkte, an denen Figuren sonst scheitern."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        import steinechse
        cls.ordner = tempfile.TemporaryDirectory()
        cls.werte = steinechse.hauptlauf(["--out", cls.ordner.name, "--ohne-backen"])

    @classmethod
    def tearDownClass(cls):
        cls.ordner.cleanup()

    def test_uv(self):
        for name, v in self.werte["uv"].items():
            with self.subTest(name):
                self.assertLess(v["median"], 1.3)
                self.assertLess(v["p95"], 2.2)
        self.assertEqual(self.werte["uv"]["Haut"]["gespiegelt"], 0)

    def test_fuesse_stehen_fest_und_beine_reichen(self):
        g = self.werte["gang"]
        self.assertLess(g["rutschen_m_s"], .001)
        self.assertLess(g["reichweite"], .99)

    def test_jeder_punkt_haengt_am_skelett(self):
        import bpy
        o = bpy.data.objects["Steinechse"]
        for v in o.data.vertices:
            self.assertTrue(1 <= len(v.groups) <= 4)
            self.assertAlmostEqual(sum(g.weight for g in v.groups), 1, places=4)

    def test_platten_durchdringen_sich_nicht_selbst(self):
        self.assertEqual(self.werte["platten_durchdrungen"], 0)

    def test_haut_ohne_umgeklappte_flaechen(self):
        import bpy
        self.assertEqual(bpy.data.objects["Steinechse"]["falten"], 0)

    def test_besteht_die_figurpruefung(self):
        """Dieselbe Prüfung wie für echte Figuren: UV, Rig, Bodenkontakt. Ohne Texturen gebaut, daher ohne Material."""
        import subprocess
        glb = Path(self.ordner.name)/"figur.glb"
        self.assertGreater(glb.stat().st_size, 100_000)
        lauf = subprocess.run([sys.executable, str(ROOT/"tools"/"figur_pruefung.py"), str(glb), "--only", "uv", "rig",
                               "--speed", str(self.werte["gang"]["tempo_m_s"]), "--ground", "0", "--loop", "Walk"],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(lauf.returncode, 0, lauf.stdout+lauf.stderr)


if __name__ == "__main__":
    unittest.main()
