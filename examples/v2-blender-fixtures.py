import bpy, sys, math
from pathlib import Path
out=Path(sys.argv[sys.argv.index("--")+1])
bpy.ops.wm.read_factory_settings(use_empty=True)
mat=bpy.data.materials.new("steel")
mat.diffuse_color=(.4,.4,.4,1)
bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,.5))
hull=bpy.context.object
hull.name="Hull"
hull.data.materials.append(mat)
bpy.ops.export_scene.gltf(filepath=str(out/"rigid.glb"),export_format="GLB")
bpy.ops.mesh.primitive_cube_add(size=.5,location=(.75,0,.25))
leg=bpy.context.object
leg.name="Leg"
leg.data.materials.append(mat)
leg.rotation_euler[1]=0
leg.keyframe_insert(data_path="rotation_euler",frame=1)
leg.rotation_euler[1]=.5
leg.keyframe_insert(data_path="rotation_euler",frame=25)
bpy.ops.export_scene.gltf(filepath=str(out/"mechanical.glb"),export_format="GLB")
