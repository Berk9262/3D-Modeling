"""Backt kleine Proben der gemalten Materialien und misst die Farben."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BPY = all(importlib.util.find_spec(m) for m in ("numpy", "bpy"))
GRAU = ((90, 90, 90), (90, 90, 90), (90, 90, 90), (90, 90, 90), (90, 90, 90), (10, 10, 10), (200, 200, 200))


@unittest.skipUnless(BPY, "bpy oder NumPy fehlt")
class Gebacken(unittest.TestCase):
    def setUp(self):
        import bpy
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)

    def farben(self, objekt, material, groesse=64, proben=8):
        """Gebackene Farbe als Zahlenfeld (Zeile = v, Spalte = u), Werte wie im PNG von 0 bis 1."""
        import bpy
        import numpy as np
        from bausteine import stein as T
        objekt.data.materials.clear()
        objekt.data.materials.append(material)
        T.backen([objekt], "Probe", groesse, self.ordner.name, proben=(("farbe", proben),), fortschritt=lambda x: None)
        b = bpy.data.images["Probe_farbe"]
        p = np.empty(groesse*groesse*4, np.float32)
        b.pixels.foreach_get(p)
        return p.reshape(groesse, groesse, 4)[..., :3]

    def ebene(self, breite=100, punkte=((0, 0), (1, 0), (1, 1), (0, 1)), **merkmale):
        """Senkrechte Ebene x = 0. u läuft entlang y, v entlang z."""
        import bpy
        m = bpy.data.meshes.new("Ebene")
        m.from_pydata([(0, (u-.5)*breite, (v-.5)*breite) for u, v in punkte], [], [(0, 1, 2, 3)])
        uv = m.uv_layers.new()
        for i, (u, v) in enumerate(punkte):
            uv.data[i].uv = (u, v)
        for name, werte in merkmale.items():
            m.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", werte)
        o = bpy.data.objects.new("Ebene", m)
        bpy.context.scene.collection.objects.link(o)
        return o

    def test_schwache_fuge_wird_nie_hell(self):
        from bausteine import stein as T
        ruhig = dict(spruenge=0, flecken=0, rostanteil=0, licht_von_oben=0, schatten=0)
        o = self.ebene()

        def streifen(kraft):
            m = T.stein("Fuge", *GRAU, fugen=[((0, 1, 0), 0)], fugen_breite=4, fugen_kraft=kraft, **ruhig)
            return self.farben(o, m).mean((0, 2))
        ohne, schwach, stark = streifen(0), streifen(.25), streifen(.9)
        mitte = slice(29, 35)
        self.assertLess(schwach[mitte].mean(), .95*ohne[mitte].mean(), "Auch eine schwache Fuge ist dunkler als der Stein")
        self.assertLess(stark[mitte].mean(), .65*ohne[mitte].mean())
        self.assertLess(abs(ohne/ohne.mean()-1).max(), .25, "Ohne Fugenkraft bleibt auch kein heller Streifen")

    def test_pupille_folgt_dem_blick(self):
        import bpy
        import numpy as np
        from bausteine import stein as T
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=10)
        o = bpy.context.object
        uv = np.array([d.uv for d in o.data.uv_layers.active.data])
        for grad in (0, 25, 50):
            w = np.radians(grad)
            blick = np.array([np.cos(w), -np.sin(w), 0])
            # quer und hoch gehören zur ungedrehten Lidspalte. Die Pupille muss trotzdem mitwandern.
            m = T.auge("Auge", (0, 0, 0), blick, (0, -1, 0), (0, 0, 1), (0, 160, 160), (0, 160, 160), (0, 160, 160),
                       (0, 160, 160), (0, 160, 160))
            bild = self.farben(o, m, 128, 4)
            dunkel = []
            for p in o.data.polygons:
                u, v = uv[list(p.loop_indices)].mean(0)
                if bild[int(v*128), int(u*128)].max() < .1 and p.center.x > 0:
                    dunkel.append(np.array(p.normal))
            self.assertGreater(len(dunkel), 4)
            mitte = np.mean(dunkel, 0)
            self.assertGreater(np.dot(mitte/np.linalg.norm(mitte), blick), np.cos(np.radians(6)), f"Blick {grad} Grad")

    def test_mischung_in_der_mischung(self):
        from bausteine import stein as T
        rot, gruen, blau = ((c, c, c) for c in ((200, 20, 20), (20, 200, 20), (20, 20, 200)))
        fleisch = {"wolken": 0}
        # aussen: rechts blau. innen: unten rot, oben grün
        o = self.ebene(rechts=(0, 1, 1, 0), oben=(0, 0, 1, 1))
        innen = (T.gemischt, (("oben", (T.fleisch, (rot, fleisch)), (T.fleisch, (gruen, fleisch))), {"fransen": 0}))
        b = self.farben(o, T.gemischt("Drei", "rechts", innen, (T.fleisch, (blau, fleisch)), fransen=0))
        self.assertEqual([int(b[z, s].argmax()) for z, s in ((8, 8), (56, 8), (8, 56), (56, 56))], [0, 1, 2, 2])

    def test_facetten_trennen_die_flaechen(self):
        import bpy
        import numpy as np
        from bausteine import stein as T
        ton = ((60, 60, 60), (120, 120, 120), (220, 220, 220), (30, 30, 30))
        bpy.ops.mesh.primitive_cube_add(size=20)
        o = bpy.context.object

        def spanne(**k):
            b = self.farben(o, T.horn("Horn", *ton, verdeckt=False, wolken=0, **k))
            uv = np.array([d.uv for d in o.data.uv_layers.active.data])
            mitten = [b[tuple((uv[list(p.loop_indices)].mean(0)[::-1]*64).astype(int))].mean() for p in o.data.polygons]
            return max(mitten)-min(mitten)
        self.assertLess(spanne(), .02)
        self.assertGreater(spanne(facetten=.75), .15)

    def test_eingesteckte_stelle_bleibt_farbig(self):
        import bpy
        from bausteine import stein as T
        ruhig = dict(spruenge=0, flecken=0, rostanteil=0, licht_von_oben=0, verdeckung_weite=30)
        o = self.ebene()
        frei = self.farben(o, T.stein("Haut", *GRAU, **ruhig)).mean(2)
        bpy.ops.mesh.primitive_cube_add(size=30)  # steckt mitten in der Ebene wie eine Platte in der Haut

        def bild(**k):
            return self.farben(o, T.stein("Haut", *GRAU, **ruhig, **k)).mean(2)
        mit, ohne = bild(), bild(verborgen=0)
        innen, daneben = (slice(27, 37), slice(27, 37)), (slice(27, 37), slice(43, 45))
        self.assertLess(ohne[innen].mean(), .5*frei[innen].mean())
        self.assertGreater(mit[innen].mean(), .95*frei[innen].mean(), "Unter der Platte steht die normale Farbe")
        self.assertLess(mit[daneben].mean(), .95*frei[daneben].mean(), "Neben der Platte bleibt der weiche Schatten")

    def test_plattenwurzel_und_plattenwechsel(self):
        from bausteine import stein as T
        ruhig = dict(platten=True, spruenge=0, flecken=0, rostanteil=0, licht_von_oben=0, schatten=0)
        o = self.ebene(laenge=(0, 0, 1, 1), teil=(3, 3, 3, 3))

        def verlauf(**k):
            return self.farben(o, T.stein("Platte", *GRAU, **ruhig, **k)).mean((1, 2))
        schmal, breit = verlauf(wurzel=(.1, .3, .9), wechsel=0), verlauf(wurzel=(.1, .9, .9), wechsel=0)
        self.assertLess(schmal[3], .4*schmal[40])
        self.assertGreater(schmal[26], 1.2*breit[26], "Eine kurze Wurzel endet früher")
        toene = []
        for teil in (1, 2, 3, 4):
            o.data.attributes["teil"].data.foreach_set("value", [teil]*4)
            toene.append([verlauf(wurzel=(.1, .3, .9), wechsel=w)[40] for w in (0, .3)])
        self.assertLess(max(t[0] for t in toene)-min(t[0] for t in toene), .002)
        self.assertGreater(max(t[1] for t in toene)-min(t[1] for t in toene), .01)

    def test_helle_kante_zerfaellt_nicht_in_striche(self):
        from bausteine import stein as T
        ruhig = dict(platten=True, spruenge=0, flecken=0, rostanteil=0, licht_von_oben=0, schatten=0, wechsel=0, wurzel=(0, .1, 0))
        farben = (*GRAU[:3], (220, 220, 220), *GRAU[4:])
        o = self.ebene(laenge=(1, 1, 1, 1), teil=(3, 3, 3, 3), kante=(1, 1, 1, 1))

        def kante(abrieb):
            return self.farben(o, T.stein("Platte", *farben, **ruhig, abrieb=abrieb)).mean(2)
        fein, ruhiger, ganz = kante((7, .08)), kante((22, .55)), kante((22, 1))
        self.assertGreater(ruhiger.min(), 1.15*fein.min(), "Die Lücken bleiben sichtbar hell")
        self.assertLess(ruhiger.std(), .6*fein.std())
        self.assertLess(ganz.std(), .6*ruhiger.std())

        def wechsel(b):  # Übergänge zwischen hell und dunkel je Zeile
            hell = b > (b.min()+b.max())/2
            return (hell[:, 1:] != hell[:, :-1]).sum()
        self.assertLess(wechsel(ruhiger), .5*wechsel(fein))


if __name__ == "__main__":
    unittest.main()
