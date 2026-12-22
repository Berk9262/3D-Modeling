"""Blender 4.x candidate conversion. No renders. Original input remains unchanged."""
import sys
from pathlib import Path
import bpy

def main():
    action, source, output = sys.argv[sys.argv.index("--")+1:]
    if Path(output).exists():
        raise ValueError("Refusing to overwrite")
    if source.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=source, load_ui=False, use_scripts=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        suffix = Path(source).suffix.lower()
        if suffix == ".glb":
            bpy.ops.import_scene.gltf(filepath=source)
        elif suffix == ".fbx":
            bpy.ops.import_scene.fbx(filepath=source)
        elif suffix == ".obj":
            bpy.ops.wm.obj_import(filepath=source, forward_axis="NEGATIVE_Z", up_axis="Y")
        else:
            raise ValueError("Unsupported input")
    if not any(o.type == "MESH" for o in bpy.context.scene.objects):
        raise ValueError("No mesh")
    if action == "obj":
        bpy.ops.wm.obj_export(filepath=output, forward_axis="NEGATIVE_Z", up_axis="Y",
                              export_materials=False, export_uv=False, export_normals=False,
                              export_triangulated_mesh=True)
    elif action == "blend":
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=output)
    elif action == "export":
        bpy.ops.export_scene.gltf(filepath=output, export_format="GLB",
                                  export_animations=True, export_yup=True)
    else:
        raise ValueError("Unknown Blender stage")

if __name__ == "__main__":
    main()
