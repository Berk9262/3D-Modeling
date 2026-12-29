extends SceneTree
# Isolated actual imported AnimationPlayer sampling. Code-driven in-place translation
# is applied exactly once. No terrain, collision response or dynamic IK claimed.

func _initialize():
    run.call_deferred()

func fail(reason):
    printerr(reason)
    quit(1)

func vec(a):
    return Vector3(float(a[0]), float(a[1]), float(a[2]))

func run():
    var p = JSON.parse_string(FileAccess.get_file_as_string("res://motion.json"))
    var model = load("res://character.glb").instantiate()
    var mover = Node3D.new()
    root.add_child(mover)
    mover.add_child(model)
    await physics_frame
    var skeletons = model.find_children("*", "Skeleton3D", true, false)
    var players = model.find_children("*", "AnimationPlayer", true, false)
    if skeletons.size()!=1 or players.size()!=1:
        fail("Motion probe expects one skeleton and one AnimationPlayer")
        return
    var sk: Skeleton3D = skeletons[0]
    var player: AnimationPlayer = players[0]
    var clip = StringName(p.clip_name)
    if not player.has_animation(clip):
        fail("Imported clip missing")
        return
    var names = {}
    for role in p.bone_mapping:
        var bone = sk.find_bone(p.bone_mapping[role])
        # Exact rendered bone name, not guessed aliases.
        if bone<0:
            fail("Missing Godot bone: "+str(p.bone_mapping[role]))
            return
        names[role]=bone
    var anim=player.get_animation(clip)
    var length=float(anim.length)
    # glTF has no loop flag. Set it in the runtime as declared in the brief, not as import evidence.
    anim.loop_mode=Animation.LOOP_NONE
    player.callback_mode_process=AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
    player.play(clip)
    player.advance(0)
    var start_root=sk.global_transform*sk.get_bone_global_pose(names.root).origin
    var start_pose=[]
    for role in names:start_pose.append(sk.get_bone_global_pose(names[role]))
    var changed=false
    var root_end=start_root
    var rows=[]
    for item in p.contacts:
        var samples=maxi(2,ceili((float(item.end)-float(item.start))*length*float(p.fps)*2)+1)
        var first=Vector3.ZERO
        var drift=0.0
        var height_error=0.0
        for i in samples:
            var time=lerpf(float(item.start),float(item.end),float(i)/float(samples-1))*length
            # Keep looping off while sampling so root-motion endpoints are not wrapped.
            mover.position=Vector3(0,0,float(p.speed_m_s)*time) if p.movement_mode=="in_place" else Vector3.ZERO
            player.seek(time,true)
            sk.force_update_all_bone_transforms()
            var tr=sk.global_transform*sk.get_bone_global_pose(names[item.role])
            var pos=tr*vec(item.point)
            if i==0:first=pos
            var delta=pos-first
            drift=maxf(drift,Vector2(delta.x,delta.z).length())
            height_error=maxf(height_error,absf(pos.y-float(p.ground_m)))
        rows.append({"role":item.role,"start":float(item.start),"end":float(item.end),"samples":samples,
                     "drift_h":drift/float(p._height_m),"height_h":height_error/float(p._height_m)})
    mover.position=Vector3.ZERO
    player.seek(length*.37,true)
    sk.force_update_all_bone_transforms()
    var index=0
    for role in names:
        var now=sk.get_bone_global_pose(names[role])
        if not now.is_equal_approx(start_pose[index]):changed=true
        index+=1
    # Seek the final sample with looping disabled temporarily to measure true root displacement.
    anim.loop_mode=Animation.LOOP_NONE
    mover.position=Vector3(0,0,float(p.speed_m_s)*length) if p.movement_mode=="in_place" else Vector3.ZERO
    player.seek(length,true)
    sk.force_update_all_bone_transforms()
    root_end=sk.global_transform*sk.get_bone_global_pose(names.root).origin
    anim.loop_mode=Animation.LOOP_LINEAR if p.loop else Animation.LOOP_NONE
    var record={"engine":Engine.get_version_info()["string"],"clip":str(clip),"duration_s":length,
        "physics":preload("res://jolt_probe.gd").identify(root.world_3d),
        "pose_changed":changed,"loop_mode":int(anim.loop_mode),"contacts":rows,"root_travel_m":root_end.z-start_root.z}
    var file=FileAccess.open("res://motion_probe.json",FileAccess.WRITE)
    file.store_string(JSON.stringify(record,"",true,true));file.close()
    model.free();mover.free();quit()
