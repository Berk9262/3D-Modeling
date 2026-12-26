"""Local Dream Loop adaptation, see external/dream-loop for attribution and limits."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

from contract import digest, read, require
from pipeline_v2 import VIEWS, number, pixel_check


def sheet_from_probe(probe):
    rows = []
    for key, field, views in (("height", "ref_height", VIEWS),
                              ("width", "ref_width", VIEWS[:2]), ("depth", "ref_width", VIEWS[2:4])):
        rows.append(dict(id=key, landmark="segmented envelope "+key,
                         values={v:probe["views"][v][field] for v in views}))
    return dict(views=list(VIEWS), projection=probe["projection"], scale=probe["scale"], measurements=rows)



def critique(probe, previous=None):
    """Report each gap, never replace an independent visual verdict with a mean."""
    require(set(probe["views"]) == set(VIEWS), "All six views required")
    if previous is not None:
        for key in ("target_sha256", "config_sha256"):
            require(probe[key] == previous[key], "Different Dream Loop target or configuration")
        require(probe["input_sha256"] != previous["input_sha256"], "Unchanged candidate")
        critique(previous)
    sheet = pixel_check(sheet_from_probe(probe))
    gaps = [dict(metric=r["id"], value=r["deviation_percent"], maximum=5)
            for r in sheet["measures"] if not r["ok"]]
    delta, regressions = {}, []
    for view in VIEWS:
        row = probe["views"][view]
        score, error = number(row["iou"]), number(row["width_error"])
        require(0 <= score <= 1 and 0 <= error <= 200, "Invalid contour measurements")
        if score < .85:
            gaps.append(dict(view=view, metric="iou", value=score, minimum=.85))
        if view in VIEWS[:4] and error > 5:
            gaps.append(dict(view=view, metric="width_error_percent", value=error, maximum=5))
        if previous is not None:
            base = previous["views"][view]
            delta[view] = round(score-base["iou"], 6)
            if delta[view] < 0:
                regressions.append(view)
    weakest = min(VIEWS, key=lambda v: probe["views"][v]["iou"])
    return dict(state="rework" if gaps or regressions else "independent_review_required",
                sheet=sheet, gaps=gaps, regressions=regressions, iou_delta=delta, weakest=weakest,
                next_step=("check camera and occlusion before depth edits" if weakest in VIEWS[4:]
                           else "compare orthographic landmarks and extremities"),
                visual_score=None, render_authorized=False)


def measure(glb, target, settings, output, blender, previous, timeout, env):
    probe = output / "silhouette.json"
    files = [glb, target, settings]
    hashes = [digest(x) for x in files]
    command = [sys.executable, str(Path(__file__).with_name("silhouette_probe.py")),
               *map(str, files), str(probe), "--blender", str(blender)]
    subprocess.run(command, check=True, timeout=timeout, env=env, stdout=subprocess.DEVNULL)
    data = read(probe)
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
