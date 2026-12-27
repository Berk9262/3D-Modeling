"""Organische Grundformen als Abstandsfelder, daraus saubere Vierecksnetze.

Eine Form ist eine Funktion f(x, y, z) -> Abstand (negativ = innen) auf NumPy-Feldern.
Formen lassen sich weich verbinden, abziehen und schneiden. Erst netz() macht daraus Flächen.
Blickrichtung der Figur ist -Y, oben ist +Z, Boden liegt bei z = 0.
"""
import numpy as np


# --- Grundformen -----------------------------------------------------------------

def ellipsoid(mitte, radien, drehung=None):
    c, r = np.asarray(mitte, float), np.asarray(radien, float)
    m = None if drehung is None else np.asarray(drehung, float)

    def f(x, y, z):
        p = [x-c[0], y-c[1], z-c[2]]
        if m is not None:
            p = [m[0, i]*p[0] + m[1, i]*p[1] + m[2, i]*p[2] for i in range(3)]
        k0 = np.sqrt((p[0]/r[0])**2 + (p[1]/r[1])**2 + (p[2]/r[2])**2)
        k1 = np.sqrt((p[0]/r[0]**2)**2 + (p[1]/r[1]**2)**2 + (p[2]/r[2]**2)**2)
        return k0*(k0-1)/np.maximum(k1, 1e-9)
    return f


def kette(punkte, radien, stauchung=(1, 1, 1)):
    """Glied aus verbundenen Rundkegeln, etwa Arm, Bein oder Wulst.

    stauchung > 1 macht das Glied entlang dieser Achse schmaler.
    """
    s = np.asarray(stauchung, float)
    pts, rad = np.asarray(punkte, float)*s, list(radien)

    def f(x, y, z):
        best = None
        for a, b, ra, rb in zip(pts[:-1], pts[1:], rad[:-1], rad[1:]):
            d = b-a
            q = (x*s[0]-a[0], y*s[1]-a[1], z*s[2]-a[2])
            t = np.clip((q[0]*d[0]+q[1]*d[1]+q[2]*d[2])/max(d@d, 1e-9), 0, 1)
            e = np.sqrt((q[0]-t*d[0])**2+(q[1]-t*d[1])**2+(q[2]-t*d[2])**2) - (ra+(rb-ra)*t)
            best = e if best is None else np.minimum(best, e)
        return best / s.max()
    return f


def rumpf(y, oben, unten, breite, bauch=0.45, rundung=2.0, rundung_unten=None,
          kuppe_vorn=0, kuppe_hinten=0, kuppe=2.4):
    """Langer Körper aus Messwerten der Seitenansicht (oben, unten) und der Front (halbe Breite).

    Alle Reihen haben dieselbe Länge wie y. bauch gibt die Höhe der breitesten Stelle an
    (0 = Unterkante, 1 = Oberkante), rundung den Superellipsen-Exponenten (2 = Ellipse).
    kuppe_vorn und kuppe_hinten runden die Enden auf dieser Länge ab. Ohne Kuppe entsteht
    an Schnauze oder Schwanzspitze eine unsaubere Kegelspitze.
    """
    y = np.asarray(y, float)
    reihen = [np.broadcast_to(np.asarray(v, float), y.shape) for v in
              (oben, unten, breite, bauch, rundung, rundung if rundung_unten is None else rundung_unten)]

    def f(px, py, pz):
        ys = np.clip(py, y[0]+kuppe_vorn, y[-1]-kuppe_hinten)
        zo, zu, w, b, no, nu = (weich_interp(ys, y, r) for r in reihen)
        zc = zu + b*(zo-zu)
        auf = pz >= zc
        h = np.maximum(np.where(auf, zo-zc, zc-zu), 1e-3)
        n = np.where(auf, no, nu)
        w = np.maximum(w, 1e-3)
        u, v = np.abs(px)/w, np.abs(pz-zc)/h
        k = (u**n + v**n + 1e-12)**(1/n)
        # Näherung des Abstands über den Radius in Blickrichtung des Punktes.
        quer = (k-1)*np.sqrt(px**2+(pz-zc)**2)/np.maximum(k, 0.15)
        quer = np.where(k < 0.15, -np.minimum(w, h), quer)
        if kuppe_vorn or kuppe_hinten:
            a = np.maximum((y[0]+kuppe_vorn-py)/max(kuppe_vorn, 1e-3), 0) if kuppe_vorn else 0
            e = np.maximum((py-y[-1]+kuppe_hinten)/max(kuppe_hinten, 1e-3), 0) if kuppe_hinten else 0
            lang = np.maximum(a, e)
            tief = lang*np.where(a > e, kuppe_vorn, kuppe_hinten)
            g = (k**kuppe + lang**kuppe + 1e-12)**(1/kuppe)
            rund = (g-1)*np.sqrt(px**2+(pz-zc)**2+tief**2)/np.maximum(g, 0.15)
            quer = np.where(lang > 0, np.where(g < 0.15, quer, rund), quer)
        # Enden ohne Kuppe werden gerade abgeschnitten.
        ende = np.maximum(-1e9 if kuppe_vorn else y[0]-py, -1e9 if kuppe_hinten else py-y[-1])
        return np.where(ende > 0, np.sqrt(np.maximum(quer, 0)**2+ende**2), quer)
    return f


def weich_interp(x, xs, werte):
    """Monotone kubische Interpolation (Fritsch-Carlson), damit Messpunkte nicht überschwingen."""
    xs, w = np.asarray(xs, float), np.asarray(werte, float)
    h, d = np.diff(xs), np.diff(w)/np.diff(xs)
    m = np.zeros_like(w)
    m[0], m[-1] = d[0], d[-1]
    if len(xs) > 2:
        innen = d[:-1]*d[1:] > 0
        a, b = 2*h[1:]+h[:-1], h[1:]+2*h[:-1]
        with np.errstate(divide="ignore", invalid="ignore"):
            m[1:-1] = np.where(innen, (a+b)/(a/d[:-1]+b/d[1:]), 0)
    x = np.clip(np.asarray(x, float), xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, x, side="right")-1, 0, len(h)-1)
    t = (x-xs[i])/h[i]
    return ((1+2*t)*(1-t)**2*w[i] + t*(1-t)**2*h[i]*m[i]
            + t*t*(3-2*t)*w[i+1] + t*t*(t-1)*h[i]*m[i+1])


# --- Verknüpfungen ---------------------------------------------------------------

def _wmin(a, b, k):
    h = np.maximum(k-np.abs(a-b), 0)/k if k > 0 else 0
    return np.minimum(a, b) - h*h*k*0.25


def verbinden(*formen, weich=0):
    def f(x, y, z):
        d = formen[0](x, y, z)
        for g in formen[1:]:
            d = _wmin(d, g(x, y, z), weich)
        return d
    return f


def abziehen(form, *werkzeuge, weich=0):
    def f(x, y, z):
        d = form(x, y, z)
        for g in werkzeuge:
            d = -_wmin(-d, g(x, y, z), weich)
        return d
    return f


def schneiden(a, b, weich=0):
    return lambda x, y, z: -_wmin(-a(x, y, z), -b(x, y, z), weich)


def gespiegelt(form):
    """Rechte Seite (x > 0) wird auch links verwendet."""
    return lambda x, y, z: form(np.abs(x), y, z)


def versetzt(form, betrag):
    """Form gleichmäßig dicker (positiv) oder dünner (negativ) machen."""
    return lambda x, y, z: form(x, y, z)-betrag


# --- Vom Feld zum Netz -----------------------------------------------------------

def oberflaeche(form, kasten, schritt):
    """Surface Nets: geschlossenes Vierecksnetz der Nullfläche. Gibt Punkte und Vierecke zurück."""
    achsen = [np.arange(a, b+schritt, schritt, dtype=np.float32) for a, b in kasten]
    d = np.empty([len(a) for a in achsen], dtype=np.float32)
    for i in range(0, len(achsen[0]), 32):
        g = np.meshgrid(achsen[0][i:i+32], achsen[1], achsen[2], indexing="ij")
        d[i:i+32] = form(*g)
    innen = d < 0
    if not innen.any():
        raise ValueError("Die Form liegt außerhalb des Kastens.")
    if any(innen.take(e, axis=k).any() for k in range(3) for e in (0, -1)):
        raise ValueError("Die Form ragt aus dem Kasten heraus. Kasten vergrößern.")
    eindeutig(d, schritt)
    summe = np.zeros([n-1 for n in d.shape]+[3], dtype=np.float32)
    zahl = np.zeros([n-1 for n in d.shape], dtype=np.int16)
    schnitt = []
    for k in range(3):
        a, b = [slice(None)]*3, [slice(None)]*3
        a[k], b[k] = slice(0, -1), slice(1, None)
        da, db = d[tuple(a)], d[tuple(b)]
        quer = (da < 0) != (db < 0)
        idx = np.argwhere(quer)
        t = da[quer]/(da[quer]-db[quer])
        schnitt.append((idx, da[quer] < 0))
        p = idx.astype(np.float32)
        p[:, k] += t
        i, j = [m for m in range(3) if m != k]
        for oi in (0, 1):
            for oj in (0, 1):
                c = idx.copy()
                c[:, i] -= oi
                c[:, j] -= oj
                ok = (c >= 0).all(1) & (c < np.array(zahl.shape)).all(1)
                flach = np.ravel_multi_index(c[ok].T, zahl.shape)
                np.add.at(summe.reshape(-1, 3), flach, p[ok])
                np.add.at(zahl.reshape(-1), flach, 1)
    belegt = zahl > 0
    nummer = np.full(zahl.shape, -1, dtype=np.int64)
    nummer[belegt] = np.arange(belegt.sum())
    # Punkte etwas in ihrer Zelle halten, sonst fallen Nachbarn auf Gitterpunkten zusammen.
    zelle = np.argwhere(belegt)
    lokal = np.clip(summe[belegt]/zahl[belegt][:, None]-zelle, 0.05, 0.95)
    punkte = (zelle+lokal)*schritt + np.array([a[0] for a in achsen])
    flaechen = []
    for k, (idx, start_innen) in enumerate(schnitt):
        i, j = (k+1) % 3, (k+2) % 3
        ecken = []
        for oi, oj in ((1, 1), (0, 1), (0, 0), (1, 0)):
            c = idx.copy()
            c[:, i] -= oi
            c[:, j] -= oj
            ecken.append(nummer[tuple(c.T)])
        q = np.stack(ecken, 1)
        flaechen.append(np.where(start_innen[:, None], q, q[:, ::-1]))
    return punkte.astype(float), np.concatenate(flaechen)


def eindeutig(d, schritt):
    """Schachbrettfälle auf Gitterflächen füllen. Sonst treffen sich dort vier Flächen an einer Kante."""
    for _ in range(20):
        offen = 0
        for i, j in ((0, 1), (0, 2), (1, 2)):
            ecken = []
            for oi, oj in ((0, 0), (1, 1), (1, 0), (0, 1)):
                s = [slice(None)]*3
                s[i] = slice(1, None) if oi else slice(0, -1)
                s[j] = slice(1, None) if oj else slice(0, -1)
                ecken.append(d[tuple(s)])
            a, b, c, e = ecken
            for (p, q), (r, t) in (((a, b), (c, e)), ((c, e), (a, b))):
                fall = (p < 0) & (q < 0) & (r >= 0) & (t >= 0)
                offen += int(fall.sum())
                r[fall] = -0.05*schritt
        if not offen:
            return


def kanten(vierecke):
    k = np.concatenate([vierecke[:, [i, (i+1) % 4]] for i in range(4)])
    return np.sort(k, axis=1)


def gradient(form, p, e=0.35):
    g = np.stack([form(*(p+v).T)-form(*(p-v).T) for v in np.eye(3)*e], 1)
    return g/np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


def anschmiegen(form, p, schritte=3, grenze=None):
    """Punkte auf die exakte Nullfläche ziehen, etwa nach dem Neuvernetzen."""
    p = np.array(p, float)
    for _ in range(schritte):
        weg = form(*p.T)[:, None]*gradient(form, p)
        if grenze:
            weg = np.clip(weg, -grenze, grenze)
        p -= weg
    return p


def objekt(name, punkte, flaechen, glatt=True):
    import bpy
    netz = bpy.data.meshes.new(name)
    netz.from_pydata(np.asarray(punkte).tolist(), [], np.asarray(flaechen).tolist()
                     if isinstance(flaechen, np.ndarray) else [list(f) for f in flaechen])
    netz.validate()
    netz.update()
    obj = bpy.data.objects.new(name, netz)
    bpy.context.scene.collection.objects.link(obj)
    if glatt:
        netz.shade_smooth()
    return obj


def aktiv(obj):
    import bpy
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def netz(name, form, kasten, schritt, vierecke, symmetrisch=True, glaetten=2):
    """Form -> gleichmäßiges Vierecksnetz mit etwa der gewünschten Flächenzahl.

    Bei symmetrisch=True wird nur die Hälfte x >= 0 vernetzt und gespiegelt.
    So stimmen Gewichte, UVs und Gelenke beider Seiten überein.
    """
    import bpy
    p, q = oberflaeche(form, kasten, schritt)
    if (np.unique(kanten(q), axis=0, return_counts=True)[1] != 2).any():
        raise ValueError(f"{name}: Form hat zu dünne Stellen. Schritt verkleinern oder Form verdicken.")
    obj = objekt(name, p, q)
    aktiv(obj)
    if symmetrisch:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.bisect(plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
        bpy.ops.object.mode_set(mode="OBJECT")
        vierecke //= 2
    vorher = len(obj.data.polygons)
    ergebnis = bpy.ops.object.quadriflow_remesh(
        mode="FACES", target_faces=vierecke, use_preserve_boundary=symmetrisch, use_mesh_symmetry=False, seed=1)
    if "FINISHED" not in ergebnis or len(obj.data.polygons) == vorher:
        raise ValueError(f"{name}: Neuvernetzung nicht gelungen.")
    if symmetrisch:
        for v in obj.data.vertices:
            if v.co.x < schritt*0.6:
                v.co.x = 0 if v.co.x < schritt*0.2 else v.co.x
        m = obj.modifiers.new("Spiegel", "MIRROR")
        m.use_clip = True
        m.merge_threshold = schritt*0.05
        bpy.ops.object.modifier_apply(modifier=m.name)
    glatt_anschmiegen(obj, form, glaetten)
    obj.data.shade_smooth()
    return obj


def _ecken(flaechen):
    """Je Flächenecke: Vorgänger, Punkt, Nachfolger, Flächennummer."""
    e = [(f[i-1], f[i], f[(i+1) % len(f)], k) for k, f in enumerate(flaechen) for i in range(len(f))]
    return np.array(e)


def gefaltet(p, ecken, grenze=-.2):
    """Wahr je Fläche, wenn sie auf ihre Nachbarfläche zurückklappt oder in sich verdreht ist."""
    a, m, b, k = ecken.T
    n = np.cross(p[b]-p[m], p[a]-p[m])
    g = np.zeros((k.max()+1, 3))
    np.add.at(g, k, n)
    g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
    schlecht = np.zeros(len(g), bool)
    schlecht[k[(n*g[k]).sum(1) < 0]] = True
    paar = np.sort(np.stack([m, b], 1), 1)
    reihe = np.lexsort(paar.T)
    gleich = (paar[reihe[1:]] == paar[reihe[:-1]]).all(1)
    x, y = k[reihe[:-1][gleich]], k[reihe[1:][gleich]]
    knick = (g[x]*g[y]).sum(1) < grenze
    schlecht[x[knick]] = schlecht[y[knick]] = True
    return schlecht


def entfalten(p, ecken, kante, form, fest, mitte, runden=60):
    """Löst umgeklappte Flächen, die beim Anschmiegen in engen Kehlen entstehen. Nur dort wird bewegt."""
    n = len(p)
    grad = np.bincount(kante.ravel(), minlength=n)[:, None]
    p = p.copy()
    beste, wenigste = p.copy(), n
    for i in range(runden):
        f = gefaltet(p, ecken)
        if f.sum() < wenigste:
            beste, wenigste = p.copy(), f.sum()
        if not f.any():
            break
        frei = np.zeros(n, bool)
        frei[ecken[f[ecken[:, 3]], 1]] = True
        for _ in range(1+i//12):
            ring = frei[kante].any(1)
            frei[kante[ring].ravel()] = True
        frei &= ~fest
        s = np.zeros_like(p)
        np.add.at(s, kante[:, 0], p[kante[:, 1]])
        np.add.at(s, kante[:, 1], p[kante[:, 0]])
        p[frei] += .7*(s/np.maximum(grad, 1)-p)[frei]
        # Nur sanft zurückführen: In der Kehle ist die Form selbst geknickt und würde sofort neu falten.
        p[frei] -= max(0, .35*(1-i/30))*np.clip(form(*p[frei].T)[:, None]*gradient(form, p[frei]), -1.5, 1.5)
        p[mitte, 0] = 0
    return beste


def _knoten_loesen(bm):
    """Entfernt Punkte mit nur zwei Kanten: Dort liegen zwei Vierecke zwangsläufig aufeinander."""
    import bmesh
    for _ in range(8):
        punkte = [v for v in bm.verts if len(v.link_edges) == 2 and not v.is_boundary]
        if not punkte:
            break
        bmesh.ops.dissolve_verts(bm, verts=punkte)
    bm.verts.index_update()


def glatt_anschmiegen(obj, form, runden=2):
    """Abwechselnd entspannen und an die Form zurückführen: gleichmäßige Vierecke ohne Formverlust."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    _knoten_loesen(bm)
    bm.verts.ensure_lookup_table()
    n = len(bm.verts)
    kante = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges])
    rand = np.array([v.is_boundary for v in bm.verts])
    p = np.array([v.co for v in bm.verts])
    mitte = np.abs(p[:, 0]) < 1e-6
    grad = np.bincount(kante.ravel(), minlength=n)[:, None]
    for _ in range(runden):
        s = np.zeros_like(p)
        np.add.at(s, kante[:, 0], p[kante[:, 1]])
        np.add.at(s, kante[:, 1], p[kante[:, 0]])
        neu = p + 0.5*(s/np.maximum(grad, 1)-p)
        neu[rand] = p[rand]
        neu[mitte, 0] = 0
        p = anschmiegen(form, neu, 2, grenze=3.0)
        p[mitte, 0] = 0
    ecken = _ecken([[v.index for v in f.verts] for f in bm.faces])
    p = entfalten(p, ecken, kante, form, rand, mitte)
    obj["falten"] = int(gefaltet(p, ecken).sum())
    for v, co in zip(bm.verts, p):
        v.co = co
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
