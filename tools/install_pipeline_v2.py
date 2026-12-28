"""Plan or stage pinned tools. Writes a local paths file only on explicit request."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pipeline_v2
from local_tools import verify_checkout
from contract import digest


def fetch(tool, dest, cfg):
    if dest.exists():
        verify_checkout(tool, dest.resolve(), cfg)
        if not (dest/".git").exists():  # Official archive, already hashed
            return
        files = subprocess.check_output(["git", "-C", str(dest), "ls-files", "--eol"], text=True,
                                        encoding="utf-8", errors="replace", timeout=30)
        if any(line.startswith("i/lf ") and " w/crlf " in line and "eol=crlf" not in line
               for line in files.splitlines()):
            raise ValueError(f"Converted line endings break the pinned hashes. Delete {dest} and fetch again")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        src = Path(tmp)/"source"
        subprocess.run(["git", "init", str(src)], check=True)
        # Git for Windows would write CRLF. The bridges compare hashes of the original bytes.
        cmd = ["git", "-C", str(src), "-c", "core.hooksPath=" + str(Path(tmp)/"disabled"),
               "-c", "core.autocrlf=false", "-c", "core.eol=lf"]
        subprocess.run([*cmd, "fetch", "--depth=1", "--no-tags", cfg["url"]+".git",
                        cfg["revision"]], check=True, timeout=600)
        subprocess.run([*cmd, "checkout", "--detach", "FETCH_HEAD"], check=True, timeout=120)
        verify_checkout(tool, src, cfg)
        src.rename(dest)


def command(path):
    resolved = shutil.which(str(path))
    if not resolved:
        raise ValueError(f"Executable missing: {path}")
    return str(Path(resolved).absolute())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    catalog = pipeline_v2.catalog()
    parser.add_argument("tool", choices=["all", *catalog])
    parser.add_argument("--root", type=Path, default=Path(".local/upstream"))
    parser.add_argument("--fetch", action="store_true", help="Download pinned source code")
    parser.add_argument("--gpu", action="store_true", help="Include optional GPU source with all")
    parser.add_argument("--write-config", type=Path, help="Record installed local paths in a new file")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--geomeshy", default="geomeshy")
    parser.add_argument("--meshvet", default="meshvet")
    parser.add_argument("--mesh-python", default=sys.executable)
    parser.add_argument("--stdio-python", help="Python with mcp, PyYAML and docutils")
    args = parser.parse_args()
    settings = {}
    for tool, cfg in catalog.items():
        if args.tool == "all":
            if cfg["gpu"] and not args.gpu:
                continue
        elif tool != args.tool:
            continue
        dest = args.root.resolve()/tool
        print(json.dumps(dict(tool=tool, destination=str(dest), action="source-only", **cfg)))
        # The local adaptation ships with the repository. Never install upstream
        # agent instructions into the environment.
        if tool == "dream-loop":
            if args.write_config:
                settings[tool] = dict(blender=command(args.blender))
            continue
        if args.fetch:
            fetch(tool, dest, cfg)
        if not args.write_config or cfg["gpu"]:
            continue
        if not dest.is_dir():
            print(f"Not configured: {tool} checkout missing", file=sys.stderr)
            continue
        verify_checkout(tool, dest.resolve(), cfg)
        exe = {"geomeshy":args.geomeshy, "meshvet":args.meshvet,
               "assetfurnace":args.mesh_python}.get(tool, args.blender)
        settings[tool] = dict(exe=command(exe), checkout=str(dest))
        settings[tool]["exe_sha256"] = digest(Path(settings[tool]["exe"]))
        if tool == "meshvet":
            settings[tool]["blender"] = command(args.blender)
        if tool == "blender-lab-mcp" and args.stdio_python:
            settings[tool]["stdio_python"] = command(args.stdio_python)
    if args.write_config:
        args.write_config.parent.mkdir(parents=True, exist_ok=True)
        with args.write_config.open("x", encoding="utf-8") as file:
            json.dump(settings, file, indent=2)
    print("No dependency install, model downloads, GPU enablement or quality approval.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
