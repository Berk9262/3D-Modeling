extends SceneTree
# Isolated Recast-backed bake + path probe. Does not test a real level.
func _initialize() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() != 1:
        quit(2)
        return
    var source := NavigationMeshSourceGeometryData3D.new()
    var plane := PlaneMesh.new()
    plane.size = Vector2(10, 10)
    source.add_mesh(plane, Transform3D.IDENTITY)
    var nav := NavigationMesh.new()
    nav.cell_height = 0.1
    nav.cell_size = 0.25
    NavigationServer3D.bake_from_source_geometry_data(nav, source)
    var map := NavigationServer3D.map_create()
    NavigationServer3D.map_set_active(map, true)
    var region := NavigationServer3D.region_create()
    NavigationServer3D.region_set_navigation_mesh(region, nav)
    NavigationServer3D.region_set_map(region, map)
    for i in range(5):
        await physics_frame
    var start := Vector3(-2, 0, -2)
    var finish := Vector3(2, 0, 2)
    var path := NavigationServer3D.map_get_path(map, start, finish, true)
    var passed := nav.get_polygon_count() > 0 and path.size() >= 2
    if passed:
        passed = path[0].distance_to(start) < 0.5 and path[-1].distance_to(finish) < 0.5
    var report := {"scope": "isolated_navigation_fixture", "ok": passed,
        "godot": Engine.get_version_info()["string"], "polygons": nav.get_polygon_count(),
        "path_points": path.size(), "path": str(path), "effekseer_emitter_registered": ClassDB.class_exists("EffekseerEmitter3D")}
    NavigationServer3D.free_rid(region)
    NavigationServer3D.free_rid(map)
    var file := FileAccess.open(args[0], FileAccess.WRITE)
    if file == null:
        quit(2)
        return
    file.store_string(JSON.stringify(report))
    file.close()
    quit(0 if passed else 1)
