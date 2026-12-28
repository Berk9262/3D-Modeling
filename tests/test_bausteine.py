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

    def test_kuppe_wird_in_jeder_lage_bemerkt(self):
        from bausteine import form as F
        from bausteine import platten as P
        boden = F.ellipsoid((0, 0, -400), (900, 900, 400))
        ort = dict(punkt=(0, 0, 0), richtung=(0, 1, 0), breite=40, laenge=40, dicke=3)
        self.assertIsNotNone(P.platte(P.Sammler(), boden, **ort, hoechstrest=.5))
        for z in (-4, 0, 2, 4, 8):
            with self.subTest(z=z):
                kuppe = F.verbinden(boden, F.ellipsoid((8, 14, z), (12, 12, 12)))
                self.assertIsNone(P.platte(P.Sammler(), kuppe, **ort, hoechstrest=.5))
        # Kleine Höcker unter der Mitte, zwischen den Ringen und am langen Seitenrand, die keine Ecke der Platte berührt.
        for x, y, r in ((0, 14.8, 6), (6, 18, 6), (18, 5, 8)):
            with self.subTest(x=x, y=y):
                hoecker = F.verbinden(boden, F.ellipsoid((x, y, 0), (r, r, r)))
                self.assertIsNone(P.platte(P.Sammler(), hoecker, **ort, hoechstrest=.5))

    def test_platte_entfaellt_wo_die_form_zu_schmal_wird(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        kugel = F.ellipsoid((0, 0, 0), (12, 12, 12))
        self.assertIsNone(P.platte(P.Sammler(), kugel, (0, 0, 12), (0, 1, 0), 24, 29, 4, hoechstrest=.5))
        schwanz = F.kette([(0, 0, 0), (0, 100, 0)], [10, 4])
        gesetzt = []
        for y in range(5, 104, 7):
            s = P.Sammler()
            if P.platte(s, schwanz, (0, y, 10-.06*y), (0, 1, 0), 14, 18, 3, streuung=0, hoechstrest=.5) is None:
                continue
            gesetzt.append(y)
            self.assertLess(schwanz(*np.array(s.punkte)[:9].T).max(), 3, f"Platte bei {y} steht weiter ab, als sie dick ist")
        self.assertGreaterEqual(len(gesetzt), 5)
        self.assertLess(max(gesetzt), 95)

    def test_heben_wirkt_bis_zur_halben_platte(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        boden = F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5))
        x, y = (v.ravel() for v in np.meshgrid(np.linspace(-20, 20, 9), np.linspace(-6, 34, 21)))

        def hoechste(z):
            return P.auflage(F.verbinden(boden, F.kette([(-60, 12, z), (60, 12, z)], [5, 5])), (0, 0, 0), *np.eye(3), x, y, 1)[0].max()
        self.assertGreater(hoechste(14), 17.5)  # Wulst 19 hoch, die Grenze liegt bei 22
        schmal = F.verbinden(boden, F.kette([(-60, 12, 16), (60, 12, 16)], [3, 3]))  # frei darüber, Unterkante bei 13
        self.assertLess(P.auflage(schmal, (0, 0, 0), *np.eye(3), x, y, 1)[0].max(), 1)

    def test_heben_legt_die_platte_ueber_den_wulst(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        boden = F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5))
        x, y = (v.ravel() for v in np.meshgrid(np.linspace(-20, 20, 9), np.linspace(-6, 34, 21)))
        for z in (-2, 0, 2, 5):
            wulst = F.verbinden(boden, F.kette([(-60, 12, z), (60, 12, z)], [5, 5]))
            hoch = np.where(abs(y-12) < 5, z+np.sqrt(np.maximum(25-(y-12)**2, 0)), 0)

            def ragt(heben):
                return (hoch-P.auflage(wulst, (0, 0, 0), *np.eye(3), x, y, heben)[0]).max()
            with self.subTest(z=z):
                self.assertGreater(ragt(0), 1)
                self.assertLess(ragt(1), .3)
                self.assertGreater(ragt(1), -1, "Die Auflage schwebt über dem Wulst")
                self.assertAlmostEqual(ragt(.5), (ragt(0)+ragt(1))/2, places=6)

    def test_arm_darueber_hebt_nicht(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        arm = F.verbinden(F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5)), F.kette([(-60, 12, 22), (60, 12, 22)], [8, 8]))
        s = P.Sammler()
        P.platte(s, arm, (0, 0, 0), (0, 1, 0), 40, 40, 3, heben=1)
        self.assertLess(np.array(s.punkte)[:, 2].max(), 4)

    def test_wand_horn_und_bein_kippen_die_platte_nicht(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        boden = F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5))

        def oben(x, y, r, hoch, **k):
            s = P.Sammler()
            form = F.verbinden(boden, F.kette([(x, y, -10), (x, y, hoch)], [r, .8*r]), weich=2)
            P.platte(s, form, (0, 0, 0), (0, 1, 0), 40, 40, 3, **k)
            return np.array(s.punkte)[:, 2].max() if s.punkte else None
        # Wand am Rand, Bein daneben, Horn und Stachel unter der Platte, zuletzt ein sehr dickes Bein.
        for x, y, r, grenze in ((22, 14, 8, 5), (25, 14, 8, 5), (28, 14, 9, 5), (24, 14, 12, 5), (18, 14, 12, 5), (0, 14, 8, 5),
                                (-8, 20, 5, 5), (12, 20, 15, 8)):
            for hoch in (15, 30, 60, 100, 200):
                with self.subTest(x=x, r=r, hoch=hoch):
                    self.assertLess(oben(x, y, r, hoch, glatt=True), grenze)
                    self.assertLess(oben(x, y, r, hoch, heben=1), grenze if hoch > 25 else hoch+r+5)
                    if x < 28:  # dort ragt die Wand nur einen Punkt breit hinein
                        self.assertIsNone(oben(x, y, r, hoch, hoechstrest=.5))
        # Die runde Spitze liegt knapp über der Grenze für heben, ihr Rand darunter.
        self.assertLess(oben(18, 14, 12, 20, heben=1), 5)

    def test_heben_folgt_dem_wulst_auch_neben_einer_wand(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        wulst = F.verbinden(F.ellipsoid((0, 0, -4e5), (9e5, 9e5, 4e5)), F.kette([(-12, -60, 2), (-12, 60, 2)], [5, 5]))
        wand = F.verbinden(wulst, F.kette([(25, 14, -10), (25, 14, 60)], [8, 8]))
        x, y = (v.ravel() for v in np.meshgrid(np.linspace(-20, 20, 11), np.linspace(-6, 34, 11)))
        ohne, mit = (P.auflage(f, (0, 0, 0), *np.eye(3), x, y, 1)[0][x == -12].min() for f in (wulst, wand))
        self.assertGreater(min(ohne, mit), 6.5)
        self.assertLess(max(ohne, mit), 9)

    def test_auflage_rechnet_in_jeder_groesse_gleich(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        x, y = (v.ravel() for v in np.meshgrid(np.linspace(-20, 20, 9), np.linspace(-6, 34, 9)))

        def mass(s):
            form = F.verbinden(F.ellipsoid((0, 0, -4e5*s), (9e5*s, 9e5*s, 4e5*s)),
                               F.kette([(14*s, 14*s, -10*s), (14*s, 14*s, 90*s)], [12*s, 12*s]))
            h, _, rest = P.auflage(form, (0, 0, 0), *np.eye(3), x*s, y*s, .5)
            return np.append(h, rest)/s
        np.testing.assert_allclose(mass(10), mass(1), atol=.2)

    def test_hoechstrest_und_heben_wirken_auch_ohne_glatt(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        kuppe = F.verbinden(F.ellipsoid((0, 0, -400), (900, 900, 400)), F.ellipsoid((8, 14, -4), (12, 12, 12)))
        ort = (kuppe, (0, 0, 0), (0, 1, 0), 40, 40, 3)
        self.assertIsNone(P.platte(P.Sammler(), *ort, hoechstrest=.5))
        a, b = P.Sammler(), P.Sammler()
        P.platte(a, *ort, heben=1)
        P.platte(b, *ort, heben=1, glatt=True)
        np.testing.assert_allclose(a.punkte, b.punkte)

    def test_leerer_sammler_meldet_sich(self):
        from bausteine import platten as P
        with self.assertRaisesRegex(ValueError, "Schuppen: Kein Teil"):
            P.Sammler().objekt("Schuppen")

    def test_schale_sitzt_auf_jeder_linie_aussen(self):
        import itertools
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        linien = {"nach hinten": [(20, -20, 10), (20, 0, 10), (20, 20, 10)],
                  "nach vorn": [(20, 20, 10), (20, 0, 10), (20, -20, 10)],
                  "senkrecht": [(20, 0, 40), (20, 0, 20), (20, 0, 0)],
                  "aufwärts": [(20, 0, 0), (20, 0, 20), (20, 0, 40)],
                  "nach unten gekippt": [(20, 0, 30), (20, -14, 28), (20, -20, 16), (20, -20, 0)],
                  "zurückgebogen": [(20, 0, 30), (20, -12, 28), (20, -18, 14), (20, -14, 0)]}
        for (name, linie), seite in itertools.product(linien.items(), (1, -1)):
            radien = [5]*len(linie)
            bis = np.linalg.norm(np.diff(np.array(linie, float), axis=0), axis=1).sum()-3
            with self.subTest(name, seite=seite):
                s = P.Sammler()
                P.schale(s, np.array(linie)*[seite, 1, 1], radien, 3, bis, (30, 80), (1, 4))
                p = np.array(s.punkte).reshape(2, -1, 3)
                form = F.gespiegelt(F.kette(linie, radien))
                self.assertGreater(form(*p[:, :30].reshape(-1, 3).T).min(), .9)
                self.assertLess(form(*p[:, 30:].reshape(-1, 3).T).max(), -1, "Der Rand der Schale reicht in den Wulst")
                self.assertGreater((p[0, :30, 0]*seite).min(), 21, "positiver Winkel liegt außen")
                np.testing.assert_allclose(p[1], p[0]*[-1, 1, 1])
                for f in (f for f in s.flaechen if max(i % len(p[0]) for i in f) < 30):
                    a, b, c, d = p.reshape(-1, 3)[f]
                    n = np.cross(c-a, d-b)/2
                    self.assertGreater(n @ P.gradient(form, (a+b+c+d)[None]/4)[0], 1, "Fläche entartet oder nach innen gedreht")
                u, v = np.moveaxis(np.array(s.uv[:len(s.uv)//2]), 2, 0)
                self.assertGreater((u*np.roll(v, -1, 1)-v*np.roll(u, -1, 1)).sum(1).min(), 0, "UV gespiegelt")

    def test_schale_reicht_von_bis_und_bleibt_auf_dem_ruecken(self):
        import numpy as np
        from bausteine import platten as P
        s = P.Sammler()
        P.schale(s, [(20, -20, 10), (20, 20, 10)], [5, 5], 4, 34, (-40, 60), (1, 4), seiten=(1,))
        y = np.array(s.punkte)[:30, 1]
        np.testing.assert_allclose((y.min(), y.max()), (-16, 14), atol=1e-6)
        x, _, z = np.array(s.punkte)[24:30].T
        np.testing.assert_allclose(np.degrees(np.arctan2(x-20, z-10)), np.linspace(-40, 60, 6), atol=1e-6)
        # Ein Finger krümmt sich nach unten und zurück. Oben am Ansatz wird vorn und dann unten.
        s = P.Sammler()
        P.schale(s, [(20, 0, 40), (20, -20, 40), (20, -30, 20), (20, -20, 0), (20, 0, 0)], [5]*5, 3, 84, (-20, 20), (1, 1),
                 seiten=(1,))
        reihe = np.array(s.punkte)[:30].reshape(5, 6, 3).mean(1)
        self.assertGreater(reihe[0, 2], 45)
        self.assertLess(reihe[2, 1], -34)
        self.assertLess(reihe[4, 2], -5)

    def test_schale_zeigt_an_senkrechter_und_querer_linie_nach_vorn(self):
        import numpy as np
        from bausteine import platten as P
        for name, linie in (("senkrecht", [(20, 0, 40), (20, 0, 20), (20, 0, 0)]), ("quer", [(10, 0, 10), (20, 0, 10), (40, 0, 10)])):
            with self.subTest(name):
                s = P.Sammler()
                P.schale(s, linie, [5]*3, 3, 25, (-10, 10) if name == "senkrecht" else (80, 100), (1, 1), seiten=(1,))
                self.assertLess(np.array(s.punkte)[:30, 1].max(), -5)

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

    def test_lidring_folgt_beiden_lidern(self):
        import numpy as np
        from bausteine.auge import Auge
        for oben, unten in ((.27, .40), (.6, .1), (.27, -.1)):
            a = Auge((50, -20, 30), 15, (.85, -.53, .02), offen_oben=oben, offen_unten=unten)
            q = a.lidringe(48)[0][48:96]-a.mitte
            q = a.mitte+q*15/np.linalg.norm(q, axis=1)[:, None]
            for name, (punkt, normale) in (("oben", a.oben), ("unten", a.unten)):
                with self.subTest(name, offen_oben=oben, offen_unten=unten):
                    drueber = (q-punkt) @ normale/np.linalg.norm(normale)
                    self.assertLess(drueber.max(), .1, "Der Ring ragt über die Lidkante")
                    self.assertGreater(drueber.max(), -1, "Der Ring erreicht die Lidkante nicht")
        # Eine schmalere Öffnung verschiebt den Anfang des Rings nicht, sonst wandert die UV-Naht.
        weit, eng = (Auge((50, -20, 30), 15, (.85, -.53, .02), offen_unten=u).lidringe(48)[0][48] for u in (.24, .2))
        self.assertLess(np.linalg.norm(weit-eng), 1.5)
        with self.assertRaisesRegex(ValueError, "keine Öffnung"):
            Auge((50, -20, 30), 15, (.85, -.53, .02), offen_oben=-.3, offen_unten=-.3).lidringe()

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

    def test_drehung_um_beliebige_achse(self):
        import numpy as np
        from bausteine import bewegung as B
        np.testing.assert_allclose(B.um((2, 0, 0), 30), B.drehung(nick=30), atol=1e-12)
        r = B.um((1, 2, -1), 50)
        np.testing.assert_allclose(r @ r.T, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(B._anteil(r, .4), B.um((1, 2, -1), 20), atol=1e-9)
        np.testing.assert_allclose(B._anteil(np.eye(3), .4), np.eye(3))

    def test_zehen_und_kniescheibe_folgen_dem_bein(self):
        import numpy as np
        from types import SimpleNamespace as N
        from bausteine import bewegung as B

        def knochen(name, eltern, kopf):
            m = np.eye(4)
            m[:3, 3] = kopf
            return N(name=name, matrix_local=m, tail_local=np.add(kopf, (0, 1, 0)), parent=eltern)
        becken = knochen("becken", None, (0, 0, 10))
        ober = knochen("ober", becken, (0, 0, 10))
        unter = knochen("unter", ober, (0, -1, 5))
        fuss = knochen("fuss", unter, (0, 0, 1))
        teile = [becken, ober, knochen("knie", ober, (0, -1, 5)), unter, fuss, knochen("zehen", fuss, (0, -2, 0))]
        f = B.Figur(N(data=N(bones=teile)))
        neigung = 25
        f.versatz["becken"] = np.array([0, 0, -2.0])
        f.bein("ober", "unter", "fuss", (0, 1, 1.5), (0, -1, 0), B.drehung(nick=neigung))
        f.mit["knie"] = ("unter", .5)
        f.dreh["zehen"] = B.drehung(nick=-neigung)
        f.rechnen()
        np.testing.assert_allclose(f.welt["zehen"][:3, :3], np.eye(3), atol=1e-9, err_msg="Die Zehen bleiben flach")
        soll = np.array([0, 1, 1.5])+B.drehung(nick=neigung) @ [0, -2, -1]
        np.testing.assert_allclose(f.welt["zehen"][:3, 3], soll, atol=1e-9)
        np.testing.assert_allclose(f.welt["knie"][:3, 3], f.welt["unter"][:3, 3], atol=1e-9)

        def winkel(a, b):
            r = f.gedreht(a).T @ f.gedreht(b)
            return np.degrees(np.arccos((np.trace(r)-1)/2))
        self.assertGreater(winkel("ober", "unter"), 20)
        self.assertAlmostEqual(winkel("ober", "knie"), .5*winkel("ober", "unter"), places=6)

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
class Teile(unittest.TestCase):
    """Prüfer für lose Teile: Selbstdurchdringung und Wurzeln."""

    def objekt(self, *teile):
        from bausteine import platten as P
        s = P.Sammler()
        for punkte, flaechen in teile:
            n = len(punkte)
            s.dazu(punkte, flaechen, [p[:2] for p in punkte], [0]*n, [0]*n, punkte[0])
        return s.objekt("Teile")

    def quader(self, *kaesten, ohne=None):
        from bausteine import form as F
        p, f = [], []
        for u, o in kaesten:
            n = len(p)
            p += [(x, y, z) for z in (u[2], o[2]) for y in (u[1], o[1]) for x in (u[0], o[0])]
            f += [[n+i for i in e] for k, e in dict(unten=(0, 2, 3, 1), oben=(4, 5, 7, 6), vorn=(0, 1, 5, 4), hinten=(2, 6, 7, 3),
                                                    links=(0, 4, 6, 2), rechts=(1, 3, 7, 5)).items() if k != ohne]
        return F.objekt("Kiefer", p, f, glatt=False)

    def zahn(self, z):
        from bausteine import platten as P
        s = P.Sammler()
        P.horn(s, [(0, 0, z), (0, 0, z+6), (0, 0, z+10)], [4, 3], [4, 3], auf=(0, -1, 0))
        return s.objekt("Zahn")

    WUERFEL = ((-10, -10, -10), (10, 10, 10))

    def test_schnitt_trotz_gemeinsamem_punkt(self):
        import bpy
        from bausteine import platten as P
        w = [(math.cos(i), math.sin(i), .3*(i % 2)) for i in range(6)]
        faecher = ([(0, 0, 1), *w], [(0, i, i+1) for i in range(1, 6)])
        stich = ([(0, 0, 0), (4, 0, 0), (0, 4, 0), (2, 1, -2), (2, 1, 2)], [(0, 1, 2), (0, 3, 4)])
        darueber = (stich[0][:3]+[(2, 1, 3), (2, 1, 1)], stich[1])
        self.assertEqual(P.selbst_durchdrungen(self.objekt(faecher, stich, darueber)), [1])
        # Eine saubere Kugel. BVHTree allein meldet hier durch Rundung zwei Paare mit gemeinsamem Punkt.
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=50)
        m = bpy.context.object.data
        kugel = [tuple(v.co) for v in m.vertices], [tuple(f.vertices) for f in m.polygons]
        self.assertEqual(P.selbst_durchdrungen(self.objekt(kugel)), [])

    def test_platten_und_schalen_durchdringen_sich_nicht(self):
        import numpy as np
        from bausteine import form as F
        from bausteine import platten as P
        s = P.Sammler()
        for i in range(20):
            P.platte(s, F.ellipsoid((0, 0, 0), (50, 50, 50)), (0, 0, 50), (0, 1, 0), 24, 29, 4.2, zufall=np.random.default_rng(i))
        for linie in ([(20, 0, 30), (20, -12, 28), (20, -18, 14), (20, -14, 0)],
                      [(20, 0, 30), (24, -12, 28), (30, -16, 16), (32, -10, 4)]):
            P.schale(s, linie, [5]*4, 2, 40, (-48, 74), (1, 5))
        self.assertEqual(P.selbst_durchdrungen(s.objekt("Platten")), [])

    def test_wurzeln_zaehlen_in_weltkoordinaten(self):
        from bausteine import platten as P
        kiefer = self.quader(self.WUERFEL)
        kiefer.location.z = 100
        self.assertAlmostEqual(P.freie_wurzeln(self.zahn(6), kiefer)[0], 84, places=4)
        self.assertEqual(P.freie_wurzeln(self.zahn(106), kiefer), {})
        kiefer.location.z, kiefer.scale = 0, (2, 2, 2)
        zahn = self.zahn(15)
        self.assertEqual(P.freie_wurzeln(zahn, kiefer), {})
        zahn.location.z = 8
        self.assertAlmostEqual(P.freie_wurzeln(zahn, kiefer)[0], 3, places=4)

    def test_ueberlappende_koerper_und_hohlraum(self):
        from bausteine import platten as P
        doppelt = self.quader(self.WUERFEL, ((-4, -4, 5), (4, 4, 13)))
        for z in (3, 7, 11):
            self.assertEqual(P.freie_wurzeln(self.zahn(z), doppelt), {}, z)
        self.assertEqual(list(P.freie_wurzeln(self.zahn(14), doppelt)), [0])
        # Ein nach innen gewendeter Körper ist ein Hohlraum. Dort hängt der Zahn frei.
        hohl = self.quader(self.WUERFEL, ((-5, -5, 2), (5, 5, 9)))
        for f in list(hohl.data.polygons)[6:]:
            f.flip()
        self.assertEqual(list(P.freie_wurzeln(self.zahn(6), hohl)), [0])
        # Eine einzelne verdrehte Fläche ändert nichts daran, was innen liegt.
        kiefer = self.quader(self.WUERFEL)
        kiefer.data.polygons[1].flip()
        self.assertEqual(P.freie_wurzeln(self.zahn(6), kiefer), {})
        # Ebenso ein Kiefer, der als Ganzes nach innen gewendet ist.
        kiefer.data.polygons[1].flip()
        for f in kiefer.data.polygons:
            f.flip()
        self.assertEqual(P.freie_wurzeln(self.zahn(6), kiefer), {})
        self.assertEqual(list(P.freie_wurzeln(self.zahn(14), kiefer)), [0])

    def test_objekt_aus_aelterer_datei(self):
        from bausteine import platten as P
        kiefer = self.quader(self.WUERFEL)
        for z, soll in ((6, []), (14, [0])):
            zahn = self.zahn(z)
            zahn.data.attributes.remove(zahn.data.attributes["wurzel"])
            self.assertEqual(list(P.freie_wurzeln(zahn, kiefer)), soll)

    def test_ungeeignete_netze_werden_gemeldet(self):
        from bausteine import platten as P
        kiefer = self.quader(self.WUERFEL)
        for ohne in ("unten", "oben"):
            with self.assertRaisesRegex(ValueError, "4 Kanten offen"):
                P.freie_wurzeln(self.zahn(-30), self.quader(self.WUERFEL, ohne=ohne))
        with self.assertRaisesRegex(ValueError, "leer"):
            P.freie_wurzeln(self.zahn(6), self.quader())
        for pruefer in (P.selbst_durchdrungen, lambda o: P.freie_wurzeln(o, kiefer)):
            with self.assertRaisesRegex(ValueError, 'Kiefer.*"teil" fehlt'):
                pruefer(kiefer)

    def test_schraeger_kristallfuss_zaehlt_ganz(self):
        from bausteine import platten as P
        kiefer = self.quader(self.WUERFEL)
        for hinten, soll in ((9, {}), (14, {0: 4})):
            s = P.Sammler()
            P.kristall(s, (0, -5, 9), (0, 5, hinten), [(0, 0, 1, 6), (12, .1, .9, 5)], (.5, 25, 0), streuung=0)
            self.assertEqual(s.wurzel, [True]*6+[False]*7)
            frei = P.freie_wurzeln(s.objekt("Kristall"), kiefer)
            self.assertEqual({k: round(v, 4) for k, v in frei.items()}, soll)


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

    def test_platten_liegen_auch_an_der_schwanzspitze_an(self):
        import steinechse
        from bausteine import skelett as K
        rumpf, *_, haut = steinechse.formen()
        p = K.punkte(steinechse.teile(rumpf)[0]).reshape(-1, 37, 3)
        self.assertGreaterEqual(len(p), 55)
        unterrand = haut(*p[:, :9].reshape(-1, 3).T)
        self.assertLess(unterrand.max(), 1)
        self.assertLess(p[..., 1].max(), steinechse.LAGE[-1])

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


@unittest.skipUnless(BPY, "bpy fehlt")
class InselAufSichSelbst(unittest.TestCase):
    """Zwei Arme derselben Insel liegen übereinander, ohne dass Verzerrung oder umgeklappte Dreiecke es verraten."""

    def _band(self, uv):
        import bpy
        punkte = [(x, y, 0) for x in range(5) for y in range(2)]
        flaechen = [(2*i, 2*i+2, 2*i+3, 2*i+1) for i in range(4)]
        netz = bpy.data.meshes.new("Band")
        netz.from_pydata(punkte, [], flaechen)
        netz.uv_layers.new(name="UVMap").data.foreach_set(
            "uv", [w for f in flaechen for p in f for w in uv(*punkte[p][:2])])
        return bpy.data.objects.new("Band", netz)

    def test_ueberlappung(self):
        from bausteine import abwicklung as A
        flach = self._band(lambda x, y: (x/4, y/4))
        self.assertEqual(A.ueberlappung(flach), 0.0)
        # Das Band kehrt nach drei Vierteln um: Fläche 4 liegt auf Fläche 3.
        gefaltet = self._band(lambda x, y: (min(x, 6-x)/4, y/4))
        self.assertAlmostEqual(A.ueberlappung(gefaltet), 1/3, delta=.02)
        # Zwei Inseln dürfen vor dem Packen übereinanderliegen, das zählt nicht.
        import bpy
        zwei = self._band(lambda x, y: (x/4, y/4))
        zwei.data.uv_layers.active.data.foreach_set("uv", [0, 0, .5, 0, .5, .5, 0, .5]*4)
        self.assertEqual(A.ueberlappung(zwei), 0.0)



@unittest.skipUnless(BPY, "bpy fehlt")
class Durchdringung(unittest.TestCase):
    """Zwei Würfel an zwei Knochen. Der Clip schiebt den linken in den rechten."""

    def setUp(self):
        import bpy
        import numpy as np
        from bausteine import skelett as K
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.r = K.armatur("R", [("mitte", None, (0, 0, 0), (0, 0, 1), (0, -1, 0)),
                                 ("arm.L", "mitte", (1, 0, 0), (1, 0, 1), (0, -1, 0)),
                                 ("arm.R", "mitte", (-1, 0, 0), (-1, 0, 1), (0, -1, 0)),
                                 ("hand.L", "arm.L", (1, 0, 1), (1, 0, 2), (0, -1, 0))], 1.0)
        stuecke = []
        for knochen, x, z, dick in (("arm.L", 1, .5, .5), ("arm.R", -1, .5, 1), ("hand.L", 1, .9, .4)):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, 0, z), scale=(1, dick, dick))
            o = bpy.context.object
            bpy.ops.object.transform_apply(location=True, scale=True)
            K.zuweisen(o, np.ones((8, 1)), [knochen])
            stuecke.append(o)
        self.o = K.verbinden(stuecke, self.r, "Netz", 1.0)

    def clip(self, weite, fps=30):
        from bausteine import bewegung as B

        def pose(t, f):
            f.versatz["arm.L"] = (-weite*min(t/.5, 1), 0, 0)
        return B.schreiben(self.r, "Schieben", 20, pose, fps)

    def test_tiefe_und_bild(self):
        from bausteine import durchdringung as D
        self.assertEqual(set(D.teile(self.o)), {"arm.L", "arm.R", "hand.L"})
        self.clip(1.2)
        f = D.in_bewegung(self.r, self.o)
        self.assertEqual({(x["teil"], x["steckt_in"]) for x in f}, {("arm.L", "arm.R"), ("hand.L", "arm.R")})
        self.assertAlmostEqual(f[0]["tiefe"], .2, delta=.01)
        self.assertGreaterEqual(f[0]["bild"], 15)
        self.assertGreater(min(f[0]["bilder"]), 10, "Vorher berühren sich die Würfel nicht")
        self.assertEqual(D.in_bewegung(self.r, self.o, ausser=[("arm", "arm"), ("hand", "arm.R")]), [])

    def test_strahl_durch_eine_kante_taeuscht_nicht(self):
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree
        from bausteine import durchdringung as D
        # Offene Schale: Von innen trifft der erste Strahl genau das Loch, die beiden anderen treffen Wände.
        w = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        seiten = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        zu, offen = BVHTree.FromPolygons(w, seiten), BVHTree.FromPolygons(w, seiten[:5])
        innen = Vector((0, -.2, -.5))
        self.assertIsNone(offen.ray_cast(innen, D.RICHTUNGEN[0])[0])
        self.assertAlmostEqual(D._drin(zu, innen), .5, places=5)
        self.assertAlmostEqual(D._drin(offen, innen), .5, places=5)
        self.assertEqual(D._drin(zu, Vector((0, 0, 1.2))), 0)

    def test_gelenk_in_ruhe_zaehlt_nicht(self):
        from bausteine import durchdringung as D
        self.clip(.6)  # Hand und Arm überlappen schon in Ruhe und bewegen sich zusammen.
        self.assertEqual(D.in_bewegung(self.r, self.o), [])

    def test_gelenke_nur_auf_wunsch(self):
        from bausteine import bewegung as B
        from bausteine import durchdringung as D

        def pose(t, f):  # Die Hand rutscht schräg in ihren eigenen Arm.
            f.versatz["hand.L"] = (.2*min(t/.5, 1), 0, -.2*min(t/.5, 1))
        B.schreiben(self.r, "Stauchen", 20, pose, 30)
        self.assertEqual(D.in_bewegung(self.r, self.o), [])
        f = D.in_bewegung(self.r, self.o, gelenke=True)
        self.assertIn(("hand.L", "arm.L"), {(x["teil"], x["steckt_in"]) for x in f})
        self.assertGreater(f[0]["tiefe"], .03)

    def test_clip_setzt_die_bildrate(self):
        import bpy
        bpy.context.scene.render.fps = 24
        self.clip(.1, 30)
        bild = bpy.context.scene.render
        self.assertAlmostEqual(bild.fps/bild.fps_base, 30)


if __name__ == "__main__":
    unittest.main()
