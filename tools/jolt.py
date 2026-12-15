"""Create a new Godot project or verify 3D physics in a trusted local project.

python tools/jolt.py init Spiel
python tools/jolt.py check Spiel Pruefung/jolt.json [--godot EXECUTABLE]
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ENGINE = "Jolt Physics"
SPACE = "JoltPhysicsDirectSpaceState3D"


def project_text(name):
    return ('config_version=5\n\n[application]\n'
            f'config/name={json.dumps(name, ensure_ascii=False)}\n\n'
            '[physics]\n'
            f'3d/physics_engine="{ENGINE}"\n')


def init_project(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "project.godot"
    content = project_text(name)
    if target.is_file() and target.read_text(encoding="utf-8") == content:
        return
    with target.open("x", encoding="utf-8") as file:
        file.write(content)


def editor_path(requested):
    editor = requested or os.getenv("GODOT") or shutil.which("godot4") or "godot"
    found = shutil.which(editor)
    if not found:
        raise ValueError("Godot-Editor ab 4.4 installieren oder mit --godot angeben. Jolt ist eingebaut. Siehe docs/godot-pruefung.md.")
    path = Path(found).resolve()
    if os.name == "nt" and path.stem.endswith("_console"):
        # The console launcher invokes the adjacent editor asynchronously.
        sibling = path.with_name(path.stem.removesuffix("_console") + ".exe")
        if sibling.is_file():
            return sibling
    return path


def backend_ok(physics):
    return (physics.get("configured") == ENGINE and physics.get("effective") == ENGINE
            and physics.get("space_class") == SPACE)


def inspect_project(folder, editor, work_dir):
    # Keep project overrides in effect. Only use this on trusted projects.
    script = Path(__file__).with_name("jolt_probe.gd").resolve()
    with tempfile.TemporaryDirectory(prefix="jolt-check-", dir=work_dir) as tmp:
        record = Path(tmp).resolve() / "physics.json"
        result = subprocess.run(
            [str(editor), "--headless", "--path", str(folder), "--fixed-fps", "60",
             "--script", str(script), "--quit-after", "240", "--", str(record)],
            cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or not record.is_file():
            print(result.stdout.decode("utf-8", "replace")[-2000:], file=sys.stderr)
            raise RuntimeError(f"Godot physics probe failed with status {result.returncode}")
        return json.loads(record.read_text(encoding="utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="Create project.godot without overwriting existing settings")
    init.add_argument("folder", type=Path)
    init.add_argument("--name", default="Character")
    check = commands.add_parser("check", help="Run Godot in a trusted project, including its autoloads")
    check.add_argument("folder", type=Path)
    check.add_argument("report", type=Path)
    check.add_argument("--godot")
    opts = parser.parse_args(argv)
    folder = opts.folder.resolve()
    if opts.action == "init":
        try:
            init_project(folder, opts.name)
            return 0
        except FileExistsError:
            print("Existing project preserved. Check its Physics > 3D > Physics Engine.", file=sys.stderr)
            return 2
        except OSError as exc:
            print(exc, file=sys.stderr)
            return 2
    if opts.report.suffix.lower() != ".json":
        parser.error("Use a separate JSON output file.")
    report = {"ok": False, "scope": "project_physics"}
    try:
        settings = (folder / "project.godot").read_bytes()
        report["project_sha256"] = hashlib.sha256(settings).hexdigest()
        opts.report.parent.mkdir(parents=True, exist_ok=True)
        physics = inspect_project(folder, editor_path(opts.godot), opts.report.parent)
        report["physics"] = physics
        report["checks"] = {"jolt": backend_ok(physics), "floor_contact": physics["landed"] is True}
        report["ok"] = all(report["checks"].values())
        status = 0 if report["ok"] else 1
        print("PASS" if not status else "FAIL", *[k for k, v in report["checks"].items() if not v])
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, KeyError, TypeError) as exc:
        print(exc, file=sys.stderr)
        report["error"] = type(exc).__name__
        status = 2
    try:
        opts.report.parent.mkdir(parents=True, exist_ok=True)
        opts.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    sys.exit(main())
