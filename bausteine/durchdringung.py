"""Findet Teile, die in einer Bewegung ineinander stecken: Hand in Hand, Flamme in Schulter, Oberarm im Brustkorb.

Gerechnet wird am fertigen Netz mit Skelett. Ein Teil ist eine zusammenhängende Insel und heißt nach dem Knochen, der
sie am stärksten führt. Teile müssen geschlossen sein. Geprüft wird jeder Netzpunkt. Kreuzen sich nur zwei lange
Kanten sehr grober Netze, bleibt das unbemerkt.
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

RICHTUNGEN = [Vector(v).normalized() for v in ((.31, .52, .79), (-.83, .22, -.41), (.17, -.91, .33))]


def _inseln(n, kanten):
    nr = np.arange(n)
    while len(kanten):
        klein = np.minimum(nr[kanten[:, 0]], nr[kanten[:, 1]])
        neu = nr.copy()
        np.minimum.at(neu, kanten[:, 0], klein)
        np.minimum.at(neu, kanten[:, 1], klein)
        neu = neu[neu]
        if (neu == nr).all():
            break
        nr = neu
    return nr


def teile(objekt, kleinste=4):
    """Name des Teils → Knochen mit spürbarem Anteil und Inseln als (Punktnummern, Dreiecke)."""
    m = objekt.data
    n = len(m.vertices)
    namen = [g.name for g in objekt.vertex_groups]
    w = np.zeros((n, len(namen)), "f")
    for v in m.vertices:
        for g in v.groups:
            w[v.index, g.group] = g.weight
    kanten = np.empty(len(m.edges)*2, int)
    m.edges.foreach_get("vertices", kanten)
    m.calc_loop_triangles()
    drei = np.empty(len(m.loop_triangles)*3, int)
    m.loop_triangles.foreach_get("vertices", drei)
    drei = drei.reshape(-1, 3)
    nr = _inseln(n, kanten.reshape(-1, 2))
    aus = {}
    for i in np.unique(nr):
        p = np.flatnonzero(nr == i)
        if len(p) < kleinste:
            continue
        summe = w[p].sum(0)
        if not summe.any():
            continue
        platz = np.full(n, -1)
        platz[p] = np.arange(len(p))
        t = aus.setdefault(namen[int(summe.argmax())], {"knochen": set(), "inseln": []})
        t["knochen"] |= {namen[k] for k in np.flatnonzero(summe > .02*len(p))}
        t["inseln"].append((p, platz[drei[nr[drei[:, 0]] == i]]))
    return aus


def _drin(baum, p):
    ort, normale, _, abstand = baum.find_nearest(p)
    if ort is None or (p-ort).dot(normale) >= 0:
        return 0.0
    # Die nächste Fläche allein täuscht an Kanten. Drei Strahlen zählen nach, weil einer genau eine Kante treffen kann.
    stimmen = 0
    for r in RICHTUNGEN:
        treffer, start = 0, p
        for _ in range(64):
            ziel = baum.ray_cast(start, r)[0]
            if ziel is None:
                break
            treffer += 1
            start = ziel+r*1e-6
        stimmen += treffer % 2
    return abstand if stimmen >= 2 else 0.0


def _tiefen(objekt, stuecke, paare):
    o = objekt.evaluated_get(bpy.context.evaluated_depsgraph_get())
    c = np.empty(len(o.data.vertices)*3, "f")
    o.data.vertices.foreach_get("co", c)
    c = c.reshape(-1, 3)
    lage = {n: [(c[p], d) for p, d in t["inseln"]] for n, t in stuecke.items()}
    ecke = {n: (np.min([p.min(0) for p, _ in t], 0), np.max([p.max(0) for p, _ in t], 0)) for n, t in lage.items()}
    baum, aus = {}, {}
    for a, b in paare:
        if (np.maximum(ecke[a][0], ecke[b][0]) > np.minimum(ecke[a][1], ecke[b][1])).any():
            continue
        tief = 0.0
        for i, (q, drei) in enumerate(lage[b]):
            if (b, i) not in baum:
                baum[b, i] = BVHTree.FromPolygons(q.tolist(), drei.tolist())
            for p, _ in lage[a]:
                for v in p[((p >= q.min(0)) & (p <= q.max(0))).all(1)]:
                    tief = max(tief, _drin(baum[b, i], Vector(v.tolist())))
        if tief:
            aus[a, b] = tief
    return aus


def in_bewegung(ruestung, objekt, clips=None, schritt=1, grenze=.004, ausser=(), gelenke=False):
    """Tiefe je Clip und Paar, zusätzlich zu dem, was schon in Ruhe ineinander steckt. Größte zuerst.

    Direkt verbundene starre Teile wie Ober- und Unterarm zählen nicht, ein Gelenk steckt immer etwas ineinander.
    Weich gebundene Teile zählen, ihre Gelenke bei Bedarf über ausser ausnehmen. ausser: Paare von Namensanfängen,
    die egal sind, zum Beispiel [("flamme", "flamme")]. grenze in Metern.

    gelenke=True misst auch direkt verbundene starre Teile. Vor der Abnahme einmal so laufen lassen und die
    Gelenke ansehen: Ohne den Schalter sagt das Ergebnis nichts über Knie, Ellbogen und Knöchel.
    """
    stuecke = teile(objekt)
    eltern = {b.name: b.parent.name if b.parent else None for b in ruestung.data.bones}

    def egal(a, b):
        weich = len(stuecke[a]["knochen"]) > 1 or len(stuecke[b]["knochen"]) > 1
        if not gelenke and not weich and (eltern.get(a) == b or eltern.get(b) == a):
            return True
        return any((a.startswith(x) and b.startswith(y)) or (a.startswith(y) and b.startswith(x)) for x, y in ausser)
    paare = [(a, b) for a in stuecke for b in stuecke if a != b and not egal(a, b)]
    szene, daten = bpy.context.scene, ruestung.animation_data_create()
    vorher = daten.action, ruestung.data.pose_position, szene.frame_current
    ruestung.data.pose_position = "REST"
    bpy.context.view_layer.update()
    ruhe = _tiefen(objekt, stuecke, paare)
    ruestung.data.pose_position = "POSE"
    aus = []
    for clip in clips or [a.name for a in bpy.data.actions]:
        act = daten.action = bpy.data.actions[clip]
        if act.slots:
            daten.action_slot = act.slots[0]
        funde = {}
        for bild in range(int(act.frame_range[0]), int(act.frame_range[1])+1, schritt):
            szene.frame_set(bild)
            for paar, tief in _tiefen(objekt, stuecke, paare).items():
                if tief-ruhe.get(paar, 0) > grenze:
                    funde.setdefault(paar, []).append((tief-ruhe.get(paar, 0), bild))
        for (a, b), werte in funde.items():
            tief, bild = max(werte)
            aus.append({"clip": clip, "teil": a, "steckt_in": b, "tiefe": round(float(tief), 5), "bild": bild,
                        "bilder": [x for _, x in werte]})
    daten.action, ruestung.data.pose_position = vorher[0], vorher[1]
    szene.frame_set(vorher[2])
    return sorted(aus, key=lambda f: -f["tiefe"])
