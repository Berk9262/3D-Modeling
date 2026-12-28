"""Call pinned Decimod.process on a static copy, without its online updater."""
import hashlib
import json
from pathlib import Path
import sys
import types


def main():
    import bpy
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("Fresh Blender background process required")
    root, src, out = map(Path, sys.argv[sys.argv.index("--") + 1:])
    if not all(x.is_absolute() for x in (root, src, out)) or out.exists():
        raise ValueError("Absolute paths and a new output required")
    path = root / "scripts" / "decimate_bake.py"
    code = path.read_bytes()
    if hashlib.sha256(code).hexdigest() != "adb746c76ba5347b01eb51ca2fab98386c1a25d1db864b5b39cbefdec21845d2":
        raise ValueError("Unexpected Decimod module")
    mod = types.ModuleType("decimod")
    mod.__file__ = str(path)
    exec(compile(code, str(path), "exec"), mod.__dict__)
    mod.setup_gpu = lambda: "CPU"
    mod.inspect_uvpm = lambda: {"check": "disabled-offline"}
    mod.get_uvpm_api = lambda: None
    configure = mod.configure_cycles

    def cpu(*args, **kwargs):
        configure(*args, **kwargs)
        bpy.context.scene.cycles.device = "CPU"

    mod.configure_cycles = cpu
    report = mod.process(str(src), str(out), max_tris=10000, res=1024, samples=32)
    if not 0 < report["export_tris"] <= 10000:
        raise ValueError("Decimod missed triangle budget")
    print("[REPORT] " + json.dumps(report))


if __name__ == "__main__":
    main()
