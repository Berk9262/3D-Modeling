"""Schuppen, Panzerplatten, Bauchbänder, Krallen und Kristalle auf eine Grundform setzen.

Jedes Teil bringt seine UV-Insel, Kantenmaske und Teilnummer mit. Der Sammler macht daraus ein Objekt.
Die Kantenmaske ("kante") steuert später helle Abriebkanten, "laenge" läuft von der Wurzel (0) zur Spitze (1).
"""
import math

import numpy as np

from .form import gradient

SCHILD = ((-.88, 0), (.88, 0), (1, .45), (.94, .80), (.46, .96), (0, 1.13), (-.46, .96), (-.94, .80), (-1, .45))
BREIT = ((-.92, 0), (.92, 0), (1, .45), (.97, .86), (.45, .97), (0, 1.05), (-.45, .97), (-.97, .86), (-1, .45))
SPITZ = ((-.72, 0), (.72, 0), (.98, .32), (.88, .66), (.42, .95), (0, 1.22), (-.42, .95), (-.88, .66), (-.98, .32))


def norm(v):
    v = np.asarray(v, float)
    return v/max(np.linalg.norm(v), 1e-9)


class Sammler:
    """Sammelt Teile. Alle Listen beziehen sich auf fortlaufende Punktnummern."""

    def __init__(self):
        self.punkte, self.flaechen, self.uv = [], [], []
        self.kante, self.laenge, self.teil, self.anker = [], [], [], []
        self.scharf, self.wurzel = [], []

    def dazu(self, punkte, flaechen, uv, kante, laenge, anker, scharf=False, wurzel=None):
        """wurzel: Anzahl der ersten Punkte, die im Träger stecken sollen. Ohne Angabe alle mit laenge 0."""
        n0, teil = len(self.punkte), len(self.anker)
        self.punkte.extend(np.asarray(punkte, float).tolist())
        for f in flaechen:
            self.flaechen.append([n0+i for i in f])
            self.uv.append([tuple(uv[i]) for i in f] if not isinstance(uv, dict) else uv[tuple(f)])
            self.scharf.append(scharf)
        self.kante.extend(kante)
        self.laenge.extend(laenge)
        self.wurzel.extend([bool(l < .01) for l in laenge] if wurzel is None else [i < wurzel for i in range(len(punkte))])
        self.teil.extend([teil]*len(punkte))
        self.anker.append(tuple(np.asarray(anker, float)))
        return teil

    def objekt(self, name, winkel=24):
        """winkel: ab diesem Knick bleibt eine Kante hart. Weiche Platten sehen aus wie Kissen."""
        if not self.anker:
            raise ValueError(f"{name}: Kein Teil gesammelt. Vielleicht sind alle Platten durch hoechstrest entfallen.")
        from .form import objekt
        obj = objekt(name, self.punkte, self.flaechen)
        m = obj.data
        if len(m.polygons) != len(self.flaechen):
            raise ValueError(f"{name}: Blender hat Flächen verworfen.")
        uv = m.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", [k for f in self.uv for p in f for k in p])
        for feld, art, werte in (("kante", "FLOAT", self.kante), ("laenge", "FLOAT", self.laenge),
                                 ("teil", "INT", self.teil), ("wurzel", "BOOLEAN", self.wurzel)):
            m.attributes.new(feld, art, "POINT").data.foreach_set("value", werte)
        m.polygons.foreach_set("use_smooth", [not s for s in self.scharf])
        m.set_sharp_from_angle(angle=math.radians(winkel))
        m.update()
        return obj


def auf_flaeche(form, p, runden=8):
    """Punkt entlang des Gefälles auf die Oberfläche ziehen."""
    p = np.array(p, float).reshape(-1, 3)
    for _ in range(runden):
        p = p - form(*p.T)[:, None]*gradient(form, p)
    return p


def strahlen(form, start, richtungen, weite=400, schritt=2.0):
    """Äußerste Durchstoßpunkte vieler Strahlen aus dem Inneren der Form. Verfehlte Strahlen ergeben NaN."""
    d = np.asarray(richtungen, float).reshape(-1, 3)
    d = d/np.linalg.norm(d, axis=1, keepdims=True)
    o = np.broadcast_to(np.asarray(start, float), d.shape)
    t = np.arange(0, weite, schritt)
    p = (o[:, None]+t[None, :, None]*d[:, None]).reshape(-1, 3)
    innen = form(*p.T).reshape(len(d), len(t)) < 0
    letzter = len(t)-1-np.argmax(innen[:, ::-1], axis=1)
    ok = innen.any(1) & (letzter < len(t)-1)
    a = t[np.minimum(letzter, len(t)-2)]
    b = a+schritt
    for _ in range(14):
        m = (a+b)/2
        drin = form(*(o+m[:, None]*d).T) < 0
        a, b = np.where(drin, m, a), np.where(drin, b, m)
    q = o+a[:, None]*d
    q[~ok] = np.nan
    return q


def strahl(form, start, richtung, weite=400, schritt=2.0):
    """Einzelner Strahl. Gibt None zurück, wenn er die Form verfehlt."""
    q = strahlen(form, start, richtung, weite, schritt)[0]
    return None if np.isnan(q[0]) else q


def querschnitt(form, mitte, von=0.0, bis=math.pi, anzahl=60, weite=400):
    """Rechte Hälfte des Körperquerschnitts von oben (0) nach unten (pi) als Punkte und Bogenlänge."""
    w = np.linspace(von, bis, anzahl)
    p = strahlen(form, mitte, np.stack([np.sin(w), 0*w, np.cos(w)], 1), weite)
    p = p[~np.isnan(p[:, 0])]
    return p, np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])


def auf_bogen(punkte, bogen, stellen):
    return np.stack([np.interp(stellen, bogen, punkte[:, i]) for i in range(3)], -1)


def _hoehen(form, ebene, n0, weite, stufen=40):
    """Höhe der Form über den Punkten ebene entlang n0, von außen gemessen. Verfehlte Strahlen ergeben NaN.

    Der Strahl startet ein Viertel von weite über der Ebene. Steckt er dort schon in der Form, zählt ihr Austritt
    nach oben. So gilt ein Wulst in voller Höhe, ein frei darüber hängender Arm dagegen nicht.
    """
    schritt = weite/stufen
    t = np.arange(-stufen//2, 2*stufen)*schritt
    start = stufen//2+stufen//4
    innen = form(*(ebene[:, None]+np.outer(t, n0)).reshape(-1, 3).T).reshape(len(ebene), len(t)) < 0
    hinauf = np.cumprod(innen[:, start:], axis=1).sum(1)
    hinab = np.argmax(innen[:, start::-1], axis=1)
    a = t[np.where(hinauf > 0, start+hinauf-1, start-hinab)]
    b = a+schritt
    for _ in range(9):
        m = (a+b)/2
        drin = form(*(ebene+np.outer(m, n0)).T) < 0
        a, b = np.where(drin, m, a), np.where(drin, b, m)
    return np.where(innen[:, start::-1].any(1), a, np.nan)


def auflage(form, punkt, s0, t0, n0, x, y, heben=0.0):
    """Glatte Auflage zweiten Grades unter einer Platte.

    Gibt Höhe und Normale an den Stellen (x, y) und die mittlere Abweichung zur echten Form zurück. Direkt
    aufgelegte Platten knittern, wo die Form knickt, zum Beispiel zwischen Bein und Bauch.
    Gemessen wird von außen entlang n0, an den Stellen selbst und verkleinert bis zu ihrer Mitte.
    heben (0 bis 1) hebt die Auflage auf die höchsten Stellen der Form, sonst versinkt sie in einem Wulst.
    Ein Horn, Stachel oder Bein ragt hindurch und hebt sie nicht. Beim Heben zählt dazu alles, was höher ist als gut
    die halbe Platte. Bedeckt es mehr als etwa ein Fünftel der Platte, kippt sie: dann hoechstrest setzen, damit sie
    dort entfällt.
    """
    o, x, y = np.asarray(punkt, float), np.asarray(x, float), np.asarray(y, float)
    weite = max(np.ptp(x), np.ptp(y))
    a, b = (np.concatenate([v.mean()+(v-v.mean())*s for s in (1, .7, .35)]+[[v.mean()]]) for v in (x, y))
    ebene = o+np.outer(a, s0)+np.outer(b, t0)
    feld = lambda p, q: np.stack([np.ones_like(p), p, q, p*p, p*q, q*q], 1)
    eigen = feld(a, b)
    h = _hoehen(form, ebene, n0, weite)
    fuss, daneben = ebene+h[:, None]*n0, np.isnan(h)
    if daneben.any():  # Übersteht die Platte die Form, zählt deren nächste Stelle.
        fuss[daneben] = auf_flaeche(form, ebene[daneben], 4)
    d = fuss-o
    a, b, h = d @ s0, d @ t0, d @ n0
    flach = gradient(form, fuss) @ n0
    hoch = ~daneben & (h > weite/3)  # zählt für rest voll, kippt die Auflage aber kaum
    w = np.where(hoch, .1, np.clip((flach-.25)/.5, .02, 1))
    m = feld(a, b)
    k = np.linalg.lstsq(m*w[:, None], np.minimum(h, weite/3)*w, rcond=None)[0]
    rest = np.clip(h-m @ k, -weite, weite)
    nor = np.outer(-(k[1]+2*k[3]*x+k[4]*y), s0)+np.outer(-(k[2]+k[4]*x+2*k[5]*y), t0)+n0
    horn = ~daneben & (h > .55*weite)  # kein Wulst mehr, auch seine steile Flanke hebt nicht
    abstand = np.hypot(np.subtract.outer(a, a[horn]), np.subtract.outer(b, b[horn])).min(1, initial=np.inf)
    liegt = ebene+np.outer(eigen @ k, n0)  # Punkte der Auflage selbst, vor dem Heben
    k[0] += heben*np.max(rest[~daneben & (flach > .4) & (abstand > weite/4)], initial=0)
    rest *= np.where(daneben | hoch, 1, np.clip(flach, 0, 1))  # an steilen Stellen quer zur Form gemessen
    if daneben.any():  # Neben der Form zählt, wie weit die Auflage dort von ihr absteht.
        rest[daneben] = form(*liegt[daneben].T)
    return feld(x, y) @ k, nor/np.linalg.norm(nor, axis=1, keepdims=True), float(np.sqrt(np.mean(rest**2)))


def platte(sammler, form, punkt, richtung, breite, laenge, dicke, umriss=SCHILD, wurzel=0.15,
           woelbung=0.12, anstellen=1.0, zufall=None, streuung=0.045, fase=0.10, glatt=False, hoechstrest=None, heben=0.0):
    """Dachziegelartige Platte. punkt liegt auf der Oberfläche, richtung zeigt zur freien Spitze.

    Die Platte folgt der Krümmung der Form. dicke ist die Höhe an der freien Kante.
    glatt: auf einer geglätteten Auflage statt direkt auf der Form, siehe auflage(). Verhindert Knittern.
    hoechstrest: weicht die Form stärker von dieser Auflage ab, entfällt die Platte und es kommt None zurück.
    Höcker, die schmaler sind als etwa ein Drittel der Platte, fallen dabei nicht sicher auf.
    hoechstrest und heben brauchen die Auflage und schalten glatt deshalb ein.
    """
    rng = zufall or np.random.default_rng(0)
    n0 = gradient(form, np.asarray(punkt, float).reshape(1, 3))[0]
    t0 = norm(np.asarray(richtung, float)-n0*np.dot(richtung, n0))
    s0 = np.cross(t0, n0)
    k = len(umriss)
    u = np.array(umriss, float)+rng.normal(0, streuung, (k, 2))*np.array([1, .8])
    mitte = np.array([0, .52])
    flanke = min(fase*min(breite, laenge)*.5, dicke*.9)
    masse = np.array([breite/2, laenge])

    def ring(skala):
        q = mitte+(u-mitte)*skala
        return q*masse

    innen = 1-2.2*flanke/min(breite, laenge)
    ringe = [(ring(1.0), None), (ring(1.0), -flanke*.75), (ring(innen), 0), (ring(.50), 0)]
    glatt = glatt or hoechstrest is not None or heben > 0
    if glatt:
        rand = ringe[0][0]
        alle = np.concatenate([q for q, _ in ringe]+[(rand+np.roll(rand, -1, 0))/2])  # auch zwischen den Ecken messen
        hoehen, normalen, rest = auflage(form, punkt, s0, t0, n0, alle[:, 0], alle[:, 1]-wurzel*laenge, heben)
        if hoechstrest is not None and rest > hoechstrest:
            return None
    punkte, uv, kante, laeng = [], [], [], []
    aussen = u-mitte
    aussen = aussen/np.linalg.norm(aussen, axis=1, keepdims=True)
    for nr, (q, dh) in enumerate(ringe):
        b = q[:, 1]/laenge
        welt = np.asarray(punkt, float)+np.outer(q[:, 1]-wurzel*laenge, t0)+np.outer(q[:, 0], s0)
        if glatt:
            fuss, nor = welt+np.outer(hoehen[nr*k:(nr+1)*k], n0), normalen[nr*k:(nr+1)*k]
        else:
            fuss = auf_flaeche(form, welt, 4)
            nor = gradient(form, fuss)
        nor = nor*.45+n0*.55
        nor /= np.linalg.norm(nor, axis=1, keepdims=True)
        frei = np.clip(b/.95, 0, 1)
        hoehe = dicke*(-.75+1.75*frei)*anstellen
        if dh is None:  # Unterrand, auch an der tief sitzenden Wurzel unter dem Rand der Fase
            h = np.minimum(-dicke*.9, hoehe-flanke*.75-dicke*.1)
        else:
            h = hoehe+dh+(woelbung*dicke*(1 if nr == 3 else 0))
        punkte.append(fuss+nor*h[:, None])
        # Seitenflächen klappen in der UV nach außen, so bleibt jede Platte eine Insel ohne Überlappung.
        weg = {0: flanke*1.2+dicke*1.7, 1: flanke*1.2, 2: 0, 3: 0}[nr]
        basis = ringe[2][0] if nr < 2 else q
        uv.append(basis+aussen*weg)
        kante.append(np.full(k, {0: 0.0, 1: .75, 2: 1.0, 3: 0.0}[nr])*np.clip(b*1.8, .15, 1))
        laeng.append(np.clip(b, 0, 1))
    p = np.concatenate(punkte)
    zentrum = p[3*k:].mean(0)+n0*woelbung*dicke*.35
    p = np.vstack([p, zentrum])
    alle_uv = np.vstack(uv+[uv[3].mean(0)[None]])
    fl = []
    for r in range(3):
        for i in range(k):
            j = (i+1) % k
            fl.append((r*k+i, r*k+j, (r+1)*k+j, (r+1)*k+i))
    fl += [(3*k+i, 3*k+(i+1) % k, 4*k) for i in range(k)]
    if np.dot(np.cross(p[fl[-1][1]]-p[fl[-1][0]], p[fl[-1][2]]-p[fl[-1][0]]), n0) < 0:
        fl = [f[::-1] for f in fl]
    return sammler.dazu(p, fl, alle_uv, np.concatenate(kante+[[0.0]]).tolist(),
                        np.concatenate(laeng+[[.5]]).tolist(), punkt)


def _rahmen(linie, tang):
    """Richtungen nach oben und außen quer zu jeder Stelle einer Linie, unabhängig von ihrer Laufrichtung.

    Steht die Linie irgendwo steil, ist oben dort unbestimmt. Dann wird es von der höchsten flachen Stelle aus
    mitgeführt, sonst spränge es beim Zurückbiegen auf die andere Seite.
    """
    e = tang/np.linalg.norm(tang, axis=1, keepdims=True)
    hoch = np.array([0, -1e-6, 1.0])  # der Hauch nach vorn entscheidet bei durchweg senkrechten Linien
    oben = hoch-(e @ hoch)[:, None]*e
    flach = np.linalg.norm(oben, axis=1)
    oben /= flach[:, None]
    if flach.min() < .3:
        start = int(np.argmax(np.where(flach > .9*flach.max(), linie[:, 2], -np.inf)))
        for i in [*range(start+1, len(e)), *range(start-1, -1, -1)]:
            v = oben[i-1 if i > start else i+1]
            oben[i] = norm(v-(v @ e[i])*e[i])
    aussen = np.cross(e, oben)
    # Außen zeigt von der Mittelebene weg, bei quer laufenden Linien nach vorn.
    weg = np.array([-1 if linie[:, 0].mean() < -1e-6 else 1, -1e-3, 0])
    return oben, aussen if aussen.mean(0) @ weg > 0 else -aussen


def schale(sammler, linie, radien, von, bis, winkel, abstand, zacke=0.0, zufall=None, reihen=5, spalten=6, tiefe=2.5,
           seiten=(1, -1)):
    """Plattenstück, das eine gebogene Linie wie ein Dachziegel umgreift, zum Beispiel über Braue oder Finger.

    linie/radien beschreiben den Wulst wie bei form.kette. von und bis sind Weglängen auf der Linie, winkel die
    Grenzen quer dazu in Grad (0 = oben, positiv = außen, von der Mittelebene weg). Biegt die Linie nach unten,
    läuft oben mit und bleibt beim Finger dessen Rücken. Steht sie ganz senkrecht, ist oben vorn.
    abstand ist (an der Wurzel, an der freien Kante).
    Eine gerade Platte passt auf eine räumlich gekrümmte Linie nie: Sie steckt fest oder steht ab.
    """
    from .form import weich_interp
    rng = zufall or np.random.default_rng(0)
    p = np.asarray(linie, float)
    weg = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    w = np.linspace(0, weg[-1], 60)
    fein = np.stack([weich_interp(w, weg, p[:, i]) for i in range(3)], 1)
    tang = np.gradient(fein, w, axis=0)
    auf, aussen = _rahmen(fein, tang)

    def an(feld, u):
        return np.array([np.interp(u, w, feld[:, i]) for i in range(3)])
    m, n = reihen, spalten
    phi, stoer = np.radians(np.linspace(*winkel, n)), rng.normal(0, .06*(abstand[1]+tiefe), (m, n))
    oben, innen = [], []
    for i, t in enumerate(np.linspace(0, 1, m)):
        for j, f in enumerate(phi):
            q = 2*j/(n-1)-1
            u = von+(bis-von+zacke*(1-1.6*abs(q-.15)))*t
            c = an(fein, u)
            f = f*(.8+.2*min(1, 3*t))
            r = norm(math.cos(f)*an(auf, u)+math.sin(f)*an(aussen, u))
            wulst = float(np.interp(u, weg, radien))
            mitten = 0 < i < m-1 and 0 < j < n-1
            oben.append(c+r*(wulst+abstand[0]+(abstand[1]-abstand[0])*t**.8+.4*stoer[i, j]*mitten))
            innen.append(c+r*(wulst-tiefe))
    oben, innen = np.array(oben), np.array(innen)
    rand = [*range(n)]+[i*n+n-1 for i in range(1, m)]+[(m-1)*n+j for j in range(n-2, -1, -1)]+[i*n for i in range(m-2, 0, -1)]
    k = len(rand)
    punkte = np.vstack([oben, innen[rand]])
    fl = [(i*n+j, i*n+j+1, (i+1)*n+j+1, (i+1)*n+j) for i in range(m-1) for j in range(n-1)]
    mitte = fl[len(fl)//2]
    a, b, c = (punkte[i] for i in mitte[:3])
    fl += [(rand[i], m*n+i, m*n+(i+1) % k, rand[(i+1) % k]) for i in range(k)]
    gewendet = np.dot(np.cross(b-a, c-a), a-innen[mitte[0]]) < 0
    if gewendet:
        fl = [f[::-1] for f in fl]
    gross = float(np.mean(radien))+abstand[1]
    laenge = np.repeat(np.linspace(0, 1, m), n)
    netz = np.stack([np.tile(phi*gross*(-1 if gewendet else 1), m), laenge*(bis-von)], 1)
    aus = netz[rand]-netz.mean(0)
    aus = aus/np.linalg.norm(aus, axis=1, keepdims=True)*np.linalg.norm(oben[rand]-innen[rand], axis=1)[:, None]
    uv = np.vstack([netz, netz[rand]+aus])
    kante = np.zeros(len(punkte))
    kante[rand] = np.clip(laenge[rand]*2, .3, 1)
    laeng = np.concatenate([laenge, laenge[rand]]).tolist()
    for s in seiten:
        g = np.array([s, 1, 1])
        sammler.dazu(punkte*g, fl if s > 0 else [f[::-1] for f in fl], uv, kante.tolist(), laeng, oben.mean(0)*g)


def _merkmal(objekt, name):
    m = objekt.data.attributes.get(name)
    if m is None:
        raise ValueError(f"{objekt.name}: Merkmal \"{name}\" fehlt. Erwartet wird ein Objekt aus Sammler.objekt.")
    w = np.empty(len(m.data), np.float32)
    m.data.foreach_get("value", w)
    return w


def selbst_durchdrungen(objekt):
    """Nummern der Teile, deren Flächen sich gegenseitig schneiden. Ziel ist eine leere Liste.

    Solche Teile reißen in der UV und beim Bewegen zuerst auf. Nachbarn mit gemeinsamer Kante zählen nicht, auch
    wenn sie flach aufeinanderklappen.
    """
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import intersect_ray_tri
    m = objekt.data
    teil = _merkmal(objekt, "teil")
    orte, gruppen = [v.co.copy() for v in m.vertices], {}
    for f in m.polygons:
        v = tuple(f.vertices)
        gruppen.setdefault(int(teil[v[0]]), []).extend((v[0], v[i], v[i+1]) for i in range(1, len(v)-1))

    def schnitt(f, g):
        gemeinsam = set(f) & set(g)
        if len(gemeinsam) != 1:
            return not gemeinsam
        # Vom gemeinsamen Punkt aus läuft ein Schnitt immer durch die Gegenkante eines der beiden Dreiecke.
        for x, y in ((f, g), (g, f)):
            a, b = (orte[i] for i in x if i not in gemeinsam)
            ort = intersect_ray_tri(*(orte[i] for i in y), b-a, a)
            if ort and 0 < (ort-a).dot(b-a) < (b-a).length_squared:
                return True
        return False
    aus = []
    for nr, dreiecke in gruppen.items():
        baum = BVHTree.FromPolygons(orte, dreiecke, epsilon=0)
        if any(i < j and schnitt(dreiecke[i], dreiecke[j]) for i, j in baum.overlap(baum)):
            aus.append(nr)
    return aus


def _umlaufzahl(p, dreiecke):
    """Wie viele geschlossene Hüllen den Punkt umschließen, aus der Summe der Raumwinkel. dreiecke: (Ecke, Achse, Nr.)."""
    a, b, c = dreiecke-np.reshape(p, (3, 1))
    skalar = lambda u, v: u[0]*v[0]+u[1]*v[1]+u[2]*v[2]
    la, lb, lc = (np.sqrt(skalar(v, v)) for v in (a, b, c))
    unten = la*lb*lc+skalar(a, b)*lc+skalar(b, c)*la+skalar(c, a)*lb
    return np.arctan2(skalar(a, np.cross(b, c, axis=0)), unten).sum()/(2*math.pi)


def freie_wurzeln(objekt, traeger):
    """Teile, deren Wurzelrand nicht ganz im Netz traeger steckt, als {Nummer: größter Abstand}. Ziel ist leer.

    Findet Zähne, Krallen und Kristalle, die frei schweben, zum Beispiel beim Öffnen des Mauls. Beide Netze in
    derselben Ruhelage, gemessen in Weltkoordinaten ohne Modifier. traeger muss geschlossen sein, darf aber aus
    mehreren Körpern bestehen, die sich überlappen.
    """
    import bmesh
    import bpy
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    teil = _merkmal(objekt, "teil")
    if "wurzel" in objekt.data.attributes:
        wurzel = _merkmal(objekt, "wurzel") > .5
    else:  # Objekt aus einer älteren Datei
        wurzel = _merkmal(objekt, "laenge") < .01
    bm = bmesh.new()
    try:
        bm.from_mesh(traeger.data)
        bm.transform(traeger.matrix_world)
        offen = sum(len(e.link_faces) % 2 for e in bm.edges)
        if offen or not bm.faces:
            raise ValueError(f"{traeger.name}: Der Träger ist {f'an {offen} Kanten offen' if offen else 'leer'}. "
                             "Innen und Außen gibt es nur bei einem geschlossenen Netz.")
        if not all(e.is_contiguous for e in bm.edges):
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        dreiecke = np.array([[k.vert.co for k in d] for d in bm.calc_loop_triangles()]).transpose(1, 2, 0).copy()
        baum = BVHTree.FromBMesh(bm)
    finally:
        bm.free()
    aus = {}
    for i in np.nonzero(wurzel)[0]:
        p = objekt.matrix_world @ objekt.data.vertices[int(i)].co
        if abs(_umlaufzahl(p, dreiecke)) < .5:
            aus[int(teil[i])] = max(aus.get(int(teil[i]), 0.0), baum.find_nearest(p)[3])
    return aus


def band(sammler, form, linien, dicke, rand=0.12):
    """Quer liegendes Bauchband. linien: Punktreihen von der Wurzel zur freien Kante, alle gleich lang."""
    reihen = [auf_flaeche(form, l, 6) for l in linien]
    n = len(reihen[0])
    a = np.linspace(0, 1, n)
    saum = np.clip(np.minimum(a, 1-a)/rand, 0, 1)
    m = len(reihen)
    punkte, kante, laeng, uv = [], [], [], []
    v = 0.0
    quer = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(reihen[m//2], axis=0), axis=1))])
    quer = quer-quer[-1]/2
    for i, r in enumerate(reihen):
        b = i/(m-1)
        if i:
            v += np.linalg.norm(r-reihen[i-1], axis=1).mean()
        punkte.append(r+gradient(form, r)*(dicke*(-.25+1.25*b)*(.15+.85*saum))[:, None])
        kante.append(np.full(n, 1.0 if i == m-1 else 0.0)*saum)
        laeng.append(np.full(n, b))
        uv.append(np.stack([quer, np.full(n, v)], 1))
    letzte = reihen[-1]
    punkte.append(letzte-gradient(form, letzte)*dicke*.8)
    kante.append(np.zeros(n))
    laeng.append(np.ones(n))
    uv.append(np.stack([quer, np.full(n, v+dicke*1.8)], 1))
    p = np.concatenate(punkte)
    fl = [(r*n+i, r*n+i+1, (r+1)*n+i+1, (r+1)*n+i) for r in range(m) for i in range(n-1)]
    mitte = reihen[m//2][n//2]
    f = fl[(m//2)*(n-1)+n//2]
    if np.dot(np.cross(p[f[1]]-p[f[0]], p[f[2]]-p[f[0]]), gradient(form, mitte.reshape(1, 3))[0]) < 0:
        fl = [g[::-1] for g in fl]
    return sammler.dazu(p, fl, np.concatenate(uv), np.concatenate(kante).tolist(),
                        np.concatenate(laeng).tolist(), mitte)


def horn(sammler, linie, breiten, hoehen, auf=(0, 0, 1), ecken=6, grat=0.18, scharf=False, versatz=0.0, zufall=None,
         streuung=0.0, profil=None, boden=None):
    """Kralle, Zahn, Horn oder Kristall: Vieleck-Querschnitte entlang einer gebogenen Linie, spitz zulaufend.

    grat hebt die obere Ecke an, scharf erzeugt kantige Facetten wie bei Kristallen.
    """
    rng = zufall or np.random.default_rng(0)
    linie = np.asarray(linie, float)
    ringe, uv_ringe = [], []
    n = len(linie)
    weg = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(linie, axis=0), axis=1))])
    w = np.linspace(0, 2*math.pi, ecken, endpoint=False)+math.pi/2+versatz
    form = np.stack([np.cos(w), np.sin(w)], 1) if profil is None else np.asarray(profil, float)
    if profil is None:
        form[np.argmax(form[:, 1]), 1] *= 1+grat
    ecken = len(form)
    for i in range(n-1):
        t = norm(linie[min(i+1, n-1)]-linie[max(i-1, 0)])
        s = norm(np.cross(t, auf))
        h = np.cross(s, t)
        q = form*(1+rng.normal(0, streuung, (ecken, 1)))
        ringe.append(linie[i]+np.outer(q[:, 0]*breiten[i]/2, s)+np.outer(q[:, 1]*hoehen[i]/2, h))
    p = np.vstack(ringe+[linie[-1:]])
    if boden is not None:
        p[:, 2] = np.maximum(p[:, 2], boden)
        ringe = [p[i*ecken:(i+1)*ecken] for i in range(n-1)]
    umfang = [np.linalg.norm(np.roll(r, -1, 0)-r, axis=1) for r in ringe]
    # Abwicklung als Streifen: an der Unterseite aufgeschnitten.
    start = int(np.argmin(form[:, 1]))
    folge = [(start+i) % ecken for i in range(ecken)]+[start]
    fl, uv = [], {}

    def uvp(r, j):
        u = umfang[r]
        breit = sum(u[folge[m]] for m in range(ecken))
        return (sum(u[folge[m]] for m in range(j))-breit/2, weg[r])
    for r in range(n-2):
        for j in range(ecken):
            a, b = folge[j], folge[j+1]
            f = (r*ecken+a, r*ecken+b, (r+1)*ecken+b, (r+1)*ecken+a)
            fl.append(f)
            uv[f] = [uvp(r, j), uvp(r, j+1), uvp(r+1, j+1), uvp(r+1, j)]
    r, spitze = n-2, (n-1)*ecken
    for j in range(ecken):
        a, b = folge[j], folge[j+1]
        f = (r*ecken+a, r*ecken+b, spitze)
        fl.append(f)
        x0, x1 = uvp(r, j)[0], uvp(r, j+1)[0]
        uv[f] = [(x0, weg[r]), (x1, weg[r]), ((x0+x1)/2*.55, weg[-1])]
    mitte = ringe[0].mean(0)
    a, b, c = (p[i] for i in fl[0][:3])
    if np.dot(np.cross(b-a, c-a), (a+b)/2-mitte) < 0:
        neu = {}
        for f in fl:
            neu[f[::-1]] = uv[f][::-1]
        fl, uv = [f[::-1] for f in fl], neu
    obere = np.zeros(ecken)
    obere[np.argmax(form[:, 1])] = 1
    kante = [k for i in range(n-1) for k in obere*(1 if i else .3)]+[1.0]
    laeng = [weg[i]/weg[-1] for i in range(n-1) for _ in range(ecken)]+[1.0]
    return sammler.dazu(p, fl, uv, kante, laeng, linie[0], scharf)


def kristall(sammler, fuss_vorn, fuss_hinten, schnitte, spitze, zufall=None, streuung=0.07, auf=(0, 0, 1)):
    """Kantiger Kristall in Finnenform.

    fuss_vorn/fuss_hinten sind die Enden der Standfläche. schnitte: Reihe von (Höhe, vorn, hinten, Dicke),
    vorn/hinten als Anteil auf der Strecke der Standfläche (0..1, auch darüber hinaus). spitze: (Anteil, Höhe, quer).
    Höhen zählen ab fuss_vorn. Eine schräge Standfläche läuft nach oben hin aus.
    """
    rng = zufall or np.random.default_rng(0)
    a, b = np.asarray(fuss_vorn, float), np.asarray(fuss_hinten, float)
    auf = norm(auf)
    d = b-a
    steigung = np.dot(d, auf)
    d = d-steigung*auf
    quer = norm(np.cross(d, auf))
    ringe = []
    for h, v, r, dicke in schnitte:
        spanne = r-v
        lage = np.array([(v, 0), (v+.30*spanne, .92), (v+.72*spanne, 1), (r, .12), (v+.68*spanne, -.95), (v+.26*spanne, -.88)])
        lage = lage+rng.normal(0, streuung, (6, 2))*np.array([spanne*.8, 1])
        hoch = h+lage[:, 0]*steigung*np.clip(1-h/spitze[1], 0, 1)+rng.normal(0, streuung, 6)*np.linalg.norm(d)*.25*(h > 0)
        ringe.append(a+np.outer(lage[:, 0], d)+np.outer(lage[:, 1]*dicke/2, quer)+np.outer(hoch, auf))
    p = np.vstack(ringe+[(a+spitze[0]*d+spitze[1]*auf+spitze[2]*quer)[None]])
    fl = []
    for r in range(len(ringe)-1):
        for i in range(6):
            j = (i+1) % 6
            q = [r*6+i, r*6+j, (r+1)*6+j, (r+1)*6+i]
            # Diagonale wechseln, damit natürlich wirkende Bruchflächen entstehen.
            fl += [(q[0], q[1], q[2]), (q[0], q[2], q[3])] if (r+i) % 2 else [(q[0], q[1], q[3]), (q[1], q[2], q[3])]
    r = len(ringe)-1
    fl += [(r*6+i, r*6+(i+1) % 6, len(p)-1) for i in range(6)]
    if np.dot(np.cross(p[fl[-1][1]]-p[fl[-1][0]], p[fl[-1][2]]-p[fl[-1][0]]), p[r*6:r*6+6].mean(0)-p[list(fl[-1][:2])].mean(0)) > 0:
        fl = [f[::-1] for f in fl]
    # Jede Bruchfläche wird eben abgelegt und nebeneinander angeordnet, dadurch keine Verzerrung.
    uv, x = {}, 0.0
    for f in fl:
        e1 = norm(p[f[1]]-p[f[0]])
        nn = np.cross(p[f[1]]-p[f[0]], p[f[2]]-p[f[0]])
        e2 = np.cross(norm(nn), e1)
        q = np.array([[(p[i]-p[f[0]])@e1, (p[i]-p[f[0]])@e2] for i in f])
        q[:, 0] += x-q[:, 0].min()
        x = q[:, 0].max()+2
        uv[f] = [tuple(t) for t in q]
    hoch = (p-a)@auf
    return sammler.dazu(p, fl, uv, [0.0]*len(p), np.clip(hoch/max(spitze[1], 1e-6), 0, 1).tolist(), (a+b)/2, scharf=True, wurzel=6)
