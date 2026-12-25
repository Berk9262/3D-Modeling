"""Test one self-contained, rigged GLB using a private Godot 4 headless import.

python tools/godot_receipt.py character.glb report.json [--godot EXECUTABLE]
Exit 0 = passed, 1 = failed checks, 2 = invalid input or editor failure.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import jolt


def glb_info(data):
    if len(data) < 20:
        raise ValueError("Incomplete GLB")
    magic, version, size, n, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, size, kind) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("Expected a GLB 2.0 file")
    doc = json.loads(data[20:20+n])
    for key in ("images", "buffers"):
        if any("uri" in entry and not entry["uri"].startswith("data:") for entry in doc.get(key, [])):
            raise ValueError("External dependencies detected. Embed resources in the GLB.")
    return doc


def remove_editor_copy(path):
    # Windows can hold the portable editor's image briefly after process exit.
    for attempt in range(7):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if attempt == 6:
                raise
            time.sleep(0.1 * 2**attempt)


@contextmanager
def import_directory(work_dir):
    with tempfile.TemporaryDirectory(prefix="godot-check-", dir=work_dir) as tmp:
        base = Path(tmp).resolve()
        try:
            yield base
        finally:
            if os.name == "nt":
                remove_editor_copy(base / "godot.exe")


def probe(data, editor, work_dir=None):
    with import_directory(work_dir) as base:
        project = base / "project"
        project.mkdir()
        (project / "project.godot").write_text(
            jolt.project_text("CharacterCheck") +
            '[debug]\nfile_logging/enable_file_logging=false\n', encoding="utf-8")
        (project / "character.glb").write_bytes(data)
        shutil.copyfile(Path(__file__).with_name("godot_probe.gd"), project / "probe.gd")
        shutil.copyfile(Path(__file__).with_name("jolt_probe.gd"), project / "jolt_probe.gd")
        if os.name == "nt":
            if (editor.parent / "_sc_").exists() or (editor.parent / "._sc_").exists():
                # Keep the existing portable editor's settings outside this test.
                shutil.copyfile(editor, base / "godot.exe")
                editor = base / "godot.exe"
                (base / "_sc_").touch()
        env = os.environ.copy()
        for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA"):
            env[key] = str(base / key)
        for args in (["--import"], ["--script", "res://probe.gd"]):
            result = subprocess.run(
                [str(editor), "--headless", "--path", str(project), "--log-file", str(base / "check.log"), *args],
                cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode or (args[0] == "--script" and not (project / "probe.json").is_file()):
                print(result.stdout.decode("utf-8", "replace")[-2000:], file=sys.stderr)
                raise RuntimeError(f"Godot {args[0]} failed with status {result.returncode}")
        return json.loads((project / "probe.json").read_text(encoding="utf-8"))


def checks(r, doc, bones=None, height=None, clip=None, seconds=None, profile="organic", max_triangles=None):
    n = r["vertices"]
    mats = r["materials"]
    channels = [m["channels"] for m in mats]
    valid_tex = all(t["width"] > 0 and t["height"] > 0 for d in channels for t in d.values())
    pbr = [m.get("pbrMetallicRoughness", {}) for m in doc.get("materials", [])]
    candidates = [c for c in r["clips"] if clip is None or c["name"] == clip]
    result = {
        "godot4": r["engine"].startswith("4."),
        "jolt": jolt.backend_ok(r.get("physics", {})),
        "mesh": r["meshes"] > 0 and n > 0 and r["triangles"] > 0,
        "normals": r["normal_vertices"] == n,
        "uv": r["uv_vertices"] == n,
        "skeleton": r["bone_count"] > 0 and (bones is None or r["bone_count"] == bones),
        "weights": r["skinned_vertices"] == n and r["bad_binds"] == r["bad_weights"] == 0,
        "height": r["height_m"] > 0 and (height is None or abs(r["height_m"]-height) <= 0.02),
        "material": len(mats) == r["surfaces"] > 0 and r["missing_materials"] == 0,
        "textures": valid_tex and (not doc.get("images") or r["texture_count"] > 0),
    }
    if profile != "organic":
        result.pop("skeleton")
        result.pop("weights")
        result["rig_if_present"] = (r["skinned_vertices"] == 0 or
            (r["bone_count"] > 0 and r["bad_binds"] == r["bad_weights"] == 0))
    if max_triangles is not None:
        result["triangle_budget"] = r["triangles"] <= max_triangles
    if any("baseColorTexture" in m for m in pbr):
        result["base_color"] = any("albedo" in d for d in channels)
    if any("metallicRoughnessTexture" in m for m in pbr):
        result["metallic_roughness"] = any("metallic" in d and "roughness" in d for d in channels)
    if doc.get("animations") or clip is not None or seconds is not None:
        result["animation"] = any(
            c["seconds"] > 0 and (c["skeleton_tracks"] > 0 if profile == "organic" else c.get("tracks", 0) > 0)
            and (seconds is None or abs(c["seconds"]-seconds) <= 0.05)
            for c in candidates)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--godot", help="Godot 4 editor path. Defaults to GODOT or godot4/godot on PATH.")
    parser.add_argument("--bones", type=int)
    parser.add_argument("--height", type=float, help="Expected height in metres, tolerance 0.02 m")
    parser.add_argument("--clip", help="Exact imported animation name")
    parser.add_argument("--seconds", type=float, help="Expected duration, tolerance 0.05 s")
    parser.add_argument("--profile", choices=("organic", "rigid", "mechanical"), default="organic")
    parser.add_argument("--max-triangles", type=int)
    opts = parser.parse_args(argv)
    if opts.max_triangles is not None and opts.max_triangles <= 0:
        parser.error("Triangle budget must be positive")
    if opts.profile != "organic" and opts.bones is not None:
        parser.error("--bones requires organic profile")
    if opts.report.suffix.lower() != ".json" or opts.report.resolve() == opts.glb.resolve():
        parser.error("Use a separate JSON output file.")
    expected = {key: getattr(opts, key) for key in ("bones", "height", "clip", "seconds")}
    for value in (opts.bones, opts.height, opts.seconds):
        if value is not None and (not math.isfinite(value) or value <= 0):
            parser.error("Measurements must be finite and positive.")
    report = {"ok": False, "scope": "isolated_import", "file": opts.glb.name, "expected": expected, "profile": opts.profile}
    try:
        data = opts.glb.read_bytes()
        report["sha256"] = hashlib.sha256(data).hexdigest()
        doc = glb_info(data)
        editor = jolt.editor_path(opts.godot)
        opts.report.parent.mkdir(parents=True, exist_ok=True)
        report.update(probe(data, editor, opts.report.parent.resolve()))
        report["bone_count"] = sum(map(len, report["skeletons"]))
        report["checks"] = checks(report, doc, **expected, profile=opts.profile, max_triangles=opts.max_triangles)
        report["ok"] = all(report["checks"].values())
        status = 0 if report["ok"] else 1
        print("PASS" if not status else "FAIL", *[k for k,v in report["checks"].items() if not v])
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, KeyError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        report["error"] = type(exc).__name__
        status = 2
    try:
        opts.report.parent.mkdir(parents=True, exist_ok=True)
        opts.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    sys.exit(main())
