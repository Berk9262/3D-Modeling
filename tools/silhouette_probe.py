"""Numerical GLB silhouette coverage without a camera, lights or rendering.

python tools/silhouette_probe.py in.glb sheet.png config.json out.json --blender /path/to/blender [--overlay gaps.png]

Requires NumPy and Pillow in the calling Python environment. Use the same PNG
and config for every comparison. See examples/v2-silhouette.json. Boxes use
[left, top, right, bottom] in pixels, right/bottom excluded.
Segmentation methods:
  background             every colour that differs from the evenly coloured panel
                         background. A soft neutral ground shadow is removed.
                         Optional "distance_gt" (1..255) fixes the threshold.
  binary                 six prepared white-on-black masks in one PNG
  chroma_or_dark_center  only the four-connected foreground component under the
                         box center. RGB thresholds are strict.
Check the masks first with "workflow.py v2 sheet". Transparency and materials
do not affect mesh coverage. Model faces -Y, Z up. Yaw is measured in degrees
about Z, 90 shows the left side of the figure. All views share one scale and one
ground line. A view whose drawn height differs from the others is measured again
at its own size ("corrected"), to tell a fault of the sheet from one of the model.
The overlay is a measurement picture of two masks, not a render of the model.
Optional "valid": ["front", "left"] names the drawing that counts when front and
back or both profiles contradict each other.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


CARDINAL = {"front": 0, "back": 180, "left": 90, "right": -90}
VIEWS = (*CARDINAL, "three_quarter_front", "three_quarter_back")
TITLES = dict(front="Front", back="Rücken", left="Linkes Profil", right="Rechtes Profil",
              three_quarter_front="Dreiviertel vorne", three_quarter_back="Dreiviertel hinten")
PAIRS = dict(front_back=("front", "back"), left_right=("left", "right"))
MEASURE = 3           # raise when IoU values of two rounds stop being comparable

# Common scale: search range around the height-based scale and least gain in median IoU.
# A body without head and horns is easily 27 % lower than the drawing.
SCALE_RANGE, SCALE_GAIN = .35, .003
# Common ground line: a claw or sword tip below the feet must not lift the whole figure.
GROUND_RANGE, GROUND_GAIN = .2, .01  # share of the figure height, least gain in median IoU
SHIFT_RANGE = .3      # horizontal search per view as share of the figure width
SIZE_NOISE = .01      # drawn heights this close to the median need no second measurement
# Local faults: ignore contour rims up to 2 x RIM of the figure height.
RIM = .01
# Background method, distances in 8-bit RGB steps, lengths as share of the figure height.
DISTANCE = 10         # least distance to the background
MIN_PART = .003       # smaller detached parts (dust, letters) are dropped, share of the figure area
MIN_GAP = .001        # smaller background-colored spots inside the figure are highlights, not gaps
SHADOW_ZONE = .3      # ground shadow only this far above the ground line
SHADOW_DARK = .4      # darker than this share of the background is never a shadow
SHADOW_HUE = 9        # tolerated colour cast of a shadow
SHADOW_EDGE = 3       # deviation from the four neighbors' mean, a shadow is smoother
PANEL = 512           # larger panels are segmented at about this size, edges depend on the resolution


def extract(source, output):
    """Blender-side worker. Include both rigid and skinned scene geometry."""
    import bpy
    import numpy as np

    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=source):
        raise ValueError("Blender GLB import failed")
    scene = bpy.context.scene
    # Some Blender versions create hidden mesh widgets for imported bones.
    bone_widgets = {bone.custom_shape for obj in scene.objects if obj.type == "ARMATURE"
                    for bone in obj.pose.bones if bone.custom_shape is not None}
    for obj in scene.objects:
        if obj.type == "ARMATURE":
            obj.data.pose_position = "REST"
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    vertices, triangles = [], []
    for obj in scene.objects:
        if obj.type != "MESH" or obj in bone_widgets:
            continue
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            offset = len(vertices)
            vertices.extend(tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices)
            triangles.extend(tuple(offset + k for k in tri.vertices) for tri in mesh.loop_triangles)
        finally:
            evaluated.to_mesh_clear()
    if not triangles:
        raise ValueError("No triangles in scene")
    np.savez(output, xyz=np.array(vertices), indices=np.array(triangles),
             blender_version=bpy.app.version_string)


def validate(config, width, height):
    if not isinstance(config, dict) or set(config)-{"three_quarter", "valid"} != {"views", "segmentation"}:
        raise ValueError("Expected views and segmentation")
    if config.get("three_quarter", "advisory") not in ("advisory", "strict"):
        raise ValueError("three_quarter is advisory or strict")
    named = config.get("valid", [])
    if (not isinstance(named, list) or any(not isinstance(v, str) or v not in CARDINAL for v in named)
            or any(sum(v in pair for v in named) > 1 for pair in PAIRS.values())):
        raise ValueError("valid names at most one view of front/back and one of left/right")
    views = config["views"]
    if not isinstance(views, dict) or set(views) != set(VIEWS):
        raise ValueError("Expected six distinct views")
    previous = []
    for name in VIEWS:
        panel = views[name]
        if not isinstance(panel, dict) or set(panel) != {"box", "yaw"}:
            raise ValueError("Each view requires only a box and yaw")
        yaw, box = panel["yaw"], panel["box"]
        if type(yaw) not in (int, float) or not -180 <= yaw <= 180:
            raise ValueError("Invalid yaw")
        if name in CARDINAL:
            valid = yaw == CARDINAL[name]
        elif name == "three_quarter_front":
            valid = 0 < abs(yaw) < 90
        else:
            valid = 90 < abs(yaw) < 180
        if not valid:
            raise ValueError("Wrong yaw for " + name)
        if not isinstance(box, list) or len(box) != 4 or any(type(i) is not int for i in box):
            raise ValueError("Expected four pixel coordinates")
        x, y, r, d = box
        if not (0 <= x < r <= width and 0 <= y < d <= height):
            raise ValueError("Panel outside PNG")
        if any(x < c and a < r and y < e and b < d for a, b, c, e in previous):
            raise ValueError("Overlapping panels")
        previous.append(box)
    params = config["segmentation"]
    if params in ({"method": "binary"}, {"method": "background"}):
        return
    if isinstance(params, dict) and set(params) == {"method", "distance_gt"}:
        if (params["method"] == "background" and type(params["distance_gt"]) is int
                and 1 <= params["distance_gt"] <= 255):
            return
    if not (isinstance(params, dict) and params.get("method") == "chroma_or_dark_center"
            and set(params) == {"method", "chroma_gt", "max_rgb_lt"}
            and all(type(params[k]) is int and 0 <= params[k] <= 255
                    for k in ("chroma_gt", "max_rgb_lt"))):
        raise ValueError("Invalid segmentation configuration")


def label(mask, diagonal=True):
    """Connected components by joining runs. Returns labels from 1 and sizes[label]."""
    import numpy as np

    h, w = mask.shape
    edges = np.diff(np.pad(mask, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    y, start = np.nonzero(edges == 1)
    end = np.nonzero(edges == -1)[1]
    row, reach = w+2, int(diagonal)
    first = np.searchsorted(y*row+end, (y-1)*row+start+1-reach)
    last = np.searchsorted(y*row+start, (y-1)*row+end+reach)
    parent = list(range(len(y)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (lo, hi) in enumerate(zip(first.tolist(), last.tolist())):
        for j in range(lo, hi):
            parent[find(i)] = find(j)
    roots, ids = np.unique([find(i) for i in range(len(y))], return_inverse=True)
    steps = np.zeros((h, w+1), dtype=np.int32)
    steps[y, start], steps[y, end] = ids+1, -ids-1
    sizes = np.bincount(ids+1, weights=end-start, minlength=len(roots)+1).astype(int)
    return np.cumsum(steps, axis=1)[:, :w], sizes


def count(mask, radius):
    """Number of set pixels in the square around each pixel."""
    import numpy as np

    total = np.pad(np.pad(mask, radius).astype(np.int32).cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    n = 2*radius+1
    return total[n:, n:] - total[:-n, n:] - total[n:, :-n] + total[:-n, :-n]


def opened(mask, radius):
    """Remove everything thinner than 2 x radius + 1 pixels."""
    return count(count(mask, radius) == (2*radius+1)**2, radius) > 0


def shift_max(values):
    """Largest value inside 3 x 3 pixels."""
    import numpy as np

    padded = np.pad(values, 1, mode="edge")
    rows = np.maximum(np.maximum(padded[:-2], padded[1:-1]), padded[2:])
    return np.maximum(np.maximum(rows[:, :-2], rows[:, 1:-1]), rows[:, 2:])


def strongest(channels):
    """Largest absolute channel value of each pixel."""
    import numpy as np

    channels = np.abs(channels)
    return np.maximum(np.maximum(channels[:, :, 0], channels[:, :, 1]), channels[:, :, 2])


def bounds(mask):
    import numpy as np

    y, x = np.nonzero(mask.any(axis=1))[0], np.nonzero(mask.any(axis=0))[0]
    return int(x[0]), int(y[0]), int(x[-1])+1, int(y[-1])+1


def backdrop(rgb):
    """Fit a smooth background to the panel border. Tolerates gradients and vignettes."""
    import numpy as np

    h, w = rgb.shape[:2]
    y, x = np.mgrid[-1:1:h*1j, -1:1:w*1j]
    terms = np.stack([np.ones_like(x), x, y, x*y, x*x, y*y], axis=-1)
    ring = np.ones((h, w), dtype=bool)
    margin = max(2, min(h, w)//50)
    ring[margin:h-margin, margin:w-margin] = False
    colors, known = rgb[ring], terms[ring]
    keep = np.abs(colors-np.median(colors, axis=0)).max(axis=1) < 40
    for _ in range(4):
        fit = np.linalg.lstsq(known[keep], colors[keep], rcond=None)[0]
        error = np.abs(colors-known@fit).max(axis=1)
        noise = float(np.median(error[keep]))
        keep = error <= max(6, 4*noise)
        if not keep.any():
            raise ValueError("Uneven panel background")
    return terms@fit, noise


def foreground(rgb, limit=None):
    """Method "background": all parts that differ from the panel background."""
    import numpy as np
    from PIL import Image

    step = max(1, round(min(rgb.shape[:2])/PANEL))
    if step > 1:
        small = foreground(np.asarray(Image.fromarray(rgb.astype(np.uint8)).reduce(step)), limit)
        return np.asarray(Image.fromarray(small).convert("L").resize(rgb.shape[1::-1], Image.BILINEAR)) > 127
    rgb = rgb.astype(float)
    back, noise = backdrop(rgb)
    distance = strongest(rgb-back)
    if limit is None:
        limit = max(DISTANCE, 4*noise)
    plain = distance <= limit
    parts, sizes = label(~plain)
    if not sizes.sum():
        return ~plain
    main = np.append(0, sizes[1:]) >= MIN_PART*sizes.sum()
    _, top, _, bottom = bounds(main[parts])
    height = bottom-top

    # A shadow is the background color times a factor, without texture or hard edges.
    shade = (rgb*back).sum(axis=2) / np.maximum((back*back).sum(axis=2), 1)
    cast = strongest(rgb-shade[:, :, None]*back)
    padded = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    mean = (padded[2:, 1:-1]+padded[:-2, 1:-1]+padded[1:-1, 2:]+padded[1:-1, :-2]) / 4
    edge = strongest(rgb-mean)
    low = np.arange(len(rgb))[:, None] > bottom-SHADOW_ZONE*height
    grey = low & ~plain & (shade < 1) & (shade > SHADOW_DARK) & (cast < SHADOW_HUE)

    # Grow from the open background into the shadow. The figure's edge stops it, a weak
    # spot in that edge must be wider than a contour rim to let the shadow through.
    # Gaps between the legs count as open background, small highlights do not.
    rim = max(1, round(RIM*height))
    soft = max(SHADOW_EDGE, 2*noise)
    smooth = plain | grey & (shift_max(edge) < soft)
    areas, sizes = label(opened(smooth, rim) & smooth, diagonal=False)
    open_pixels = np.bincount(areas.ravel(), weights=plain.ravel(), minlength=len(sizes))
    is_open = open_pixels > MIN_GAP*(~plain).sum()
    is_open[np.concatenate((areas[0], areas[-1], areas[:, 0], areas[:, -1]))] = True
    is_open[0] = False
    ground = is_open[areas]
    wider = plain | grey & (shift_max(edge) < 2*soft)  # a few more pixels, up to the feet
    for step in range(3*rim+2):
        padded = np.pad(ground, 1)
        beside = padded[2:, 1:-1] | padded[:-2, 1:-1] | padded[1:-1, 2:] | padded[1:-1, :-2]
        ground |= beside & (wider if step <= 3*rim else plain | grey & (edge < 2*soft))
    areas, _ = label(ground | plain & low, diagonal=False)  # clear rest of a narrow gap
    mask = ~(np.isin(areas, np.unique(areas[ground])) & (areas > 0))
    # Thin rest of a contact shadow under the feet
    mask &= ~(grey & ~opened(mask, rim) & (count(ground & grey, rim) > 0))
    parts, sizes = label(mask)
    return (np.append(0, sizes[1:]) >= MIN_PART*sizes.sum())[parts] & mask


def segment(rgb, params):
    import numpy as np

    if params["method"] == "background":
        return foreground(rgb, params.get("distance_gt"))
    if params["method"] == "binary":
        if not np.all((rgb == 255).all(axis=2) | (rgb == 0).all(axis=2)):
            raise ValueError("Binary panels must be white on black")
        return rgb[:, :, 0] == 255
    peak = rgb.max(axis=2)
    mask = (peak-rgb.min(axis=2) > params["chroma_gt"]) | (peak < params["max_rgb_lt"])
    parts, _ = label(mask, diagonal=False)
    center = parts[mask.shape[0]//2, mask.shape[1]//2]
    return (parts == center) & mask


def masks_from_png(data, config):
    import numpy as np
    from PIL import Image

    masks = {}
    with Image.open(io.BytesIO(data), formats=["PNG"]) as sheet:
        validate(config, *sheet.size)
        if sheet.width * sheet.height > 32_000_000 or sheet.n_frames != 1:
            raise ValueError("Expected a single PNG sheet up to 32 megapixels")
        for name in VIEWS:
            panel = sheet.crop(config["views"][name]["box"]).convert("RGBA")
            if panel.getextrema()[3] != (255, 255):
                raise ValueError("Flatten transparency first: " + name)
            mask = segment(np.asarray(panel)[:, :, :3], config["segmentation"])
            if not mask.any() or mask.all():
                raise ValueError("Empty or solid mask: " + name)
            masks[name] = (mask, bounds(mask))
    return masks


def place(box, area):
    """Plain German position of a box inside the figure's box, as seen in the picture."""
    left, top, right, bottom = area
    x = ((box[0]+box[2])/2-left) / (right-left)
    y = ((box[1]+box[3])/2-top) / (bottom-top)
    row = "oben" if y < 1/3 else "unten" if y > 2/3 else ""
    column = "links" if x < 1/3 else "rechts" if x > 2/3 else ""
    return " ".join(filter(None, (row, column))) or "in der Mitte"


def region(mask, pixels, area, offset=(0, 0)):
    """Largest connected patch that is more than a contour rim."""
    import numpy as np

    height = area[3]-area[1]
    parts, sizes = label(opened(mask, max(1, round(RIM*height))))
    if len(sizes) < 2:
        return dict(area_percent=0.0, box=None, position="")
    best = int(np.argmax(np.append(0, sizes[1:])))
    box = bounds(parts == best)
    return dict(area_percent=round(100*int(sizes[best])/pixels, 2),
                box=[box[0]+offset[0], box[1]+offset[1], box[2]+offset[0], box[3]+offset[1]],
                position=place(box, area))


def opening(mask, area):
    """Largest background-colored spot enclosed by the figure. A gap, or a lost light part."""
    import numpy as np

    parts, sizes = label(~mask, diagonal=False)
    sizes[np.concatenate((parts[0], parts[-1], parts[:, 0], parts[:, -1]))] = 0
    if not sizes[1:].any():
        return dict(area_percent=0.0, position="")
    best = int(np.argmax(np.append(0, sizes[1:])))
    share = round(100*int(sizes[best])/int(mask.sum()), 2)
    return dict(area_percent=share, position=place(bounds(parts == best), area) if share else "")


def overlaps(figure, model, drops):
    """Shared pixels of two cropped shapes for each lowering of the model and each column."""
    import numpy as np

    (rows, width), (height, span) = figure.shape, model.shape
    size = [2**(n-1).bit_length() for n in (max(rows, height)+int(np.abs(drops).max()), width+span)]
    first, second = (np.fft.rfft2(part.astype(np.float32), size) for part in (figure, model))
    table = np.rint(np.fft.irfft2(first*second.conj(), size))
    center = (width-span) / 2
    columns = np.arange(math.ceil(center-SHIFT_RANGE*width), math.floor(center+SHIFT_RANGE*width)+1)
    return columns, table[np.ix_((rows-height+np.asarray(drops)) % size[0], columns % size[1])].astype(int)


def match(figure, model, drops=(0,)):
    """Find the position of a cropped model with the largest overlap.

    Both start centered on the same ground line. Where a drawing sits in its panel says
    nothing about the figure, but one missing wing or a long tail would shift the center
    of the box and make every contour look wrong. A drop lowers the model by that many
    rows below the ground line. Returns drop, column and IoU.
    """
    import numpy as np

    columns, shared = overlaps(figure, model, drops)
    center = (figure.shape[1]-model.shape[1]) / 2
    row, column = min(np.argwhere(shared >= .999*shared.max()).tolist(),
                      key=lambda at: (abs(drops[at[0]]), abs(columns[at[1]]-center)))
    common = int(shared[row, column])
    return int(drops[row]), int(columns[column]), common / (int(figure.sum())+int(model.sum())-common)


def union(figure, model, column, drop=0):
    """Both cropped shapes on one canvas, the model lowered below the common ground line."""
    import numpy as np

    left, ground = min(0, column), max(len(figure), len(model)-drop)
    canvas = np.zeros((2, ground+max(0, drop), max(figure.shape[1], column+model.shape[1])-left), dtype=bool)
    for layer, part, x, low in zip(canvas, (figure, model), (-left, column-left), (ground, ground+drop)):
        layer[low-len(part):low, x:x+part.shape[1]] = part
    return canvas


def cropped(mask, box):
    left, top, right, bottom = box
    return mask[top:bottom, left:right]


def drawings(masks):
    """Compare the drawings with each other, without any model.

    A silhouette from behind is the mirror image of the one from the front. No single
    model can therefore match both drawings of a pair better than (1+IoU)/2 at once.
    """
    import numpy as np
    from PIL import Image

    views, pairs = {}, {}
    for name in VIEWS:
        mask, box = masks[name]
        left, top, right, bottom = box
        h, w = mask.shape
        sides = zip(("links", "oben", "rechts", "unten"), (left == 0, top == 0, right == w, bottom == h))
        views[name] = dict(width=right-left, height=bottom-top, mask_percent=round(100*float(mask.mean()), 2),
                           border=[side for side, touched in sides if touched], opening=opening(mask, box))
    for name, (one, two) in PAIRS.items():
        first, other = cropped(*masks[one]), cropped(*masks[two])
        second = other[:, ::-1]
        _, column, score = match(first, second)
        # Same comparison with another height of the ground line or another common size of
        # the second drawing, to tell the camera and the drawn size from the shape.
        reach = round(GROUND_RANGE*len(first)/2)
        drop, _, moved = match(first, second, range(-reach, reach+1))
        ratio = len(first) / len(second)
        fitted = np.asarray(Image.fromarray(second).resize((max(1, round(second.shape[1]*ratio)), len(first))))
        a, b = union(first, second, column)
        area, reference = bounds(a), int(first.sum())
        pairs[name] = dict(views=[one, two], iou=score, upper_bound=(1+score)/2,
                           same_size_iou=match(first, fitted)[2], unmirrored_iou=match(first, other)[2],
                           moved_iou=moved, moved_down_px=drop,
                           only_first=region(a & ~b, reference, area), only_second=region(b & ~a, reference, area))
    return dict(views=views, pairs=pairs)


def rasterize(points, indices):
    """Draw one projected view into its own box, right and up are positive."""
    import numpy as np
    from PIL import Image, ImageDraw

    size = np.ptp(points, axis=0)
    width, height = (math.ceil(v)+1 for v in size)
    if width*height > 64_000_000:
        raise ValueError("Excessive projection dimensions")
    coords = np.column_stack((points[:, 0]-points[:, 0].min(), height-1-points[:, 1]+points[:, 1].min()))
    grid = Image.new("1", (width, height))
    draw = ImageDraw.Draw(grid)
    for tri in coords[indices]:
        draw.polygon([tuple(p) for p in tri], fill=1)
    return np.asarray(grid)


def common_fit(models, figures, height):
    """Find the one scale factor and the one ground line that suit the median view best.

    The height alone is misleading. A horn that is too long would shrink the whole body, a
    claw below the feet would lift it. Returns the factor, the pixels the model reaches
    below the ground line and whether the search ended at the edge of its range. An
    optimum at the edge is no optimum.
    """
    import numpy as np

    def medians(ratios, drops, every):
        scores = np.empty((len(ratios), len(drops), len(VIEWS)))
        for layer, name in enumerate(VIEWS):
            figure, model = figures[name][::-every, ::every][::-1], models[name]
            for row, ratio in enumerate(ratios):
                rows, width = (max(1, round(length*ratio/every)) for length in model.shape)
                y = len(model)-1-np.rint(np.arange(rows)[::-1]*every/ratio).astype(int)
                x = np.rint(np.arange(width)*every/ratio).astype(int)
                small = model[np.ix_(y.clip(0), x.clip(max=model.shape[1]-1))]
                shared = overlaps(figure, small, drops)[1].max(axis=1)
                scores[row, :, layer] = shared / (figure.sum()+small.sum()-shared)
        return np.median(scores, axis=2)

    steps, every = round(100*SCALE_RANGE), max(1, round(height/60))
    ratios, reach = 1+np.arange(-steps, steps+1)/100, round(GROUND_RANGE*height/every)
    drops = np.arange(-reach, reach+1)
    coarse = medians(ratios, drops, every)
    if coarse[:, reach].max() >= coarse.max()-GROUND_GAIN:  # the lowest points do match
        coarse, drops = coarse[:, [reach]], drops[[reach]]
    best, low = np.unravel_index(coarse.argmax(), coarse.shape)
    edge = bool(best in (0, len(ratios)-1))
    if edge or len(drops) == 1 and coarse[best, 0] < coarse[steps, 0]+SCALE_GAIN:
        return 1.0, 0, edge
    ratios, fine = ratios[best]+np.arange(-4, 5)/400, max(1, round(height/250))
    if len(drops) > 1:
        low = round(drops[low]*every/fine)
        drops = np.arange(low-every, low+every+1)
    scores = medians(ratios, drops, fine)
    row, column = min(np.argwhere(scores >= scores.max()-.002).tolist(),
                      key=lambda at: abs(ratios[at[0]]-1)+abs(drops[at[1]])*fine/height)
    return round(float(ratios[row]), 4), int(drops[column])*fine, False


def compare(xyz, indices, masks, views, layers=None):
    """Measure all views. Pass a dict as layers to receive the masks for an overlay."""
    import numpy as np

    xyz = np.asarray(xyz, dtype=float)
    if not len(indices) or not np.isfinite(xyz).all():
        raise ValueError("Expected finite geometry with triangles")
    size = np.ptp(xyz, axis=0)
    if size[2] <= 0:
        raise ValueError("Zero model height")
    # One scale for all views and axes and one ground line. Every view is centered after its
    # rotation. A mask of n rows spans n-1 steps between pixel centers.
    figures = {name: cropped(*masks[name]) for name in VIEWS}
    middle = sorted(len(figure) for figure in figures.values())[2:4]
    sheet_height = sum(middle) / 2
    by_height = (sheet_height-1) / float(size[2])
    points = {}
    for name in VIEWS:
        angle = np.deg2rad(views[name]["yaw"])
        points[name] = np.column_stack((xyz[:, 0]*np.cos(angle) + xyz[:, 1]*np.sin(angle), xyz[:, 2]))
    ratio, drop, edge = common_fit({name: rasterize(points[name]*by_height, indices) for name in VIEWS},
                                   figures, sheet_height)
    scale = by_height*ratio
    top = float(size[2])*scale + 1 - drop
    # Three small and three large drawings have no common height. The scale fits one group.
    sheet_height = float(min(middle, key=lambda height: abs(height-top)))
    result = dict(measure=MEASURE, projection="orthographic", scale="common", px_per_m=scale,
                  px_per_m_by_height=by_height, scale_ratio=ratio, scale_at_edge=edge,
                  height_error=200*(top-sheet_height)/(top+sheet_height),
                  below_ground_percent=round(100*drop/sheet_height, 2),
                  size_xyz_m=size.tolist(), triangles=len(indices), views={})

    def measure(name, scale, drop):
        figure, model = figures[name], rasterize(points[name]*scale, indices)
        _, column, _ = match(figure, model, (drop,))
        reference, grid = union(figure, model, column, drop)
        left, _, right, bottom = masks[name][1]
        x, y = views[name].get("box", (0, 0))[:2]
        corner = x+left+min(0, column), y+bottom+max(0, drop)-len(grid)
        area, pixels = bounds(reference), int(figure.sum())
        span, ref = float(np.ptp(points[name][:, 0])*scale)+1, right-left
        row = dict(iou=int((reference & grid).sum())/int((reference | grid).sum()),
                   model_width=round(span, 2), width_error=200*abs(span-ref)/(span+ref),
                   shift_px=round(column-(ref-model.shape[1])/2, 1),
                   missing=region(reference & ~grid, pixels, area, corner),
                   extra=region(grid & ~reference, pixels, area, corner))
        return row, (reference, grid, corner)

    for name in VIEWS:
        height, width = figures[name].shape
        row, layer = measure(name, scale, drop)
        result["views"][name] = dict(yaw=views[name]["yaw"], ref_width=width, ref_height=height, **row)
        if layers is not None:
            layers[name] = layer
        # All drawings show one figure, so their heights must agree. If this one differs,
        # measure again against its own size and its own ground line. That tells a fault of
        # the drawing from a fault of the model. The result above stays unscaled.
        off = height/sheet_height
        if abs(off-1) > SIZE_NOISE:
            tries = [dict(cause=cause, height_percent=round(100*(off-1), 2), **measure(name, *place)[0])
                     for cause, place in (("size", (scale*off, round(drop*off))),
                                          ("ground", (scale, drop-round(height-sheet_height))))]
            result["views"][name]["corrected"] = max(tries, key=lambda t: t["iou"])
    return result


def overlay(sheet, layers, output):
    """Measurement picture: matching light grey, missing red, extra blue, sheet greyed."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.load_default(size=18)
    except (TypeError, ImportError):  # Pillow before 10.1 or without FreeType
        font = ImageFont.load_default()
    tiles = []
    for name in VIEWS:
        reference, grid, (x, y) = layers[name]
        reference, grid = (np.pad(part, 12) for part in (reference, grid))
        x, y = x-12, y-12
        h, w = grid.shape
        crop = Image.new("L", (w, h), 255)
        crop.paste(sheet.convert("L"), (-x, -y))
        tile = np.repeat((np.asarray(crop)*.35+150).astype(np.uint8)[:, :, None], 3, axis=2)
        for area, color in ((reference & grid, (225, 225, 225)), (reference & ~grid, (215, 40, 40)),
                            (grid & ~reference, (40, 90, 215))):
            tile[area] = tile[area]*.25 + np.multiply(color, .75)
        tile = Image.fromarray(tile)
        tile.thumbnail((640, 640))
        tiles.append((TITLES[name].replace("ü", "ue"), tile))  # not in the built-in font
    width, height = (max(getattr(t, k) for _, t in tiles) for k in ("width", "height"))
    board = Image.new("RGB", (3*width+40, 2*(height+36)+10), "white")
    draw = ImageDraw.Draw(board)
    for i, (title, tile) in enumerate(tiles):
        x, y = 10+(i % 3)*(width+10), 6+(i//3)*(height+36)
        draw.text((x, y), title, fill="black", font=font)
        board.paste(tile, (x, y+26))
    with output.open("xb") as file:
        board.save(file, format="PNG")


def probe(source, target, config_path, blender, picture=None):
    import numpy as np
    from PIL import Image
    from contract import unique
    from godot_receipt import glb_info

    glb, png, raw = (p.read_bytes() for p in (source, target, config_path))
    glb_info(glb)
    config = json.loads(raw, object_pairs_hook=unique)
    masks = masks_from_png(png, config)
    with tempfile.TemporaryDirectory(prefix="silhouette-") as work:
        base = Path(work).resolve()
        model, mesh = base/"input.glb", base/"mesh.npz"
        model.write_bytes(glb)
        command = [str(blender.resolve(strict=True)), "-b", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                   "--", "extract", str(model), str(mesh)]
        process = subprocess.run(command, cwd=base, timeout=180, capture_output=True,
                                 text=True, errors="replace")
        if process.returncode or not mesh.is_file():
            raise ValueError("Blender import failed: " + (process.stdout+process.stderr)[-1500:])
        with np.load(mesh, allow_pickle=False) as arrays:
            layers = {}
            result = compare(arrays["xyz"], arrays["indices"], masks, config["views"], layers)
            result["blender_version"] = str(arrays["blender_version"])
    result["three_quarter"] = config.get("three_quarter", "advisory")
    result["valid"] = config.get("valid", [])
    result["drawings"] = drawings(masks)
    if picture:
        with Image.open(io.BytesIO(png)) as sheet:
            overlay(sheet, layers, picture)
    for key, data in (("input", glb), ("target", png), ("config", raw)):
        result[key+"_sha256"] = hashlib.sha256(data).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "target", "config", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--overlay", type=Path, help="New PNG with missing (red) and extra (blue) areas")
    args = parser.parse_args()
    try:
        if args.output.exists() or args.overlay and args.overlay.exists():
            raise ValueError("Use a fresh output path")
        result = probe(args.source, args.target, args.config, args.blender, args.overlay)
        text = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(text + "\n")
        print(text)
    except (OSError, ValueError, ImportError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    if "bpy" in sys.modules and sys.argv[-4:-2] == ["--", "extract"]:
        extract(*sys.argv[-2:])
    else:
        main()
