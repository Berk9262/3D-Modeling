"""Parametrische Schnittteile in cm. Nur der Export lädt GarmentCode."""
import importlib
import json
import math
from pathlib import Path
import sys

import contract


SOURCE = Path(__file__).resolve().parents[1] / "external" / "GarmentCode"
SETUP = ("GarmentCode fehlt oder ist nicht startbereit. "
         "git submodule update --init --depth 1 external/GarmentCode und "
         "python -m pip install -r requirements-garment.txt ausführen. Siehe docs/kleidung.md.")


def cross(a, b, c):
    return (b[0]-a[0]) * (c[1]-a[1]) - (b[1]-a[1]) * (c[0]-a[0])


def intersects(a, b, c, d):
    for i in (0, 1):
        if max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]):
            return False
    return (cross(a, b, c) * cross(a, b, d) <= 0 and
            cross(c, d, a) * cross(c, d, b) <= 0)


def outline(name, points):
    if not name.strip() or not isinstance(points, list) or len(points) < 3:
        raise ValueError(f"Schnittteil {name!r} braucht einen Namen und mindestens drei Punkte.")
    for p in points:
        if not (isinstance(p, list) and len(p) == 2 and
                all(type(x) in (float, int) and math.isfinite(x) for x in p)):
            raise ValueError(f"{name} enthält ungültige Zentimeterwerte.")
    if points[0] != [0, 0]:
        raise ValueError(f"{name} muss im lokalen Ursprung [0, 0] beginnen.")
    edges = list(zip(points, points[1:] + points[:1]))
    for i, (a, b) in enumerate(edges):
        if math.dist(a, b) < 0.01:
            raise ValueError(f"{name} hat eine Nullkante oder eine Kante unter 0,01 cm.")
        c = points[i-1]
        if cross(c, a, b) == 0 and sum((x-y)*(z-y) for x, y, z in zip(c, a, b)) > 0:
            raise ValueError(f"{name} hat eine rückläufige Kante.")
        for j in range(i+2, len(edges)):
            if (i, j) != (0, len(edges)-1) and intersects(a, b, *edges[j]):
                raise ValueError(f"{name} hat einen Selbstschnitt an Kante {i} und {j}.")
    if abs(sum(cross(points[0], a, b) for a, b in edges)) < 1e-6:
        raise ValueError(f"{name} hat keine Fläche.")
    return [math.dist(a, b) for a, b in edges]


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {"panels_cm", "stitches"}:
        raise ValueError("Erwartet werden panels_cm und stitches.")
    panels, stitches = spec["panels_cm"], spec["stitches"]
    if not isinstance(panels, dict) or not panels or not isinstance(stitches, list):
        raise ValueError("Schnittteile oder Nahtliste fehlen.")
    lengths = {name: outline(name, pts) for name, pts in panels.items()}
    paired = set()
    endpoints = []
    for pair in stitches:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Jede Naht braucht zwei Kanten.")
        sides = []
        for ref in pair:
            if not (isinstance(ref, list) and len(ref) == 2 and isinstance(ref[0], str)
                    and ref[0] in lengths and type(ref[1]) is int
                    and 0 <= ref[1] < len(lengths[ref[0]])):
                raise ValueError(f"Unbekannte Kante {ref!r}.")
            name, index = ref
            if (name, index) in paired:
                raise ValueError(f"Kante {ref} doppelt vernäht.")
            paired.add((name, index))
            sides.append(lengths[name][index])
        # GarmentCode reverses the first edge of each regular seam.
        (a, i), (b, j) = pair
        endpoints.append([[[a, (i+1) % len(panels[a])], [b, j]],
                          [[a, i], [b, (j+1) % len(panels[b])]]])
        if abs(sides[0]-sides[1]) > 0.01:
            raise ValueError(f"Abweichende Nahtlängen bei {pair} in cm {sides}.")
    return {"panels": len(panels), "stitches": len(stitches),
            "open_edges": sum(map(len, lengths.values())) - len(paired),
            "seam_vertex_pairs": endpoints}


def validate_pattern(pattern):
    """Prüfe auch registrierte, bereits ausgegebene Schnitte ohne pygarment."""
    try:
        panels = pattern["panels"]
        points = {name: panel["vertices"] for name, panel in panels.items()}
        for panel in panels.values():
            n = len(panel["vertices"])
            ends = [edge["endpoints"] for edge in panel["edges"]]
            if ends != [[i, (i+1) % n] for i in range(n)]:
                raise ValueError("Schnittkanten sind nicht fortlaufend geschlossen.")
        if not isinstance(pattern["stitches"], list):
            raise ValueError("Nahtliste fehlt.")
        pairs = [[[r["panel"], r["edge"]] for r in pair] for pair in pattern["stitches"]]
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Schnittteile, Kanten oder Nähte sind unvollständig.") from exc
    spec = {"panels_cm": points, "stitches": pairs}
    validate(spec)
    return spec


def assemble(spec):
    module = SOURCE / "pygarment" / "__init__.py"
    if not module.is_file():
        raise ValueError(SETUP)
    sys.path.insert(0, str(SOURCE))
    try:
        try:
            pyg = importlib.import_module("pygarment")
        except (ImportError, OSError) as exc:
            raise ValueError(f"{SETUP} {exc}") from exc
        if Path(pyg.__file__).resolve() != module.resolve():
            raise ValueError("Eine andere pygarment-Kopie ist geladen. Mit neuem Python-Prozess starten.")
        garment = pyg.Component("Garment")
        pieces = {}
        for name, points in spec["panels_cm"].items():
            piece = pyg.Panel(name)
            piece.edges = pyg.EdgeSeqFactory.from_verts(*(p[:] for p in points), loop=True)
            garment.subs.append(piece)
            pieces[name] = piece
        for pair in spec["stitches"]:
            garment.stitching_rules.append(tuple(
                pyg.Interface(pieces[name], pieces[name].edges[i]) for name, i in pair))
        return garment.assembly().pattern
    finally:
        sys.path.pop(0)


def export(src, output=None):
    spec = contract.read(src)
    report = validate(spec)
    if output is None:
        return dict(report, mode="check")
    if output.exists() or output.suffix.lower() != ".json":
        raise ValueError("Für den Schnitt einen neuen JSON-Dateinamen wählen.")
    pattern = assemble(spec)
    if validate_pattern(pattern) != spec:
        raise ValueError("GarmentCode hat die Schnittpunkte oder die Nahtzuordnung verändert.")
    data = json.dumps(pattern, ensure_ascii=False, allow_nan=False, indent=2)
    with output.open("x", encoding="utf-8") as file:
        file.write(data + "\n")
    return dict(report, mode="GarmentCode", output=str(output), sha256=contract.digest(output))
