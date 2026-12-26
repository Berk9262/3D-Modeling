"""Private, explicitly configured external commands. No dependency or model fetch."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import contract
from contract import require, digest, read
from godot_receipt import glb_info

HERE = Path(__file__).resolve().parent
BRIDGES = {"decimod": "decimod_bridge.py", "mat-baker": "mat_baker_bridge.py",
           "blender-lab-mcp": "blender_lab_bridge.py"}
DIAGNOSTICS = ("assetfurnace", "assetfurnace-forensics", "meshvet")
OUTPUTS = {"decimod": ".glb", "geomeshy": ".glb", "skintokens": ".glb",
           "pixal3d": ".glb", "mat-baker": "", "blender-lab-mcp": ".json"}
INPUTS = {"geomeshy": "expression", "decimod": "raw", "blender-lab-mcp": "blend",
          "pixal3d": "views", "skintokens": "skin_input"}


def project(tool):
    return "assetfurnace" if tool == "assetfurnace-forensics" else tool


def environment():
    # Keep paths needed by installed executables, not credentials from the parent.
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE",
               "LANG", "LC_ALL", "LOCALAPPDATA", "APPDATA", "LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES",
               "CUDA_HOME", "HF_HOME", "XDG_RUNTIME_DIR", "SSL_CERT_FILE")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_DATASETS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", GRADIO_ANALYTICS_ENABLED="False",
               DISABLE_TELEMETRY="true", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    return env


def adapter_command(tool, executable, source, output=None, checkout=None, blender=None, weights=None):
    e, s = str(executable), str(source)
    o = str(output) if output else None
    if tool == "geomeshy":
        expression = source.read_text(encoding="utf-8").strip()
        require(expression and len(expression) <= 30000 and not expression.startswith("-"),
                "Expected one local GeoMeshy expression, not CLI options")
        return [e, "eval", expression, "-o", o]
    if tool in BRIDGES:
        return [e, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                "--python", str(HERE / BRIDGES[tool]), "--", str(checkout), s, o]
    if tool == "meshvet":
        return [e, "check", s, "--engine", "godot", "--json", "--blender-path", str(blender)]
    if tool == "assetfurnace":
        return [e, "-I", str(checkout/"scripts/mesh_health.py"), s]
    if tool == "assetfurnace-forensics":
        return [e, "-I", str(checkout/"scripts/glb_forensics.py"), "--json", s]
    if tool in ("skintokens", "pixal3d"):
        return [e, "-I", "-B", str(HERE/"gpu_bridge.py"), tool, str(checkout), s, o,
                str(weights) if weights else "<reviewed-local-weights>"]
    raise ValueError("Unknown adapter")


def verify_checkout(tool, base, cfg):
    # Lab can also be supplied as an official archive. The bridge hashes the only module used.
    if tool == "blender-lab-mcp" and not (base/".git").exists():
        path = base/"mcp/blmcp/tools/get_blendfile_summary_datablocks_toolcode.py"
        require(digest(path) == "7fc2ad8d1ef87fa69acaba9f705a141e6d01430cb28908a5e69172ffc061712f",
                "Blender Lab archive mismatch")
        return
    def git(*args):
        return subprocess.check_output(["git", "-C", str(base), "-c", "core.fsmonitor=false", *args],
                                       text=True, timeout=30, stderr=subprocess.PIPE).strip()
    require(Path(git("rev-parse", "--show-toplevel")).resolve() == base, "Checkout root required")
    require(git("rev-parse", "HEAD") == cfg["revision"], "Unexpected upstream revision")
    require(not git("status", "--porcelain", "--untracked-files=no"), "Modified upstream source")
    if tool in ("pixal3d", "skintokens"):
        files = git("ls-files", "-z", "--others")
        require(not files, "Use a clean GPU code checkout. Keep weights in a separate directory.")


def weights_digest(path):
    if path.is_file():
        return digest(path)
    h = hashlib.sha256()
    for item in sorted(path.rglob("*")):
        require(not item.is_symlink(), "Local weights only. No links")
        if item.is_file():
            h.update(item.relative_to(path).as_posix().encode() + bytes([0]))
            file_hash = hashlib.sha256()
            with item.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    file_hash.update(block)
            h.update(file_hash.digest())
    return h.hexdigest()


def validate_views(root):
    require(root.is_dir() and not any(p.is_symlink() for p in root.rglob("*")), "Unsafe views")
    doc = read(root/"transforms.json")
    frames = doc["frames"]
    require(isinstance(frames, list) and 2 <= len(frames) <= 128, "Expected calibrated views")
    seen = set()
    for i, frame in enumerate(frames):
        path = frame["file_path"]
        image = (root/path).resolve(strict=True)
        require(not Path(path).is_absolute() and image.is_relative_to(root) and image.is_file()
                and image.suffix.lower() in (".png", ".jpeg", ".jpg") and image not in seen,
                "Invalid or duplicate calibrated image")
        seen.add(image)
        fov = frame.get("camera_angle_x", doc.get("camera_angle_x"))
        require(type(fov) in (float, int) and 0 < fov < math.pi, "Invalid horizontal FOV")
        matrix = frame["transform_matrix"]
        require(len(matrix) == 4 and all(len(row) == 4 and all(
            type(n) in (float, int) and math.isfinite(n) for n in row) for row in matrix)
            and matrix[3] == [0, 0, 0, 1], "Invalid camera transform")
        rotation = [row[:3] for row in matrix[:3]]
        for i1, axis in enumerate(rotation):
            for i2, other in enumerate(rotation):
                dot = sum(a*b for a,b in zip(axis,other))
                require(abs(dot-int(i1 == i2)) < .001, "Camera rotation must be orthonormal")
        if i == 0:
            front = ((1,0,0), (0,0,-1), (0,1,0))
            require(all(abs(a-b) < .001 for row,ref in zip(rotation, front)
                        for a,b in zip(row,ref)), "Expected a front view")
        x,y,z = [r[3] for r in matrix[:3]]
        require(math.hypot(x,y,z) > 0 and (i != 0 or y < 0 and max(abs(x),abs(z)) < -y*.001),
                "First camera must be the canonical front view")
    return [root/"transforms.json", *sorted(seen)]


def validate_source(tool, source):
    if tool == "pixal3d":
        return validate_views(source)
    require(source.is_file(), "Local input file required")
    if tool == "blender-lab-mcp":
        require(source.suffix.lower() == ".blend", "Blender source required")
    elif tool != "geomeshy":
        require(source.suffix.lower() == ".glb", "Embedded GLB required")
        data = glb_info(source.read_bytes())
        if tool == "decimod":
            require(not (data.get("animations") or data.get("skins"))
                    and not any("skin" in n for n in data.get("nodes", []))
                    and all(not p.get("targets") and "JOINTS_0" not in p["attributes"]
                            for m in data["meshes"] for p in m["primitives"]),
                    "Decimod requires a static raw copy without rig, animation or morphs")
    return [source]


def blender_version(exe):
    text = subprocess.check_output([str(exe), "--version"], env=environment(),
                                   text=True, timeout=20)
    match = re.search(r"^Blender (\d+)\.(\d+)", text)
    require(match, "Unknown Blender version")
    return tuple(map(int, match.groups()))


def transfer(tool, candidate, output, source_hash, result):
    require(not candidate.is_symlink(), "Invalid candidate")
    if tool in ("mat-baker", "blender-lab-mcp"):
        baker = tool == "mat-baker"
        manifest = read(candidate/"receipt.json" if baker else candidate)
        require(manifest["ok"] is True and manifest["source_sha256"] == source_hash
                and manifest["revision"] == result["revision"], "Unbound Blender receipt")
        if baker:
            require(not any(p.is_symlink() for p in candidate.rglob("*")), "Unsafe bake paths")
            maps = [channel for job in manifest["jobs"] for channel in job["channels"].values()]
            require(maps, "Empty texture set")
            for channel in maps:
                path = (candidate/channel["file"]).resolve()
                require(path.is_relative_to(candidate) and digest(path) == channel["sha256"],
                        "Incomplete baked channel")
            shutil.copytree(candidate, output)
            result.update(channels=len(maps), jobs=len(manifest["jobs"]),
                          manifest_sha256=digest(output/"receipt.json"))
            return
        result["stats"] = manifest["stats"]
    else:
        glb_info(candidate.read_bytes())
    with candidate.open("rb") as src, output.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    result["candidate_sha256"] = digest(output)


def execute_adapter(args, cfg):
    """Run only in an explicitly isolated environment. Never promote a candidate."""
    if not args.isolated or not args.contract or not args.checkout or not args.report:
        raise ValueError("Execution requires --isolated --contract --checkout --report")
    tool = args.tool
    doc = read(args.contract)
    require(doc.get("pipeline_v2", {}).get("profile") == args.profile
            and args.profile in cfg["profiles"], "Contract profile mismatch")
    contract.validate(doc, before=cfg["stage"])
    checkout = args.checkout.resolve(strict=True)
    verify_checkout(tool, checkout, cfg)
    require(1 <= args.timeout <= 3600, "Invalid timeout")
    require(not args.report.exists(), "New report required")
    if tool in OUTPUTS:
        require(args.output and not args.output.exists() and not args.output.is_symlink()
                and args.output.resolve() != args.report.resolve()
                and (not OUTPUTS[tool] or args.output.suffix.lower() == OUTPUTS[tool]),
                "Separate new output required")
    else:
        require(args.output is None, "Diagnostics do not take a model output")
    # Keep the executable's venv path (including symlinks).
    exe = args.exe.absolute()
    require(exe.is_file(), "Executable file required")
    exe_hash = digest(exe)
    if tool in ("meshvet", "geomeshy") or getattr(args, "exe_sha256", None):
        require(exe_hash == getattr(args, "exe_sha256", None), "Reviewed executable SHA256 required")
    source = args.source.resolve(strict=True)
    inputs = validate_source(tool, source)
    before = {str(p): digest(p) for p in inputs}
    weights = None
    if cfg["gpu"]:
        require(args.gpu and getattr(args, "weights", None), "GPU opt-in and local weights required")
        weights = args.weights.resolve(strict=True)
        require(weights.is_file() if tool == "skintokens" else weights.is_dir(),
                "Expected a local SkinTokens checkpoint or Pixal3D model directory")
        if tool == "pixal3d":
            require((weights/"pipeline_mv.json").is_file() and (weights/"naf/hubconf.py").is_file()
                    and (weights/"dinov3").is_dir(), "Local MV model, DINOv3 and NAF required")
        require(weights_digest(weights) == getattr(args, "weights_sha256", None),
                "Reviewed weight checksum required")
    blender = args.blender.absolute() if args.blender else None
    unsupported = False
    if tool == "meshvet":
        require(blender, "Meshvet Blender path required")
        unsupported = blender_version(blender) < (5, 3)
        require(not unsupported or getattr(args, "diagnostic", False),
                "Meshvet needs Blender 5.3+ or explicit diagnostic mode")
    if tool == "mat-baker":
        require(blender_version(exe) >= (4, 2), "Mat-Baker needs Blender 4.2+")
    with tempfile.TemporaryDirectory(prefix="v2-adapter-") as work:
        work = Path(work).resolve()
        staging = work/"source"
        staging.mkdir()
        copied = staging/source.name
        if source.is_dir():
            for path in inputs:
                dst = copied/path.relative_to(source)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dst)
        else:
            shutil.copyfile(source, copied)
        candidate = work/("candidate" + OUTPUTS[tool]) if args.output else None
        command = adapter_command(tool, exe, copied, candidate, checkout, blender, weights)
        proc = subprocess.run(command, cwd=checkout if cfg["gpu"] else work, env=environment(),
                              capture_output=True, text=True, errors="replace", timeout=args.timeout)
        intact = all(digest(Path(p)) == value for p,value in before.items())
        result = dict(status="executed_not_quality_approved", tool=tool, revision=cfg["revision"],
                      exit_code=proc.returncode, source_unchanged=intact, input_sha256=before,
                      executable_sha256=exe_hash, unsupported_blender=unsupported,
                      weights_sha256=getattr(args, "weights_sha256", None),
                      stdout=proc.stdout[-20000:], stderr=proc.stderr[-20000:])
        ok = proc.returncode == 0 and intact
        try:
            if (ok and tool in DIAGNOSTICS) or (tool == "meshvet" and proc.returncode == 1):
                from mesh_diagnostics import parse_report
                result["diagnosis"] = parse_report(tool, proc.stdout, copied)
            if ok and candidate is not None:
                transfer(tool, candidate, args.output, next(iter(before.values())), result)
        except (OSError, KeyError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
            ok = False
        if tool == "geomeshy" and ok:
            result["geometry"] = json.loads(proc.stdout)
        if tool == "decimod" and ok:
            report = next((line for line in proc.stdout.splitlines() if line.startswith("[REPORT] ")), "")
            result["geometry"] = json.loads(report[9:])
        if tool == "pixal3d":
            result["views"] = {p.relative_to(source).as_posix():before[str(p)] for p in inputs}
        result["execution_ok"] = ok
        if not ok:
            result["status"] = "failed"
        with args.report.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2, ensure_ascii=False, allow_nan=False)
        return result
