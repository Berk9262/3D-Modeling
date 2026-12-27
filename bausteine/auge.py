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
