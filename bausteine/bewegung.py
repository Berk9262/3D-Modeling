"""Bewegung ohne Constraints: Vorwärtskinematik, Zwei-Knochen-IK, verankerte Füße, geschlossene Zyklen.

Vorn ist -Y, oben ist +Z. Winkel sind in Grad um die Weltachsen der Ruhepose gemeint:
nick (X, positiv = Nase runter), roll (Y), gier (Z).
"""
import math

import numpy as np


def drehung(nick=0, roll=0, gier=0):
    a, b, c = (math.radians(w) for w in (nick, roll, gier))
    rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return rz @ rx @ ry


def um(achse, grad):
    """Drehung um eine beliebige Achse, zum Beispiel ein schräges Fingergelenk."""
    a = np.asarray(achse, float)
    x, y, z = a/np.linalg.norm(a)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    w = math.radians(grad)
    return np.eye(3)+math.sin(w)*k+(1-math.cos(w))*k @ k


def weich(x):
    x = min(max(x, 0.0), 1.0)
    return x*x*(3-2*x)


def verlauf(t, *punkte):
    """Weiche Kurve durch (Zeit, Wert)-Paare."""
    if t <= punkte[0][0]:
        return punkte[0][1]
    for (a, x), (b, y) in zip(punkte, punkte[1:]):
        if t <= b:
            return x+(y-x)*weich((t-a)/(b-a))
    return punkte[-1][1]


def _rahmen(richtung, seite):
    y = richtung/np.linalg.norm(richtung)
    x = seite-np.dot(seite, y)*y
    x = x/np.linalg.norm(x)
    return np.stack([x, y, np.cross(x, y)], 1)


def _anteil(r, anteil):
    """Bruchteil einer Drehmatrix um dieselbe Achse."""
    achse = np.array([r[2, 1]-r[1, 2], r[0, 2]-r[2, 0], r[1, 0]-r[0, 1]])
    lang = np.linalg.norm(achse)
    return um(achse, math.degrees(math.atan2(lang, np.trace(r)-1))*anteil) if lang > 1e-9 else np.eye(3)


class Figur:
    """Rechnet eine Pose aus. dreh[name] = Weltdrehung relativ zum Eltern, versatz[name] = Weltverschiebung.

    mit[name] = (Knochen, Anteil) lässt einen Knochen anteilig mitdrehen, zum Beispiel die Kniescheibe halb mit dem
    Unterschenkel. Knochen unterhalb eines Beins (Zehen, Kniescheibe) werden nach dem Bein gerechnet.
    """

    def __init__(self, ruestung):
        self.r = ruestung
        self.ruhe = {b.name: np.array(b.matrix_local) for b in ruestung.data.bones}
        self.eltern = {b.name: b.parent.name if b.parent else None for b in ruestung.data.bones}
        self.folge = [b.name for b in ruestung.data.bones]
        self.kopf = {n: m[:3, 3].copy() for n, m in self.ruhe.items()}
        self.ende = {b.name: np.array(b.tail_local) for b in ruestung.data.bones}
        self.neu()

    def neu(self):
        self.dreh, self.versatz, self.mit, self.beine, self.welt, self.basis = {}, {}, {}, [], {}, {}

    def bein(self, ober, unter, fuss, ziel, pol, fussdrehung):
        self.beine.append((ober, unter, fuss, np.asarray(ziel, float), np.asarray(pol, float), fussdrehung))

    def _setze(self, n, m):
        e = self.eltern[n]
        vor = self.welt[e] @ np.linalg.inv(self.ruhe[e]) @ self.ruhe[n] if e else self.ruhe[n]
        self.basis[n] = np.linalg.inv(vor) @ m
        self.welt[n] = m

    def gedreht(self, n):
        """Drehung eines gerechneten Knochens gegenüber der Ruhepose, in Weltachsen."""
        return self.welt[n][:3, :3] @ self.ruhe[n][:3, :3].T if n else np.eye(3)

    def _vorwaerts(self, n):
        e = self.eltern[n]
        m = self.welt[e] @ np.linalg.inv(self.ruhe[e]) @ self.ruhe[n] if e else self.ruhe[n].copy()
        r = self.dreh.get(n)
        if n in self.mit:
            quelle, anteil = self.mit[n]
            halb = _anteil(self.gedreht(self.eltern[quelle]).T @ self.gedreht(quelle), anteil)
            r = halb if r is None else halb @ r
        if r is not None:
            m[:3, :3] = self.gedreht(e) @ r @ self.ruhe[n][:3, :3]
        if n in self.versatz:
            m[:3, 3] += self.versatz[n]
        self._setze(n, m)

    def rechnen(self):
        gebeugt = {b for x in self.beine for b in x[:3]}
        danach = set()  # hängen an einem Bein und kommen erst nach ihm dran
        for n in self.folge:
            if n not in gebeugt and (self.eltern[n] in gebeugt or self.eltern[n] in danach):
                danach.add(n)
        self.reichweite = {}
        for n in self.folge:
            if n not in gebeugt and n not in danach:
                self._vorwaerts(n)
        for ober, unter, fuss, ziel, pol, fd in self.beine:
            e = self.eltern[ober]
            h = (self.welt[e] @ np.linalg.inv(self.ruhe[e]) @ np.append(self.kopf[ober], 1))[:3]
            a = np.linalg.norm(self.kopf[unter]-self.kopf[ober])
            b = np.linalg.norm(self.kopf[fuss]-self.kopf[unter])
            d = ziel-h
            l = np.linalg.norm(d)
            self.reichweite[ober] = l/(a+b)
            l2 = min(l, (a+b)*.9995)
            d = d/l
            x = (a*a-b*b+l2*l2)/(2*l2)
            hoch = math.sqrt(max(a*a-x*x, 0))
            p = pol-np.dot(pol, d)*d
            p = p/np.linalg.norm(p)
            knie = h+d*x+p*hoch
            knoechel = h+d*l2
            r1, r2 = self.kopf[unter]-self.kopf[ober], self.kopf[fuss]-self.kopf[unter]
            n0, n1 = np.cross(r1, r2), np.cross(knie-h, knoechel-knie)
            for name, start, ruhe_r, neu_r in ((ober, h, r1, knie-h), (unter, knie, r2, knoechel-knie)):
                m = np.eye(4)
                m[:3, :3] = _rahmen(neu_r, n1) @ _rahmen(ruhe_r, n0).T @ self.ruhe[name][:3, :3]
                m[:3, 3] = start
                self._setze(name, m)
            m = np.eye(4)
            m[:3, :3] = fd @ self.ruhe[fuss][:3, :3]
            m[:3, 3] = knoechel
            self._setze(fuss, m)
        for n in self.folge:
            if n in danach:
                self._vorwaerts(n)
        return self.basis


def fussweg(phase, stand, schritt, hub, abroll=26, aufsetz=-10):
    """Weg eines Fußes über einen Zyklus: (vor/zurück, Höhe, Fußneigung). Im Stand läuft er gleichmäßig nach hinten."""
    p = phase % 1.0
    if p < stand:
        s = p/stand
        return -schritt/2+schritt*s, 0.0, abroll*weich((s-.74)/.26)
    t = (p-stand)/(1-stand)
    # Anschluss an die Standgeschwindigkeit, damit der Fuß weder reißt noch rutscht.
    v = schritt*(1-stand)/stand
    a, b = schritt/2, -schritt/2
    h00, h10, h01, h11 = 2*t**3-3*t**2+1, t**3-2*t**2+t, -2*t**3+3*t**2, t**3-t**2
    y = h00*a+h10*v+h01*b+h11*v
    neig = abroll+(aufsetz-abroll)*weich(t/.6) if t < .6 else aufsetz*(1-weich((t-.6)/.4))
    return y, hub*math.sin(math.pi*t)**1.2, neig


def abgerollt(ziel, drehpunkt, neigung, sohle=None):
    """Knöchelziel und Fußdrehung beim Abrollen über die Zehen (positiv) oder die Ferse (negativ).

    sohle: Punkte des Fußes relativ zum Knöchel, siehe sohle(). Krallen vor dem Drehpunkt tauchen
    sonst in den Boden ein. Der Fuß wird dann genau so weit angehoben, dass sein tiefster Punkt aufliegt.
    """
    r = drehung(nick=neigung)
    ort = drehpunkt+r @ (ziel-drehpunkt)
    if sohle is not None:
        ort = ort+[0, 0, max(0.0, -float((ort+sohle @ r.T)[:, 2].min()))]
    return ort, r


def sohle(objekt, ruestung, knochen, anteil=.5):
    """Punkte des Netzes, die überwiegend am Fußknochen hängen, relativ zu dessen Gelenk."""
    g = objekt.vertex_groups[knochen].index
    p = [tuple(objekt.matrix_world @ v.co) for v in objekt.data.vertices if any(x.group == g and x.weight >= anteil for x in v.groups)]
    p = np.array(p)-np.array(ruestung.matrix_world @ ruestung.data.bones[knochen].head_local)
    return p[p[:, 2] < p[:, 2].min()+.5*np.ptp(p[:, 2])]


def schreiben(ruestung, name, bilder, pose, fps=30, zyklus=False):
    """Erzeugt eine Action. pose(t, figur) stellt die Figur für die Zeit t in Sekunden ein. Gibt Messwerte zurück."""
    import bpy
    from mathutils import Matrix
    # Der Export rechnet Bilder mit der Bildrate der Szene in Sekunden um. Steht dort 24, läuft alles zu langsam.
    bild = bpy.context.scene.render
    bild.fps = round(fps)
    bild.fps_base = round(fps)/fps
    f = Figur(ruestung)
    ruestung.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    ruestung.animation_data.action = act
    if zyklus:
        act.use_cyclic = True
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, bilder
    letzte, weite, wege = {}, {}, []
    for i in range(bilder+1):
        f.neu()
        pose((i % bilder if zyklus else i)/fps, f)
        basis = f.rechnen()
        for n, w in f.reichweite.items():
            weite[n] = max(weite.get(n, 0), w)
        wege.append({n: m.copy() for n, m in f.welt.items()})
        for n, m in basis.items():
            p = ruestung.pose.bones[n]
            ort, q, _ = Matrix(m.tolist()).decompose()
            if n in letzte and letzte[n].dot(q) < 0:
                q.negate()
            letzte[n] = q.copy()
            p.location, p.rotation_quaternion = ort, q
            p.keyframe_insert("rotation_quaternion", frame=i, group=n)
            if n in f.versatz or i == 0 or n in getattr(f, "ort_noetig", ()):
                p.keyframe_insert("location", frame=i, group=n)
    ruestung.animation_data.action = None
    for p in ruestung.pose.bones:
        p.location, p.rotation_quaternion = (0, 0, 0), (1, 0, 0, 0)
    return act, {"reichweite": weite, "wege": wege}
