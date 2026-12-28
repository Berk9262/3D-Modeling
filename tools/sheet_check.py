"""Prüft das Ansichtenblatt vor dem Modellieren. Ohne Modell, ohne Blender, ohne Netzwerk.

python tools/workflow.py v2 sheet blatt.png ansichten.json --propose
python tools/workflow.py v2 sheet blatt.png ansichten.json --report blatt.json --masks masken.png

--propose sucht die sechs Felder in einem Raster mit drei Spalten und zwei Reihen und
schreibt eine fertige Maskenkonfiguration. Der zweite Aufruf vergleicht die Zeichnungen
untereinander. Widersprüche im Blatt kann kein Modell ausgleichen. Gilt nach Absprache
eine der beiden Zeichnungen, steht sie als "valid": ["front"] in der Konfiguration.
masken.png hat die Größe des Blattes und lässt sich von Hand verbessern und mit "binary"
weiterverwenden.
Benötigt NumPy und Pillow.
"""
import hashlib
import json
from pathlib import Path
import sys

import silhouette_probe as probe

# Reihenfolge aus prompts/sheets/01-ansichten.md, zeilenweise von links oben
ORDER = ("front", "three_quarter_front", "left", "back", "three_quarter_back", "right")
ANGLES = dict(probe.CARDINAL, three_quarter_front=35, three_quarter_back=145)

TARGET = .85          # verlangte Deckung je Ansicht
AGREEMENT = TARGET+.02  # darunter träfe selbst ein exaktes Modell der einen Zeichnung die andere nicht
DEVIATION = 5         # erlaubter Unterschied vergleichbarer Maße in Prozent
REGION = 1.5          # größte zusammenhängende Fehlstelle in Prozent der Figurenfläche
OPENING = 1.0         # ab dieser Größe wird eine eingeschlossene Lücke gemeldet


def deviation(values):
    return 200*(max(values)-min(values))/(max(values)+min(values))


def median(values):
    values = sorted(values)
    return (values[(len(values)-1)//2]+values[len(values)//2]) / 2


def percent(value):
    return f"{value:.1f}".replace(".", ",") + " %"


def conflicts(drawings, valid=()):
    """Widersprüche zwischen den Zeichnungen mit einer Handlungsempfehlung.

    valid nennt die Ansichten, für die sich die Person entschieden hat. Betrifft ein
    Widerspruch nur noch deren Gegenansicht, gilt er als entschieden ("decided").
    """
    views, titles, found = drawings["views"], probe.TITLES, []
    ruled_out = {v for pair in probe.PAIRS.values() for v in pair if v not in valid and set(pair) & set(valid)}

    def add(metric, names, value, limit, text, pair=None):
        found.append(dict(kind="sheet_conflict", metric=metric, views=list(names), value=round(value, 2),
                          limit=limit, decided=bool(ruled_out & set(names) if pair else set(names) <= ruled_out),
                          explanation=text, **({"pair": pair} if pair else {})))

    for name, row in views.items():
        if row["border"]:
            add("border", [name], len(row["border"]), 0,
                f"Ansicht {titles[name]} stößt am Feldrand an ({', '.join(row['border'])}). Den Kasten größer wählen. "
                "Ist die Figur im Bild selbst abgeschnitten, die Ansicht mit mehr Rand neu zeichnen.")
    heights = {name: row["height"] for name, row in views.items()}
    spread = deviation(heights.values())
    if spread > DEVIATION:
        middle = median(heights.values())
        far = sorted((n for n in heights if abs(heights[n]/middle-1) > DEVIATION/200),
                     key=lambda n: -abs(heights[n]-middle))
        add("height", far, spread, DEVIATION,
            f"Die Figur ist nicht überall gleich hoch ({min(heights.values())} bis {max(heights.values())} px, "
            f"Unterschied {percent(spread)}). Vom mittleren Wert {middle:.0f} px weichen ab: "
            + ", ".join(f"{titles[n]} {heights[n]} px" for n in far)
            + ". Diese Ansichten in gleicher Größe und ohne Kamerahöhe neu zeichnen.")
    for name, metric in (("front_back", "width"), ("left_right", "depth")):
        pair = drawings["pairs"][name]
        one, two = pair["views"]
        both = f"{titles[one]} und {titles[two]}"
        chosen = [titles[v] for v in (one, two) if v in valid]
        decide = (f"Entschieden ist: Es gilt die Ansicht {chosen[0]}." if chosen else
                  "Eine der beiden neu zeichnen oder entscheiden, welche gilt, und das mit \"valid\" in der "
                  "Maskenkonfiguration und im Vertrag festhalten.")
        sizes = [views[v]["width"] for v in (one, two)]
        if deviation(sizes) > DEVIATION:
            add(metric, (one, two), deviation(sizes), DEVIATION,
                f"{both} sind verschieden breit ({sizes[0]} und {sizes[1]} px, Unterschied "
                f"{percent(deviation(sizes))}). Beide zeigen dieselbe Figur und müssen gleich breit sein. {decide}", name)
        if pair["unmirrored_iou"] > pair["iou"]+.05:
            add("mirroring", (one, two), 100*pair["unmirrored_iou"], round(100*pair["iou"], 2),
                f"{both} decken sich ohne Spiegelung besser als gespiegelt. " + (
                    "Beide Profile schauen in dieselbe Richtung. Im linken Profil zeigt der Kopf nach links, im "
                    "rechten nach rechts. " if name == "left_right" else
                    "Ein einseitiges Merkmal sitzt auf der falschen Körperseite. ") + decide, name)
        patch, seen, other = max(((pair["only_first"], one, two), (pair["only_second"], two, one)),
                                 key=lambda entry: entry[0]["area_percent"])
        if pair["iou"] >= AGREEMENT and patch["area_percent"] <= REGION:
            continue
        text = (f"Die Umrisse {titles[one]} und {titles[two]} (gespiegelt) decken sich nur zu "
                f"{percent(100*pair['iou'])}. Ein Modell kann beide zugleich höchstens zu "
                f"{percent(100*pair['upper_bound'])} treffen. ")
        if patch["area_percent"]:
            text += (f"Größter Unterschied: {percent(patch['area_percent'])} der Fläche, {patch['position']} "
                     f"in der Ansicht {titles[one]} gesehen. Das zeigt nur die Ansicht {titles[seen]}, "
                     f"nicht die Ansicht {titles[other]}. ")
        size, moved = pair["same_size_iou"], pair.get("moved_iou", 0)
        if max(size, moved) > pair["iou"]+.05 and size >= moved:
            small = min(pair["views"], key=lambda v: views[v]["height"])
            text += (f"Auf gleiche Höhe gebracht wären es {percent(100*size)}. "
                     f"Die Ansicht {titles[small]} ist also vor allem zu klein gezeichnet. ")
        elif moved > pair["iou"]+.05:
            down = pair["moved_down_px"]
            low = titles[two if down > 0 else one]
            text += (f"Schiebt man die Ansicht {titles[two]} um {abs(down)} px nach {'unten' if down > 0 else 'oben'}, "
                     f"wären es {percent(100*moved)}. In der Ansicht {low} hängt also ein Teil unter die Füße. "
                     "Wahrscheinliche Ursache ist die Kamerahöhe. Die Kamera blickt nicht waagerecht auf die Figur. ")
        if pair["iou"] < AGREEMENT:
            add("contour", (one, two), 100*pair["iou"], round(100*AGREEMENT, 2), text+decide, name)
        else:
            add("contour_region", (one, two), patch["area_percent"], REGION, text+decide, name)
    return found


def hints(drawings):
    """Stellen, die nur ein Blick auf die Maske klären kann."""
    return [f"{probe.TITLES[name]}: eingeschlossene Stelle in Hintergrundfarbe, {row['opening']['position']}, "
            f"{percent(row['opening']['area_percent'])} der Fläche. Bei einer echten Lücke ist das richtig. "
            "Liegt dort ein helles Körperteil, fehlt es in der Maske und das Blatt braucht einen anderen Hintergrund."
            for name, row in drawings["views"].items() if row["opening"]["area_percent"] >= OPENING]


def review(drawings, valid=()):
    found = conflicts(drawings, valid)
    return dict(ok=all(c["decided"] for c in found), views=drawings["views"], pairs=drawings["pairs"],
                valid=list(valid), sheet_conflicts=found, hints=hints(drawings))


def cuts(spans, parts, length, what):
    """Teilt die Belegung einer Achse an ihren breitesten Lücken in gleich viele Felder."""
    blocks = []
    for start, end in sorted(spans):
        if blocks and start <= blocks[-1][1]:
            blocks[-1][1] = max(end, blocks[-1][1])
        else:
            blocks.append([start, end])
    gaps = sorted(((b[0]-a[1], (a[1]+b[0])//2) for a, b in zip(blocks, blocks[1:])), reverse=True)[:parts-1]
    if len(gaps) < parts-1:
        raise ValueError(f"Keine {parts} getrennten {what} gefunden. Die Ansichten berühren oder überlappen sich "
                         "oder der Hintergrund ist nicht gleichmäßig. Kästen von Hand eintragen.")
    return [0, *sorted(middle for _, middle in gaps), length]


def propose(data, order=ORDER):
    """Sechs Kästen aus den Figuren im Raster drei mal zwei, zeilenweise benannt."""
    import io
    import numpy as np
    from PIL import Image

    if sorted(order) != sorted(probe.VIEWS):
        raise ValueError("--order braucht jede Ansicht genau einmal: " + ",".join(ORDER))
    with Image.open(io.BytesIO(data), formats=["PNG"]) as sheet:
        width, height = sheet.size
        image = sheet.convert("RGB")
    image.thumbnail((1600, 1600))
    rgb = np.asarray(image)
    factor = width/image.width

    def spans(part, axis):
        labels, sizes = probe.label(probe.opened(probe.foreground(part), 1))
        boxes = [probe.bounds(labels == i) for i in range(1, len(sizes))]
        return [(box[axis], box[axis+2]) for box in boxes]

    rows = cuts(spans(rgb, 1), 2, len(rgb), "Reihen")
    views, names = {}, iter(order)
    for top, bottom in zip(rows, rows[1:]):
        columns = cuts(spans(rgb[top:bottom], 0), 3, rgb.shape[1], "Ansichten in einer Reihe")
        for left, right in zip(columns, columns[1:]):
            name = next(names)
            box = [min(round(v*factor), full) for v, full in
                   zip((left, top, right, bottom), (width, height, width, height))]
            views[name] = dict(box=box, yaw=ANGLES[name])
    config = dict(segmentation=dict(method="background"), views={name: views[name] for name in probe.VIEWS})
    probe.validate(config, width, height)
    return config


def save_masks(masks, config, data, path):
    """Weiß auf Schwarz in Blattgröße, mit denselben Kästen als "binary" verwendbar."""
    import io
    from PIL import Image

    with Image.open(io.BytesIO(data)) as sheet:
        board = Image.new("L", sheet.size)
    for name, (mask, _) in masks.items():
        board.paste(Image.fromarray(mask), tuple(config["views"][name]["box"][:2]))
    with path.open("xb") as file:
        board.save(file, format="PNG")


def register(p):
    p.add_argument("sheet", type=Path, help="Ansichtenblatt als PNG")
    p.add_argument("config", type=Path, nargs="?", help="Maskenkonfiguration, mit --propose neue Datei dafür")
    p.add_argument("--propose", action="store_true", help="Sechs Kästen vorschlagen und Konfiguration ausgeben")
    p.add_argument("--order", default=",".join(ORDER), help="Ansichten zeilenweise von links oben, mit Komma getrennt")
    p.add_argument("--report", type=Path, help="Neue JSON-Datei für den Bericht")
    p.add_argument("--masks", type=Path, help="Neue PNG-Datei mit den erkannten Masken")


def run(args):
    from PIL import UnidentifiedImageError

    from contract import unique

    data = args.sheet.read_bytes()
    try:
        if args.propose:
            config = propose(data, tuple(name.strip() for name in args.order.split(",")))
            if args.config:
                with args.config.open("x", encoding="utf-8") as file:
                    json.dump(config, file, indent=2)
            print("Vorschlag. Kästen und Reihenfolge der Ansichten am Blatt prüfen, dann v2 sheet mit --masks starten.",
                  file=sys.stderr)
            return config
        if not args.config:
            raise ValueError("Maskenkonfiguration angeben oder mit --propose vorschlagen lassen")
        raw = args.config.read_bytes()
        config = json.loads(raw, object_pairs_hook=unique)
        masks = probe.masks_from_png(data, config)
    except UnidentifiedImageError as exc:
        raise ValueError("Das Ansichtenblatt muss eine PNG-Datei sein") from exc
    result = review(probe.drawings(masks), config.get("valid", ()))
    for key, content in (("sheet", data), ("config", raw)):
        result[key+"_sha256"] = hashlib.sha256(content).hexdigest()
    if args.masks:
        save_masks(masks, config, data, args.masks)
    if args.report:
        with args.report.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2, ensure_ascii=False, allow_nan=False)
    return result
