"""UV-Abwicklung: Nähte aus Regionen, Inseln in gleicher Texeldichte, gemeinsames Packen, Verzerrung messen."""
import math

import bmesh
import bpy
import numpy as np


def _aktiv(objekte):
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    for o in objekte:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objekte[0]


def naehte(obj, region, kleinste=40):
    """Setzt Nähte überall dort, wo zwei Flächen verschiedene Regionen haben.

    region(mitten, normalen) gibt je Fläche eine Zahl zurück. Splitter unter kleinste Flächen gehen in die
    Nachbarregion über.
    """
    m = obj.data
    n = len(m.polygons)
    c, no = np.empty(n*3), np.empty(n*3)
    m.polygons.foreach_get("center", c)
    m.polygons.foreach_get("normal", no)
    nr = np.asarray(region(c.reshape(-1, 3), no.reshape(-1, 3))).astype(int)
    bm = bmesh.new()
    bm.from_mesh(m)
    bm.faces.ensure_lookup_table()
    for _ in range(12):
        neu = nr.copy()
        for f in bm.faces:
            nachbarn = [nr[g.index] for e in f.edges for g in e.link_faces if g is not f]
            if nachbarn:
                w, z = np.unique(nachbarn, return_counts=True)
                if z.max() >= 3 and w[z.argmax()] != nr[f.index]:
                    neu[f.index] = w[z.argmax()]
        if (neu == nr).all():
            break
        nr = neu
    for _ in range(4):  # abgetrennte Kleinstücke auflösen
        gesehen, klein = set(), False
        for start in bm.faces:
            if start.index in gesehen:
                continue
            stueck, stapel = [start], [start]
            gesehen.add(start.index)
            while stapel:
                f = stapel.pop()
                for e in f.edges:
                    for g in e.link_faces:
                        if g.index not in gesehen and nr[g.index] == nr[start.index]:
                            gesehen.add(g.index)
                            stueck.append(g)
                            stapel.append(g)
            if len(stueck) < kleinste:
                rand = [nr[g.index] for f in stueck for e in f.edges for g in e.link_faces if nr[g.index] != nr[start.index]]
                if rand:
                    w, z = np.unique(rand, return_counts=True)
                    for f in stueck:
                        nr[f.index] = w[z.argmax()]
                    klein = True
        if not klein:
            break
    for e in bm.edges:
        lf = e.link_faces
        e.seam = bool(len(lf) != 2 or nr[lf[0].index] != nr[lf[1].index])
    bm.to_mesh(m)
    bm.free()
    a = m.attributes.get("region") or m.attributes.new("region", "INT", "FACE")
    a.data.foreach_set("value", nr.astype(np.int32))
    m.update()
    return nr


def naehte_aus_inseln(obj):
    """Übernimmt die vorhandenen Inselgrenzen als Nähte, damit ein neues Abwickeln sie behält."""
    m = obj.data
    bm = bmesh.new()
    bm.from_mesh(m)
    lage = bm.loops.layers.uv.active
    for e in bm.edges:
        if len(e.link_loops) != 2:
            e.seam = True
            continue
        a, b = e.link_loops
        e.seam = bool((a[lage].uv-b.link_loop_next[lage].uv).length > 1e-5 or
                      (a.link_loop_next[lage].uv-b[lage].uv).length > 1e-5)
    bm.to_mesh(m)
    bm.free()
    m.update()


def abwickeln(obj, runden=60):
    """Winkeltreue Startlösung, danach Verzerrung verringern. Zählt, ob dabei Dreiecke umklappen."""
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    ergebnisse = []
    for verfahren in ("MINIMUM_STRETCH", "ANGLE_BASED", "CONFORMAL"):
        _aktiv([obj])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        zusatz = {"iterations": runden, "fill_holes": True} if verfahren == "MINIMUM_STRETCH" else {}
        bpy.ops.uv.unwrap(method=verfahren, margin=.002, **zusatz)
        bpy.ops.object.mode_set(mode="OBJECT")
        v = verzerrung(obj)
        gesamt = sum(p.loop_total-2 for p in obj.data.polygons)
        fehl = min(v["gespiegelt"], gesamt-v["gespiegelt"])
        uv = np.empty(len(obj.data.loops)*2)
        obj.data.uv_layers.active.data.foreach_get("uv", uv)
        ergebnisse.append((fehl > gesamt*.002, v["p95"], verfahren, uv))
        if not fehl and v["p95"] < 2:
            break
    beste = min(ergebnisse, key=lambda e: e[:2])
    obj.data.uv_layers.active.data.foreach_set("uv", beste[3])
    return beste[2]


def _dreiecke(obj):
    m = obj.data
    m.calc_loop_triangles()
    n = len(m.loop_triangles)
    ecken, punkte = np.empty(n*3, int), np.empty(n*3, int)
    m.loop_triangles.foreach_get("loops", ecken)
    m.loop_triangles.foreach_get("vertices", punkte)
    co = np.empty(len(m.vertices)*3)
    m.vertices.foreach_get("co", co)
    uv = np.empty(len(m.loops)*2)
    m.uv_layers.active.data.foreach_get("uv", uv)
    return co.reshape(-1, 3)[punkte].reshape(-1, 3, 3), uv.reshape(-1, 2)[ecken].reshape(-1, 3, 2), ecken.reshape(-1, 3)


def verzerrung(obj):
    """Median und 95-Prozent-Wert des Verhältnisses der Streckungen (1 = unverzerrt), dazu gespiegelte Dreiecke."""
    p, t, _ = _dreiecke(obj)
    e1, e2 = p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]
    x = np.linalg.norm(e1, axis=1)
    ok = x > 1e-9
    u = e1/np.where(ok, x, 1)[:, None]
    a = (e2*u).sum(1)
    b = np.linalg.norm(e2-a[:, None]*u, axis=1)
    f1, f2 = t[:, 1]-t[:, 0], t[:, 2]-t[:, 0]
    ok &= b > 1e-9
    f1, f2, x, a, b = f1[ok], f2[ok], x[ok], a[ok], b[ok]
    j1 = f1/x[:, None]
    j2 = (f2-j1*a[:, None])/b[:, None]
    s = np.linalg.svd(np.stack([j1, j2], 2), compute_uv=False)
    gewicht = x*b
    q = np.where(s[:, 1] > 1e-5*np.median(s[:, 0]), s[:, 0]/np.maximum(s[:, 1], 1e-12), 1e6)  # 1e6 = zusammengefallen
    r = np.argsort(q)
    k = np.cumsum(gewicht[r])/gewicht.sum()
    det = f1[:, 0]*f2[:, 1]-f1[:, 1]*f2[:, 0]
    return {"median": float(q[r][np.searchsorted(k, .5)]), "p95": float(q[r][np.searchsorted(k, .95)]),
            "gespiegelt": int((det < 0).sum())}


def _inseln(obj):
    """Nummer der UV-Insel je Fläche und die Anzahl der Inseln."""
    m = obj.data
    bm = bmesh.new()
    bm.from_mesh(m)
    lage = bm.loops.layers.uv.active
    insel = np.full(len(m.polygons), -1)
    nr = 0
    bm.faces.ensure_lookup_table()
    for start in bm.faces:
        if insel[start.index] >= 0:
            continue
        insel[start.index] = nr
        stapel = [start]
        while stapel:
            f = stapel.pop()
            for l in f.loops:
                g = l.link_loop_radial_next
                if g is l or insel[g.face.index] >= 0:
                    continue
                if (l[lage].uv-g.link_loop_next[lage].uv).length < 1e-6 and (l.link_loop_next[lage].uv-g[lage].uv).length < 1e-6:
                    insel[g.face.index] = nr
                    stapel.append(g.face)
        nr += 1
    bm.free()
    return insel, nr


def ueberlappung(obj, raster=256):
    """Größter Anteil einer Insel, der auf sich selbst liegt (0 = sauber).

    Weder umgeklappte Dreiecke noch die Verzerrung verraten diesen Fehler: Zwei Arme derselben Insel können sauber
    abgewickelt übereinanderliegen. Beim Backen überschreiben sie sich gegenseitig, im Bild als dunkle Krümel.
    """
    _, t, _ = _dreiecke(obj)
    m = obj.data
    insel, nr = _inseln(obj)
    flaeche = np.empty(len(m.loop_triangles), int)
    m.loop_triangles.foreach_get("polygon_index", flaeche)
    zu = insel[flaeche]
    schlimm = 0.0
    for i in range(nr):
        q = t[zu == i]
        lo, hi = q.min((0, 1)), q.max((0, 1))
        q = (q-lo)/max((hi-lo).max(), 1e-12)*(raster-1)
        zahl = np.zeros((raster+1, raster+1), int)
        for d in q:
            x0, y0 = np.floor(d.min(0)).astype(int)
            x1, y1 = np.ceil(d.max(0)).astype(int)+1
            x, y = np.meshgrid(np.arange(x0, x1)+.4871, np.arange(y0, y1)+.5137)  # nie genau auf einer Kante
            e = [(d[(k+1) % 3, 0]-d[k, 0])*(y-d[k, 1])-(d[(k+1) % 3, 1]-d[k, 1])*(x-d[k, 0]) for k in range(3)]
            drin = ((e[0] > 0) & (e[1] > 0) & (e[2] > 0)) | ((e[0] < 0) & (e[1] < 0) & (e[2] < 0))
            zahl[y0:y1, x0:x1] += drin[:raster+1-y0, :raster+1-x0]
        schlimm = max(schlimm, float((zahl > 1).sum()/max((zahl > 0).sum(), 1)))
    return schlimm


def gleiche_dichte(obj, faktor=1.0):
    """Skaliert jede Insel so, dass eine Welteinheit genau faktor UV-Einheiten ergibt."""
    p, t, ecken = _dreiecke(obj)
    m = obj.data
    insel, nr = _inseln(obj)
    flaeche = np.empty(len(m.loop_triangles), int)
    m.loop_triangles.foreach_get("polygon_index", flaeche)
    a3 = np.linalg.norm(np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]), axis=1)
    d = (t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])
    a2 = np.abs(d[0][:, 0]*d[1][:, 1]-d[0][:, 1]*d[1][:, 0])
    gross = np.bincount(insel[flaeche], a3, nr)
    klein = np.bincount(insel[flaeche], a2, nr)
    s = faktor*np.sqrt(gross/np.maximum(klein, 1e-12))
    uv = np.empty(len(m.loops)*2)
    m.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    poly = np.empty(len(m.loops), int)
    for q in m.polygons:
        poly[q.loop_start:q.loop_start+q.loop_total] = q.index
    uv *= s[insel[poly]][:, None]
    m.uv_layers.active.data.foreach_set("uv", uv.ravel())
    p, t, _ = _dreiecke(obj)
    d = (t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])
    if np.median(d[0][:, 0]*d[1][:, 1]-d[0][:, 1]*d[1][:, 0]) < 0:  # spiegelverkehrte Lage richten
        uv[:, 0] *= -1
        m.uv_layers.active.data.foreach_set("uv", uv.ravel())
    return nr


def packen(objekte, aufloesung=2048, rand=6):
    """Packt alle Inseln mehrerer Objekte ohne Überlappung in eine gemeinsame Fläche von 0 bis 1."""
    _aktiv(objekte)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, margin_method="FRACTION",
                            margin=rand/aufloesung, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
