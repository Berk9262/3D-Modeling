"""Vergleicht Materialien am GLB-Export mit gemessenen Blattfarben.

Farben vom Charakterblatt messen, Kästen in Pixeln [links, oben, rechts, unten):
python tools/material_quality.py palette BLATT.png --box Fell 120 300 180 360 --box Horn 40 60 70 90

Die Prüfung der Materialien läuft über figur_pruefung.py --palette.
"""
import argparse
import json
from pathlib import Path
import re
import sys

from glb_reader import de, finding, grade, number

try:
    import numpy as np
except ImportError:  # Import bleibt möglich, die Aufrufer melden das Fehlen.
    np = None

# (Hinweis, Problem). Startwerte mit Begründung in docs/figurpruefung.md.
LIMITS = {"mat_metallic": (0.5, None), "mat_uniform": (1.0, None), "mat_normal": (0.95, 0.8),
          "mat_texture_size": (4096, None)}
MAX_DELTA_E, MIN_SHARE = 12, 0.02
TRACE = 0.002  # Kleinere Anteile einer gesuchten Farbe gelten als Zufallstreffer.
POINTS = 4000
METAL = re.compile(r"met+al|gold|silb|silver|eisen|iron|stahl|steel|bronze|kupfer|copper|chrom|messing|brass|"
                   r"r(ü|ue)stung|armou?r|klinge|blade|schwert|sword|schnalle|buckle|kette|chain", re.I)
SLOTS = {"baseColor": "Grundfarbe", "normal": "Normal Map", "metallicRoughness": "Metallic/Roughness",
         "emissive": "Emission", "occlusion": "Occlusion"}


# Farbräume und Farbabstand

def to_linear(srgb):
    c = np.asarray(srgb, float)/255
    return np.where(c <= 0.04045, c/12.92, ((c+0.055)/1.055)**2.4)


def to_srgb(linear):
    c = np.clip(linear, 0, 1)
    return 255*np.where(c <= 0.0031308, c*12.92, 1.055*c**(1/2.4)-0.055)


def lab(srgb):
    xyz = to_linear(srgb) @ np.array([[0.4124564, 0.2126729, 0.0193339], [0.3575761, 0.7151522, 0.1191920],
                                      [0.1804375, 0.0721750, 0.9503041]]) / (0.95047, 1, 1.08883)
    f = np.where(xyz > 216/24389, np.cbrt(xyz), (24389/27*xyz+16)/116)
    return np.stack([116*f[..., 1]-16, 500*(f[..., 0]-f[..., 1]), 200*(f[..., 1]-f[..., 2])], axis=-1)


def ciede2000(first, second):
    """Farbabstand CIEDE2000 (kL = kC = kH = 1) zwischen Lab-Werten."""
    l1, a1, b1 = np.moveaxis(np.asarray(first, float), -1, 0)
    l2, a2, b2 = np.moveaxis(np.asarray(second, float), -1, 0)
    mean = (np.hypot(a1, b1)+np.hypot(a2, b2))/2
    g = 1.5-0.5*np.sqrt(mean**7/(mean**7+25**7))
    c1, c2 = np.hypot(g*a1, b1), np.hypot(g*a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, g*a1)) % 360, np.degrees(np.arctan2(b2, g*a2)) % 360
    both = c1*c2 > 0
    dh = np.where(both, (h2-h1+180) % 360-180, 0)
    dl, dc = l2-l1, c2-c1
    dbig = 2*np.sqrt(c1*c2)*np.sin(np.radians(dh)/2)
    lm, cm = (l1+l2)/2, (c1+c2)/2
    hm = np.where(both, (h1+dh/2) % 360, h1+h2)
    t = (1-0.17*np.cos(np.radians(hm-30))+0.24*np.cos(np.radians(2*hm))
         + 0.32*np.cos(np.radians(3*hm+6))-0.2*np.cos(np.radians(4*hm-63)))
    sl = 1+0.015*(lm-50)**2/np.sqrt(20+(lm-50)**2)
    sc, sh = 1+0.045*cm, 1+0.015*cm*t
    turn = -np.sin(np.radians(60*np.exp(-((hm-275)/25)**2)))*2*np.sqrt(cm**7/(cm**7+25**7))
    return np.sqrt((dl/sl)**2+(dc/sc)**2+(dbig/sh)**2+turn*(dc/sc)*(dbig/sh))


# Palette

def check_palette(data):
    entries = data.get("materials") if isinstance(data, dict) else None
    if not isinstance(entries, dict) or not entries:
        raise ValueError('Palette braucht {"materials": {"NAME": {"rgb": [r, g, b]}}}.')
    result = {}
    for name, entry in entries.items():
        if not isinstance(entry, dict) or not name.strip():
            raise ValueError(f"Palette {name!r}: Eintrag mit rgb erwartet.")
        rgb = entry.get("rgb")
        if not (isinstance(rgb, list) and len(rgb) == 3
                and all(type(v) in (int, float) and 0 <= v <= 255 for v in rgb)):
            raise ValueError(f"Palette {name}: rgb braucht drei sRGB-Werte von 0 bis 255.")
        # Ohne eigenes min_share gilt der Startwert nur als Anhalt. Augen und Krallen sind oft kleiner.
        limit, share = entry.get("max_delta_e", MAX_DELTA_E), entry.get("min_share", MIN_SHARE)
        if type(limit) not in (int, float) or limit <= 0 or type(share) not in (int, float) or not 0 <= share <= 1:
            raise ValueError(f"Palette {name}: max_delta_e über 0 und min_share von 0 bis 1 erwartet.")
        channel = entry.get("channel", "base")
        if channel not in ("base", "emissive"):
            raise ValueError(f"Palette {name}: channel ist base oder emissive.")
        result[name] = dict(rgb=[float(v) for v in rgb], max_delta_e=float(limit), min_share=float(share),
                            strict="min_share" in entry, channel=channel)
    return result


def measure_sheet(path, boxes):
    """Median je Name über alle seine Kästen, dazu Hinweise auf gemischte Farben und Hintergrund."""
    from PIL import Image

    with Image.open(path) as picture:
        pixels = np.asarray(picture.convert("RGBA"))
    height, width = pixels.shape[:2]
    rim = np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])[:, :3]
    paper = lab(np.median(rim, axis=0))
    found, order = {}, []
    for name, *corners in boxes:
        try:
            x0, y0, x1, y1 = (int(v) for v in corners)
        except ValueError as exc:
            raise ValueError(f"{name}: vier ganze Pixelwerte erwartet.") from exc
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height) or (x1-x0)*(y1-y0) < 16:
            raise ValueError(f"{name}: Kasten mit mindestens 16 Pixeln innerhalb von {width} x {height} erwartet.")
        crop = pixels[y0:y1, x0:x1].reshape(-1, 4)
        found.setdefault(name, []).append(crop[crop[:, 3] > 127, :3])
        order.append([name, x0, y0, x1, y1])
    materials, notes = {}, {}
    for name, parts in found.items():
        colors = np.concatenate(parts)
        if not len(colors):
            raise ValueError(f"{name}: Kasten enthält nur transparente Pixel.")
        rgb = np.median(colors, axis=0)
        spread = float(np.quantile(ciede2000(lab(colors), lab(rgb)), 0.75))
        notes[name] = f"Streuung {de(spread)}" + (
            "  Farbe entspricht dem Blattrand, Kasten auf die Figur setzen" if ciede2000(lab(rgb), paper) < 3 else
            "  Kasten mischt Farben oder Schatten, enger setzen" if spread > MAX_DELTA_E else "")
        materials[name] = dict(rgb=[int(round(v)) for v in rgb], max_delta_e=MAX_DELTA_E)
    return dict(sheet=Path(path).name, boxes=order, materials=materials), notes


def keep_settings(path, materials):
    """Übernimmt eigene Werte gleichnamiger Einträge aus einer vorhandenen Palette und nennt die übrigen Namen."""
    if not path.exists():
        return []
    try:
        old = json.loads(path.read_text(encoding="utf-8-sig"))
        check_palette(old)
    except ValueError as exc:
        raise ValueError(f"{path} ist keine gültige Palette und bleibt unverändert ({exc}). "
                         "Datei prüfen oder mit --out einen anderen Namen wählen.") from exc
    for name, entry in materials.items():
        saved = old["materials"].get(name, {})
        entry.update({key: saved[key] for key in ("max_delta_e", "min_share", "channel") if key in saved})
    return [name for name in old["materials"] if name not in materials]


# Messung am Export

def surface_points(glb, material):
    """Gleichmäßig nach Fläche verteilte Punkte aller Teile eines Materials."""
    parts = [p for p in glb.parts if p.material == material]
    areas = [np.linalg.norm(np.cross(p.world[p.tri[:, 1]]-p.world[p.tri[:, 0]],
                                     p.world[p.tri[:, 2]]-p.world[p.tri[:, 0]]), axis=1)/2 for p in parts]
    total = sum(a.sum() for a in areas)
    result = []
    for part, area in zip(parts, areas):
        n = int(np.ceil(POINTS*area.sum()/total)) if total > 0 else 0
        if not n:
            continue
        pick = np.searchsorted(np.cumsum(area), (np.arange(n)+0.5)/n*area.sum()).clip(0, len(area)-1)
        # Quasi-zufällige Lage im Dreieck. Sie ist bei jedem Lauf gleich.
        a, b = (0.5+0.7548776662*np.arange(n)) % 1, (0.5+0.5698402910*np.arange(n)) % 1
        fold = a+b > 1
        a, b = np.where(fold, 1-a, a), np.where(fold, 1-b, b)
        corner = part.tri[pick]
        result.append((part, lambda values, c=corner, a=a, b=b: values[c[:, 0]]*(1-a-b)[:, None]
                       + values[c[:, 1]]*a[:, None]+values[c[:, 2]]*b[:, None], n))
    return result, float(total)


def lookup(image, uv):
    height, width = image.shape[:2]
    x, y = np.floor(uv[:, 0] % 1*width).astype(int), np.floor(uv[:, 1] % 1*height).astype(int)
    return image[y.clip(0, height-1), x.clip(0, width-1)]


def measure(glb, index):
    """Farbe und Werte eines Materials, an der Oberfläche abgetastet."""
    mat = glb.materials[index] if index is not None else {}
    pbr = mat.get("pbrMetallicRoughness", {})
    points, area = surface_points(glb, index)
    row = dict(name="ohne Material" if index is None else mat.get("name") or f"Material {index}", index=index,
               area_m2=area, meshes=sorted({p.label for p in glb.parts if p.material == index}),
               textures={}, unreadable=[], metallic_set="metallicFactor" in pbr,
               alpha_mode=mat.get("alphaMode", "OPAQUE"), double_sided=bool(mat.get("doubleSided")),
               has_uv=all(p.uv for p, _, _ in points))
    infos = {"baseColor": pbr.get("baseColorTexture"), "metallicRoughness": pbr.get("metallicRoughnessTexture"),
             "normal": mat.get("normalTexture"), "emissive": mat.get("emissiveTexture"),
             "occlusion": mat.get("occlusionTexture")}
    sampled = {}
    for slot, info in infos.items():
        texture = glb.texture(info)
        if not texture:
            continue
        try:
            image = glb.image(texture["image"])
        except ValueError as exc:
            row["unreadable"].append(str(exc))
            continue
        row["textures"][slot] = dict(image=texture["image"], name=glb.image_name(texture["image"]),
                                     size=[image.shape[1], image.shape[0]])
        rows = []
        for part, spread, count in points:
            uv = glb.coordinates(part, texture)
            rows.append(np.full((count, 4), np.nan) if uv is None else lookup(image, spread(uv)).astype(float))
        sampled[slot] = np.concatenate(rows) if rows else np.zeros((0, 4))
    count = sum(n for _, _, n in points)
    white = np.full((count, 4), 255.0)

    def values(slot):
        data = sampled.get(slot, white)
        return np.where(np.isnan(data), 255, data)
    factor = np.array(pbr.get("baseColorFactor", (1, 1, 1, 1)), float)
    tint = np.ones((count, 3))
    if points and any(p.color is not None for p, _, _ in points):
        tint = np.concatenate([np.ones((n, 3)) if p.color is None else s(p.color[:, :3]) for p, s, n in points])
    base = to_srgb(to_linear(values("baseColor")[:, :3])*factor[:3]*tint)
    glow = np.array(mat.get("emissiveFactor", (0, 0, 0)), float)
    strength = mat.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1.0)
    emissive = to_srgb(to_linear(values("emissive")[:, :3])*glow)
    mean = base.mean(axis=0) if count else np.zeros(3)
    alpha = values("baseColor")[:, 3]/255*factor[3]
    share = lambda channel: float(values("metallicRoughness")[:, channel].mean()/255) if count else 0.0
    row.update(
        base_rgb=mean.round(1).tolist(), base_factor=factor.tolist(), vertex_color=bool((tint != 1).any()),
        base_spread=float(np.quantile(ciede2000(lab(base), lab(np.median(base, axis=0))), 0.95)) if count else 0.0,
        metallic=share(2)*pbr.get("metallicFactor", 1.0), roughness=share(1)*pbr.get("roughnessFactor", 1.0),
        emissive_rgb=emissive.mean(axis=0).round(1).tolist() if count else [0, 0, 0],
        emissive_factor=glow.tolist(), emissive_strength=strength, alpha_min=float(alpha.min()) if count else 1.0)
    if "normal" in sampled:
        normal = sampled["normal"][~np.isnan(sampled["normal"][:, 0]), :3]/127.5-1
        length = np.linalg.norm(normal, axis=1)
        row["normal_valid"] = float(((normal[:, 2] > 0.2) & (np.abs(length-1) < 0.3)).mean()) if len(normal) else 0.0
    return row, dict(base=base, emissive=emissive)


def assign(palette, names):
    """Materialnummern je Eintrag. Der genaue Name samt Blenders Duplikaten (.001) gilt vor dem Namensanfang."""
    entries = {entry.lower(): entry for entry in palette}
    exact, prefix = {entry: [] for entry in palette}, {entry: [] for entry in palette}
    for i, name in enumerate(n.lower() for n in names):
        base = re.sub(r"\.\d{3,}$", "", name)
        fitting = [e for e in entries if name.startswith(e)]
        if name in entries or base in entries:
            exact[entries[name if name in entries else base]].append(i)
        elif fitting:
            prefix[entries[max(fitting, key=len)]].append(i)
    return {entry: exact[entry] or prefix[entry] for entry in palette}


def compare(palette, rows, surfaces):
    """Vergleicht jeden Paletteneintrag mit seinen Materialien, sonst mit der ganzen Oberfläche.

    Die zweite Rückgabe nennt Materialien, deren Farbe kein Eintrag abdeckt.
    """
    total = max(sum(r["area_m2"] for r in rows), 1e-30)
    real = [i for i, r in enumerate(rows) if len(surfaces[i]["base"])]
    owners = {name: [real[k] for k in found]
              for name, found in assign(palette, [rows[i]["name"] for i in real]).items()}
    result, fits = [], {i: np.zeros(len(surfaces[i]["base"]), bool) for i in real}
    for name, entry in palette.items():
        target, chosen, limit = lab(entry["rgb"]), owners[name], entry["max_delta_e"]
        near = {i: ciede2000(lab(surfaces[i][entry["channel"]]), target) <= limit for i in chosen or real}
        inside = float(sum(rows[i]["area_m2"]*hit.mean() for i, hit in near.items())/total)
        row = dict(name=name, target_rgb=entry["rgb"], channel=entry["channel"], max_delta_e=limit,
                   min_share=entry["min_share"], materials=[rows[i]["name"] for i in chosen], share_in_tolerance=inside)
        if chosen:
            each = []
            for i in chosen:
                mean = surfaces[i][entry["channel"]].mean(axis=0)
                each.append(dict(name=rows[i]["name"], found_rgb=mean.round(1).tolist(),
                                 delta_e=float(ciede2000(lab(mean), target)), share=float(rows[i]["area_m2"]/total)))
            each.sort(key=lambda e: -e["delta_e"])
            share = sum(e["share"] for e in each)
            level = ("problem" if each[0]["delta_e"] > limit else "gut" if share >= entry["min_share"]
                     else "problem" if entry["strict"] else "info")
            row.update(found_rgb=each[0]["found_rgb"], delta_e=each[0]["delta_e"], share=share, each=each)
        else:
            level = ("gut" if inside >= max(entry["min_share"], 1e-9)
                     else "problem" if entry["strict"] or inside < TRACE else "hinweis")
            row.update(found_rgb=None, delta_e=None, share=inside, each=[])
            for i, hit in near.items():
                fits[i] |= hit
        result.append(dict(row, level=level, ok=level != "problem"))
    known = {i for chosen in owners.values() for i in chosen}
    return result, [rows[i]["name"] for i in real if i not in known and rows[i]["index"] is not None
                    and rows[i]["area_m2"]/total >= MIN_SHARE and fits[i].mean() < 0.5]


def judge(rows, compared, unmeasured):
    found = []

    def add(code, level, where, text, action, **values):
        found.append(finding("material", code, level, where, text, action, **values))
    show = lambda rgb: "RGB " + "/".join(f"{v:.0f}" for v in rgb)
    names = lambda items: ", ".join(items[:4])+(f" und {len(items)-4} weitere" if len(items) > 4 else "")
    confirmed = {m for c in compared if c["ok"] for m in c["materials"]}
    total = max(sum(r["area_m2"] for r in rows), 1e-30)
    plain, partly = [], []
    for row in rows:
        name, textures, share = row["name"], row["textures"], row["area_m2"]/total
        if row["index"] is None:
            add("mat_missing", "problem", names(row["meshes"]), "Netzteil ohne Material, erscheint weiß",
                "In Blender ein Material zuweisen und neu exportieren.")
            continue
        for text in row["unreadable"]:
            add("mat_unreadable", "hinweis", name, text, "PNG oder JPEG einbetten. Nicht geprüft.")
        factor = row["base_factor"][:3]
        if "baseColor" not in textures and not row["unreadable"] and name not in confirmed:
            grey = max(abs(v-0.8) for v in factor) < 0.005
            if (grey or min(factor) > 0.99) and not row["vertex_color"]:
                add("mat_default", "problem" if grey or share > 0.05 else "hinweis", name,
                    f"Unverändertes {'Standardgrau' if grey else 'Weiß'} auf {de(100*share)} % der Oberfläche",
                    "Farbe vom Blatt messen (material_quality.py palette) und Textur oder Grundfarbe setzen.")
            else:
                plain.append(name)
        if "baseColor" in textures and grade(-row["base_spread"], (-LIMITS["mat_uniform"][0], None)) != "gut":
            dead = max(row["base_rgb"]) < 8 or min(row["base_rgb"]) > 250
            add("mat_uniform", "problem" if dead else "hinweis", name,
                f"Farbtextur {textures['baseColor']['name']} ist auf der Oberfläche fast einfarbig, "
                f"{show(row['base_rgb'])}",
                "Backen prüfen: Quelle, Rand und aktive UV. Sonst genügt eine Grundfarbe.")
        if "metallicRoughness" not in textures and grade(row["metallic"], LIMITS["mat_metallic"]) != "gut" \
                and not METAL.search(name):
            add("mat_metallic", "hinweis", name,
                f"Metallic {de(row['metallic'], 2)} auf {de(100*share)} % der Oberfläche"
                + ("" if row["metallic_set"] else ", weil der Wert fehlt und glTF dann 1 annimmt"),
                "Für Haut, Fell, Stein, Stoff und Horn Metallic auf 0 setzen.", value=row["metallic"])
        elif 0.02 < row["metallic"] and not METAL.search(name):
            partly.append(f"{name} {de(row['metallic'], 2)}")
        if "normal" in textures:
            level = grade(row["normal_valid"], LIMITS["mat_normal"])
            if level != "gut":
                add("mat_normal", level, name, f"Nur {de(100*row['normal_valid'])} % der Normal Map "
                    f"{textures['normal']['name']} enthalten gültige Tangentennormalen",
                    "Bild prüfen: Tangent Space, Non-Color, keine Farb- oder Höhenkarte im Normaleneingang.",
                    value=row["normal_valid"])
        for other in ("normal", "metallicRoughness", "occlusion"):
            if textures.get(other, {}).get("image", -1) == textures.get("baseColor", {}).get("image"):
                add("mat_shared_image", "problem", name, f"{SLOTS[other]} verwendet das Bild der Grundfarbe",
                    "Eigenes Bild für diesen Kanal backen und verbinden.")
        if "emissive" in textures and max(row["emissive_factor"]) == 0:
            add("mat_emissive", "hinweis", name, "Emissionstextur ohne Wirkung, der Faktor ist 0",
                "Emissionsstärke setzen oder die Textur entfernen.")
        if row["alpha_mode"] == "BLEND" and row["alpha_min"] > 0.99:
            add("mat_alpha", "hinweis", name, "Transparenz (BLEND) ohne durchsichtige Stelle, kann falsch sortieren",
                "Alpha auf Opaque stellen, für harte Kanten Alpha Clip nutzen.")
        for slot, tex in textures.items():
            if max(tex["size"]) > LIMITS["mat_texture_size"][0] or any(v & (v-1) for v in tex["size"]):
                add("mat_texture_size", "hinweis", name, f"{SLOTS[slot]} {tex['size'][0]} x {tex['size'][1]} px",
                    "Auf eine Zweierpotenz bis 4096 px bringen.", value=max(tex["size"]))
    if plain:
        add("mat_flat", "hinweis", names(plain),
            f"{number(len(plain), 'Material', 'Materialien')} nur mit Farbwert, ohne Farbtextur",
            "Wenn das Blatt Zeichnung oder Struktur zeigt, Farbe und Roughness backen.")
    if partly:
        add("mat_metallic", "info", names(partly), "Metallic über 0, bei Haut, Stein und Stoff unüblich", "")
    used = [r for r in rows if r["index"] is not None]
    missing = [c["name"] for c in compared if not c["materials"]]
    if len(compared) > 1 and len(used) == 1 and missing:
        open_colors = [c["name"] for c in compared if not c["materials"] and not c["ok"]]
        add("mat_single", "problem" if open_colors else "info", used[0]["name"],
            f"Ein Material für {len(compared)} Palettenfarben" +
            (f", es fehlen {names(open_colors)}" if open_colors else ", alle Farben in der Textur gefunden"),
            "Je Blattfarbe eine Materialzone anlegen oder die Farben in die gemeinsame Textur backen.")
    for c in compared:
        share, wrong = f"{de(100*c['share'], 2 if c['share'] < 0.1 else 1)} % der Oberfläche", c["each"][:1]
        if c["level"] == "gut":
            detail = f"Delta E {de(c['delta_e'])}" if wrong else "auf der Figur gefunden"
            add("mat_palette", "gut", c["name"], f"Blattfarbe getroffen, {detail}, {share}", "")
        elif not wrong:
            add("mat_palette", c["level"], c["name"], f"Kein Material mit diesem Namen, Blattfarbe "
                f"{show(c['target_rgb'])} "+("fehlt" if c["share"] < TRACE else f"nur auf {share} gefunden"),
                "Material mit diesem Namen anlegen oder Farbe in die Textur aufnehmen. Ist das Teil so klein, "
                "min_share in der Palette senken.", value=c["share"])
        elif c["delta_e"] > c["max_delta_e"]:
            wrong, others = wrong[0], [e["name"] for e in c["each"][1:] if e["delta_e"] > c["max_delta_e"]]
            double = wrong["name"].lower() != c["name"].lower() and re.search(r"\.\d{3,}$", wrong["name"])
            add("mat_palette", "problem", c["name"],
                f"Material {wrong['name']} zeigt {show(wrong['found_rgb'])} statt {show(c['target_rgb'])}, "
                f"Delta E {de(wrong['delta_e'])} (Grenze {c['max_delta_e']:g}), auf {de(100*wrong['share'])} % der "
                "Oberfläche"+(f". Ebenso {names(others)}" if others else ""),
                (f"Das doppelte Material durch {c['name']} ersetzen oder für seine eigene Farbe einen Kasten messen."
                 if double else "Grundfarbe auf den Blattwert setzen. Farbraum sRGB und dunkle Occlusion in der "
                 "Farbtextur prüfen."), value=wrong["delta_e"])
        elif c["level"] == "info":
            add("mat_palette", "info", c["name"], f"Blattfarbe getroffen, Delta E {de(c['delta_e'])}, aber nur auf "
                f"{share}. Bei kleinen Teilen wie Augen richtig, sonst die Flächenzuweisung prüfen", "")
        else:
            add("mat_palette", "problem", c["name"],
                f"Farbe stimmt, bedeckt aber nur {share} statt {de(100*c['min_share'], 2)} % (min_share)",
                "Materialzuweisung der Flächen prüfen. Ist das Teil so klein, min_share in der Palette senken.",
                value=c["share"])
    if unmeasured:
        add("mat_unmeasured", "hinweis", names(unmeasured),
            f"{number(len(unmeasured), 'Material', 'Materialien')} ohne Paletteneintrag, keine Blattfarbe gemessen",
            "Farbe mit material_quality.py palette messen, der Name des Kastens ist der Materialname.")
    if not any(f["level"] in ("problem", "hinweis") for f in found):
        add("mat_ok", "gut", names([r["name"] for r in used]),
            f"{number(len(used), 'Material', 'Materialien')} ohne Auffälligkeit"
            + ("" if compared else ", Blattfarben ohne --palette nicht geprüft"), "")
    elif not compared:
        add("mat_no_palette", "info", "Palette", "Blattfarben nicht geprüft, --palette fehlt", "")
    return found


def inspect(glb, palette=None):
    used = sorted({p.material for p in glb.parts}, key=lambda v: -1 if v is None else v)
    pairs = [measure(glb, index) for index in used]
    rows = [r for r, _ in pairs]
    compared, unmeasured = compare(palette, rows, [s for _, s in pairs]) if palette else ([], [])
    total = max(sum(r["area_m2"] for r in rows), 1e-30)
    for row in rows:
        row["share"] = row["area_m2"]/total
    findings = judge(rows, compared, unmeasured)
    unused = [m.get("name") or f"Material {i}" for i, m in enumerate(glb.materials) if i not in used]
    if unused:
        findings.append(finding("material", "mat_unused", "info", ", ".join(unused[:4]),
                                f"{number(len(unused), 'Material', 'Materialien')} ohne Fläche in der GLB"))
    return dict(materials=rows, palette=compared, color_difference="CIEDE2000, D65, Mittelwert in sRGB"), findings


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest="action", required=True)
    cmd = sub.add_parser("palette", help="Mediane Farben aus Kästen eines Blatts messen")
    cmd.add_argument("sheet", type=Path)
    cmd.add_argument("--box", nargs=5, action="append", required=True, metavar=("NAME", "X0", "Y0", "X1", "Y1"),
                     help="Name wie das Material in Blender, dann die Kastenecken. Mehrfach erlaubt.")
    cmd.add_argument("--out", type=Path, default=Path(".local/palette.json"))
    args = cli.parse_args(argv)
    if np is None:
        cli.error("NumPy und Pillow installieren: python -m pip install numpy pillow")
    try:
        data, notes = measure_sheet(args.sheet, args.box)
        dropped = keep_settings(args.out, data["materials"])
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    except (OSError, ValueError, ImportError) as exc:
        cli.error(str(exc))
    for name, entry in data["materials"].items():
        r, g, b = entry["rgb"]
        print(f"{name:20} RGB {r:3} {g:3} {b:3}  #{r:02x}{g:02x}{b:02x}  {notes[name]}")
    if dropped:
        print(f"Nicht mehr enthalten, weil kein Kasten genannt ist: {', '.join(dropped)}")
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
