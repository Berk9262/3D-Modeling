"""Blender-Hintergrundskript. Baut ein öffentlich reproduzierbares Zwei-Flächen-Beispiel."""
from pathlib import Path
import sys
import bpy


def generate(output, same_channel):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objects = []
    for label, x, color, uv_name in [
        ("Koerper", -1.1, (.4,.2,.1,1), "UVMap"),
        ("Fluegel",  1.1, (1,.45,.04,1), "UVMap" if same_channel else "Membran")
    ]:
        bpy.ops.mesh.primitive_plane_add(location=(x,0,0))
        obj = bpy.context.object
        obj.name = label
        obj.data.uv_layers.active.name = uv_name
        mat = bpy.data.materials.new(name=label)
        mat.diffuse_color = color
        obj.data.materials.append(mat)
        objects.append(obj)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB")


if "--" not in sys.argv or len(sys.argv[sys.argv.index("--")+1:]) != 1:
    raise SystemExit("Hinter -- den Zielordner für die zwei GLB-Dateien angeben.")
out = Path(sys.argv[-1]).resolve()
out.mkdir(parents=True,exist_ok=True)
for file in ("uv-defekt.glb", "uv-korrigiert.glb"):
    if (out/file).exists():
        raise FileExistsError(f"Beispielausgabe existiert bereits: {out/file}")
generate(out/"uv-defekt.glb",False)
generate(out/"uv-korrigiert.glb",True)
