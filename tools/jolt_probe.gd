extends SceneTree
# Shared backend identification for both the isolated import and the target project.

static func identify(world: World3D) -> Dictionary:
    const KEY := "physics/3d/physics_engine"
    var space := world.direct_space_state
    # Read the file itself so a local override.cfg cannot mask a missing setting.
    var config := ConfigFile.new()
    var configured := ""
    if config.load("res://project.godot") == OK:
        configured = config.get_value("physics", "3d/physics_engine", "")
    return {
        "engine": Engine.get_version_info()["string"],
        "configured": configured,
        "effective": ProjectSettings.get_setting_with_override(KEY),
        "space_class": space.get_class() if space else "",
    }


func box(body: PhysicsBody3D, size: Vector3, height: float, parent: Node) -> void:
    var collider := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    collider.shape = shape
    body.add_child(collider)
    body.position.y = height
    parent.add_child(body)


func _initialize() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() != 1:
        quit(2)
        return
    await physics_frame
    var result := identify(root.world_3d)
    # A private world keeps the reference floor independent of the game's geometry.
    var viewport := SubViewport.new()
    viewport.own_world_3d = true
    root.add_child(viewport)
    box(StaticBody3D.new(), Vector3(6, 1, 6), -0.5, viewport)
    var body := CharacterBody3D.new()
    box(body, Vector3.ONE, 2.0, viewport)
    var grounded := 0
    result["ticks_per_second"] = Engine.physics_ticks_per_second
    for tick in 2 * Engine.physics_ticks_per_second + 5:
        await physics_frame
        body.velocity.y = -2.0
        body.move_and_slide()
        if body.is_on_floor() and absf(body.position.y - 0.5) < 0.02:
            grounded += 1
            if grounded == 5:
                break
        else:
            grounded = 0
    result["landed"] = grounded == 5
    result["height_m"] = body.position.y
    viewport.free()
    var output := FileAccess.open(args[0], FileAccess.WRITE)
    if output == null:
        quit(2)
        return
    output.store_string(JSON.stringify(result))
    output.close()
    quit()
