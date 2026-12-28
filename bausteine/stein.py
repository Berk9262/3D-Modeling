"""Gemalte Stein-, Kristall- und Hornmaterialien als Knoten, dazu das Backen in Texturen.

Farben kommen als sRGB-Werte (0 bis 255) direkt aus dem Sheet. Jedes Material legt seine Kanäle unter festen Namen
ab, damit backen() Farbe, Relief, Rauheit und Leuchten verlustfrei ausgeben kann.
"""
import bpy
import numpy as np


def _netz(name):
    return name if isinstance(name, Netz) else Netz(name)


def linear(rgb):
    v = np.asarray(rgb, float)/255
    v = np.where(v <= .04045, v/12.92, ((v+.055)/1.055)**2.4)
    return (*v.tolist(), 1.0)


class Netz:
    """Kurze Schreibweise für Shaderknoten. Alle Rechenmethoden nehmen Zahlen oder Ausgänge."""

    def __init__(self, name):
        self.mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()
        self.ort = self.k("ShaderNodeNewGeometry").outputs["Position"]
        self.normale = self.k("ShaderNodeNewGeometry").outputs["Normal"]

    def k(self, art, ein=None, **eigen):
        n = self.t.nodes.new(art)
        for a, w in eigen.items():
            setattr(n, a, w)
        for a, w in (ein or {}).items():
            self.ein(n.inputs[a], w)
        return n

    def ein(self, buchse, w):
        if isinstance(w, bpy.types.NodeSocket):
            self.t.links.new(w, buchse)
        else:
            buchse.default_value = w

    def m(self, art, a, b=0.0, c=0.0, begrenzt=False):
        return self.k("ShaderNodeMath", {0: a, 1: b, 2: c}, operation=art, use_clamp=begrenzt).outputs[0]

    def mal(self, a, b): return self.m("MULTIPLY", a, b)
    def plus(self, a, b): return self.m("ADD", a, b)

    def stufe(self, w, von, bis, a=0.0, b=1.0):
        return self.k("ShaderNodeMapRange", {"Value": w, "From Min": von, "From Max": bis, "To Min": a, "To Max": b},
                      interpolation_type="SMOOTHSTEP").outputs[0]

    def mische(self, f, a, b, art="MIX"):
        n = self.k("ShaderNodeMix", data_type="RGBA", blend_type=art, clamp_factor=True)
        self.ein(n.inputs[0], f)
        self.ein(n.inputs[6], a)
        self.ein(n.inputs[7], b)
        return n.outputs[2]

    def rauschen(self, mass, detail=3.0, ort=None, rauheit=.55):
        return self.k("ShaderNodeTexNoise", {"Vector": ort or self.ort, "Scale": 1/mass, "Detail": detail,
                                             "Roughness": rauheit}).outputs[0]

    def vek(self, art, a, b=(0, 0, 0), skala=None):
        n = self.k("ShaderNodeVectorMath", {0: a, 1: b}, operation=art)
        if skala is not None:
            self.ein(n.inputs["Scale"], skala)
        return n.outputs["Value" if art in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def verzerrt(self, mass, staerke, dehnung=(1, 1, 1)):
        v = self.k("ShaderNodeTexNoise", {"Vector": self.ort, "Scale": 1/mass, "Detail": 2.0}).outputs["Color"]
        p = self.vek("ADD", self.ort, self.vek("SCALE", self.vek("SUBTRACT", v, (.5, .5, .5)), skala=staerke))
        return self.vek("MULTIPLY", p, dehnung)

    def zellen(self, ort, mass):
        """Zufallsfarbe je Zelle und Abstand zur nächsten Zellgrenze in Welteinheiten."""
        a = self.k("ShaderNodeTexVoronoi", {"Vector": ort, "Scale": 1/mass}, feature="F1")
        b = self.k("ShaderNodeTexVoronoi", {"Vector": ort, "Scale": 1/mass}, feature="DISTANCE_TO_EDGE")
        return a.outputs["Color"], self.mal(b.outputs["Distance"], mass)

    def merkmal(self, name):
        return self.k("ShaderNodeAttribute", attribute_name=name, attribute_type="GEOMETRY").outputs["Fac"]

    def verdeckung(self, weite, proben=12, nur_eigen=False):
        return self.k("ShaderNodeAmbientOcclusion", {"Distance": weite}, samples=proben, only_local=nur_eigen).outputs["AO"]

    def kippen(self, zellfarbe, staerke):
        """Neigt die Normale je Zelle zufällig. Das wirkt wie grob behauene Flächen."""
        zufall = self.vek("SCALE", self.vek("SUBTRACT", zellfarbe, (.5, .5, .5)), skala=staerke*2)
        return self.vek("NORMALIZE", self.vek("ADD", self.normale, zufall))

    def relief(self, hoehe, tiefe, normale=None):
        n = self.k("ShaderNodeBump", {"Strength": 1.0, "Distance": tiefe, "Height": hoehe})
        if normale is not None:
            self.ein(n.inputs["Normal"], normale)
        return n.outputs[0]

    def fugen(self, liste, breite):
        """Eingeritzte Fugen als leicht verzerrte Ebenen. Gibt Tiefe und hellen Nachbarstreifen zurück."""
        teile = self.k("ShaderNodeSeparateXYZ", {0: self.verzerrt(24, 9)}).outputs
        p = self.k("ShaderNodeCombineXYZ", {0: self.m("ABSOLUTE", teile[0]), 1: teile[1], 2: teile[2]}).outputs[0]
        tief, neben = 0.0, 0.0
        for normale, abstand, *grenze in liste:
            weit = self.m("ABSOLUTE", self.plus(self.vek("DOT_PRODUCT", p, tuple(normale)), -abstand))
            t = self.stufe(weit, breite*.45, breite*1.5, 1, 0)
            u = self.stufe(weit, breite*1.2, breite*3.4, 1, 0)
            for g_normale, g_abstand in zip(grenze[::2], grenze[1::2]):
                g = self.stufe(self.plus(self.vek("DOT_PRODUCT", p, tuple(g_normale)), -g_abstand), -3, 3)
                t, u = self.mal(t, g), self.mal(u, g)
            tief, neben = self.m("MAXIMUM", tief, t), self.m("MAXIMUM", neben, u)
        return tief, neben

    def fertig(self, farbe, rauheit, normale, leuchten=(0, 0, 0, 1), verdeckung=1.0):
        if getattr(self, "roh", False):
            return farbe, rauheit, normale, verdeckung
        aus = {"farbe": farbe, "leuchten": leuchten}
        orm = self.k("ShaderNodeCombineColor", {0: verdeckung, 1: rauheit, 2: 0.0}).outputs[0]
        aus["orm"] = orm
        for name, w in aus.items():
            r = self.k("ShaderNodeMix", data_type="RGBA")
            r.name = "AUS_"+name
            self.ein(r.inputs[0], 0.0)
            self.ein(r.inputs[6], w)
        p = self.k("ShaderNodeBsdfPrincipled", {"Base Color": farbe, "Roughness": rauheit, "Normal": normale,
                                                "Emission Color": leuchten, "Emission Strength": 1.0})
        p.name = "BSDF"
        o = self.k("ShaderNodeOutputMaterial")
        o.name = "ZIEL"
        self.t.links.new(p.outputs[0], o.inputs[0])
        return self.mat


def fuge(a, b):
    """Fuge, die in der Seitenansicht durch die Punkte a und b (y, z) läuft, als (Normale, Abstand)."""
    d = np.asarray(b, float)-np.asarray(a, float)
    n = np.array([0, d[1], -d[0]])/np.linalg.norm(d)
    return tuple(n.tolist()), float(n[1]*a[0]+n[2]*a[1])


def stein(name, mitte, dunkel, hell, saum, rost, tiefe, ader, zelle=26, kippung=.22, ader_breite=.55, platten=False,
          verdeckung_weite=16, spruenge=1.0, rostanteil=1.0, flecken=1.0, saum_ab=.80, schatten=.92, fugen=(),
          fugen_breite=1.1, fugen_kraft=.88, offen=None, lidrand=None, licht_von_oben=.10,
          wurzel=(.05, .72, .72), wechsel=.16, verborgen=.04, abrieb=(7, .08)):
    """Gemalter Stein: behauene Flächen, feine Adern, helle abgeriebene Kanten, Rostspuren, dunkle Fugen.

    flecken dämpft die Farbunterschiede der Zellen. Auf großen glatten Flächen wirken sie sonst wie Tarnmuster.
    fugen: Liste aus (Normale, Abstand[, Normale, Abstand der Grenze]), siehe fuge(). x zählt gespiegelt.
    fugen_kraft: Deckkraft der dunklen Fuge. Auf dunkler Haut kleiner wählen, sonst wirkt sie aufgemalt.
    offen: Punktmerkmal (0 bis 1), das die Verdeckung aufhebt, etwa an Lippen eines geschlossenen Mauls.
    schatten: Stärke der eingemalten Verdeckung. Unter beweglichen Platten kleiner wählen, sonst bleiben Flecken.
    verborgen: Unter dieser Verdeckung gilt eine Stelle als eingesteckt und behält ihre Farbe. Sonst kommen in der
        Bewegung schwarze Flecken mit harter Kante zum Vorschein. 0 schaltet das ab.
    abrieb: (Länge, kleinste Deckkraft) der hellen Kante. Kurze Längen zerhacken sie in Striche, 1 macht sie durchgehend.
    lidrand: (Augenmitte, innen, außen) malt den Lidrand rund um den Augapfel dunkel.
    licht_von_oben: leichte eingemalte Aufhellung nach oben und Abdunklung nach unten.
    platten: Teile aus platten.py mit abgeriebener Kante und dunkler Wurzel. Gilt auch für Bauchbänder.
    wurzel: (Anfang, Ende, Stärke) der dunklen Fuge unter der Nachbarplatte, gemessen von der Wurzel bis zur Kante.
    wechsel: Helligkeitsunterschied von Platte zu Platte.
    """
    n = _netz(name)
    ort = n.verzerrt(34, 16)
    farbe_z, abstand = n.zellen(ort, zelle)
    farbe_k, abstand_k = n.zellen(n.verzerrt(12, 7), zelle*.42)
    grau = n.k("ShaderNodeSeparateColor", {0: farbe_z}).outputs[0]
    grau_k = n.k("ShaderNodeSeparateColor", {0: farbe_k}).outputs[1]
    wolke = n.rauschen(38, 4)
    fein = n.rauschen(3.2, 5)
    c = n.mische(n.stufe(wolke, .34, .68), linear(dunkel), linear(mitte))
    c = n.mische(n.mal(n.stufe(grau, .45, 1), .55*flecken), c, linear(hell))
    c = n.mische(n.mal(n.stufe(grau_k, .55, 1), .28*flecken), c, linear(hell))
    c = n.mische(1.0, c, n.k("ShaderNodeCombineColor", {i: n.stufe(fein, .2, .8, .86, 1.14) for i in range(3)}).outputs[0], "MULTIPLY")
    if platten:
        z = n.k("ShaderNodeTexWhiteNoise", {"W": n.merkmal("teil")}, noise_dimensions="1D").outputs["Value"]
        heller = n.stufe(z, 0, 1, 1-wechsel, 1+wechsel)
        c = n.mische(1.0, c, n.k("ShaderNodeCombineColor", {i: heller for i in range(3)}).outputs[0], "MULTIPLY")
        c = n.mische(n.stufe(n.merkmal("laenge"), wurzel[0], wurzel[1], wurzel[2], 0), c, linear(tiefe))
    luecke = n.stufe(n.rauschen(20, 2), .40, .56)
    linie = n.mal(n.mal(n.stufe(abstand, ader_breite*.45, ader_breite*1.5, 1, 0), luecke), spruenge)
    linie_k = n.mal(n.mal(n.stufe(abstand_k, ader_breite*.25, ader_breite*.9, 1, 0), n.stufe(n.rauschen(14, 2), .5, .62)), .55*spruenge)
    c = n.mische(n.mal(n.m("MAXIMUM", linie, linie_k), .62), c, linear(ader))
    tief_f = None
    if fugen:
        tief_f, neben = n.fugen(fugen, fugen_breite)
        neben = n.mal(neben, n.m("SUBTRACT", 1.0, tief_f))
        c = n.mische(n.mal(neben, n.stufe(n.rauschen(10, 3), .38, .62, 0, .62*fugen_kraft)), c, linear(ader))
        c = n.mische(n.mal(tief_f, fugen_kraft), c, linear(tiefe))
    ao = n.verdeckung(verdeckung_weite)
    if verborgen:
        ao = n.m("MAXIMUM", ao, n.stufe(ao, verborgen*.5, verborgen, 1, 0))
    if offen:
        ao = n.m("MAXIMUM", ao, n.merkmal(offen))
    c = n.mische(n.stufe(ao, .15, .92, schatten, 0), c, linear(tiefe))
    if lidrand:
        teile = n.k("ShaderNodeSeparateXYZ", {0: n.ort}).outputs
        v = n.k("ShaderNodeCombineXYZ", {0: n.m("ABSOLUTE", teile[0]), 1: teile[1], 2: teile[2]}).outputs[0]
        weit = n.vek("LENGTH", n.vek("SUBTRACT", v, tuple(float(w) for w in lidrand[0])))
        c = n.mische(n.stufe(weit, lidrand[1], lidrand[2], .92, 0), c, linear(tiefe))
    if platten:
        rand = n.merkmal("kante")
        breite = n.stufe(rand, saum_ab, min(.97, saum_ab+.06) if saum_ab < .9 else .99)
        kante_da = n.stufe(n.rauschen(abrieb[0], 4 if abrieb[0] < 10 else 2), .38, .60, abrieb[1], 1)
        c = n.mische(n.mal(n.mal(n.stufe(rand, saum_ab-.45, 1), n.stufe(n.rauschen(13, 3), .50, .72)), .42*rostanteil), c, linear(rost))
        c = n.mische(n.mal(n.mal(breite, kante_da), .78), c, linear(saum))
    else:
        c = n.mische(n.mal(n.mal(linie, n.stufe(n.rauschen(11, 3), .54, .68)), .8*rostanteil), c, linear(rost))
    licht = n.stufe(n.k("ShaderNodeSeparateXYZ", {0: n.normale}).outputs[2], -1, 1, 1-licht_von_oben, 1+licht_von_oben)
    c = n.mische(1.0, c, n.k("ShaderNodeCombineColor", {i: licht for i in range(3)}).outputs[0], "MULTIPLY")
    flaechig = n.kippen(farbe_z, kippung)
    hoehe = n.plus(n.plus(n.mal(fein, .35), n.mal(n.rauschen(9, 3), .55)), n.m("MULTIPLY", n.m("MAXIMUM", linie, linie_k), -.8))
    if tief_f is not None:
        hoehe = n.plus(hoehe, n.mal(tief_f, -2.6))
    rau = n.stufe(fein, .2, .8, .70, .88)
    if platten:  # abgeriebene Kanten sind glatter
        rau = n.m("SUBTRACT", rau, n.mal(breite, .12))
    return n.fertig(c, rau, n.relief(hoehe, .9, flaechig), verdeckung=ao)


def kristall(name, dunkel, mitte, hell, kante, leuchtkraft=.12, zelle=34, risse=.45, muster=.25, facetten=.6,
             licht=(.25, -.45, .85), kantenbreite=1.1):
    """Große Bruchflächen aus dem Netz, helle Kanten, nur wenige feine Risse.

    muster und risse klein halten: Farbfelder quer über echte Flächen lassen den Kristall flach wirken.
    facetten: Jede echte Fläche bekommt nach ihrer Neigung zu licht einen eigenen Ton von dunkel bis hell.
    """
    n = _netz(name)
    farbe_z, _ = n.zellen(n.verzerrt(40, 9), zelle)
    _, abstand = n.zellen(n.verzerrt(26, 14, (1, 1, .55)), zelle*.8)
    grau = n.k("ShaderNodeSeparateColor", {0: farbe_z}).outputs[0]
    seite = n.k("ShaderNodeTexWhiteNoise", {"Vector": n.vek("SNAP", n.normale, (.12, .12, .12))}, noise_dimensions="3D").outputs["Value"]
    l = n.merkmal("laenge")
    c = n.mische(n.stufe(n.plus(l, n.mal(grau, muster)), .05, .85), linear(dunkel), linear(mitte))
    c = n.mische(n.mal(n.stufe(l, .45, 1.05), .7), c, linear(hell))
    c = n.mische(n.mal(n.stufe(seite, .55, 1), .45), c, linear(hell))
    c = n.mische(n.mal(n.stufe(seite, .45, 0), .45), c, linear(dunkel))
    if facetten:
        l_n = np.asarray(licht, float)/np.linalg.norm(licht)
        an = n.vek("DOT_PRODUCT", n.normale, tuple(l_n.tolist()))
        c = n.mische(n.mal(n.stufe(an, .15, .95), facetten), c, linear(hell))
        c = n.mische(n.mal(n.stufe(an, .20, -.75), facetten), c, linear(dunkel))
    c = n.mische(n.mal(n.stufe(n.rauschen(9, 5), .48, .72), .12), c, linear(hell))
    fase = n.k("ShaderNodeBevel", {"Radius": kantenbreite}, samples=8).outputs[0]
    knick = n.stufe(n.vek("DOT_PRODUCT", fase, n.normale), .997, .97)
    linie = n.mal(n.stufe(abstand, .10, .60, 1, 0), n.stufe(n.rauschen(16, 2), .50, .60))
    c = n.mische(n.mal(n.m("MAXIMUM", n.mal(knick, .9), n.mal(linie, risse)), .85), c, linear(kante))
    ao = n.verdeckung(14)
    c = n.mische(n.stufe(ao, .2, .85, .75, 0), c, linear(dunkel))
    return n.fertig(c, n.stufe(grau, 0, 1, .22, .36), n.relief(n.rauschen(12, 3), .5, n.kippen(farbe_z, .07)),
                    n.vek("SCALE", c, skala=leuchtkraft), ao)


def horn(name, dunkel, mitte, hell, tiefe, verdeckt=True, facetten=0.0, wolken=.4, licht=(.25, -.45, .85)):
    """Krallen, Zähne und Hörner. facetten tönt jede ebene Fläche nach ihrer Neigung zu licht, wolken sind Flecken."""
    n = _netz(name)
    l = n.merkmal("laenge")
    c = n.mische(n.stufe(l, .0, .45), linear(dunkel), linear(mitte))
    c = n.mische(n.stufe(l, .5, 1.0, 0, .7), c, linear(hell))
    c = n.mische(n.mal(n.stufe(n.rauschen(8, 5), .42, .7), wolken), c, linear(dunkel))
    if facetten:
        l_n = np.asarray(licht, float)/np.linalg.norm(licht)
        an = n.vek("DOT_PRODUCT", n.normale, tuple(l_n.tolist()))
        c = n.mische(n.mal(n.stufe(an, .25, .95), facetten), c, linear(hell))
        c = n.mische(n.mal(n.stufe(an, .30, -.60), facetten), c, linear(dunkel))
    c = n.mische(n.mal(n.stufe(n.merkmal("kante"), .55, .95), .6), c, linear(hell))
    ao = n.verdeckung(10, nur_eigen=not verdeckt)
    c = n.mische(n.stufe(ao, .15, .8, .75, 0), c, linear(tiefe))
    return n.fertig(c, n.stufe(n.rauschen(6, 3), .3, .7, .42, .6), n.relief(n.rauschen(5, 4), .35), verdeckung=ao)


def fleisch(name, dunkel, mitte, hell, mass=9, wolken=.4):
    """Maulinnenraum und Zunge. Ohne Verdeckung durch das geschlossene Maul, sonst würde alles schwarz."""
    n = _netz(name)
    c = n.mische(n.stufe(n.rauschen(mass*2.2, 4), .3, .7), linear(dunkel), linear(mitte))
    c = n.mische(n.mal(n.stufe(n.rauschen(mass*.6, 4), .5, .75), wolken), c, linear(hell))
    return n.fertig(c, n.stufe(n.rauschen(mass, 3), .3, .7, .35, .55), n.relief(n.rauschen(mass*.7, 4), .8))


def auge(name, mitte, blick, quer, hoch, iris, unten, licht, rand, weiss, weite=1.0, schlitz=.125,
         glanzpunkt=(.22, .26)):
    """Iris mit Schlitzpupille, gerechnet aus der Richtung vom Augenmittelpunkt. Gilt für beide Augen.

    weite vergrößert die Iris, schlitz ist die halbe Breite der Pupille.
    glanzpunkt: Lage des gemalten Lichts entlang quer und hoch. Tief genug setzen, sonst liegt es unter dem Lid.
    quer und hoch werden senkrecht zu blick ausgerichtet, sonst bliebe die Pupille beim Drehen der Iris stehen.
    """
    n = _netz(name)
    blick = np.asarray(blick, float)/np.linalg.norm(blick)
    quer = np.asarray(quer, float)-blick*np.dot(quer, blick)
    quer = quer/np.linalg.norm(quer)
    hoch = np.cross(quer, blick)*np.sign(np.dot(np.cross(quer, blick), hoch))
    blick, quer, hoch = (tuple(r.tolist()) for r in (blick, quer, hoch))
    teile = n.k("ShaderNodeSeparateXYZ", {0: n.ort}).outputs
    v = n.k("ShaderNodeCombineXYZ", {0: n.m("ABSOLUTE", teile[0]), 1: teile[1], 2: teile[2]}).outputs[0]
    v = n.vek("NORMALIZE", n.vek("SUBTRACT", v, tuple(mitte)))
    a, b, h = (n.vek("DOT_PRODUCT", v, tuple(r)) for r in (blick, quer, hoch))
    winkel = n.m("DIVIDE", n.m("ARCCOSINE", a), weite)  # weite über 1 vergrößert die Iris
    strahlen = n.rauschen(.11, 3, n.k("ShaderNodeCombineXYZ", {0: n.m("ARCTAN2", h, b), 1: n.mal(winkel, .12), 2: 0.0}).outputs[0])
    c = n.mische(n.stufe(h, .35, -.55), linear(iris), linear(unten))
    c = n.mische(n.mal(n.stufe(strahlen, .4, .7), .55), c, linear(licht))
    c = n.mische(n.stufe(winkel, .62, .86), c, linear(rand))
    c = n.mische(n.stufe(winkel, .92, 1.02), c, linear(rand))
    form = n.plus(n.m("POWER", n.m("ABSOLUTE", n.m("DIVIDE", b, schlitz)), 1.6), n.m("POWER", n.m("ABSOLUTE", n.m("DIVIDE", h, .52)), 1.6))
    pupille = n.mal(n.stufe(form, 1.15, .85), n.stufe(a, 0, .1))
    c = n.mische(pupille, c, linear((8, 14, 20)))
    p = n.vek("LENGTH", n.vek("SUBTRACT", n.k("ShaderNodeCombineXYZ", {0: b, 1: h, 2: 0.0}).outputs[0], (*glanzpunkt, 0)))
    glanz = n.stufe(p, .10, .06)
    c = n.mische(glanz, c, linear(weiss))
    return n.fertig(c, .12, n.normale, n.vek("SCALE", n.mische(pupille, c, (0, 0, 0, 1)), skala=.35))


def gemischt(name, merkmal, a, b, fransen=.5):
    """Zwei Materialien weich über ein Punktmerkmal (0 bis 1) verbinden, zum Beispiel Rücken und Bauch.

    fransen: Unruhe der Grenze, 0 ergibt eine glatte Linie.
    a und b sind Paare (Funktion, Argumente), auch gemischt selbst. Ein Wechsel je Fläche ergäbe eine gezackte
    Farbgrenze.
    """
    n = _netz(name)
    aussen = getattr(n, "roh", False)
    n.roh = True
    fa, ra, na, va = a[0](n, *a[1][0], **a[1][1])
    fb, rb, nb, vb = b[0](n, *b[1][0], **b[1][1])
    n.roh = aussen
    f = n.stufe(n.plus(n.merkmal(merkmal), n.mal(n.plus(n.rauschen(7, 3), -.5), fransen)), .42, .58)

    def zahl(x, y):
        return n.plus(n.mal(x, n.m("SUBTRACT", 1.0, f)), n.mal(y, f))
    normale = n.vek("NORMALIZE", n.vek("ADD", n.vek("SCALE", na, skala=n.m("SUBTRACT", 1.0, f)), n.vek("SCALE", nb, skala=f)))
    return n.fertig(n.mische(f, fa, fb), zahl(ra, rb), normale, verdeckung=zahl(va, vb))


def bild(name, groesse, farbraum, grund=(0, 0, 0, 1)):
    alt = bpy.data.images.get(name)
    if alt:
        bpy.data.images.remove(alt)
    b = bpy.data.images.new(name, groesse, groesse, alpha=False, float_buffer=False)
    b.colorspace_settings.name = farbraum
    b.generated_color = grund
    return b


def rand_fuellen(b, rand=8):
    """Zieht die Farben aller Inseln gemeinsam nach außen und füllt den Rest mit weichen Mittelwerten.

    Blenders eigener Backrand kennt nur das gerade gebackene Objekt und überschreibt Nachbarinseln
    der vorher gebackenen. Darum ohne Rand backen und den Rand hier einmal für das ganze Bild ziehen.
    """
    n, m = b.size
    p = np.empty(n*m*4, np.float32)
    b.pixels.foreach_get(p)
    p = p.reshape(m, n, 4)
    farbe, voll = p[..., :3].copy(), p[..., 3] > .5
    for _ in range(rand):
        summe, zahl = np.zeros_like(farbe), np.zeros(voll.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            v = np.roll(voll, (dy, dx), (0, 1))
            summe += np.roll(farbe, (dy, dx), (0, 1))*v[..., None]
            zahl += v
        neu = ~voll & (zahl > 0)
        farbe[neu] = summe[neu]/zahl[neu, None]
        voll |= neu
    # Rest über halbierte Stufen auffüllen, damit kleine Mipmap-Stufen kein Schwarz einziehen.
    stufen = [(farbe*voll[..., None], voll.astype(np.float32))]
    while min(stufen[-1][1].shape) > 1:
        f, g = stufen[-1]
        f, g = (x[:x.shape[0]//2*2, :x.shape[1]//2*2] for x in (f, g))
        g2 = g[::2, ::2]+g[1::2, ::2]+g[::2, 1::2]+g[1::2, 1::2]
        f2 = f[::2, ::2]+f[1::2, ::2]+f[::2, 1::2]+f[1::2, 1::2]
        stufen.append((f2/np.maximum(g2, 1e-6)[..., None]*(g2 > 0)[..., None], (g2 > 0).astype(np.float32)))
    grob = stufen[-1][0]
    for f, g in reversed(stufen[:-1]):
        gross = np.repeat(np.repeat(grob, 2, 0), 2, 1)
        gross = np.pad(gross, ((0, f.shape[0]-gross.shape[0]), (0, f.shape[1]-gross.shape[1]), (0, 0)), "edge")
        grob = np.where(g[..., None] > 0, f, gross)
    p[..., :3], p[..., 3] = grob, 1
    b.pixels.foreach_set(p.ravel())
    b.update()


def backen(objekte, name, groesse, ordner, proben=(("farbe", 8), ("orm", 4), ("normal", 4), ("leuchten", 1)), rand=8, fortschritt=print):
    """Backt alle Kanäle der Objekte in gemeinsame Bilder und speichert sie als PNG."""
    import time
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.use_denoising = False
    s.render.bake.margin = 0
    stoffe = {m for o in objekte for m in o.data.materials if m}
    aus = {}
    for kanal, anzahl in proben:
        t = time.time()
        b = bild(f"{name}_{kanal}", groesse, "sRGB" if kanal in ("farbe", "leuchten") else "Non-Color",
                 (.5, .5, 1, 0) if kanal == "normal" else (0, 0, 0, 0))
        merken = []
        for m in stoffe:
            nt = m.node_tree
            z = nt.nodes.new("ShaderNodeTexImage")
            z.image = b
            nt.nodes.active = z
            e = None
            if kanal != "normal":
                e = nt.nodes.new("ShaderNodeEmission")
                nt.links.new(nt.nodes["AUS_"+kanal].outputs[2], e.inputs[0])
                nt.links.new(e.outputs[0], nt.nodes["ZIEL"].inputs[0])
            merken.append((nt, z, e))
        bpy.ops.object.select_all(action="DESELECT")
        for o in objekte:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objekte[0]
        s.cycles.samples = anzahl
        erste = True
        for o in objekte:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            s.render.bake.use_clear = erste
            bpy.ops.object.bake(type="NORMAL" if kanal == "normal" else "EMIT", use_clear=erste, margin=0)
            erste = False
        for nt, z, e in merken:
            nt.nodes.remove(z)
            if e:
                nt.nodes.remove(e)
                nt.links.new(nt.nodes["BSDF"].outputs[0], nt.nodes["ZIEL"].inputs[0])
        rand_fuellen(b, rand)
        pfad = f"{ordner}/{name}_{kanal}.png"
        b.filepath_raw = pfad
        b.file_format = "PNG"
        b.save()
        aus[kanal] = pfad
        fortschritt(f"{name} {kanal}: {time.time()-t:.1f} s")
    return aus


def fertigmaterial(name, bilder, leuchtkraft=1.0):
    """Schlankes Material nur aus Texturen, so wie es GLB und Godot verstehen."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    p = t.nodes.new("ShaderNodeBsdfPrincipled")
    o = t.nodes.new("ShaderNodeOutputMaterial")
    t.links.new(p.outputs[0], o.inputs[0])

    def tex(kanal, farbraum):
        n = t.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(bilder[kanal], check_existing=True)
        n.image.colorspace_settings.name = farbraum
        return n.outputs[0]
    t.links.new(tex("farbe", "sRGB"), p.inputs["Base Color"])
    tr = t.nodes.new("ShaderNodeSeparateColor")
    t.links.new(tex("orm", "Non-Color"), tr.inputs[0])
    t.links.new(tr.outputs[1], p.inputs["Roughness"])
    t.links.new(tr.outputs[2], p.inputs["Metallic"])
    gruppe = bpy.data.node_groups.get("glTF Material Output")
    if not gruppe:  # daran erkennt der GLB-Export die Verdeckung
        gruppe = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        gruppe.interface.new_socket("Occlusion", socket_type="NodeSocketFloat")
    g = t.nodes.new("ShaderNodeGroup")
    g.node_tree = gruppe
    t.links.new(tr.outputs[0], g.inputs["Occlusion"])
    nm = t.nodes.new("ShaderNodeNormalMap")
    t.links.new(tex("normal", "Non-Color"), nm.inputs["Color"])
    t.links.new(nm.outputs[0], p.inputs["Normal"])
    if "leuchten" in bilder:
        t.links.new(tex("leuchten", "sRGB"), p.inputs["Emission Color"])
        p.inputs["Emission Strength"].default_value = leuchtkraft
    return m
