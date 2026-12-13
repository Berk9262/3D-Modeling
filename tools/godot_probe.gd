extends SceneTree
# Isolated headless project created by godot_receipt.py. No render or game code.

var low := INF
var high := -INF
var textures := {}
var stats := {
    "engine": Engine.get_version_info()["string"], "meshes": 0, "surfaces": 0,
    "vertices": 0, "triangles": 0, "uv_vertices": 0, "normal_vertices": 0,
    "skinned_vertices": 0, "bad_weights": 0, "max_weight_error": 0.0,
    "max_influences": 0, "bad_binds": 0, "skeletons": [], "materials": [], "clips": [],
    "missing_materials": 0
}


func _initialize():
    inspect.call_deferred()


func check_material(material):
    if not material:
        stats.missing_materials += 1
    var channels := {}
    if material is BaseMaterial3D:
        for key in ["albedo", "roughness", "metallic", "normal", "ao", "emission"]:
            var tex = material.get(key + "_texture")
            if tex is Texture2D:
                var id = tex.get_instance_id()
                if not textures.has(id):
                    textures[id] = textures.size()
                channels[key] = {"id": textures[id], "width": tex.get_width(), "height": tex.get_height()}
    stats.materials.append({"name": material.resource_name if material else "", "channels": channels})


func check_mesh(node: MeshInstance3D):
    if not node.mesh:
        return
    stats.meshes += 1
    var skeleton = node.get_node_or_null(node.skeleton)
    var skin = node.skin
    var binds := 0
    if skin and skeleton is Skeleton3D:
        binds = skin.get_bind_count()
        for i in binds:
            var bone = skin.get_bind_bone(i)
            if skin.get_bind_name(i) != &"":
                bone = skeleton.find_bone(skin.get_bind_name(i))
            if bone < 0 or bone >= skeleton.get_bone_count():
                stats.bad_binds += 1
    for s in node.mesh.get_surface_count():
        var arrays = node.mesh.surface_get_arrays(s)
        var verts = arrays[Mesh.ARRAY_VERTEX]
        var normals = arrays[Mesh.ARRAY_NORMAL]
        var uv = arrays[Mesh.ARRAY_TEX_UV]
        var idx = arrays[Mesh.ARRAY_INDEX]
        var ids = arrays[Mesh.ARRAY_BONES]
        var weights = arrays[Mesh.ARRAY_WEIGHTS]
        stats.surfaces += 1
        stats.vertices += verts.size()
        stats.triangles += int((idx.size() if idx != null else verts.size()) / 3.0)
        check_material(node.get_active_material(s))
        var stride := 0
        if binds and ids != null and weights != null and ids.size() == weights.size():
            if weights.size() in [4*verts.size(), 8*verts.size()]:
                stride = int(weights.size() / float(verts.size()))
        for i in verts.size():
            var pos = node.global_transform * verts[i]
            low = minf(pos.y, low)
            high = maxf(pos.y, high)
            if normals != null and i < normals.size() and normals[i].is_finite() and normals[i].length() > 0.5:
                stats.normal_vertices += 1
            if uv != null and i < uv.size() and uv[i].is_finite():
                stats.uv_vertices += 1
            if not stride:
                continue
            stats.skinned_vertices += 1
            var total := 0.0
            var influences := 0
            var valid := true
            for j in stride:
                var k = i*stride+j
                var w = weights[k]
                if not is_finite(w) or w < 0.0:
                    valid = false
                elif w > 0.0:
                    influences += 1
                    total += w
                    if ids[k] < 0 or ids[k] >= binds:
                        valid = false
            stats.max_influences = maxi(stats.max_influences, influences)
            stats.max_weight_error = maxf(stats.max_weight_error, absf(total-1.0))
            if not valid or absf(total-1.0) > 0.001:
                stats.bad_weights += 1


func check_player(player: AnimationPlayer):
    for key in player.get_animation_list():
        if key == "RESET":
            continue
        var clip = player.get_animation(key)
        var bound := 0
        var base = player.get_node(player.root_node)
        for t in clip.get_track_count():
            var target = clip.track_get_path(t)
            var sk = base.get_node_or_null(NodePath(target.get_concatenated_names()))
            if sk is Skeleton3D and target.get_subname_count() and sk.find_bone(target.get_subname(0)) >= 0:
                bound += 1
        stats.clips.append({"name": str(key), "seconds": clip.length, "tracks": clip.get_track_count(),
                            "skeleton_tracks": bound, "loop_mode": clip.loop_mode})


func inspect():
    await physics_frame
    stats["physics"] = preload("res://jolt_probe.gd").identify(root.world_3d)
    var scene = load("res://character.glb")
    if not scene is PackedScene:
        quit(1)
        return
    var model = scene.instantiate()
    root.add_child(model)
    var nodes = [model] + model.find_children("*", "", true, false)
    for node in nodes:
        if node is Skeleton3D:
            var names := []
            for i in node.get_bone_count():
                names.append(str(node.get_bone_name(i)))
            stats.skeletons.append(names)
        elif node is MeshInstance3D:
            check_mesh(node)
        elif node is AnimationPlayer:
            check_player(node)
    stats["texture_count"] = textures.size()
    stats["height_m"] = high-low if is_finite(high) else 0
    stats["floor_m"] = low if is_finite(low) else 0
    var output = FileAccess.open("res://probe.json", FileAccess.WRITE)
    output.store_string(JSON.stringify(stats, "", true, true))
    output.close()
    model.free()
    quit(0)
