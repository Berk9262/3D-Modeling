"""Synthetic controlled Blender A/B, not production character or captured motion.
blender --background --factory-startup --disable-autoexec --python examples/motion_ab_fixture.py -- OUT
"""
import bpy
import sys
import math
import json
from pathlib import Path
from mathutils import Vector
out=Path(sys.argv[sys.argv.index("--")+1]).resolve();out.mkdir(parents=True,exist_ok=True)
T=1.;FPS=30;SPEED=.4;STANCE=.6
def build(bad):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene;scene.render.fps=FPS;scene.frame_start=1;scene.frame_end=31
    arm=bpy.data.armatures.new("AB skeleton");rig=bpy.data.objects.new("MotionRig",arm);scene.collection.objects.link(rig)
    rig.select_set(True);bpy.context.view_layer.objects.active=rig;bpy.ops.object.mode_set(mode="EDIT")
    spec={}
    def bone(name,head,tail,parent=None):
        b=arm.edit_bones.new(name);b.head=head;b.tail=tail
        if parent:b.parent=arm.edit_bones[parent]
        spec[name]=(Vector(head),Vector(tail))
    bone("root",(0,0,0),(0,0,.2))
    bone("pelvis",(0,0,.91),(0,0,1.08),"root")
    bone("chest",(0,0,1.08),(0,0,1.43),"pelvis")
    bone("head",(0,0,1.43),(0,0,1.7),"chest")
    for side,x in (("l",.16),("r",-.16)):
        bone("thigh_"+side,(x,0,.91),(x,-.09,.49),"pelvis")
        bone("shin_"+side,(x,-.09,.49),(x,0,.10),"thigh_"+side)
        bone("foot_"+side,(x,0,.10),(x,-.23,.10),"shin_"+side)
        bone("upper_arm_"+side,(x*1.55,0,1.4),(x*1.75,0,1.13),"chest")
        bone("forearm_"+side,(x*1.75,0,1.13),(x*1.75,-.035,.89),"upper_arm_"+side)
        bone("hand_"+side,(x*1.75,-.035,.89),(x*1.75,-.035,.78),"forearm_"+side)
    bpy.ops.object.mode_set(mode="OBJECT")
    mat=bpy.data.materials.new("Neutral fixture");mat.diffuse_color=(.55,.55,.55,1)
    def mesh_for(name,radius):
        a,b=spec[name];d=b-a
        bpy.ops.mesh.primitive_cube_add(size=1,location=(a+b)/2)
        mesh=bpy.context.object;mesh.name=name+"_mesh"
        # Scale along bone and rotate then apply so local mesh stays correct under armature.
        mesh.rotation_euler=d.to_track_quat("Z","Y").to_euler()
        mesh.scale=(radius,radius,d.length*.87)
        bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
        vg=mesh.vertex_groups.new(name=name);vg.add(list(range(len(mesh.data.vertices))),1,"REPLACE")
        mod=mesh.modifiers.new("Rig","ARMATURE");mod.object=rig;mesh.parent=rig
        mesh.data.materials.append(mat)
    for name in spec:
        if name=="root":continue
        mesh_for(name,.27 if name in ("pelvis","chest","head") else .13 if name.startswith(("thigh","shin","foot")) else .085)
    # Foot soles: actual bottom of the mesh is approx ankle - radius/2, choose anchor at ground separately.
    # IK planted target object at ankle plus separate foot rotation target in rest orientation.
    anchors={}
    targets={}
    for side,x in (("l",.16),("r",-.16)):
        foot=rig.pose.bones["foot_"+side];shin=rig.pose.bones["shin_"+side]
        def empty(name,position):
            ob=bpy.data.objects.new(name,None);scene.collection.objects.link(ob);ob.location=position;return ob
        target=empty("ankle_target_"+side,(x,0,.10));pole=empty("knee_pole_"+side,(x,-1,.49))
        ik=shin.constraints.new("IK");ik.target=target;ik.pole_target=pole;ik.chain_count=2;ik.pole_angle=-math.pi/2;ik.use_stretch=False
        shin.ik_stretch=0;rig.pose.bones["thigh_"+side].ik_stretch=0
        orient=empty("sole_rotation_"+side,(0,0,0));orient.rotation_mode="QUATERNION";orient.rotation_quaternion=rig.data.bones[foot.name].matrix_local.to_quaternion()
        copy=foot.constraints.new("COPY_ROTATION");copy.target=orient;copy.target_space="WORLD";copy.owner_space="WORLD"
        anchors[side]=list(rig.data.bones[foot.name].matrix_local.inverted()@Vector((x,0,0)))
        targets[side]=target
    for frame in range(1,32):
        p=(frame-1)/FPS;q=2*math.pi*p;scene.frame_set(frame)
        pelvis=rig.pose.bones["pelvis"];pelvis.location=(0,.015*math.cos(2*q),0)  # local bone Y is world Z
        pelvis.rotation_mode="XYZ";pelvis.rotation_euler=(0,.035*math.sin(q),0)
        pelvis.keyframe_insert("location",frame=frame);pelvis.keyframe_insert("rotation_euler",frame=frame)
        for name,value in (("chest",-.045),("head",.010)):
            b=rig.pose.bones[name];b.rotation_mode="XYZ";b.rotation_euler=(0,value*math.sin(q),0);b.keyframe_insert("rotation_euler",frame=frame)
        for side,shift in (("l",0),("r",.5)):
            phase=(p+shift)%1
            if phase<=STANCE:
                y=-SPEED*STANCE/2+SPEED*phase;z=.10
                if bad:y+=.09*math.sin(2*math.pi*phase/STANCE)
            else:
                u=(phase-STANCE)/(1-STANCE);a=SPEED*STANCE/2;b=-a;m=SPEED*(1-STANCE)
                y=(2*u**3-3*u**2+1)*a+(u**3-2*u**2+u)*m+(-2*u**3+3*u**2)*b+(u**3-u**2)*m
                z=.10+.11*math.sin(math.pi*u)**2
            target=targets[side];target.location.y=y;target.location.z=z;target.keyframe_insert("location",frame=frame)
            for role,amp,delay,base in (("upper_arm",.24,0,0),("forearm",.13,.45,.25),("hand",.055,.75,0)):
                b=rig.pose.bones[role+"_"+side];b.rotation_mode="XYZ";b.rotation_euler=(base+amp*math.sin(q+shift*2*math.pi-delay),0,0);b.keyframe_insert("rotation_euler",frame=frame)
    scene.frame_set(1)
    name="A_baseline" if bad else "B_contact"
    bpy.ops.wm.save_as_mainfile(filepath=str(out/(name+".blend")))
    return anchors
a=build(True);b=build(False);assert a==b
# Profile from known design and actual neutral bone geometry, not reverse-inferred from the result.
mapping={"root":"root","pelvis":"pelvis","chest":"chest","head":"head"}
for side in ("l","r"):
    mapping.update({r+"_"+side:r+"_"+side for r in ("thigh","shin","foot","upper_arm","forearm","hand")})
profile=dict(version=1,anatomical_profile="fantasy_custom",clip_name="Walk",locomotion_type="walk",loop=True,movement_mode="in_place",
             fps=FPS,duration_s=T,speed_m_s=SPEED,ground_m=0,bone_mapping=mapping,
             contacts=[dict(role="foot_l",start=0,end=.6,point=a["l"]),dict(role="foot_r",start=0,end=.1,point=a["r"]),
                       dict(role="foot_r",start=.5,end=1,point=a["r"])],
             joint_limits={name:dict(axis=[0,1,0],twist_deg=[-180,180],swing_deg=180,max_deg_s=1600,max_deg_s2=90000) for name in mapping if name!="root"},
             authoring=dict(biomechanics="Synthetic articulated two-legged gait fixture; no human normative claim",
                            stance_recovery="ankle IK contact, two-bone pole, lifted swing with Hermite recovery",
                            torso_head="pelvis bob and rotation, chest counter-rotation, head correction",
                            follow_through="staggered shoulder, elbow, hand FK"),
             references=["Synthetic analytical test; Kovar et al. Footskate Cleanup for Motion Capture Editing 2002"],
             limits=dict(contact_drift_h=.01,contact_height_h=.015,speed_relative=.05,rotation_loop_deg=2.))
(out/"walk-motion.json").write_text(json.dumps(profile,indent=2),encoding="utf-8")
