"""Numerical GLB silhouette coverage without a camera, lights or image output.

python tools/silhouette_probe.py in.glb sheet.png config.json out.json --blender /path/to/blender

Requires NumPy and Pillow in the calling Python environment. Use the same PNG
and config for every comparison. See examples/v2-silhouette.json. Boxes use
[left, top, right, bottom] in pixels, right/bottom excluded. For six prepared
white-on-black masks in one PNG use "segmentation": {"method": "binary"}.
For chroma_or_dark_center only the four-connected foreground component under
the box center is used. RGB thresholds are strict. Check segmentation manually,
especially for detached parts. Transparency and materials do not affect mesh
coverage. Model faces -Y, Z up. Yaw is measured in degrees about Z.
"""
import argparse
from collections import deque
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
    if not isinstance(config, dict) or set(config) != {"views", "segmentation"}:
        raise ValueError("Expected views and segmentation")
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
    if params == {"method": "binary"}:
        return
    if not (isinstance(params, dict) and params.get("method") == "chroma_or_dark_center"
            and set(params) == {"method", "chroma_gt", "max_rgb_lt"}
            and all(type(params[k]) is int and 0 <= params[k] <= 255
                    for k in ("chroma_gt", "max_rgb_lt"))):
        raise ValueError("Invalid segmentation configuration")


def segment(rgb, params):
    import numpy as np

    if params["method"] == "binary":
        if not np.all((rgb == 255).all(axis=2) | (rgb == 0).all(axis=2)):
            raise ValueError("Binary panels must be white on black")
        return rgb[:, :, 0] == 255
    peak = rgb.max(axis=2)
    mask = (peak-rgb.min(axis=2) > params["chroma_gt"]) | (peak < params["max_rgb_lt"])
    seen = np.zeros_like(mask)
    h, w = mask.shape
    queue = deque([(h//2, w//2)])
    while queue:
        y, x = queue.popleft()
        if 0 <= x < w and 0 <= y < h and not seen[y, x] and mask[y, x]:
            seen[y, x] = True
            queue.extend(((y+1, x), (y-1, x), (y, x+1), (y, x-1)))
    return seen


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
            y, x = np.where(mask)
            if not len(x) or mask.all():
                raise ValueError("Empty or solid mask: " + name)
            masks[name] = (mask, (int(x.min()), int(y.min()), int(x.max()+1), int(y.max()+1)))
    return masks


def compare(xyz, indices, masks, views):
    import numpy as np
    from PIL import Image, ImageDraw

    xyz = np.asarray(xyz, dtype=float).copy()
    if not len(indices) or not np.isfinite(xyz).all():
        raise ValueError("Expected finite geometry with triangles")
    size = np.ptp(xyz, axis=0)
    if size[2] <= 0:
        raise ValueError("Zero model height")
    # Normalize once to median sheet height. Center the 3D bounding box
    # once, then use reference ground and horizontal midpoint in every crop.
    scale = float(np.median([d-t for _, (_, t, _, d) in masks.values()]) / size[2])
    xyz *= scale
    xyz[:, 2] -= xyz[:, 2].min()
    xyz[:, :2] -= (xyz[:, :2].max(axis=0) + xyz[:, :2].min(axis=0)) / 2
    result = dict(projection="orthographic", scale="common", px_per_m=scale,
                  size_xyz_m=size.tolist(), triangles=len(indices), views={})
    for name in VIEWS:
        mask, (left, top, right, bottom) = masks[name]
        yaw = views[name]["yaw"]
        angle = np.deg2rad(yaw)
        x = xyz[:, 0]*np.cos(angle) + xyz[:, 1]*np.sin(angle)
        coords = np.column_stack((x + (left+right)/2, bottom-1-xyz[:, 2]))
        h, w = mask.shape
        # Include every model pixel outside the crop in the union.
        dx, dy = np.maximum(0, -np.floor(coords.min(axis=0)))
        coords += [dx, dy]
        width = max(w+int(dx), math.ceil(coords[:, 0].max())+1)
        height = max(h+int(dy), math.ceil(coords[:, 1].max())+1)
        if width*height > 64_000_000:
            raise ValueError("Excessive projection dimensions")
        grid = Image.new("1", (width, height))
        draw = ImageDraw.Draw(grid)
        for tri in coords[indices]:
            draw.polygon([tuple(p) for p in tri], fill=1)
        coverage = np.asarray(grid)
        crop = coverage[int(dy):int(dy)+h, int(dx):int(dx)+w]
        intersection = int((crop & mask).sum())
        union = int(coverage.sum()) + int(mask.sum()) - intersection
        span, ref = float(np.ptp(x)), right-left
        result["views"][name] = dict(yaw=yaw, iou=intersection/union,
            ref_width=ref, ref_height=bottom-top, model_width=round(span, 2),
            width_error=200*abs(span-ref)/(span+ref))
    return result


def probe(source, target, config_path, blender):
    import numpy as np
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
            result = compare(arrays["xyz"], arrays["indices"], masks, config["views"])
            result["blender_version"] = str(arrays["blender_version"])
    for key, data in (("input", glb), ("target", png), ("config", raw)):
        result[key+"_sha256"] = hashlib.sha256(data).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "target", "config", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--blender", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        result = probe(args.source, args.target, args.config, args.blender)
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
