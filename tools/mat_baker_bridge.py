"""Headless Mat-Baker CPU adapter. Run in an isolated Blender process only.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python mat_baker_bridge.py -- CHECKOUT INPUT.glb NEW_DIRECTORY

One UV0 texture set per used mesh/material slot. No scene save, UI operator,
preview, installation or modification of the GLB. The receipt certifies file
generation only. Check UV overlap, resolution and game appearance separately.
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import types

import bmesh
import bpy

# Only this reviewed, self-contained module is loaded from the external tree.
REVISION = "879d9d28ca8112b9455e1bb4ca313d9ac6655f03"
MODULE_SHA256 = "768387984748061f2604215e76ce27ab22cc94279c0f782d1bcffd3e2dce03ff"
RESOLUTION = 512


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def load_baker(checkout):
    path = checkout / "mat_baker" / "__init__.py"
    code = path.read_bytes()
    if digest(code) != MODULE_SHA256:
        raise ValueError(f"Mat-Baker module mismatch, expected revision {REVISION}")
    # Execute exactly the bytes checked above. Do not search the checkout for
    # imports, execute adjacent startup files or load cached bytecode.
    module = types.ModuleType("mat_baker")
    module.__package__ = module.__name__
    module.__file__ = str(path)
    exec(compile(code, str(path), "exec"), module.__dict__)
    return module


def validate_glb(blob):
    magic, version, length, size, kind = struct.unpack_from("<4sIII4s", blob)
    if (magic, version, length, kind) != (b"glTF", 2, len(blob), b"JSON"):
        raise ValueError("Expected a complete GLB 2.0 file")
    doc = json.loads(blob[20:20 + size])
    if len(doc["buffers"]) != 1 or "uri" in doc["buffers"][0]:
        raise ValueError("Only a single embedded binary buffer is supported")
    if any("uri" in img or "bufferView" not in img for img in doc.get("images", [])):
        raise ValueError("Images must be embedded in the binary buffer")
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            if (primitive.get("mode", 4) != 4 or "material" not in primitive
                    or "TEXCOORD_0" not in primitive["attributes"]):
                raise ValueError("Every primitive must have triangles, UV0 and a material")


def slot_copy(obj, index, label):
    # Upstream OBJECT replaces every slot on its target. Restrict its copy to
    # this slot's faces so a different material never populates unrelated UVs.
    material = obj.material_slots[index].material.copy()
    material.name = label
    mesh = obj.data.copy()
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        remove = [face for face in bm.faces if face.material_index != index]
        bmesh.ops.delete(bm, geom=remove, context="FACES")
        for face in bm.faces:
            face.material_index = 0
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.materials.clear()
    mesh.materials.append(material)
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    uv = mesh.uv_layers[0].data
    mesh.calc_loop_triangles()
    for tri in mesh.loop_triangles:
        a, b, c = [uv[i].uv for i in tri.loops]
        if not all(0 <= x <= 1 for v in (a, b, c) for x in v):
            raise ValueError(f"{label}: UV0 outside the unit tile")
        if abs((b - a).cross(c - a)) < 1e-12:
            raise ValueError(f"{label}: collapsed UV0 triangle")
    target = bpy.data.objects.new(label, mesh)
    bpy.context.scene.collection.objects.link(target)
    target.matrix_world = obj.matrix_world
    return material, target


def bake_job(baker, settings, obj, index, label, directory):
    material, target = slot_copy(obj, index, label)
    state = baker._Restore()
    try:
        directory.mkdir()
        log, results = [], []
        for _, message in baker.run_export(bpy.context, settings, [(material, target)],
                                           str(directory), state, log, results):
            print(label, message, flush=True)
        if len(results) != 1 or any(level == "ERROR" for level, _ in log):
            raise RuntimeError(f"{label}: Mat-Baker failed: {log}")
        files = dict(results[0]["maps"])
        if results[0]["pack_file"]:
            files["orm"] = results[0]["pack_file"]
        if not {"basecolor", "roughness", "metallic", "orm"} <= files.keys():
            raise RuntimeError(f"{label}: required PBR maps missing: {log}")
        maps = {}
        for channel, filename in files.items():
            path = directory / filename
            data = path.read_bytes()
            if (not data.startswith(b"\x89PNG\r\n\x1a\n")
                    or struct.unpack_from(">II", data, 16) != (RESOLUTION, RESOLUTION)
                    or not data.endswith(b"IEND\xaeB`\x82")):
                raise ValueError(f"Incomplete or invalid texture: {filename}")
            maps[channel] = {"file": f"{label}/{filename}", "sha256": digest(data),
                             "bytes": len(data)}
        return {"object": obj.name, "slot": index, "material": obj.material_slots[index].name,
                "triangles": len(target.data.loop_triangles), "channels": maps,
                "manifest": f"{label}/{material.name}_pbr.json", "log": log}
    finally:
        state.restore()
        mesh = target.data
        bpy.data.objects.remove(target, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        bpy.data.materials.remove(material)


def bake(checkout, source, output, receipt):
    baker = load_baker(checkout)
    blob = source.read_bytes()
    receipt["source_sha256"] = digest(blob)
    validate_glb(blob)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not bpy.app.build_options.cycles or not hasattr(bpy.context.scene, "cycles"):
        raise RuntimeError("Blender with Cycles enabled is required")
    # Use a fixed temporary filename. No user-supplied GLB material or mesh
    # name is used as a path or as part of the checkout's import path.
    copy = output / "input.glb"
    try:
        with copy.open("xb") as f:
            f.write(blob)
        if bpy.ops.import_scene.gltf(filepath=str(copy)) != {"FINISHED"}:
            raise RuntimeError("GLB import failed")
    finally:
        copy.unlink(missing_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.bake.use_clear = True
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 2
    scene.render.bake.target = "IMAGE_TEXTURES"
    scene.render.bake.normal_space = "TANGENT"
    # glTF ORM, separate scalar channels and source-dependent maps. AO
    # defaults to 1 in the pack. No fabricated normal or scene occlusion.
    settings = types.SimpleNamespace(
        **baker.PRESETS["GLTF"], bake_mode="OBJECT", resolution=RESOLUTION,
        file_format="PNG", color_depth="8", write_manifest=True, use_subfolder=False,
        keep_images=False, ao_method="HEIGHT", normalize_height=False, samples=1)
    settings.map_roughness = settings.map_metallic = True
    for number, obj in enumerate(list(scene.objects)):
        # Ignore the hidden bone-shape Icosphere created by the glTF importer.
        if obj.type != "MESH" or not obj.visible_get():
            continue
        for index in sorted({p.material_index for p in obj.data.polygons}):
            label = f"mesh_{number:04d}_slot_{index:04d}"
            receipt["jobs"].append(bake_job(baker, settings, obj, index, label, output / label))
    if not receipt["jobs"]:
        raise ValueError("No mesh material to bake")
    if digest(source.read_bytes()) != receipt["source_sha256"]:
        raise RuntimeError("Source changed during bake")


def main():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use a fresh Blender background process")
    checkout, source, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
    if not all(p.is_absolute() for p in (checkout, source, output)):
        raise ValueError("Three absolute paths required")
    if output.resolve().is_relative_to(checkout.resolve()):
        raise ValueError("Keep the tool checkout read-only")
    output.mkdir(exist_ok=False)
    receipt = {"ok": False, "tool": "mat-baker", "revision": REVISION,
               "module_sha256": MODULE_SHA256, "blender": bpy.app.version_string,
               "device": "CPU", "resolution": RESOLUTION, "jobs": []}
    try:
        bake(checkout, source, output, receipt)
        receipt["ok"] = True
    except Exception as exc:
        receipt["error"] = str(exc)
        raise
    finally:
        with (output / "receipt.json").open("x", encoding="utf-8") as f:
            json.dump(receipt, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
