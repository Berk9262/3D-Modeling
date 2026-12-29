"""Misst Gewichte, Clips, Verformung und Bodenkontakt am GLB-Export. Aufruf über figur_pruefung.py."""
import re

from glb_reader import components, compose, de, finding, grade, number, skin, weld

try:
    import numpy as np
except ImportError:  # Import bleibt möglich, figur_pruefung.py meldet das Fehlen.
    np = None

# (Hinweis, Problem). Startwerte mit Begründung in docs/figurpruefung.md. Längen als Anteil der Figurhöhe.
LIMITS = {
    "rig_unweighted": (0, 0), "rig_weight_sum": (0.01, 0.05), "rig_tiny": (0.1, None), "rig_outside": (0.03, 0.15),
    "clip_loop": (0.002, 0.01), "clip_seam": (1.5, 3.0), "clip_dead": (0.002, None),
    "deform_stretch_p99": (1.6, 2.5), "deform_stretch_p999": (3.0, 5.0), "deform_volume": (0.08, 0.2),
    "deform_flipped": (0.005, 0.02), "deform_crack": (0.001, 0.005), "stress_stretch_p95": (2.0, 3.0),
    "deform_spike": (0.01, 0.08), "rig_follow": (0.01, 0.02), "clip_pace": (0.1, 0.25),
    "foot_slide": (0.02, 0.05), "foot_sink": (0.01, 0.03), "foot_float": (0.01, 0.03), "foot_move": (0.05, 0.01),
    "foot_backwards": (0.02, 0.05),
}
FOOT = re.compile(r"foot|feet|paw|fu(ß|ss)|pfote|tatze|toe|zeh|hoof|huf(?!t)|leg.*tip|bein.*spitze", re.I)
WALK = re.compile(r"walk|(?<![bgt])run|trot|gallop|sprint|sneak|crawl|march|lauf|geh|renn|trab|galopp|schleich|"
                  r"kriech|schritt", re.I)
STAND = re.compile(r"idle|breath|atm|ruhe|(?<!auf)steh|stand(?!.?up)", re.I)
BACK = re.compile(r"back(?!e|flip|up)|r(ü|ue)ckw|zur(ü|ue)ck|retreat|reverse|moonwalk", re.I)
LEG = re.compile(FOOT.pattern+r"|leg(?!end)|(?<!schlüssel)(?<!schluessel)(?<!nasen)(?<!elfen)bein|thigh|shin|calf|knee|"
                 r"ankle|schenkel|knie|wade|kn(ö|oe)chel", re.I)
# Steuerknochen ohne Punkte sind üblich. Die Haut folgt dann den eigentlichen Knochen.
CONTROL = re.compile(r"(?<![a-z])(ik|fk|mch|org|ctl|pole?|target|ziel|roll|anchor|anker)(?![a-z])|control|ctrl|steuer|"
                     r"hilfs|helper|socket|(?-i:[a-z][IF]K(?![a-z]))", re.I)
LOOP = re.compile(WALK.pattern+r"|idle|loop|cycle|zyklus|breath|atm|ruhe|(?<!auf)steh|fly|flug|flieg|flap|swim|"
                  r"schwimm|hover|schweb", re.I)
BODY_FRAMES, FOOT_FRAMES = 25, 121
SHORT_EDGE = 0.002  # Kürzere Kanten verfälschen das Verhältnis, Anteil der Figurhöhe.
SPIKE = 5  # Ab dieser Dehnung zählt eine Kante als Zacke, wenn sie auch sichtbar länger wird.
LOOSE = 0.05  # Gelenke, deren Punkte alle weniger Gewicht tragen, bewegen die Haut nicht.


class Body:
    """Alle Netzteile gemeinsam, mit Bindepose, Kanten und Hüllen."""

    def __init__(self, glb):
        self.glb, parts = glb, glb.parts
        width = max(p.joints.shape[1] for p in parts)
        pad = lambda a, value: np.pad(a, ((0, 0), (0, width-a.shape[1])), constant_values=value)
        start = np.cumsum([0]+[len(p.pos) for p in parts])
        joints = np.concatenate([pad(p.joints, 0) for p in parts])
        weights = np.concatenate([pad(p.weights, 0.0) for p in parts])
        self.part_of = np.repeat(np.arange(len(parts)), np.diff(start))
        tri = np.concatenate([p.tri+s for p, s in zip(parts, start)])
        local = np.concatenate([p.pos for p in parts])
        state = glb.slot_matrices(glb.world())[0]
        rest = np.concatenate([p.world for p in parts])
        # Bindepose: gemeinsame Matrix je Teil. Sie gilt auch, wenn die Datei eine andere Pose speichert.
        used = [np.bincount(p.joints.ravel(), p.weights.ravel()).argmax() for p in parts]
        self.base = state[used]
        base = self.base[self.part_of]
        bind = np.einsum("vij,vj->vi", base[:, :, :3], local)+base[:, :, 3]
        self.height = max(float(np.ptp(rest[:, 1])), 1e-9)
        self.floor = float(rest[:, 1].min())
        self.posed = float(np.linalg.norm(rest-bind, axis=1).max())/self.height
        size = max(float(np.ptp(bind, axis=0).max()), 1e-9)
        meshes = np.array([p.node for p in parts])[self.part_of]
        welded = weld(np.column_stack([meshes, np.round(bind/size*1e5)]))
        first = np.unique(welded, return_index=True)[1]
        # Doppelte Punkte an UV-Nähten zählen einmal. Abweichende Gewichte dort öffnen Risse.
        dense = np.argsort(np.where(weights > 1e-4, -joints, 1), axis=1, kind="stable")
        key = np.where(np.take_along_axis(weights, dense, 1) > 1e-4,
                       np.take_along_axis(joints, dense, 1)+np.round(np.take_along_axis(weights, dense, 1), 2)/2, -1)
        torn = np.flatnonzero(np.abs(key-key[first[welded]]).max(axis=1) > 0.006)
        self.torn = torn
        self.torn_base = welded[torn]
        self.joints, self.weights, self.local, self.bind = joints[first], weights[first], local[first], bind[first]
        self.owner = self.part_of[first]
        self.all = joints, weights, local
        tri = welded[tri]
        self.tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])]
        if not len(self.tri):
            raise ValueError("Die Figur enthält nur entartete Dreiecke.")
        sides = np.sort(np.concatenate([self.tri[:, [0, 1]], self.tri[:, [1, 2]], self.tri[:, [2, 0]]]), axis=1)
        code, uses = np.unique(sides[:, 0]*len(first)+sides[:, 1], return_counts=True)
        self.edges = np.stack([code//len(first), code % len(first)], axis=1)
        self.length = np.linalg.norm(self.bind[self.edges[:, 0]]-self.bind[self.edges[:, 1]], axis=1)
        self.degree = np.bincount(self.edges.ravel(), minlength=len(first))
        self.long = self.length > min(SHORT_EDGE*self.height, float(np.median(self.length))/4)
        self.main = self.joints[np.arange(len(first)), self.weights.argmax(axis=1)]
        shell = components(len(first), self.edges[:, 0], self.edges[:, 1])
        self.shell = shell[self.tri[:, 0]]
        total = np.bincount(shell[self.edges[:, 0]], minlength=shell.max()+1)
        rim = np.bincount(shell[self.edges[:, 0]], uses != 2, minlength=shell.max()+1)
        self.closed = rim <= 0.02*np.maximum(total, 1)
        cross = lambda p: np.cross(p[self.tri[:, 1]]-p[self.tri[:, 0]], p[self.tri[:, 2]]-p[self.tri[:, 0]])
        # Normalen im Netzraum, damit die gemischten Matrizen sie direkt drehen. Spiegelungen kehren sie um.
        mirror = np.sign(np.linalg.det(self.base[:, :, :3]))
        self.normal = cross(self.local)*mirror[self.owner[self.tri[:, 0]], None]
        self.area = np.linalg.norm(cross(self.bind), axis=1)/2
        self.volume = self.volumes(self.bind)

    def volumes(self, points):
        """Volumen je zusammenhängender Hülle, bezogen auf ihren Mittelpunkt."""
        count = len(self.closed)
        p = points[self.tri]
        middle = p.mean(axis=1)
        faces = np.maximum(np.bincount(self.shell, minlength=count), 1)
        center = np.stack([np.bincount(self.shell, middle[:, k], count)/faces for k in range(3)], axis=1)
        p = p-center[self.shell][:, None]
        return np.bincount(self.shell, (np.cross(p[:, 0], p[:, 1])*p[:, 2]).sum(axis=1)/6, count)

    def slot(self, vertex):
        return self.glb.slot_name(int(self.main[vertex]))

    def share(self, under):
        """Gewicht je Punkt auf allen Slots, die under auswählt."""
        return sum(self.weights[:, k]*under[self.joints[:, k]] for k in range(self.joints.shape[1]))

    def spikes(self, now, rest):
        """Stark gedehnte Kanten, die dabei sichtbar länger werden. Winzige Kanten allein zählen nicht."""
        return (now > SPIKE*rest) & (now-rest > LIMITS["deform_spike"][0]*self.height)

    def pulled(self, edges):
        """Anzahl der Punkte, die allein herausstehen. An einer Gewichtsgrenze ist es nur ein Teil ihrer Kanten."""
        hits = np.bincount(edges.ravel(), minlength=len(self.degree))
        return int(((hits >= 3) & (2*hits >= self.degree)).sum())


def subtree(glb, slots):
    """under[k, j] ist wahr, wenn Slot k zum Gelenk von Slot j gehört oder darunter hängt."""
    ancestors = []
    for node in glb.slots:
        chain = set()
        while node >= 0:
            chain.add(node)
            node = glb.parent[node]
        ancestors.append(chain)
    return np.array([[glb.slots[j] in chain for j in slots] for chain in ancestors])


def turn(axis, degrees):
    half = np.radians(degrees)/2
    q = np.zeros(4)
    q[axis], q[3] = np.sin(half), np.cos(half)
    return compose(np.zeros(3), q, np.ones(3))


def check_weights(glb, body):
    """Gewichte, ungenutzte Gelenke und Gelenke außerhalb der Figur."""
    rows, joints = [], []
    for part in glb.parts:
        if part.raw_weights is None:
            continue
        raw, total = part.raw_weights, part.raw_weights.sum(axis=1)
        used = raw > 0
        loaded = total > 1e-6
        rows.append(dict(mesh=part.label, vertices=len(raw), unweighted=int((~loaded).sum()),
                         weight_sum_error=float(np.abs(total[loaded]-1).max(initial=0)),
                         influences_max=int(used.sum(axis=1).max()), over_four=int((used.sum(axis=1) > 4).sum()),
                         tiny=float((used & (raw < 0.01)).any(axis=1).mean()),
                         single=float((used.sum(axis=1) == 1).mean())))
    load = np.bincount(np.array(glb.slots)[body.joints.ravel()], body.weights.ravel(), len(glb.names))
    seen = set()  # Mehrere Skins dürfen dasselbe Skelett verwenden.
    corner = body.bind[body.tri]
    for number, table in enumerate(glb.skin_slots):
        parts = [i for i, p in enumerate(glb.parts) if p.skin == number]
        if not parts:
            continue
        base = np.vstack([body.base[parts[0]], (0, 0, 0, 1)])
        for slot in table:
            if glb.slots[slot] in seen:
                continue
            seen.add(glb.slots[slot])
            frame = base @ np.linalg.pinv(glb.inverse[slot])
            head = frame[:3, 3]
            distance = float(np.sqrt(((body.bind-head)**2).sum(axis=1).min()))/body.height
            # Umlaufzahl: rund 1 im Körper, 0 außerhalb.
            a, b, c = np.moveaxis(corner-head, 1, 0)
            la, lb, lc = (np.maximum(np.linalg.norm(v, axis=1), 1e-12) for v in (a, b, c))
            winding = np.arctan2((np.cross(a, b)*c).sum(axis=1), la*lb*lc+(a*b).sum(axis=1)*lc
                                 + (b*c).sum(axis=1)*la+(c*a).sum(axis=1)*lb).sum()/(2*np.pi)
            joints.append(dict(name=glb.slot_name(slot), slot=int(slot), frame=frame,
                               load=float(load[glb.slots[slot]]), head_m=head.tolist(),
                               inside=bool(abs(winding) > 0.5), distance=distance))
    under = subtree(glb, [j["slot"] for j in joints])
    for column, joint in enumerate(joints):
        joint["reach"] = float(body.share(under[:, column]).max())
    return rows, joints


def nearest(body, spot, count=12):
    away = ((body.bind-spot)**2).sum(axis=1)
    return np.argpartition(away, count)[:count] if len(away) > count else np.arange(len(away))


def idle_joints(glb, body, joints):
    """Gelenke, denen samt Kindgelenken keine Haut folgt, mit der Haut in ihrer Nähe."""
    by_node = {glb.slots[j["slot"]]: j for j in joints}
    found = []
    for node, joint in by_node.items():
        leg = bool(LEG.search(joint["name"]))
        if joint["reach"] > LOOSE or CONTROL.search(joint["name"]) or (joint["distance"] > 0.1 and not leg):
            continue
        up = glb.parent[node]
        while up >= 0 and (up not in by_node or by_node[up]["reach"] <= LOOSE):
            up = glb.parent[up]
        found.append(dict(name=joint["name"], leg=leg, near=nearest(body, joint["frame"][:3, 3]),
                          node=node, back=np.linalg.pinv(joint["frame"]),
                          up=up, up_back=np.linalg.pinv(by_node[up]["frame"]) if up >= 0 else None))
    return found


def lagging(body, idle, world, states):
    """Bewegte Gelenke, hinter denen die nahe Haut zurückbleibt. Weg gegen das nächste Gelenk mit Punkten."""
    result = []
    span = lambda d: float(np.median(np.linalg.norm(d-d[0], axis=2), axis=1).max())/body.height
    note, bad = LIMITS["rig_follow"]
    for joint in idle:
        # Beine ohne Punkte machen einen Clip unbrauchbar. Andere Gelenke können gewollt leer sein.
        limit = note if joint["leg"] or bad is None else bad
        pick = joint["near"]
        spot = np.column_stack([body.bind[pick], np.ones(len(pick))])
        led = np.einsum("tij,vj->tvi", world[:, joint["node"]] @ joint["back"], spot)[..., :3]
        held = 0*led if joint["up"] < 0 else np.einsum("tij,vj->tvi", world[:, joint["up"]] @ joint["up_back"],
                                                       spot)[..., :3]
        if span(led-held) <= limit:
            continue
        mix = sum(body.weights[pick, k, None, None]*states[:, body.joints[pick, k]]
                  for k in range(body.joints.shape[1]))
        skinned = np.einsum("tvij,vj->tvi", mix[..., :3], body.local[pick])+mix[..., 3]
        lag = min(span(led-held), span(led-skinned))
        if lag > limit:
            result.append(dict(joint=joint["name"], leg=joint["leg"], lag=lag, lag_mm=lag*body.height*1000))
    return sorted(result, key=lambda r: -r["lag"])


def deform(body, points, mix, state):
    """Kantenlängen, Volumen und umgeklappte Dreiecke einer Pose gegen die Bindepose."""
    now = np.linalg.norm(points[body.edges[:, 0]]-points[body.edges[:, 1]], axis=1)
    ratio = now[body.long]/body.length[body.long]
    squash, p99, p999 = np.quantile(ratio, (0.01, 0.99, 0.999))
    result = dict(stretch_p99=float(p99), stretch_p999=float(p999), stretch_max=float(ratio.max()),
                  squash_p01=float(squash), worst_edge=int(np.flatnonzero(body.long)[ratio.argmax()]))
    spikes = body.spikes(now, body.length)
    if spikes.any():
        far = int(np.where(spikes, now-body.length, 0).argmax())
        result.update(spikes=spikes, spike=float((now-body.length)[far]/body.height), spike_edge=far,
                      spike_ratio=float(now[far]/max(body.length[far], 1e-9)))
    usable = body.closed & (np.abs(body.volume) > 0)
    if usable.any():
        now, rest = np.abs(body.volumes(points)[usable]), np.abs(body.volume[usable])
        result["volume_ratio"] = float(now.sum()/rest.sum())
        big = rest > 0.05*rest.sum()
        local = np.where(big, np.abs(now/rest-1), 0)
        result["volume_shell"] = int(np.flatnonzero(usable)[local.argmax()])
        result["volume_shell_change"] = float(local.max())
    turned = (mix[body.tri].mean(axis=1) @ body.normal[:, :, None])[:, :, 0]
    now = np.cross(points[body.tri[:, 1]]-points[body.tri[:, 0]], points[body.tri[:, 2]]-points[body.tri[:, 0]])
    flipped = ((now*turned).sum(axis=1) < 0) & (body.area > 1e-6*body.area.max())
    result["flipped"] = float(body.area[flipped].sum()/body.area.sum())
    if flipped.any():
        result["flipped_bone"] = int(np.bincount(body.main[body.tri[flipped, 0]], body.area[flipped]).argmax())
    if len(body.torn):
        joints, weights, local = (a[body.torn] for a in body.all)
        apart = np.linalg.norm(skin(state, joints, weights, local)[0]-points[body.torn_base], axis=1)
        result["crack"], result["crack_vertex"] = float(apart.max()/body.height), int(body.torn_base[apart.argmax()])
    return result


def find_feet(glb, body, names, joints):
    """Punkte je Fuß und Fußgelenke ohne Punkte. Der oberste passende Knochen einer Kette steht für den Fuß."""
    slots = [int(s) for table in glb.skin_slots for s in table] or list(range(len(glb.slots)))
    if names:
        known = {glb.slot_name(s): s for s in slots}
        unknown = [n for n in names if n not in known]
        if unknown:
            raise ValueError(f"Fußgelenk nicht gefunden: {', '.join(unknown)}. "
                             f"Vorhanden: {', '.join(sorted(known))}")
        chosen = [known[n] for n in names]
    else:
        hits = {glb.slots[s]: s for s in slots if FOOT.search(glb.slot_name(s))}
        chosen = []
        for node, slot in hits.items():
            up = glb.parent[node]
            while up >= 0 and up not in hits:
                up = glb.parent[up]
            if up < 0:
                chosen.append(slot)
    if not chosen:
        return {}, []
    under, feet, bare = subtree(glb, chosen), {}, []
    for column, slot in enumerate(chosen):
        share = body.share(under[:, column])
        if share.max() > LOOSE:
            feet[glb.slot_name(slot)] = np.flatnonzero(share >= (0.5 if share.max() >= 0.5 else share.max()/2))
        else:
            bare.append(slot)
    if not names:
        # Neben dem eigentlichen Fußknochen dürfen Steuerknochen mit ähnlichem Namen stehen.
        known = np.concatenate([*feet.values(), np.zeros(0, int)])
        heads = {glb.slots[j["slot"]]: j["frame"][:3, 3] for j in joints}
        bare = [s for s in bare if not CONTROL.search(glb.slot_name(s)) and glb.slots[s] in heads
                and np.isin(nearest(body, heads[glb.slots[s]]), known).mean() < 0.5]
    return feet, [glb.slot_name(s) for s in bare]


def ground_contact(body, tracks, times, speed, root, ground, tolerance):
    """Fußhöhe, Standphasen und Rutschen gegen eine gleichmäßige Fortbewegung in der Ebene.

    speed ist der verlangte Vorschub oder None, root das Tempo der Eigenbewegung in X und Z.
    """
    dt, height = np.diff(times), body.height
    rows, steps = {}, []
    for name, points in tracks.items():
        low = points[:, :, 1].min(axis=1)
        level = float(low.min())
        # Weg des Fußes gegen die Figur. Eine Eigenbewegung des ganzen Körpers zählt nicht als Schritt.
        path = points.mean(axis=1)-np.outer(times-times[0], (root[0], 0, root[1]))
        rows[name] = dict(range=float(np.linalg.norm(np.ptp(path, axis=0))/height),
                          lowest_mm=(level-ground)*1000, lowest_s=float(times[low.argmin()]),
                          highest_mm=(float(low.max())-ground)*1000, contact_share=0.0)
        rows[name]["touches"] = abs(level-ground) <= 0.1*height
        if not rows[name]["touches"]:
            continue
        down = low <= level+tolerance*height
        rows[name]["contact_share"] = float(down.mean())
        contact = down[:-1] & down[1:]
        # Aufsetzen und Abheben gehören nicht zur Standphase. Dort bewegt sich der Fuß schon senkrecht.
        moving = np.abs(np.diff(low)) > 0.25*tolerance*height
        edge = ~np.append(contact[1:], False) | ~np.append(False, contact[:-1])
        for k in np.flatnonzero(contact & ~(edge & moving)):
            sole = points[k, :, 1] <= low[k]+tolerance*height
            move = np.median(points[k+1, sole]-points[k, sole], axis=0)/dt[k]
            steps.append((name, k, move[0], move[2]))
    if not steps:
        return rows, None
    flow = np.median([s[2:] for s in steps], axis=0)
    # Bewegt sich die Figur selbst, steht der Fuß in der Welt still. Kleine Drift am Ort zählt nicht dazu.
    carried = bool(root.any() and 1.2*np.linalg.norm(root) >= np.linalg.norm(flow))
    expected = np.zeros(2) if carried else flow if speed is None else np.array([0.0, -speed])
    forward = root if carried else -flow
    for name in {s[0] for s in steps}:
        chosen = [(k, np.array([x, z])-expected) for n, k, x, z in steps if n == name]
        drift, worst, path = np.zeros(2), (0.0, 0), [np.zeros(2)]
        for position, (k, slip) in enumerate(chosen):
            if position and chosen[position-1][0] != k-1:
                drift, path = np.zeros(2), [np.zeros(2)]
            drift = drift+slip*dt[k]
            far = max(np.linalg.norm(drift-p) for p in path)
            path.append(drift)
            worst = max(worst, (float(far), int(k+1)))
        speeds = [np.linalg.norm(slip) for _, slip in chosen]
        rows[name].update(slide_mm=worst[0]*1000, slide=worst[0]/height, slide_s=float(times[worst[1]]),
                          slip_m_s=float(np.quantile(speeds, 0.95)))
    return rows, dict(speed_m_s=float(forward[1]), side_m_s=float(forward[0]), target_m_s=speed, own_motion=carried)


def check_clip(glb, body, clip, feet, idle, options):
    """Zeitbereich, Schleife, Verformung und Bodenkontakt eines Clips."""
    length = clip.end-clip.start
    profile = options.get("motion_profile")
    row = dict(name=clip.name, seconds=length, start_s=clip.start, fps=clip.fps, channels=len(clip.channels))
    if length <= 0:
        row["poses"] = 1
        return row
    count = int(np.clip(round(length*clip.fps)+1, 5, FOOT_FRAMES))
    times = np.linspace(clip.start, clip.end, count)
    world = glb.world(clip.sample(times), count)
    states = glb.slot_matrices(world)
    pose = lambda k, pick=slice(None): skin(states[k], body.joints[pick], body.weights[pick], body.local[pick])
    ends = [pose(k)[0] for k in (0, 1, count-2, count-1)]
    # Marker folgen starr je einem Gelenk und zeigen Weg und Tempo über alle Bilder.
    used = np.unique(body.main)
    mass = np.maximum(np.bincount(body.main, minlength=len(glb.slots)), 1)
    middle = np.stack([np.bincount(body.main, body.local[:, k], len(glb.slots))/mass for k in range(3)], axis=1)
    marks = np.einsum("tsij,sj->tsi", states[:, used][..., :3], middle[used])+states[:, used][..., 3]
    travel = np.median(ends[3]-ends[0], axis=0)*(1, 0, 1)
    row["root_motion_m"] = float(np.linalg.norm(travel)) if np.linalg.norm(travel) > 0.05*body.height else 0.0
    offset = ends[0]-ends[3]+(travel if row["root_motion_m"] else 0)
    gap = np.linalg.norm(offset, axis=1)
    # Ein Abstand von genau einem Bildschritt heißt: Das letzte Bild fehlt nur im Export.
    last, first = ends[3]-ends[2], ends[1]-ends[0]
    blend = ((offset-last)*(first-last)).sum(axis=1)/np.maximum(((first-last)**2).sum(axis=1), 1e-18)
    step = last+np.clip(blend, 0, 1)[:, None]*(first-last)
    one_step = np.linalg.norm(offset-step) < 0.5*np.linalg.norm(offset)
    velocity = np.diff(marks, axis=0)/np.diff(times)[:, None, None]
    fastest = float(np.linalg.norm(velocity, axis=2).max())
    change = np.linalg.norm(np.diff(velocity, axis=0), axis=2)
    seam = np.linalg.norm(velocity[0]-velocity[-1], axis=1)
    # Je Gelenk gilt sein eigener größter Tempowechsel. Harte Fußaufsetzer im Clip heben die Untergrenze.
    usual = np.maximum(change.max(axis=0, initial=0), max(0.4*change.max(initial=0), 0.05*fastest, 1e-9))
    jump = int((seam/usual).argmax())
    row.update(poses=count, loop_gap=float(gap.max()/body.height), loop_gap_mm=float(gap.max()*1000),
               loop_bone=body.slot(int(gap.argmax())), loop_one_frame=bool(one_step),
               seam_jump_m_s=float(seam[jump]), seam_ratio=float(seam[jump]/usual[jump]),
               seam_bone=glb.slot_name(int(used[jump])),
               loop=clip.name in options["loops"] if options["loops"] is not None else bool(LOOP.search(clip.name)),
               walk=bool(WALK.search(clip.name)), stand=bool(STAND.search(clip.name)),
               lagging=lagging(body, idle, world, states))
    if profile:
        row["loop"] = profile["loop"]
        row["walk"] = profile["locomotion_type"] in ("walk", "run", "crawl")
        row["stand"] = profile["locomotion_type"] == "idle"
    row["speed_given"] = options["speeds"].get(clip.name, options["speeds"].get(None) if row["walk"] else None)
    worst, motion, spikes = {}, 0.0, np.zeros(len(body.edges), bool)
    for k in np.unique(np.linspace(0, count-1, min(count, BODY_FRAMES)).round().astype(int)):
        points, mix = pose(k)
        one = deform(body, points, mix, states[k])
        when = float(times[k])
        motion = max(motion, float(np.linalg.norm(points-ends[0], axis=1).max()/body.height))
        spikes |= one.get("spikes", False)
        for key, sign in (("stretch_p99", 1), ("stretch_p999", 1), ("stretch_max", 1), ("squash_p01", -1),
                          ("spike", 1), ("flipped", 1), ("crack", 1), ("volume_shell_change", 1), ("volume_ratio", 0)):
            if key not in one:
                continue
            score = abs(one[key]-1) if sign == 0 else sign*one[key]
            if key not in worst or score > worst[key][0]:
                worst[key] = (score, one, when)
    row["motion"] = motion
    for key, (_, one, when) in worst.items():
        row[key], row[key+"_s"] = one[key], when
    edge = body.edges[worst["stretch_max"][1]["worst_edge"]]
    row["stretch_bones"] = sorted({body.slot(v) for v in edge})
    row["stretch_mesh"] = glb.parts[body.owner[edge[0]]].label
    if spikes.any():
        far = worst["spike"][1]
        edge = body.edges[far["spike_edge"]]
        row.update(spike_edges=int(spikes.sum()), spike_points=body.pulled(body.edges[spikes]),
                   spike_ratio=far["spike_ratio"], spike_bones=sorted({body.slot(v) for v in edge}),
                   spike_mesh=glb.parts[body.owner[edge[0]]].label)
    if row["flipped"]:
        row["flipped_bone"] = glb.slot_name(worst["flipped"][1]["flipped_bone"])
    if row.get("crack"):
        row["crack_bone"] = body.slot(worst["crack"][1]["crack_vertex"])
    if "volume_ratio" in worst:
        shell = worst["volume_shell_change"][1]["volume_shell"]
        row["volume_mesh"] = glb.parts[body.owner[body.tri[(body.shell == shell).argmax(), 0]]].label
    if feet:
        tracks = {name: np.stack([pose(k, pick)[0] for k in range(count)]) for name, pick in feet.items()}
        speed = 0.0 if row["stand"] and not row["walk"] and row["speed_given"] is None else row["speed_given"]
        root = (travel/length)[[0, 2]] if row["root_motion_m"] else np.zeros(2)
        row["feet"], row["travel"] = ground_contact(body, tracks, times, speed, root,
                                                    options["ground"], options["tolerance"])
    return row


def stress(glb, body, joints):
    """Dreht jedes belastete Gelenk einzeln um bis zu ±30 Grad und misst die Kanten im Übergang.

    Kurze Glieder in dicken Körperteilen, etwa eine Wirbelkette, teilen sich eine Biegung.
    Ihr Winkel sinkt deshalb im Verhältnis Gliedlänge zu Abstand der Haut.
    """
    slots = [j["slot"] for j in joints if j["load"] > 0]
    if not slots:
        return []
    under = subtree(glb, slots)
    frames = {j["slot"]: j["frame"] for j in joints}
    linked = {j["slot"]: [] for j in joints}
    by_node = {glb.slots[s]: s for s in frames}
    for slot in frames:
        up = glb.parent[glb.slots[slot]]
        if up in by_node:
            gap = float(np.linalg.norm(frames[slot][:3, 3]-frames[by_node[up]][:3, 3]))
            linked[slot].append(gap)
            linked[by_node[up]].append(gap)
    ends, length = body.edges, np.maximum(body.length, 1e-9)
    rows = []
    for column, slot in enumerate(slots):
        share = body.share(under[:, column])
        a, b = share[ends[:, 0]], share[ends[:, 1]]
        zone = (np.abs(a-b) > 1e-4) | ((a > 1e-4) & (a < 1-1e-4))
        if not zone.any():
            continue  # Alles hängt starr an diesem Gelenk, zum Beispiel an der Wurzel.
        edge, rest, usable = ends[zone], length[zone], body.long[zone]
        own = np.unique(edge)
        place = np.zeros(len(share), np.int64)
        place[own] = np.arange(len(own))
        start, weight, frame = body.bind[own], share[own][:, None], frames[slot]
        back = np.linalg.pinv(frame)
        radius = max(float(np.median(np.linalg.norm(start-frame[:3, 3], axis=1))), 1e-9)
        angle = 30*min(1.0, max(linked[slot], default=radius)/radius)
        worst, spikes, spike = None, np.zeros(len(edge), bool), 0.0
        for axis in range(3):
            for degrees in (-angle, angle):
                move = frame @ turn(axis, degrees) @ back
                moved = start+weight*(start @ move[:3, :3].T+move[:3, 3]-start)
                now = np.linalg.norm(moved[place[edge[:, 0]]]-moved[place[edge[:, 1]]], axis=1)
                out = body.spikes(now, rest)
                spikes |= out
                spike = max(spike, float((now-rest)[out].max(initial=0)/body.height))
                ratio = np.where(usable, now/rest, 0)
                score = float(np.quantile(ratio[usable], 0.95)) if usable.any() else 1.0
                if worst is None or score > worst["stretch_p95"]:
                    worst = dict(joint=glb.slot_name(slot), axis="XYZ"[axis], degrees=degrees, stretch_p95=score,
                                 stretch_max=float(ratio.max()), edges=int(zone.sum()),
                                 mesh=glb.parts[body.owner[edge[ratio.argmax(), 0]]].label)
        rows.append(dict(worst, spike_edges=int(spikes.sum()), spike_points=body.pulled(edge[spikes]), spike=spike,
                         spike_mesh=glb.parts[body.owner[edge[spikes.argmax(), 0]]].label))
    return sorted(rows, key=lambda r: -r["stretch_p95"])


SPIKE_FIX = "Falsch gewichtete Punkte suchen, das fremde Gelenk entfernen und die Gewichte der Nachbarn übernehmen."


def names(items, limit=4):
    items = list(items)
    return ", ".join(items[:limit])+(f" und {len(items)-limit} weitere" if len(items) > limit else "")


def judge_rig(glb, body, rows, joints, stressed, static, lag, bare, named):
    found = []

    def add(code, level, where, text, action="", **values):
        found.append(finding("rig", code, level, where, text, action, **values))
    for row in rows:
        if row["unweighted"]:
            add("rig_unweighted", "problem", row["mesh"],
                f"{row['unweighted']} von {row['vertices']} Punkten ohne Gewicht",
                "Punkte dem nächsten Knochen zuweisen, dann Normalize All und neu exportieren.",
                value=row["unweighted"])
        level = grade(row["weight_sum_error"], LIMITS["rig_weight_sum"])
        if level != "gut":
            add("rig_weight_sum", level, row["mesh"],
                f"Gewichtssumme weicht bis {de(row['weight_sum_error'], 3)} von 1 ab",
                "Normalize All in Blender ausführen.", value=row["weight_sum_error"])
        if row["over_four"]:
            add("rig_influences", "hinweis", row["mesh"],
                f"{row['over_four']} Punkte mit mehr als 4 Knochen (bis {row['influences_max']})",
                "Limit Total auf 4 setzen und danach normalisieren.", value=row["influences_max"])
        if grade(row["tiny"], LIMITS["rig_tiny"]) != "gut":
            add("rig_tiny", "hinweis", row["mesh"],
                f"{de(100*row['tiny'])} % der Punkte tragen Kleinstgewichte unter 0,01",
                "Clean mit Grenze 0,01 ausführen, danach normalisieren.", value=row["tiny"])
    loaded = [j for j in joints if j["load"] > 0]
    outside = [j for j in loaded if not j["inside"]]
    for level in ("problem", "hinweis"):
        chosen = [j for j in outside if grade(j["distance"], LIMITS["rig_outside"]) == level]
        if chosen:
            far = max(j["distance"] for j in chosen)
            add("rig_outside", level, names(j["name"] for j in chosen),
                f"{number(len(chosen), 'Gelenk liegt', 'Gelenke liegen')} außerhalb der Figur, "
                f"bis {de(100*far)} % der Höhe",
                "Gelenk in die Mitte des Körperteils an den Drehpunkt setzen und neu gewichten.", value=far)
    for level in ("problem", "hinweis"):
        chosen = [s for s in stressed if grade(s["stretch_p95"], LIMITS["stress_stretch_p95"]) == level]
        if chosen:
            first = chosen[0]
            add("stress_stretch", level, names(s["joint"] for s in chosen),
                f"Drehung um {abs(first['degrees']):.0f} Grad dehnt Kanten im Übergang auf das "
                f"{de(first['stretch_p95'])}-Fache ({first['joint']}, Achse {first['axis']}, {first['mesh']})",
                "Gewichte über mehrere Kantenreihen auslaufen lassen (Smooth) und Gelenkloops ergänzen.",
                value=first["stretch_p95"])
    for level in ("problem", "hinweis"):
        # Der Drehtest ist strenger als jeder Clip. Eine Gewichtsgrenze zählt erst, wenn ihre Kanten sehr lang werden.
        chosen = [s for s in stressed if level == (
            "problem" if s["spike_points"] else
            "hinweis" if grade(s["spike"], LIMITS["deform_spike"]) == "problem" else "gut")]
        if chosen:
            first = max(chosen, key=lambda s: (s["spike_points"], s["spike"]))
            count = number(first["spike_points"], "einzelnen Punkt", "einzelne Punkte")+" heraus" \
                if first["spike_points"] else number(first["spike_edges"], "Kante", "Kanten")+" als Zacken heraus"
            add("stress_spike", level, names(s["joint"] for s in chosen),
                f"Drehtest zieht {count}, bis {de(1000*first['spike']*body.height)} mm "
                f"({first['joint']}, {first['spike_mesh']})", SPIKE_FIX, value=first["spike"])
    for level in ("problem", "hinweis"):
        chosen = [r for r in lag if level == (grade(r["lag"], LIMITS["rig_follow"]) if r["leg"] else "hinweis")]
        if chosen:
            far = max(chosen, key=lambda r: r["lag"])
            add("rig_follow", level, names(r["joint"] for r in chosen),
                f"{number(len(chosen), 'Gelenk bewegt', 'Gelenke bewegen')} sich in Clip {far['clip']} bis "
                f"{de(far['lag_mm'])} mm, aber die Haut folgt nicht. Es sind keine Punkte zugewiesen",
                ("Das Bein" if far["leg"] else "Den Körperteil")+" diesen Gelenken zuweisen (Weight Paint) und neu "
                "exportieren. Reine Steuerknochen vom Export ausnehmen (Only Deform Bones).", value=far["lag"])
    if bare:
        known = {r["joint"] for r in lag}
        add("foot_empty", "problem" if named else "info" if known.issuperset(bare) else "hinweis", names(bare),
            f"{number(len(bare), 'Fußgelenk', 'Fußgelenke')} ohne Punkte, Bodenkontakt dort nicht geprüft",
            "Fußpunkte zuweisen oder das Gelenk, das den Fuß wirklich bewegt, mit --feet nennen.")
    idle = [j["name"] for j in joints if j["load"] <= 0]
    if idle:
        add("rig_unused", "info", names(idle), f"{len(idle)} von {len(joints)} Gelenken ohne Punkte")
    if static:
        add("rig_static", "hinweis", names(static),
            f"{number(len(static), 'Netzteil hängt', 'Netzteile hängen')} weder am Skelett noch an einem Clip",
            "Mit Gewichten oder Bone-Parent an das Skelett hängen.")
    if joints and not any(f["level"] in ("problem", "hinweis") for f in found):
        add("rig_ok", "gut", number(len(joints), "Gelenk", "Gelenke"), "Gewichte vollständig"
            + (f", im Drehtest 95 % der Übergangskanten höchstens {de(stressed[0]['stretch_p95'])}-fach gedehnt, "
               f"einzelne bis {de(max(s['stretch_max'] for s in stressed))}-fach" if stressed else ""))
    return found


def judge_clip(glb, body, row, options):
    found = []
    where = f"Clip {row['name']}"
    frame = lambda s: f"{de(s, 2)} s (Bild {round(s*row['fps'])} bei {row['fps']:.0f} fps)"

    def add(code, level, text, action="", **values):
        if level != "gut":
            found.append(finding("animation", code, level, where, text, action, **values))
    if row["poses"] < 2 or grade(-row["motion"], (-LIMITS["clip_dead"][0], None)) != "gut":
        add("clip_dead", "hinweis", "Der Clip bewegt die Figur nicht sichtbar",
            "Aktion prüfen: richtige Action aktiv, Schlüsselbilder auf den Deform-Knochen gebacken.",
            value=row.get("motion", 0.0))
        return found
    if row["start_s"] > 0.001:
        add("clip_start", "problem" if row["loop"] else "hinweis",
            f"Erstes Schlüsselbild erst bei {de(row['start_s'], 3)} s, davor steht die Figur still",
            "Aktion auf Bild 0 beginnen lassen und neu exportieren.", value=row["start_s"])
    if row["loop"]:
        level = grade(row["loop_gap"], LIMITS["clip_loop"])
        if level == "problem" and row["loop_one_frame"]:
            level = "hinweis"
        add("clip_loop", level, f"Schleife schließt nicht, Abstand {de(row['loop_gap_mm'])} mm "
            f"({de(100*row['loop_gap'], 2)} % der Höhe) bei {row['loop_bone']}"
            + (", das entspricht einem fehlenden Bild" if row["loop_one_frame"] else ""),
            "Erste Pose als zusätzliches letztes Schlüsselbild anhängen." if row["loop_one_frame"] else
            "Letzte Pose gleich der ersten setzen und die Kurven davor anpassen.", value=row["loop_gap"])
        if level == "gut":
            add("clip_seam", grade(row["seam_ratio"], LIMITS["clip_seam"]),
                f"Tempo springt am Übergang um {de(row['seam_jump_m_s'], 2)} m/s, {de(row['seam_ratio'])}-mal so stark "
                f"wie sonst im Clip ({row['seam_bone']})",
                "Kurven an Anfang und Ende mit gleicher Steigung versehen (Cycles-Modifier vor dem Backen).",
                value=row["seam_ratio"])
    spike = "gut"
    if row.get("spike_edges"):
        spike = "problem" if row["spike_points"] else grade(row["spike"], LIMITS["deform_spike"])
        add("deform_spike", spike,
            (f"{number(row['spike_points'], 'einzelner Punkt wird', 'einzelne Punkte werden')} aus der Haut gezogen, "
             if row["spike_points"] else "")
            + f"{number(row['spike_edges'], 'Kante ragt', 'Kanten ragen')} als Zacken heraus, bis "
            f"{de(1000*row['spike']*body.height)} mm länger und {de(row['spike_ratio'])}-fach gedehnt, bei "
            f"{' und '.join(row['spike_bones'])} ({row['spike_mesh']}), {frame(row['spike_s'])}", SPIKE_FIX,
            value=row["spike"])
    spread, peak = (grade(row[k], LIMITS["deform_"+k]) for k in ("stretch_p99", "stretch_p999"))
    if spike == "problem" or spike == peak:
        peak = "gut"  # Dieselbe Stelle nicht zweimal melden.
    level = "problem" if "problem" in (spread, peak) else "hinweis" if "hinweis" in (spread, peak) else "gut"
    add("deform_stretch", level,
        f"1 % der Kanten über {de(row['stretch_p99'])}-fach gedehnt, einzelne bis {de(row['stretch_max'])}-fach bei "
        f"{' und '.join(row['stretch_bones'])} ({row['stretch_mesh']}), {frame(row['stretch_max_s'])}",
        "Gewichte dort weicher verteilen oder den Winkel im Clip verringern.", value=row["stretch_p999"])
    if "volume_ratio" in row:
        change = max(abs(row["volume_ratio"]-1), row["volume_shell_change"])
        when = row["volume_shell_change_s"] if change == row["volume_shell_change"] else row["volume_ratio_s"]
        add("deform_volume", grade(change, LIMITS["deform_volume"]),
            f"Volumen ändert sich um {de(100*change)} % ({row['volume_mesh']}) bei {frame(when)}",
            "Einknickende Gelenke mit Zusatzloops, Hilfsknochen oder kleineren Winkeln stützen.", value=change)
    add("deform_flipped", grade(row["flipped"], LIMITS["deform_flipped"]),
        f"{de(100*row['flipped'], 2)} % der Oberfläche klappt um"
        + (f", vor allem bei {row['flipped_bone']}, {frame(row['flipped_s'])}" if row["flipped"] else ""),
        "Gewichte am Gelenk glätten und Durchdringung an der Innenseite verringern.", value=row["flipped"])
    if row.get("crack"):
        add("deform_crack", grade(row["crack"], LIMITS["deform_crack"]),
            f"Naht reißt {de(1000*row['crack']*body.height)} mm auf bei {row['crack_bone']}, {frame(row['crack_s'])}",
            "Doppelte Punkte mit Merge by Distance verschweißen oder gleich gewichten.", value=row["crack"])
    feet = row.get("feet") or {}
    touching = {n: f for n, f in feet.items() if f["touches"]}
    given = row["speed_given"]
    grounded = row["walk"] or row["stand"] or given is not None
    walking = row["walk"] or bool(given)
    if feet and grounded and not touching:
        add("foot_float", "problem", f"Kein Fuß erreicht den Boden bei {de(options['ground'], 3)} m",
            "Figur oder Aktion auf den Boden setzen, sonst --ground angeben.")
    if touching:
        low = min(touching, key=lambda n: touching[n]["lowest_mm"])
        depth = -touching[low]["lowest_mm"]/1000/body.height
        level = grade(depth, LIMITS["foot_sink"])
        add("foot_sink", level if grounded or level == "gut" else "hinweis",
            f"{low} sinkt {de(-touching[low]['lowest_mm'])} mm in den Boden, {frame(touching[low]['lowest_s'])}",
            "Fußhöhe in der Standphase auf den Boden setzen und erneut backen.", value=depth)
        high = max(touching, key=lambda n: touching[n]["lowest_mm"])
        if grounded:
            lift = touching[high]["lowest_mm"]/1000/body.height
            add("foot_float", grade(lift, LIMITS["foot_float"]),
                f"{high} bleibt {de(touching[high]['lowest_mm'])} mm über dem Boden",
                "Standphase dieses Fußes bis auf den Boden führen.", value=lift)
        sliding = {n: f for n, f in touching.items() if "slide" in f}
        if sliding and grounded:
            worst = max(sliding, key=lambda n: sliding[n]["slide"])
            level = grade(sliding[worst]["slide"], LIMITS["foot_slide"])
            travel = row["travel"]
            real = f"{de(travel['speed_m_s'], 2)} m/s"
            pace = f"bei {real} Eigenbewegung" if travel["own_motion"] else "ohne Vorschub" if not walking else \
                f"bei {real} geschätztem Vorschub" if given is None else \
                f"bei {de(given, 2)} m/s vorgegebenem Vorschub, die Füße passen zu {real}"
            add("foot_slide", level,
                f"{worst} rutscht {de(sliding[worst]['slide_mm'])} mm in einer Standphase bis "
                f"{frame(sliding[worst]['slide_s'])}, {pace}",
                "Fuß in der Standphase am Boden halten und die Eigenbewegung an die Schrittlänge anpassen."
                if travel["own_motion"] else
                "Fuß in der Standphase gleichmäßig nach hinten führen und das Spieltempo auf den Vorschub abstimmen.",
                value=sliding[worst]["slide"])
            forward = max(abs(travel["speed_m_s"]), 0.02*body.height)
            if walking and given is None and abs(travel["side_m_s"]) > forward:
                add("foot_direction", "hinweis", "Die Füße laufen seitlich statt entlang der Z-Achse",
                    "Blickrichtung prüfen: in Blender nach -Y, in glTF nach +Z.")
            elif walking and not BACK.search(row["name"]) and not (given or 0) < 0:
                add("foot_backwards", grade(-travel["speed_m_s"]/body.height, LIMITS["foot_backwards"]),
                    ("Die Figur bewegt sich" if travel["own_motion"] else "Die Füße schieben die Figur")
                    + f" rückwärts, {de(-travel['speed_m_s'], 2)} m/s nach -Z",
                    "Blickrichtung prüfen (in Blender -Y), sonst den Clip vorwärts abspielen. Bei gewolltem "
                    "Rückwärtsgang den Clip so benennen.", value=-travel["speed_m_s"]/body.height)
            if travel["own_motion"] and given:
                off = abs(travel["speed_m_s"]-given)/abs(given)
                add("clip_pace", grade(off, LIMITS["clip_pace"]),
                    f"Der Clip bewegt sich selbst mit {real} statt {de(given, 2)} m/s",
                    "Weg des Wurzelknochens und Schrittlänge auf das Spieltempo abstimmen.", value=off)
    if feet and walking:
        level = grade(min(f["range"] for f in feet.values()), LIMITS["foot_move"])
        still = {n: f["range"] for n, f in feet.items() if grade(f["range"], LIMITS["foot_move"]) == level}
        add("foot_move", level, f"{names(still)} {'bewegt' if len(still) == 1 else 'bewegen'} sich im Laufclip nur "
            f"{de(1000*max(still.values())*body.height)} mm gegen die Figur",
            "Beine animieren und auf die Deform-Knochen backen. Danach die Gewichte des Beins prüfen.",
            value=min(still.values()))
    if not any(f["level"] in ("problem", "hinweis") for f in found):
        text = (f"{de(row['seconds'], 2)} s, 99 % der Kanten höchstens {de(row['stretch_p99'], 2)}-fach gedehnt, "
                f"einzelne bis {de(row['stretch_max'], 2)}-fach")
        if row["loop"]:
            text += f", Schleife schließt auf {de(row['loop_gap_mm'])} mm"
        if row["root_motion_m"]:
            text += f", bewegt sich selbst {de(row['root_motion_m'], 2)} m weit"
        elif walking and row.get("travel"):
            text += f", Vorschub {de(row['travel']['speed_m_s'], 2)} m/s"
        behind = [r["joint"] for r in row["lagging"]]
        if behind:
            text += f". Nicht als gut gewertet, weil die Haut {names(behind)} nicht folgt (siehe Rig)"
        found.append(finding("animation", "clip_open" if behind else "clip_ok", "info" if behind else "gut", where, text))
    return found


def inspect(glb, feet=None, speeds=None, ground=None, loops=None, tolerance=0.005, motion_profiles=None):
    body = Body(glb)
    rows, joints = check_weights(glb, body)
    animated = {node for clip in glb.clips for node, _ in clip.channels}
    bones = {glb.slots[s] for table in glb.skin_slots for s in table}
    static = []
    for part in glb.parts:
        node, chain = part.node, set()
        while node >= 0:
            chain.add(node)
            node = glb.parent[node]
        if part.skin is None and (bones or animated) and not chain & (bones | animated):
            static.append(part.mesh)
    unknown = [n for n in (*(loops or ()), *filter(None, speeds or ())) if n not in {c.name for c in glb.clips}]
    if unknown:
        raise ValueError(f"Clip nicht gefunden: {', '.join(unknown)}. Vorhanden: {', '.join(c.name for c in glb.clips)}")
    motion_profiles = motion_profiles or {}
    for name in motion_profiles:
        if sum(c.name == name for c in glb.clips) != 1:
            raise ValueError(f"Motion-Brief: Clip {name} fehlt oder ist mehrdeutig")
    options = dict(speeds=speeds or {}, ground=body.floor if ground is None else ground, loops=loops,
                   tolerance=tolerance)
    chosen, bare = find_feet(glb, body, feet, joints)
    stressed = stress(glb, body, joints)
    idle = idle_joints(glb, body, joints)
    clips, per_clip_options = [], []
    for clip in glb.clips:
        opts = options.copy()
        clip_feet = chosen
        if clip.name in motion_profiles:
            profile,_ = motion_profiles[clip.name]
            opts.update(motion_profile=profile, ground=profile["ground_m"])
            mapped_feet = [name for role,name in profile["bone_mapping"].items() if role.startswith("foot")]
            if mapped_feet and profile["anatomical_profile"] != "mechanical":
                clip_feet, missing = find_feet(glb,body,mapped_feet,joints)
                require_names = set(mapped_feet)
                if missing or set(clip_feet) != require_names:
                    raise ValueError(f"{clip.name}: gemappte Fußgelenke ohne Hautgewicht")
        clips.append(check_clip(glb,body,clip,clip_feet,idle,opts))
        per_clip_options.append(opts)
    lag = {}
    for row in clips:
        for item in row.get("lagging", ()):
            if item["joint"] not in lag or item["lag"] > lag[item["joint"]]["lag"]:
                lag[item["joint"]] = dict(item, clip=row["name"])
    lag = sorted(lag.values(), key=lambda r: -r["lag"])
    findings = judge_rig(glb, body, rows, joints, stressed, sorted(set(static)), lag, bare, bool(feet))
    if not joints:
        findings.append(finding("rig", "rig_none", "info", "Figur", "Kein Skin in der GLB, Gewichte nicht geprüft"))
    if ground is None and abs(body.floor) > 0.02*body.height:
        findings.append(finding("rig", "rig_floor", "hinweis", "Ruhelage",
                                f"Tiefster Punkt liegt bei {de(body.floor, 3)} m statt auf dem Boden",
                                "Ursprung zwischen die Füße auf Z = 0 legen und Transformation anwenden.",
                                value=body.floor))
    if body.posed > 0.01:
        findings.append(finding("rig", "rig_posed", "info", "Ruhelage",
                                f"Gespeicherte Knotenpose weicht {de(100*body.posed)} % der Höhe von der Bindepose ab"))
    motion_reports = []
    for clip, row, opts in zip(glb.clips, clips, per_clip_options):
        if clip.name in motion_profiles:
            import animation_profile
            profile, sha = motion_profiles[clip.name]
            row["loop"] = profile["loop"]
            # Classification is explicit rather than inferred from the Action name.
            row["walk"] = profile["locomotion_type"] in ("walk", "run", "crawl")
            row["stand"] = profile["locomotion_type"] == "idle"
            checked, extra = animation_profile.evaluate(glb, body, clip, profile, sha)
            motion_reports.append(checked)
            findings.extend(extra)
        findings.extend(judge_clip(glb, body, row, opts))
    if None in options["speeds"] and not any(row.get("walk") for row in clips):
        findings.append(finding("animation", "speed_unused", "hinweis", "Clips",
                                "--speed blieb ohne Wirkung, kein Clipname deutet auf einen Laufclip",
                                "Clip nennen, zum Beispiel --speed CLIP=0.8."))
    if clips and loops is None and not any(row.get("loop") for row in clips):
        findings.append(finding("animation", "clip_names", "info", "Clips",
                                "Kein Name deutet auf eine Schleife. Schleifenclips mit --loop angeben"))
    if clips and not chosen and not bare:
        findings.append(finding("animation", "foot_none", "hinweis" if any(r.get("walk") for r in clips) else "info",
                                "Füße", "Kein Gelenkname deutet auf einen Fuß, Bodenkontakt nicht geprüft",
                                "Fußgelenke mit --feet nennen und die Prüfung wiederholen."))
    for joint in joints:
        del joint["frame"], joint["slot"]
    return dict(height_m=body.height, floor_m=body.floor, ground_m=options["ground"], rest_offset=body.posed,
                feet=sorted(chosen), skinned=rows, joints=joints, stress=stressed, clips=clips,
                **({"motion_profiles": motion_reports} if motion_profiles else {})), findings
