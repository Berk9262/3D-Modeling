"""One-time setup in a new directory, after fetching and reviewing pinned CPU sources."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

from local_tools import verify_checkout
from pipeline_v2 import catalog

# Direct dependencies for the tested CLI paths. Meshvet's own MCP server is
# deliberately excluded. No unrequested model packages or runtime downloads.
WHEELS = ["numpy==2.3.5", "scipy==1.17.0", "pillow==13.0.0", "trimesh==4.11.5",
          "typer==0.16.0", "rich==14.0.0", "mcp==1.29.0", "pyyaml==6.0.3",
          "docutils==0.23.2", "hatchling"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(".local/upstream"))
    parser.add_argument("--dest", type=Path, default=Path(".local/cpu"))
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--install", action="store_true", help="Build and install in a new environment")
    args = parser.parse_args()
    base, dest = args.root.resolve(), args.dest.absolute()
    if not args.install:
        print("Plan only. CPU Python wheels plus transitive dependencies:", *WHEELS)
        print("Build pinned GeoMeshy via cargo --locked and Meshvet CLI via hatchling in", dest)
        return
    if not ((3, 11) <= sys.version_info[:2] <= (3, 13)) or not shutil.which("cargo") or not shutil.which(args.blender):
        parser.error("Use Python 3.11–3.13, stable Rust with Cargo and Blender")
    for tool, cfg in catalog().items():
        if not cfg["gpu"] and tool != "dream-loop":
            verify_checkout(tool, (base/tool).resolve(strict=True), cfg)
    dest.mkdir(parents=True, exist_ok=False)
    env = dest/"venv"
    venv.create(env, with_pip=True)
    windows = os.name == "nt"
    suffix = ".exe" if windows else ""
    scripts = env/("Scripts" if windows else "bin")
    python = str(scripts/("python"+suffix))
    pip = [python, "-m", "pip", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", "--only-binary=:all:", *WHEELS], check=True)
    subprocess.run([*pip, "install", "--no-deps", "--no-build-isolation", str(base/"meshvet")], check=True)
    with (dest/"installed.txt").open("x", encoding="utf-8") as file:
        subprocess.run([*pip,"freeze"], stdout=file, check=True)
    subprocess.run(["cargo", "build", "--locked", "--jobs", "2", "--package", "geomeshy-cli",
                    "--target-dir", str(dest/"build")], cwd=base/"geomeshy", check=True)
    installer = Path(__file__).with_name("install_pipeline_v2.py")
    subprocess.run([python, str(installer), "all", "--root", str(base), "--blender", args.blender,
                    "--mesh-python", python, "--stdio-python", python, "--meshvet",
                    str(scripts/("meshvet"+suffix)), "--geomeshy", str(dest/"build/debug"/("geomeshy"+suffix)),
                    "--write-config", str(dest/"tools.json")], check=True)
    print("Use", python, "with --config", dest/"tools.json")


if __name__ == "__main__":
    main()
