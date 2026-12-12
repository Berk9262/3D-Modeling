"""Im Unreal Editor ausführen. UCW_MESH und UCW_ANIMATION sind Unreal-Assetpfade."""
import json
import os
from pathlib import Path
import unreal


def existing(key, cls):
    value = os.environ.get(key)
    if not value:
        raise ValueError(f"{key} mit dem Assetpfad aus dem Inhaltsbrowser setzen.")
    asset = unreal.load_asset(value)
    if not isinstance(asset,cls):
        raise ValueError(f"{key}: Asset vom Typ {cls.__name__} erwartet.")
    return asset


mesh = existing("UCW_MESH",unreal.SkeletalMesh)
clip = existing("UCW_ANIMATION",unreal.AnimSequence)
skeleton = mesh.get_editor_property("skeleton")
if skeleton is None or skeleton != clip.get_editor_property("skeleton"):
    raise ValueError("Mesh und Clip benötigen für diesen Test dasselbe Skelett.")
duration = clip.get_play_length()
if duration <= 0:
    raise ValueError("Der Clip enthält keine positive Dauer.")
bounds = mesh.get_bounds()
report = {
    "engine": unreal.SystemLibrary.get_engine_version(),
    "mesh": mesh.get_path_name(),
    "skeleton": skeleton.get_path_name(),
    "animation": clip.get_path_name(),
    "duration_seconds": duration,
    "mesh_bounds_height_cm": 2*bounds.box_extent.z,
    "material_slots": len(mesh.get_editor_property("materials"))
}
folder = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()))/"CharacterWorkflow"
folder.mkdir(parents=True,exist_ok=True)
output = folder/"Unreal-Import.json"
output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
unreal.log(f"CHARACTER_WORKFLOW_RECEIPT {output}")
