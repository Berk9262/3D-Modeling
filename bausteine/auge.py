"""Augen mit echten Lidern statt aufgesetzter Kugeln."""
import numpy as np

from . import form as F


class Auge:
    """Rechnet Höhle und Lider für das Auge auf der Seite mit positivem X. gespiegelt() ergänzt die andere Seite.

    offen_oben/offen_unten: Abstand der Lidkanten von der Augenmitte. zorn > 0 senkt das Lid zur Schnauze hin.
    """

    def __init__(self, mitte, radius, blick, offen_oben=.27, offen_unten=.40, zorn=.52, lid=.16):
        self.mitte, self.radius = np.asarray(mitte, float), float(radius)
        b = np.asarray(blick, float)
        self.blick = b/np.linalg.norm(b)
        q = np.cross(self.blick, [0, 0, 1.0])
        q = q/np.linalg.norm(q)
        self.quer = -q if q[1] > 0 else q  # zeigt nach vorn zur Schnauze
        h = np.cross(self.quer, self.blick)
        self.hoch = h if h[2] > 0 else -h
        r = self.radius
        self.oben = (self.mitte+self.hoch*r*offen_oben, self.hoch+self.quer*zorn)
        self.unten = (self.mitte-self.hoch*r*offen_unten, -(self.hoch+self.quer*.12))
        self.lid = lid*r

    @staticmethod
    def _seite(punkt, normale):
        n = normale/np.linalg.norm(normale)
        return lambda x, y, z: -((x-punkt[0])*n[0]+(y-punkt[1])*n[1]+(z-punkt[2])*n[2])

    def einsetzen(self, kopf):
        """Gräbt die Höhle und setzt beide Lider ein. Der Kopf muss danach noch keinen Augapfel enthalten."""
        r = self.radius
        hoehle = F.ellipsoid(self.mitte+self.blick*r*.6, (r*1.13, r*1.2, r*.93))
        kugel = F.ellipsoid(self.mitte, (r+self.lid,)*3)
        o = F.schneiden(kugel, self._seite(*self.oben), weich=r*.17)
        u = F.schneiden(kugel, self._seite(*self.unten), weich=r*.17)
        kopf = F.abziehen(kopf, F.gespiegelt(hoehle), weich=r*.47)
        return F.verbinden(kopf, F.gespiegelt(F.verbinden(o, u)), weich=r*.40)

    def lidringe(self, anzahl=24, breite=.42, dicke=.17, weite=.86):
        """Lidrand als eigener sauberer Ring, denn das Kopfnetz allein schneidet den Augapfel gezackt an.

        Gibt Punkte (Reihen mal anzahl), Reihenzahl und die Anteile von innen (0) nach außen (1) für die Seite mit
        positivem X zurück. Die Lidflächen des Kopfs dafür etwas weiter öffnen, der Ring deckt ihren Rand ab.
        """
        r = self.radius
        ebenen = [((p-self.mitte) @ np.array([self.quer, self.hoch]).T, n @ np.array([self.quer, self.hoch]).T)
                  for p, n in (self.oben, self.unten)]
        ebenen = [(p, n/np.linalg.norm(n)) for p, n in ebenen]

        def g(p):
            w = [(p-e) @ n for e, n in ebenen]+[np.linalg.norm(p, axis=1)-weite*r]
            return -F._wmin(F._wmin(-w[0], -w[1], .22*r), -w[2], .22*r)
        start = np.array([-.15*r, -.12*r])
        if g(start[None])[0] > -.1*r:  # fast geschlossene Lider: von der weitesten Stelle der Öffnung aus suchen
            gitter = np.stack(np.meshgrid(*[np.linspace(-r, r, 81)]*2), -1).reshape(-1, 2)
            start = gitter[np.argmin(g(gitter))]
            if g(start[None])[0] >= 0:
                raise ValueError("Die Lider lassen keine Öffnung. offen_oben oder offen_unten vergrößern.")
        w = np.linspace(0, 2*np.pi, 360, endpoint=False)
        d = np.stack([np.cos(w), np.sin(w)], 1)
        a, b = np.zeros(360), np.full(360, 1.3*r)
        for _ in range(30):
            m = (a+b)/2
            drin = g(start+d*m[:, None]) < 0
            a, b = np.where(drin, m, a), np.where(drin, b, m)
        rand = start+d*a[:, None]
        v = rand-[-.15*r, -.12*r]  # Punkt 0 liegt möglichst in derselben Richtung, sonst wandert die UV-Naht. Schmale Schlitze verschieben ihn.
        rand = np.roll(rand, -np.argmin(np.abs(np.arctan2(v[:, 1], v[:, 0]))), axis=0)
        bogen = np.concatenate([[0], np.cumsum(np.linalg.norm(np.roll(rand, -1, 0)-rand, axis=1))])
        zu = np.vstack([rand, rand[:1]])
        stellen = np.linspace(0, bogen[-1], anzahl, endpoint=False)
        rand = np.stack([np.interp(stellen, bogen, zu[:, i]) for i in (0, 1)], 1)
        tang = np.roll(rand, -1, 0)-np.roll(rand, 1, 0)
        aus = np.stack([tang[:, 1], -tang[:, 0]], 1)
        aus = aus/np.linalg.norm(aus, axis=1, keepdims=True)
        tief = np.sqrt(np.maximum(r*r-(rand**2).sum(1), 0))
        welt = lambda q, t: q[:, :1]*self.quer+q[:, 1:]*self.hoch+np.asarray(t).reshape(-1, 1)*self.blick
        innen = welt(rand, tief)/r
        seit = welt(aus, np.zeros(anzahl))
        seit = seit-(seit*innen).sum(1, keepdims=True)*innen
        seit = seit/np.linalg.norm(seit, axis=1, keepdims=True)
        reihen = []
        for anteil, hoehe in ((0, -.04), (0, dicke*.55), (.22, dicke), (.62, dicke*1.05), (1, -.02)):
            t = anteil*breite
            reihen.append(self.mitte+(innen*np.cos(t)+seit*np.sin(t))*r*(1+hoehe))
        return np.vstack(reihen), 5, (0, 0, .22, .62, 1)

    def augaepfel(self, segmente=32):
        """Zwei Kugeln mit übernommener Lage im Netz, damit sie sich später um ihre Mitte drehen lassen."""
        import bpy
        aus = []
        for s, k in ((1, "L"), (-1, "R")):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=segmente, ring_count=segmente//2, radius=self.radius,
                                                 location=tuple(self.mitte*[s, 1, 1]))
            o = bpy.context.object
            o.name = f"Auge.{k}"
            o.data.shade_smooth()
            bpy.context.view_layer.update()
            o.data.transform(o.matrix_world)
            o.matrix_world.identity()
            aus.append(o)
        return aus
