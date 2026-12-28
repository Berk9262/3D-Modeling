"""Local Dream Loop adaptation, see external/dream-loop for attribution and limits."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

from contract import digest, read, require
from pipeline_v2 import VIEWS, number, pixel_check
from sheet_check import DEVIATION, REGION, TARGET, conflicts, percent
from silhouette_probe import PAIRS, TITLES

TOLERANCE = .005      # smaller IoU losses are measurement noise
GROUND = 2            # percent of the figure height a part may reach below the ground line


def sheet_from_probe(probe):
    rows = []
    for key, field, views in (("height", "ref_height", VIEWS),
                              ("width", "ref_width", VIEWS[:2]), ("depth", "ref_width", VIEWS[2:4])):
        rows.append(dict(id=key, landmark="segmented envelope "+key,
                         values={v:probe["views"][v][field] for v in views}))
    return dict(views=list(VIEWS), projection=probe["projection"], scale=probe["scale"], measurements=rows)


def model_gaps(row, view, at_edge=False):
    """Deviations of one view from its drawing, worst place first."""
    title, gaps = TITLES[view], []
    score, error = number(row["iou"]), number(row["width_error"])
    require(0 <= score <= 1 and 0 <= error <= 200, "Invalid contour measurements")
    after = {"size": " Die abweichende Größe der Zeichnung ist dabei ausgeglichen.",
             "ground": " Die abweichende Bodenlinie der Zeichnung ist dabei ausgeglichen."}.get(row.get("cause"), "")
    for key, text in (("missing", "fehlt eine Fläche von"), ("extra", "steht eine Fläche über, Größe")):
        patch = row.get(key)  # not measured in older rounds
        if patch and number(patch["area_percent"]) > REGION and not at_edge:
            share = percent(patch["area_percent"])
            gaps.append(dict(view=view, metric=key+"_region", value=patch["area_percent"],
                             maximum=REGION, box=patch["box"], position=patch["position"],
                             explanation=f"{title}: {patch['position']} {text} {share}.{after}"))
    if score < TARGET:
        gaps.append(dict(view=view, metric="iou", value=score, minimum=TARGET,
                         explanation=f"{title}: Deckung {percent(100*score)}, "
                                     f"verlangt sind {percent(100*TARGET)}.{after}"))
    if view in VIEWS[:4] and error > DEVIATION:
        gaps.append(dict(view=view, metric="width_error_percent", value=error, maximum=DEVIATION,
                         explanation=f"{title}: Breite weicht um {percent(error)} ab, "
                                     f"erlaubt sind {percent(DEVIATION)}.{after}"))
    return gaps


def height_gaps(probe):
    """Scale and ground line follow the body, so a wrong height is a finding of its own."""
    if probe.get("scale_at_edge"):
        return [dict(metric="scale", value=None, explanation="Kein gemeinsamer Maßstab passt zu den Ansichten. "
                     "Erst die Grundproportionen von Rumpf, Kopf und Beinen prüfen, dann Einzelteile.")], []
    gaps, advisory = [], []
    error, below = number(probe.get("height_error", 0)), number(probe.get("below_ground_percent", 0))
    if abs(error) > DEVIATION:
        gaps.append(dict(metric="height_error_percent", value=error, maximum=DEVIATION, explanation=(
            f"Das Modell ist {percent(abs(error))} {'höher' if error > 0 else 'niedriger'} als gezeichnet, gemessen "
            "im Maßstab des Körpers. " + ("Hohe Spitzen wie Hörner, Fühler oder Kristalle kürzen." if error > 0
                                          else "Oben fehlt etwas oder eine Spitze ist zu kurz."))))
    if below > GROUND:
        gaps.append(dict(metric="below_ground_percent", value=below, maximum=GROUND, explanation=(
            f"Ein Teil des Modells reicht {percent(below)} der Höhe unter die Bodenlinie der Zeichnungen. "
            "Eine Kralle, Schwanz- oder Waffenspitze unter den Füßen anheben oder zu lange Beine kürzen.")))
    elif below < -GROUND:  # A camera looking down gives the same impression, so allow more
        (gaps if below < -DEVIATION else advisory).append(dict(
            metric="below_ground_percent", value=below, maximum=DEVIATION, explanation=(
                f"Das Modell endet {percent(-below)} der Höhe über der Bodenlinie der Zeichnungen. Beine oder "
                "Füße sind zu kurz, oder das Blatt ist nicht mit waagerechter Kamera gezeichnet.")))
    return gaps, advisory


def on_the_sheet(view, reason, gaps):
    """Findings of one view that no change of the model can solve."""
    return dict(kind="sheet_conflict", metric="drawing", views=[view], value=len(gaps), limit=0, decided=False,
                findings=gaps, explanation=f"{TITLES[view]}: {reason} Nicht am Modell ausgleichen.")


def critique(probe, previous=None):
    """Report each gap, never replace an independent visual verdict with a mean."""
    require(set(probe["views"]) == set(VIEWS), "All six views required")
    if previous is not None:
        for key in ("target_sha256", "config_sha256"):
            require(probe[key] == previous[key], "Different Dream Loop target or configuration")
        require(probe["input_sha256"] != previous["input_sha256"], "Unchanged candidate")
        critique(previous)
    sheet = pixel_check(sheet_from_probe(probe))
    drawings, valid = probe.get("drawings"), probe.get("valid", ())
    if drawings:
        sheet_conflicts = conflicts(drawings, valid)
    else:  # Rounds measured before the drawings were compared with each other
        sheet_conflicts = [dict(kind="sheet_conflict", metric=r["id"], value=r["deviation_percent"], limit=DEVIATION,
                                decided=False, explanation="Dieses Maß weicht zwischen den Zeichnungen ab.")
                           for r in sheet["measures"] if not r["ok"]]
    # Camera angle and perspective of a drawn three-quarter view are unknown. Older rounds were strict.
    loose = VIEWS[4:] if probe.get("three_quarter", "strict") == "advisory" else ()
    edge = probe.get("scale_at_edge", False)

    def fair(data, view):
        """The measurement that is free from a wrongly sized or placed drawing."""
        row = data["views"][view]
        return max((row, row.get("corrected", row)), key=lambda r: r["iou"])

    plain = {view: model_gaps(probe["views"][view], view, edge) for view in VIEWS}
    found = {view: model_gaps(fair(probe, view), view, edge) for view in VIEWS}
    # The model's outline from behind is the exact mirror image of its front, and its right side
    # that of the left. If two drawings contradict each other, one of them decides and the
    # difference of the other one cannot be a fault of the model.
    judge = {}
    disputed = {c["pair"] for c in sheet_conflicts if c.get("pair")}
    for name, pair in PAIRS.items():
        named = [v for v in pair if v in valid]
        if named or name in disputed:
            best = named[0] if named else min(pair, key=lambda v: (  # best without any correction
                bool(found[v]), bool(plain[v]), -fair(probe, v)["iou"]))
            judge[pair[pair[0] == best]] = best
    (gaps, advisory), blamed = height_gaps(probe), []
    for view in VIEWS:
        raw = plain[view]
        if view in judge:
            best, reason = TITLES[judge[view]], "Beide Zeichnungen widersprechen sich"
            if judge[view] in valid:
                reason = "Laut Maskenkonfiguration gilt die Gegenansicht"
            if raw:
                blamed.append(on_the_sheet(view, f"{reason}, geprüft wird die Ansicht {best}.", raw))
                blamed[-1]["decided"] = judge[view] in valid
            continue
        (advisory if view in loose else gaps).extend(found[view])
        if raw and not found[view] and view not in loose:
            row = probe["views"][view]["corrected"]
            off = row["height_percent"]
            blamed.append(on_the_sheet(view, (
                f"Der Umriss passt, sobald man die Größe der Zeichnung angleicht. Sie ist {percent(abs(off))} zu "
                f"{'groß' if off > 0 else 'klein'} gezeichnet. Die Ansicht in gleicher Höhe neu zeichnen."
                if row["cause"] == "size" else
                f"Der Umriss passt, sobald man die Zeichnung um {percent(abs(off))} der Höhe nach "
                f"{'unten' if off > 0 else 'oben'} schiebt. Sie steht nicht auf der Bodenlinie der übrigen "
                "Ansichten, meist blickt die Kamera nicht waagerecht. Die Ansicht neu zeichnen."), raw))
    sheet_conflicts += blamed
    comparable = previous is not None and previous.get("measure") == probe.get("measure")
    delta, regressions = {}, []
    for view in VIEWS if previous is not None else ():
        delta[view] = round(fair(probe, view)["iou"]-fair(previous, view)["iou"], 6)
        if comparable and delta[view] < -TOLERANCE and view not in judge:
            if view in loose:
                advisory.append(dict(view=view, metric="iou_delta", value=delta[view], minimum=-TOLERANCE,
                                     explanation=f"{TITLES[view]}: schlechter als in der Vorrunde."))
            else:
                regressions.append(view)
    whole = ("height_error_percent", "below_ground_percent")
    if gaps:
        first = max(gaps, key=lambda g: (g["metric"] == "scale", g["metric"] in whole, abs(g["value"] or 0) if (
            g["metric"] in whole or g["metric"].endswith("_region")) else 0))
        step = "Größte Abweichung zuerst: "+first["explanation"]
    elif regressions:
        step = "Schlechter als die Vorrunde: "+", ".join(TITLES[v] for v in regressions)
    elif not all(c["decided"] for c in sheet_conflicts):
        step = ("Modell liegt in den Grenzen. Widersprüche im Blatt mit der Person klären, siehe sheet_conflicts. "
                "Nicht am Modell ausgleichen.")
    elif advisory:
        step = "Hinweise unter advisory ansehen. Winkel und Kamerahöhe der Zeichnungen sind nicht sicher bekannt."
    else:
        step = "Unabhängige Sichtprüfung beauftragen."
    if previous is not None and not comparable:
        step += " Die Vorrunde wurde mit einer älteren Messung erstellt, für einen Vergleich neu messen."
    return dict(state="rework" if gaps or regressions else "independent_review_required",
                sheet=sheet, sheet_conflicts=sheet_conflicts, judged_by=judge, gaps=gaps,
                advisory=advisory, regressions=regressions, iou_delta=delta,
                weakest=min((v for v in VIEWS if v not in loose and v not in judge),
                            key=lambda v: fair(probe, v)["iou"]),
                next_step=step, visual_score=None, render_authorized=False)


def measure(glb, target, settings, output, blender, previous, timeout, env):
    probe = output / "silhouette.json"
    picture = output / "overlay.png"
    files = [glb, target, settings]
    hashes = [digest(x) for x in files]
    command = [sys.executable, str(Path(__file__).with_name("silhouette_probe.py")),
               *map(str, files), str(probe), "--blender", str(blender), "--overlay", str(picture)]
    subprocess.run(command, check=True, timeout=timeout, env=env, stdout=subprocess.DEVNULL)
    data = read(probe)
    digest(picture)
    require(hashes == [digest(x) for x in files] == [
        data[k] for k in ("input_sha256", "target_sha256", "config_sha256")],
        "Probe or target changed")
    sheet = output/"sheet.json"
    with sheet.open("x", encoding="utf-8") as file:
        json.dump(sheet_from_probe(data), file, indent=2)
    if previous:
        previous = shutil.copyfile(previous, output/"previous.json")
    result = critique(data, read(previous) if previous else None)
    with (output/"pixel.json").open("x", encoding="utf-8") as file:
        json.dump(dict(result["sheet"], input_sha256=digest(sheet)), file, indent=2)
    if previous:
        result["previous_sha256"] = digest(previous)
    return result
