"""Generate and import synthetic GLBs without rendering. Run from repository root."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--blender", default="blender")
p.add_argument("--godot", default="godot")
args = p.parse_args()
with tempfile.TemporaryDirectory(prefix="v2-fixtures-") as work:
    work = Path(work)
    subprocess.run([args.blender, "-b", "--factory-startup", "--disable-autoexec",
                    "--python-exit-code", "1", "--python", str(ROOT/"examples/v2-blender-fixtures.py"),
                    "--", str(work)], check=True, timeout=180)
    for profile in ("rigid", "mechanical"):
        report = work/f"{profile}.json"
        subprocess.run([sys.executable, str(ROOT/"tools/godot_receipt.py"),
                        str(work/f"{profile}.glb"), str(report), "--profile", profile,
                        "--godot", args.godot, "--max-triangles", "10000"],
                       check=True, timeout=400)
        data = json.loads(report.read_text())
        print(profile, data["engine"], data["triangles"], data["checks"])
    # The same unskinned asset must be rejected under the organic profile.
    result = subprocess.run([sys.executable, str(ROOT/"tools/godot_receipt.py"),
                    str(work/"rigid.glb"), str(work/"organic-negative.json"), "--profile",
                    "organic", "--godot", args.godot], timeout=400)
    if result.returncode != 1:
        raise RuntimeError("Rigid asset must fail organic skin checks")
