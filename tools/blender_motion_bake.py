"""Blender-Python: bake evaluated IK/FK on a separate output, preserving the source.

blender --background --disable-autoexec SOURCE.blend --python tools/blender_motion_bake.py -- \
  --profile motion.json --armature Rig --start 1 --output .local/baked.glb --copy .local/baked.blend

Run from the checkout. The Motion Brief uses the eventual GLB local axes; configure
Blender IK limits/poles by the reviewed source-rig axes first. Never auto-apply GLB axes to IK.
"""
from pathlib import Path
import argparse
import hashlib
import sys
import math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import animation_profile


def main():
    import bpy
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--profile",required=True,type=Path)
    cli.add_argument("--armature",required=True)
    cli.add_argument("--start",type=int,default=1)
    cli.add_argument("--output",required=True,type=Path)
    cli.add_argument("--copy",type=Path)
    opts=cli.parse_args(sys.argv[sys.argv.index("--")+1:])
    profile,_=animation_profile.read(opts.profile)
    source=Path(bpy.data.filepath).resolve()
    if not bpy.data.filepath or not source.is_file():
        raise ValueError("Eine gespeicherte Blender-Quelldatei öffnen")
    if profile.get("source_sha256") and hashlib.sha256(source.read_bytes()).hexdigest()!=profile["source_sha256"]:
        raise ValueError("Motion-Brief gehört zu anderer Quelldatei")
    targets=[p.resolve() for p in (opts.output,opts.copy) if p]
    if opts.output.suffix.lower()!=".glb" or (opts.copy and opts.copy.suffix.lower()!=".blend"):
        raise ValueError("GLB-Ausgabe und optionale BLEND-Kopie erforderlich")
    if len(set(targets))!=len(targets) or source in targets or opts.profile.resolve() in targets or any(p.exists() for p in targets):
        raise ValueError("Neue, separate Ausgabe-Dateinamen verwenden; nichts überschreiben")
    rig=bpy.data.objects.get(opts.armature)
    if rig is None or rig.type!="ARMATURE":raise ValueError("Armature nicht gefunden")
    missing=set(profile["bone_mapping"].values())-set(rig.data.bones.keys())
    if missing:raise ValueError("Fehlende Knochen: "+", ".join(sorted(missing)))
    scene=bpy.context.scene
    if not math.isclose(scene.render.fps/scene.render.fps_base,profile["fps"],rel_tol=0,abs_tol=.001):
        raise ValueError("Szenen-FPS widersprechen Motion Brief")
    end=opts.start+round(profile["duration_s"]*profile["fps"])
    if end<=opts.start:raise ValueError("Clip zu kurz")
    meshes=[obj for obj in scene.objects if obj.type=="MESH" and
            any(m.type=="ARMATURE" and m.object==rig for m in obj.modifiers)]
    if not meshes:raise ValueError("Keine gebundenen Meshes für Armature")
    # Explicitly isolate the animation in this process only. Files are untouched until the copy/export.
    if bpy.context.object and bpy.context.object.mode!="OBJECT":bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True);bpy.context.view_layer.objects.active=rig
    scene.frame_start=opts.start;scene.frame_end=end
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.select_all(action="SELECT")
    # Source may contain IK controls, linked target motion or constraints. Evaluate first, then bake on
    # a new single Action; do not retain constraints that could be applied twice.
    result=bpy.ops.nla.bake(frame_start=opts.start,frame_end=end,step=1,only_selected=False,
                            visual_keying=True,clear_constraints=True,use_current_action=False,
                            bake_types={"POSE"})
    if "FINISHED" not in result:raise RuntimeError("Blender Pose Bake fehlgeschlagen")
    bpy.ops.object.mode_set(mode="OBJECT")
    if not rig.animation_data or not rig.animation_data.action:raise RuntimeError("Keine gebackene Action")
    action=rig.animation_data.action
    existing=bpy.data.actions.get(profile["clip_name"])
    if existing is not None and existing!=action:existing.name=profile["clip_name"]+"_source_preserved"
    action.name=profile["clip_name"]
    for track in rig.animation_data.nla_tracks:track.mute=True
    # Export only the authored skeleton and bound geometry. Targets/poles stay in the saved copy.
    bpy.ops.object.select_all(action="DESELECT");rig.select_set(True)
    for obj in meshes:obj.select_set(True)
    bpy.context.view_layer.objects.active=rig;scene.frame_set(opts.start)
    for target in targets:target.parent.mkdir(parents=True,exist_ok=True)
    if opts.copy:bpy.ops.wm.save_as_mainfile(filepath=str(opts.copy.resolve()))
    for obj in scene.objects:
        if obj != rig and obj.animation_data:
            obj.animation_data_clear()
    for other in list(bpy.data.actions):
        if other != action:
            bpy.data.actions.remove(other)
    settings={"filepath":str(opts.output.resolve()),"export_format":"GLB","use_selection":True,
              "export_animations":True,"export_force_sampling":True,"export_frame_range":True,
              "export_animation_mode":"ACTIONS","export_nla_strips":False,"export_anim_single_armature":False}
    available=bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    if "export_anim_slide_to_zero" in available:settings["export_anim_slide_to_zero"]=True
    if "export_negative_frame" in available:settings["export_negative_frame"]="SLIDE"
    bpy.ops.export_scene.gltf(**settings)
    print("MOTION_BAKE",profile["clip_name"],opts.start,end,len(rig.data.bones),str(opts.output))

if __name__=="__main__":
    main()
