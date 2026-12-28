"""Skelett aus Messpunkten, Gewichte aus der Form und starre Mitnahme von Platten."""
import numpy as np


def armatur(name, knochen, skala=1.0):
    """knochen: Liste aus (Name, Eltern oder None, Kopf, Ende, Auf-Richtung). Maße werden mit skala multipliziert."""
    import bpy
    from mathutils import Vector
    d = bpy.data.armatures.new(name)
    o = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    for n, eltern, kopf, ende, auf in knochen:
        b = d.edit_bones.new(n)
        b.head, b.tail = Vector(np.asarray(kopf, float)*skala), Vector(np.asarray(ende, float)*skala)
        b.align_roll(Vector(auf))
        if eltern:
            b.parent = d.edit_bones[eltern]
            b.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for p in o.pose.bones:
        p.rotation_mode = "QUATERNION"
    return o


def weich(x):
    x = np.clip(x, 0, 1)
    return x*x*(3-2*x)


def kette(wert, grenzen, namen, blende):
    """Gewichte entlang einer Achse. grenzen trennen die Knochen, blende ist die halbe Übergangsbreite je Grenze."""
    wert = np.asarray(wert, float)
    blende = np.broadcast_to(blende, len(grenzen))
    rest, aus = np.ones_like(wert), {}
    for g, b, n in zip(grenzen, blende, namen[:-1]):
        weiter = weich((wert-g+b)/(2*b))
        aus[n] = rest*(1-weiter)
        rest = rest*weiter
    aus[namen[-1]] = rest
    return aus


def mischen(teile):
    """teile: Liste aus (Anteil je Punkt, Gewichte). Ergebnis ist eine Tabelle Punkt x Knochen mit den Namen."""
    namen = list(dict.fromkeys(n for _, g in teile for n in g))
    w = np.zeros((len(np.atleast_1d(teile[0][0])), len(namen)))
    for anteil, g in teile:
        for n, v in g.items():
            w[:, namen.index(n)] += anteil*v
    return w, namen


def glaetten(obj, w, runden=6, staerke=.5, fest=None):
    """Glättet Gewichte über die Kanten des Netzes, damit Schulter und Hüfte sauber falten."""
    e = np.empty(len(obj.data.edges)*2, int)
    obj.data.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    grad = np.bincount(e.ravel(), minlength=len(w)).astype(float)
    for _ in range(runden):
        s = np.zeros_like(w)
        np.add.at(s, e[:, 0], w[e[:, 1]])
        np.add.at(s, e[:, 1], w[e[:, 0]])
        neu = w*(1-staerke)+staerke*s/np.maximum(grad, 1)[:, None]
        w = neu if fest is None else np.where(fest[:, None], w, neu)
    return w


def zuweisen(obj, w, namen, hoechstens=4):
    """Begrenzt auf vier Einflüsse, normiert und schreibt die Vertexgruppen."""
    w = np.maximum(w, 0)
    if w.shape[1] > hoechstens:
        w = w.copy()
        np.put_along_axis(w, np.argsort(w, 1, kind="stable")[:, :-hoechstens], 0, 1)
    w = np.where(w < .01, 0, w)
    w = w/w.sum(1, keepdims=True)
    obj.vertex_groups.clear()
    for i, n in enumerate(namen):
        gr = obj.vertex_groups.new(name=n)
        for j in np.nonzero(w[:, i])[0]:
            gr.add([int(j)], float(w[j, i]), "REPLACE")
    return w


def uebertragen(quelle, ziele, w, nachbarn=8):
    """Überträgt Gewichte von der Haut auf andere Punkte, weich gemittelt über die nächsten Nachbarn."""
    from mathutils.kdtree import KDTree
    k = KDTree(len(quelle))
    for i, p in enumerate(quelle):
        k.insert(p, i)
    k.balance()
    aus = np.zeros((len(ziele), w.shape[1]))
    for j, p in enumerate(ziele):
        treffer = k.find_n(p, nachbarn)
        g = np.array([1/(d+1e-3) for _, _, d in treffer])
        aus[j] = (g[:, None]*w[[i for _, i, _ in treffer]]).sum(0)/g.sum()
    return aus


def punkte(obj):
    c = np.empty(len(obj.data.vertices)*3)
    obj.data.vertices.foreach_get("co", c)
    return c.reshape(-1, 3)


def starr_je_teil(obj, quelle, w):
    """Jedes lose Teil (Merkmal "teil") übernimmt die Gewichte des Hautpunkts unter seiner Mitte und bleibt starr."""
    c = punkte(obj)
    t = np.empty(len(c), np.int32)
    obj.data.attributes["teil"].data.foreach_get("value", t)
    anzahl = t.max()+1
    mitte = np.stack([np.bincount(t, c[:, i], anzahl)/np.bincount(t, minlength=anzahl) for i in range(3)], 1)
    return uebertragen(quelle, mitte, w)[t], mitte, t


def verbinden(objekte, ruestung, name, skala=1.0):
    """Fügt alle Teile zu einem Netz mit einem Armature-Modifier zusammen."""
    import bpy
    for o in objekte:
        c = punkte(o)*skala
        o.data.vertices.foreach_set("co", c.ravel())
        for a in [a.name for a in o.data.attributes if a.name in ("kante", "laenge", "teil", "wurzel", "maske", "region")]:
            o.data.attributes.remove(o.data.attributes[a])
    bpy.ops.object.select_all(action="DESELECT")
    for o in objekte:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objekte[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    o.parent = ruestung
    m = o.modifiers.new("Skelett", "ARMATURE")
    m.object = ruestung
    return o
