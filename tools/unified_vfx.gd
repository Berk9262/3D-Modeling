extends SceneTree
# Run only in a trusted project with the compatible Effekseer plugin loaded.
# Tests emitter lifecycle, not visual appearance or target frame time.
func _initialize() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() != 2 or not args[0].begins_with("res://"):
        quit(2)
        return
    var report := {"scope": "effekseer_emitter_lifecycle", "ok": false,
        "godot": Engine.get_version_info()["string"], "effect": args[0],
        "plugin_registered": ClassDB.class_exists("EffekseerEmitter3D")}
    if report["plugin_registered"]:
        var effect := ResourceLoader.load(args[0])
        if effect != null and effect.is_class("EffekseerEffect"):
            var emitter := ClassDB.instantiate("EffekseerEmitter3D") as Node3D
            if emitter != null and emitter.has_method("play") and emitter.has_method("stop") and emitter.has_method("is_playing"):
                emitter.set("effect", effect)
                root.add_child(emitter)
                await process_frame
                emitter.call("play")
                report["started"] = bool(emitter.call("is_playing"))
                await process_frame
                emitter.call("stop")
                await process_frame
                report["stopped"] = not bool(emitter.call("is_playing"))
                report["ok"] = report["started"] and report["stopped"]
                emitter.queue_free()
            else:
                report["error"] = "Emitter API not available"
        else:
            report["error"] = "Compatible imported EffekseerEffect required"
    else:
        report["error"] = "EffekseerForGodot4 not loaded"
    var file := FileAccess.open(args[1], FileAccess.WRITE)
    if file == null:
        quit(2)
        return
    file.store_string(JSON.stringify(report))
    file.close()
    quit(0 if report["ok"] else 1)
