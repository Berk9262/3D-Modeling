"""Misst UV-Güte am GLB-Export je Textursatz. Aufruf über figur_pruefung.py."""
import math

from glb_reader import components, de, finding, grade, number, quantile, weld

try:
    import numpy as np
except ImportError:  # Import bleibt möglich, figur_pruefung.py meldet das Fehlen.
    np = None

# (Hinweis, Problem). Startwerte mit Begründung in docs/figurpruefung.md.
LIMITS = {
    "uv_overlap": (0.002, 0.01), "uv_stacked": (0.002, 0.01), "uv_stretch_p95": (1.6, 2.5),
    "uv_density_spread": (2.0, 3.5), "uv_coverage": (0.5, 0.25), "uv_outside": (0.0001, 0.01),
    "uv_gap": (1/256, 1/512), "uv_tiny": (0.2, None), "uv_shredded": (8, 3), "uv_folded": (0.002, 0.02),
    "uv_collapsed": (0.0, 0.002), "uv_set_spread": (4.0, None),
}
SUB = 256  # Feinraster je Pixel. Ganzzahlen vermeiden Doppelzählung an Kanten.
GAP_REACH = 8


def fragments(px, grid, keep):
    """Pixelnummer und Dreiecksnummer für jede überdeckte Pixelmitte. px hat Kachelmaß grid."""
    p = np.round(px*SUB).astype(np.int64)
    e1, e2 = p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]
    area = e1[:, 0]*e2[:, 1]-e1[:, 1]*e2[:, 0]
    p[area < 0] = p[area < 0][:, [0, 2, 1]]
    low = -((SUB//2-p.min(axis=1)) // SUB)
    size = np.maximum((p.max(axis=1)-SUB//2) // SUB - low + 1, 0)
    count = size[:, 0]*size[:, 1]
    count[(area == 0) | ~keep] = 0
    pixels, owners = [], []
    ends = np.cumsum(count)
    first = 0
    while first < len(p):
        last = max(np.searchsorted(ends, (ends[first-1] if first else 0)+2_000_000, side="right"), first+1)
        n = count[first:last]
        owner = np.repeat(np.arange(first, last), n)
        local = np.arange(len(owner))-np.repeat(np.cumsum(n)-n, n)
        x = low[owner, 0]+local % np.maximum(size[owner, 0], 1)
        y = low[owner, 1]+local // np.maximum(size[owner, 0], 1)
        inside = np.ones(len(owner), bool)
        for k in range(3):
            a, d = p[:, k], p[:, (k+1) % 3]-p[:, k]
            edge = d[owner, 0]*(y*SUB+SUB//2-a[owner, 1])-d[owner, 1]*(x*SUB+SUB//2-a[owner, 0])
            # Jede Kante gehört genau einem der beiden Nachbardreiecke.
            own = (d[:, 1] > 0) | ((d[:, 1] == 0) & (d[:, 0] > 0))
            inside &= (edge > 0) | ((edge == 0) & own[owner])
        pixels.append((y[inside] % grid)*grid + x[inside] % grid)
        owners.append(owner[inside])
        first = last
    return np.concatenate(pixels), np.concatenate(owners)


def singular_values(tri3, tri2):
    """Größter und kleinster Dehnfaktor von 3D nach UV je Dreieck."""
    e1, e2 = tri3[:, 1]-tri3[:, 0], tri3[:, 2]-tri3[:, 0]
    a = np.maximum(np.linalg.norm(e1, axis=1), 1e-12)
    b = (e1*e2).sum(axis=1)/a
    h = np.maximum(np.linalg.norm(np.cross(e1, e2), axis=1)/a, 1e-12)
    f1, f2 = tri2[:, 1]-tri2[:, 0], tri2[:, 2]-tri2[:, 0]
    du = f1/a[:, None]
    dv = (f2-du*b[:, None])/h[:, None]
    p, q = (du**2).sum(axis=1)+(dv**2).sum(axis=1), np.abs(du[:, 0]*dv[:, 1]-du[:, 1]*dv[:, 0])
    root = np.sqrt(np.maximum(p*p/4-q*q, 0))
    large = np.sqrt(p/2+root)
    return large, q/np.maximum(large, 1e-12)


def texture_sets(glb):
    """Netzteile mit derselben Textur teilen sich eine UV-Fläche, ohne Textur zählt das ganze Netz."""
    groups = {}
    done = set()
    for part in glb.parts:
        if (part.mesh_id, part.index) in done:
            continue  # Dasselbe Netz an mehreren Knoten hat dieselben UVs.
        done.add((part.mesh_id, part.index))
        mat = glb.materials[part.material] if part.material is not None else {}
        pbr = mat.get("pbrMetallicRoughness", {})
        slots = (pbr.get("baseColorTexture"), mat.get("normalTexture"), pbr.get("metallicRoughnessTexture"),
                 mat.get("emissiveTexture"), mat.get("occlusionTexture"))
        texture = next((glb.texture(s) for s in slots if s), None)
        key = ("bild", texture["image"]) if texture and texture["image"] is not None else ("netz", part.mesh_id)
        entry = groups.setdefault(key, dict(parts=[], materials=[], image=key[1] if key[0] == "bild" else None))
        entry["parts"].append((part, texture))
        name = "ohne Material" if part.material is None else mat.get("name") or f"Material {part.material}"
        if name not in entry["materials"]:
            entry["materials"].append(name)
    return list(groups.values())


def distinct(ordered):
    """Verschiedene Werte eines sortierten Felds."""
    return ordered[np.append(True, ordered[1:] != ordered[:-1])] if len(ordered) else ordered


def overlaps(pixel, owner, island, box, area):
    """Trennt Teilüberlappung, Faltung und deckungsgleich gestapelte Inseln je Pixel."""
    count = len(box)
    order = np.argsort(pixel*count+island[owner], kind="stable")
    pixel, owner, isle = pixel[order], owner[order], island[owner[order]]
    same = pixel[1:] == pixel[:-1]
    fold = same & (isle[1:] == isle[:-1])
    cross = same & ~fold
    a, b = isle[:-1][cross], isle[1:][cross]
    pairs = distinct(np.sort(a*count+b))
    pa, pb = pairs//count, pairs % count
    twin = (np.abs(box[pa]-box[pb]).max(axis=1) <= 2) & (np.abs(area[pa]-area[pb]) <= 0.02*np.maximum(area[pa], 1))
    stack = components(count, pa[twin], pb[twin])
    partial = np.zeros(len(same), bool)
    partial[cross] = stack[a] != stack[b]
    covered = len(distinct(pixel))
    bad = distinct(pixel[1:][fold | partial])
    stacked = distinct(pixel[1:][cross & ~partial])
    stacked = stacked[~np.isin(stacked, bad, assume_unique=True)]
    hit = np.isin(pixel, bad)
    return dict(covered=covered, bad=bad, stacked=stacked, owners=owner[hit], pixels=pixel[hit],
                cluster=components(count, pa, pb), stack=stack)


def extent(tri2, label, grid):
    """Je Gruppe die ganze Kachel ihrer Lage, ihr Rahmen und ihre Fläche in Rasterpixeln."""
    count = int(label.max())+1
    low, high = np.full((count, 2), np.inf), np.full((count, 2), -np.inf)
    np.minimum.at(low, label, tri2.min(axis=1))
    np.maximum.at(high, label, tri2.max(axis=1))
    tile = np.floor(low+1e-4)
    a, b = tri2[:, 1]-tri2[:, 0], tri2[:, 2]-tri2[:, 0]
    area = np.bincount(label, np.abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0])/2, count)
    return tile, np.hstack([low-tile, high-tile])*grid, area*grid*grid


def split_mirrored(joint, uv, island, turn, grid):
    """Trennt Inseln an Kanten, an denen beide Seiten deckungsgleich aufeinanderliegen.

    Eine Hälfte aus dem Mirror-Modifier teilt mit der anderen auf der Mittellinie Position und UV. Für die
    Suche nach Inseln hängen beide zusammen, gemeint ist aber ein Stapel. Andere Umklappungen bleiben verbunden.
    turn ist der Umlaufsinn je Dreieck in UV, 0 ohne brauchbare Fläche.
    """
    faces = np.arange(len(joint))
    side = np.concatenate([np.sort(joint[:, [k, (k+1) % 3]], axis=1) for k in range(3)])
    owner, third = np.tile(faces, 3), np.repeat([2, 0, 1], len(joint))
    order = np.lexsort((side[:, 1], side[:, 0]))
    side, owner, third = side[order], owner[order], third[order]
    code = side[:, 0]*(int(joint.max())+1)+side[:, 1]
    first = np.flatnonzero(np.append(True, code[1:] != code[:-1]))
    size = np.diff(np.append(first, len(code)))
    pair = first[size == 2]
    f, g = owner[pair], owner[pair+1]
    a, b = uv[f, (third[pair]+1) % 3], uv[f, (third[pair]+2) % 3]
    lies = lambda p: (b[:, 0]-a[:, 0])*(p[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(p[:, 0]-a[:, 0])
    bent = (lies(uv[f, third[pair]])*lies(uv[g, third[pair+1]]) > 0) & (turn[f]*turn[g] != 0)
    if not bent.any():
        return island
    # Kanten mit mehr als zwei Flächen verbinden alle ihre Flächen.
    many = np.repeat(size != 2, size)
    joined = np.concatenate([np.stack([f[~bent], g[~bent]], 1),
                             np.stack([owner[many], owner[np.repeat(first, size)][many]], 1)])
    piece = components(len(joint), joined[:, 0], joined[:, 1])
    tile, box, area = extent(uv, piece, grid)
    pixel, owner = fragments((uv-tile[piece][:, None])*grid, grid, turn != 0)
    stack = overlaps(pixel, owner, piece, box, area)["stack"]
    # Eine Spiegelung kehrt den Umlauf um. Bei verdrehten Normalen zählt sie ab einigen Dreiecken trotzdem.
    cut = (stack[piece[f]] == stack[piece[g]]) & ((turn[f] != turn[g]) | (np.bincount(piece)[piece[f]] >= 8))
    if not (bent & cut).any():
        return island
    joined = np.concatenate([joined, np.stack([f, g], 1)[bent & ~cut]])
    piece = components(len(joint), joined[:, 0], joined[:, 1])
    # Nur Inseln mit solchen Kanten zerlegen. Sonst zählen auch gemeinsame Einzelpunkte als Verbindung.
    torn = np.zeros(int(island.max())+1, bool)
    torn[island[f[bent & cut]]] = True
    return np.unique(np.where(torn[island], piece, len(joint)+island), return_inverse=True)[1].reshape(-1)


def closest(pixel, label, grid):
    """Kleinster Abstand verschiedener Inseln in Rasterpixeln, dessen Ort und die zu nahen Inseln."""
    side = grid+2*GAP_REACH
    field = np.zeros(side*side, np.int64)
    spot = (pixel//grid+GAP_REACH)*side+pixel % grid+GAP_REACH
    field[spot] = label+1
    spot = np.flatnonzero(field)
    edge = np.zeros(len(spot), bool)
    for step in (1, -1, side, -side):
        edge |= field[spot+step] != field[spot]
    spot = spot[edge]
    own = field[spot]
    reach = range(-GAP_REACH, GAP_REACH+1)
    offsets = sorted((math.hypot(dx, dy), dy*side+dx) for dy in range(GAP_REACH+1) for dx in reach
                     if (dy > 0 or dx > 0) and math.hypot(dx, dy) <= GAP_REACH)
    best, where, near = None, None, set()
    for length, step in offsets:
        other = field[spot+step]
        clash = (other > 0) & (other != own)
        if clash.any():
            if best is None:
                best, where = length-1, int(spot[clash][0])
            if (length-1)/grid < LIMITS["uv_gap"][0]:
                near.update(np.unique(np.concatenate([own[clash], other[clash]])).tolist())
            else:
                break
    if where is not None:
        where = blender_uv((where//side-GAP_REACH)*grid+where % side-GAP_REACH, grid)
    return best, where, len(near)


def blender_uv(pixel, grid):
    """Pixelmitte im UV-Editor von Blender. glTF zählt v von oben."""
    return [round((int(pixel) % grid+0.5)/grid, 3), round(1-(int(pixel)//grid+0.5)/grid, 3)]


def bone_of(glb, part, tri):
    """Name des Gelenks mit dem größten Gewicht an den angegebenen Dreiecken."""
    if part.skin is None or not len(tri):
        return None
    corner = tri.reshape(-1)
    slot = part.joints[corner, part.weights[corner].argmax(axis=1)]
    return glb.slot_name(int(np.bincount(slot).argmax()))


def measure(glb, group, grid, size, tiled):
    """Messwerte eines Textursatzes und die Daten für das Übersichtsbild."""
    rows, missing = [], []
    for part, texture in group["parts"]:
        uv = glb.coordinates(part, texture)
        if uv is None:
            missing.append(part.label)
        else:
            rows.append((part, uv))
    texel = np.array([size, size], float)
    if group["image"] is not None:
        try:
            height, width = glb.image(group["image"]).shape[:2]
            texel = np.array([width, height], float)
        except ValueError:
            pass  # material_quality.py meldet das unlesbare Bild.
    row = dict(materials=group["materials"], texture=None if group["image"] is None else glb.image_name(group["image"]),
               texture_size=[int(v) for v in texel], meshes=sorted({p.label for p, _ in group["parts"]}),
               missing_uv=missing, triangles=int(sum(len(p.tri) for p, _ in rows)))
    if not rows:
        return row, None
    pos = np.concatenate([p.world[p.tri] for p, _ in rows])
    uv = np.concatenate([u[p.tri] for p, u in rows])
    owner_part = np.repeat(np.arange(len(rows)), [len(p.tri) for p, _ in rows])
    joint = weld(np.hstack([pos.reshape(-1, 3), np.round(uv.reshape(-1, 2), 6)])).reshape(-1, 3)
    island = components(joint.max()+1, np.concatenate([joint[:, 0], joint[:, 1]]),
                        np.concatenate([joint[:, 1], joint[:, 2]]))[joint[:, 0]]
    island = np.unique(island, return_inverse=True)[1].reshape(-1)

    area3 = np.linalg.norm(np.cross(pos[:, 1]-pos[:, 0], pos[:, 2]-pos[:, 0]), axis=1)/2
    e1, e2 = uv[:, 1]-uv[:, 0], uv[:, 2]-uv[:, 0]
    signed = (e1[:, 0]*e2[:, 1]-e1[:, 1]*e2[:, 0])/2
    area2 = np.abs(signed)
    solid = area3 > 1e-12*max(area3.max(), 1e-12)
    collapsed = solid & (area2 < 1e-12)
    use = solid & ~collapsed
    total3 = max(area3.sum(), 1e-30)
    while area2.sum()*grid*grid > 30_000_000 and grid > 64:
        grid //= 2  # Stark gekachelte UVs würden sonst zu viele Pixel erzeugen.
    whole, island = island, split_mirrored(joint, uv, island, np.sign(signed)*use, grid)
    count = int(island.max())+1
    isle3, isle2 = np.bincount(island, area3), np.bincount(island, area2)
    turn = np.bincount(island, signed)
    folded = use & (np.sign(signed) != np.sign(turn[island]))

    large, small = singular_values(pos, uv*texel)
    density = np.sqrt(large*small)
    middle = quantile(density[use], area3[use], 0.5)
    isle_density = np.sqrt(isle2*texel.prod()/np.maximum(isle3, 1e-30))
    own = np.maximum(isle_density[island], 1e-9)
    floor = np.maximum(small, 1e-9)
    stretch = np.minimum(np.maximum(large/own, own/floor), 99)
    stretch_set = np.minimum(np.maximum(large/max(middle, 1e-9), middle/floor), 99)
    good = isle2 > 0
    spread = (quantile(isle_density[good], isle3[good], 0.05), quantile(isle_density[good], isle3[good], 0.95))

    outside = ((uv < -1e-4) | (uv > 1+1e-4)).any(axis=(1, 2))
    # Ganze Kacheln je Insel abziehen, damit verschobene Inseln auf der wiederholten Textur landen.
    tile, box, area = extent(uv, island, grid)
    pixel, owner = fragments((uv-tile[island][:, None])*grid, grid, use)
    lap = overlaps(pixel, owner, island, box, area)
    covered = max(lap["covered"], 1)
    # Überlappende Inseln und die Hälften einer gespiegelten Insel sind für den Abstand nicht fremd.
    group = np.concatenate([lap["cluster"][island], whole+count])
    group = components(int(group.max())+1, group[:len(uv)], group[len(uv):])[group[:len(uv)]]
    gap, gap_at, near = closest(pixel, group[owner], grid) if not tiled and len(pixel) else (None,)*3
    tiny = (isle2*texel.prod() < 64) & (isle3 > 0)
    bad_tri = np.bincount(lap["owners"], minlength=len(uv)) > 0

    def spot(mask, weight):
        """Netz und Gelenk mit dem größten betroffenen Anteil."""
        if not mask.any():
            return None
        worst = int(np.bincount(owner_part[mask], weight[mask]).argmax())
        begin = int(sum(len(p.tri) for p, _ in rows[:worst]))
        part = rows[worst][0]
        chosen = part.tri[np.flatnonzero(mask[begin:begin+len(part.tri)])]
        bone = bone_of(glb, part, chosen)
        return part.label+(f", bei Gelenk {bone}" if bone else "")
    limit = LIMITS["uv_stretch_p95"][0]
    slow = isle_density[island] < 0.6*middle
    row.update(
        islands=count, islands_tiny=int(tiny.sum()), overlap=len(lap["bad"])/covered,
        overlap_at=None if not len(lap["bad"]) else blender_uv(lap["bad"][len(lap["bad"])//2], grid),
        overlap_where=spot(bad_tri, area2), stacked=len(lap["stacked"])/covered,
        stretch_median=quantile(stretch[use], area3[use], 0.5), stretch_p95=quantile(stretch[use], area3[use], 0.95),
        stretch_set_median=quantile(stretch_set[use], area3[use], 0.5),
        stretch_set_p95=quantile(stretch_set[use], area3[use], 0.95),
        stretch_where=spot(use & (stretch > limit), area3),
        density_px_per_m=middle, density_p5=spread[0], density_p95=spread[1],
        density_spread=spread[1]/max(spread[0], 1e-9), density_low_where=spot(use & slow, area3),
        coverage=lap["covered"]/grid**2, outside=float(area3[outside].sum()/total3), outside_where=spot(outside, area3),
        gap_px=None if gap is None else gap*float(texel.min())/grid, gap_uv=None if gap is None else gap/grid,
        gap_at=gap_at, islands_too_close=near or 0,
        folded=float(area3[folded].sum()/total3), folded_where=spot(folded, area3),
        collapsed_triangles=int(collapsed.sum()), collapsed=float(area3[collapsed].sum()/total3),
        collapsed_where=spot(collapsed, area3), mirrored=float(area3[use & (signed > 0)].sum()/total3),
        raster=grid)
    ratio = np.where(middle/floor >= large/max(middle, 1e-9), middle/floor, -large/max(middle, 1e-9))
    return row, dict(pixel=pixel, owner=owner, bad=lap["bad"], stacked=lap["stacked"], stretch=ratio, island=island,
                     grid=grid)


def judge(row, tiled, stacked_ok, untextured_ok):
    """Übersetzt Messwerte in Befunde mit Ort und Maßnahme."""
    quiet = untextured_ok and row["texture"] is None
    where = ", ".join(row["materials"][:3])+(" …" if len(row["materials"]) > 3 else "")
    result = []

    def add(code, value, limits, text, action, soften=False):
        level = grade(value, limits)
        if level != "gut":
            level = "info" if soften or quiet else level
            result.append(finding("uv", code, level, where, text, action, value=value, limit=limits))
    if row["missing_uv"]:
        result.append(finding("uv", "uv_missing", "info" if quiet else "problem", ", ".join(row["missing_uv"][:4]),
                              f"{number(len(row['missing_uv']), 'Netzteil', 'Netzteile')} ohne UV-Kanal für ihre Textur",
                              "UVs abwickeln und mit exportieren. Den UV-Namen im Material prüfen."))
    if "islands" not in row:
        return result
    pct = lambda v: de(100*v)+" %"
    spot = lambda key: f" ({row[key]})" if row[key] else ""
    at = f" um UV {de(row['overlap_at'][0], 2)}/{de(row['overlap_at'][1], 2)}" if row["overlap_at"] else ""
    add("uv_collapsed", row["collapsed"], LIMITS["uv_collapsed"],
        f"{number(row['collapsed_triangles'], 'Dreieck', 'Dreiecke')} ohne UV-Fläche, "
        f"{pct(row['collapsed'])} der Oberfläche"
        + spot("collapsed_where"),
        "Diese Flächen neu abwickeln. Sie zeigen sonst nur eine einzelne Farbe.")
    if row["collapsed"] > 0.5:
        return result  # Ohne UV-Fläche sagen Dichte, Abstand und Belegung nichts aus.
    add("uv_overlap", row["overlap"], LIMITS["uv_overlap"],
        f"{pct(row['overlap'])} der belegten UV-Fläche überlappt teilweise"+at+spot("overlap_where"),
        "Inseln neu packen (mit Rand) und gefaltete Inseln an einer Naht trennen.", tiled)
    add("uv_stacked", row["stacked"], LIMITS["uv_stacked"],
        f"{pct(row['stacked'])} der UV-Fläche deckungsgleich gestapelt oder gespiegelt",
        "Bei Absicht --stacked-ok setzen. Für eigene Bemalung je Seite Inseln trennen.", tiled or stacked_ok)
    add("uv_folded", row["folded"], LIMITS["uv_folded"],
        f"{pct(row['folded'])} der Oberfläche liegt in ihrer Insel umgeklappt"+spot("folded_where"),
        "Naht ergänzen und Insel neu abwickeln, danach entspannen (Minimize Stretch).")
    add("uv_stretch_p95", row["stretch_p95"], LIMITS["uv_stretch_p95"],
        f"Verzerrung Median {de(row['stretch_median'], 2)}, 95 % unter {de(row['stretch_p95'], 2)}"
        + spot("stretch_where"),
        "Nähte an die verzerrten Stellen legen und neu abwickeln. Objektskalierung vorher anwenden.")
    add("uv_density_spread", row["density_spread"], LIMITS["uv_density_spread"],
        f"Texeldichte schwankt um Faktor {de(row['density_spread'])} "
        f"({row['density_p5']:.0f} bis {row['density_p95']:.0f} px/m)"+(
            f", zu wenig bei {row['density_low_where']}" if row["density_low_where"] else ""),
        "Inselgrößen angleichen (Average Islands Scale). Nur das Gesicht darf bewusst mehr bekommen.")
    add("uv_outside", row["outside"], LIMITS["uv_outside"],
        f"{pct(row['outside'])} der Oberfläche liegt außerhalb von 0 bis 1"+spot("outside_where"),
        "Inseln in die Kachel verschieben. Bei gewollter Wiederholung --tiled MATERIAL setzen.", tiled)
    add("uv_coverage", row["coverage"], LIMITS["uv_coverage"],
        f"Nur {pct(row['coverage'])} der Textur belegt", "Inseln größer skalieren und dichter packen.", tiled)
    if row["gap_uv"] is not None:
        add("uv_gap", row["gap_uv"], LIMITS["uv_gap"],
            f"Kleinster Inselabstand etwa {row['gap_px']:.0f} px bei {row['texture_size'][0]} px, "
            f"{row['islands_too_close']} Inseln zu nah, zum Beispiel UV "
            f"{de(row['gap_at'][0], 2)}/{de(row['gap_at'][1], 2)}",
            f"Mit mindestens {math.ceil(LIMITS['uv_gap'][0]*row['texture_size'][0])} px Rand packen "
            "und beim Backen denselben Rand auffüllen.")
    if row["islands"] >= 60:
        add("uv_shredded", row["triangles"]/row["islands"], LIMITS["uv_shredded"],
            f"{row['islands']} Inseln, im Mittel nur {de(row['triangles']/row['islands'])} Dreiecke je Insel",
            "Nähte gezielt an verdeckte Kanten legen, statt jede Fläche einzeln abzulegen.")
    if row["islands"] >= 20:
        add("uv_tiny", row["islands_tiny"]/row["islands"], LIMITS["uv_tiny"],
            f"{row['islands_tiny']} von {row['islands']} Inseln kleiner als 8 x 8 px",
            "Weniger und längere Nähte setzen, damit größere zusammenhängende Inseln entstehen.")
    if not any(f["level"] in ("problem", "hinweis") for f in result):
        result.append(finding("uv", "uv_ok", "gut", where,
                              f"{number(row['islands'], 'Insel', 'Inseln')}, "
                              f"Verzerrung p95 {de(row['stretch_p95'], 2)}, "
                              f"{row['density_px_per_m']:.0f} px/m, {pct(row['coverage'])} belegt, "
                              f"{pct(row['overlap'])} überlappt"))
    return result


def layout(pictures, target):
    """Schreibt je Textursatz das UV-Layout mit Karomuster und eingefärbter Verzerrung."""
    from PIL import Image, ImageDraw

    side, head = 640, 46
    plain = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
    columns = min(len(pictures), 4)
    sheet = Image.new("RGB", (columns*side, math.ceil(len(pictures)/columns)*(side+head)+42), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)
    stops = np.array([[60, 110, 220], [150, 185, 215], [205, 205, 200], [240, 165, 60], [205, 40, 30]], float)
    for i, (row, data) in enumerate(pictures):
        left, top = i % columns*side, i//columns*(side+head)
        title = ", ".join(row["materials"]).translate(plain)  # Pillows Standardschrift kennt keine Umlaute.
        draw.text((left+8, top+6), title[:90], fill=(240, 240, 240))
        if data is None:
            draw.text((left+8, top+24), "keine UVs", fill=(240, 120, 110))
            continue
        draw.text((left+8, top+24), f"{row['islands']} Inseln  Verzerrung p95 {de(row['stretch_p95'], 2)}  "
                  f"doppelt {de(100*row['overlap'])} %  gestapelt {de(100*row['stacked'])} %  "
                  f"belegt {de(100*row['coverage'])} %", fill=(200, 200, 205))
        grid = data["grid"]
        value = np.sign(data["stretch"])*np.log2(np.clip(np.abs(data["stretch"]), 1, 4))
        color = np.stack([np.interp(value, (-2, -0.7, 0, 0.7, 2), stops[:, c]) for c in range(3)], axis=1)
        image = np.full((grid*grid, 3), 40, float)
        label = np.zeros(grid*grid, np.int64)
        image[data["pixel"]] = color[data["owner"]]
        label[data["pixel"]] = data["island"][data["owner"]]+1
        y, x = np.divmod(np.arange(grid*grid), grid)
        cell = max(grid//32, 1)
        image[(x//cell+y//cell) % 2 == 0] *= 0.82
        # Gestreift, damit die Verzerrung unter gewollten Stapeln sichtbar bleibt.
        stack = data["stacked"][(data["stacked"] % grid+data["stacked"]//grid)//max(grid//64, 1) % 2 == 0]
        image[stack] = (40, 175, 95)
        image[data["bad"]] = (235, 30, 225)
        label = label.reshape(grid, grid)
        border = np.zeros((grid, grid), bool)
        border[1:] |= label[1:] != label[:-1]
        border[:, 1:] |= label[:, 1:] != label[:, :-1]
        image = image.reshape(grid, grid, 3)
        image[border] *= 0.35
        picture = Image.fromarray(image.astype(np.uint8))
        sheet.paste(picture.resize((side-8, side-8), Image.BOX if grid > side else Image.NEAREST), (left+4, top+head))
    draw.text((8, sheet.height-36), "blau: zu viel Textur   grau: passend   orange/rot: gedehnt, zu wenig Textur\n"
              "magenta: doppelt belegt   gruene Streifen: deckungsgleich gestapelt oder gespiegelt", fill=(220, 220, 220))
    sheet.save(target, format="PNG")


def inspect(glb, grid=1024, size=2048, tiled=(), stacked_ok=False, untextured_ok=False, image=None):
    rows, findings, pictures = [], [], []
    for group in texture_sets(glb):
        repeat = any(m.lower().startswith(t.lower()) for m in group["materials"] for t in tiled)
        row, data = measure(glb, group, grid, size, repeat)
        rows.append(row)
        findings.extend(judge(row, repeat, stacked_ok, untextured_ok))
        if image:
            pictures.append((row, data))
    known = [r for r in rows if r.get("density_px_per_m")]
    if len(known) > 1:
        low, high = (f(known, key=lambda r: r["density_px_per_m"]) for f in (min, max))
        ratio = high["density_px_per_m"]/low["density_px_per_m"]
        if grade(ratio, LIMITS["uv_set_spread"]) != "gut":
            findings.append(finding(
                "uv", "uv_set_spread", "hinweis", low["materials"][0],
                f"Textursatz hat {low['density_px_per_m']:.0f} px/m, {high['materials'][0]} dagegen "
                f"{high['density_px_per_m']:.0f} px/m", "Texturgrößen oder UV-Skalierung der Sätze angleichen.",
                value=ratio, limit=LIMITS["uv_set_spread"]))
    if image:
        layout(pictures, image)
    return rows, findings
