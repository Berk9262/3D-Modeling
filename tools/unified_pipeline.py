"""Pinned multi-repository pipeline. No installs, inference or sharing by default."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
MANIFEST = ROOT / "pipeline/repositories.json"
DEFAULT_STORE = Path(r"D:\Claude\Claude\repositories") if os.name == "nt" else Path.home() / "gamedev-repositories"
STAGES = {
    "trellis": ("TRELLIS.2", (".png", ".jpg", ".jpeg", ".webp"), ".glb"),
    "obj": (None, (".glb", ".blend", ".fbx"), ".obj"),
    "lowpoly": ("MeshAnythingV2", (".obj",), ".obj"),
    "skeleton": ("UniRig", (".glb", ".obj"), ".fbx"),
    "skin": ("UniRig", (".fbx",), ".fbx"),
    "merge": ("UniRig", (".fbx",), ".glb"),
    "blend": (None, (".glb", ".obj", ".fbx"), ".blend"),
    "export": (None, (".blend",), ".glb"),
}
def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def repos():
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))["repositories"]
    if len(rows) != 10 or len({r["name"] for r in rows}) != 10:
        raise ValueError("Expected ten distinct repositories")
    for r in rows:
        if (not re.fullmatch(r"[A-Za-z0-9._-]+", r["name"])
                or r["url"] != "https://github.com/Berk9262/" + r["name"] + ".git"
                or not re.fullmatch(r"[0-9a-f]{40}", r["commit"])):
            raise ValueError("Invalid repository lock entry")
    return {r["name"]: r for r in rows}

def git(folder, *args):
    return subprocess.check_output(["git", "-C", str(folder), *args], text=True, timeout=60).strip()

def check_repo(folder, row):
    if not (folder / ".git").exists():
        raise ValueError(f"Missing checkout: {folder}")
    if git(folder, "remote", "get-url", "origin") != row["url"]:
        raise ValueError(f"Unexpected origin: {folder}")
    if git(folder, "rev-parse", "HEAD") != row["commit"]:
        raise ValueError(f"Wrong revision: {folder}")
    if git(folder, "status", "--porcelain", "--untracked-files=normal"):
        raise ValueError(f"Dirty checkout: {folder}; preserve it separately")
    return folder

def sync(store):
    store.mkdir(parents=True, exist_ok=True)
    for name, row in repos().items():
        if name == "3D-Modeling":
            continue  # active hub, never change its branch
        dest = store / name
        if not dest.exists():
            subprocess.run(["git", "clone", "--no-checkout", row["url"], str(dest)],
                           check=True, timeout=1800)
            subprocess.run(["git", "-C", str(dest), "checkout", "--detach", row["commit"]],
                           check=True, timeout=300)
        check_repo(dest, row)
        # no automatic submodule download or execution; review dependencies first
        print(name, "source pinned (not installed)")

def doctor(store):
    data = {"hub": str(ROOT), "executables": {x: shutil.which(x) for x in
            ("git", "conda", "blender", "godot4", "godot", "nvidia-smi", "bash", "node")},
            "repositories": {}, "runtime_verified": False}
    for name, row in repos().items():
        if name == "3D-Modeling":
            data["repositories"][name] = {"status": "active_hub"}
            continue
        try:
            check_repo(store / name, row)
            data["repositories"][name] = {"status": "source_pinned", "sha": row["commit"]}
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            data["repositories"][name] = {"status": "unverified", "reason": str(exc)}
    return data

def approved(path, expected):
    path = path.resolve(strict=True)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Missing or empty input")
    if digest(path) != expected:
        raise ValueError("Input hash does not match explicit approval")
    return path

def exclusive_json(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")

def safe_unirig(path):
    # Upstream shell scripts interpolate arguments into eval; reject metacharacters.
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", str(path)):
        raise ValueError("UniRig requires Linux/WSL paths without spaces or shell metacharacters")
    return str(path)

def stage(args):
    tool, extensions, out_ext = STAGES[args.stage]
    src = approved(args.input, args.approved_sha)
    output = args.output.resolve()
    if src.suffix.lower() not in extensions or output.suffix.lower() != out_ext:
        raise ValueError("Wrong input/output format")
    receipt = output.with_suffix(output.suffix + ".receipt.json")
    log = output.with_suffix(output.suffix + ".log")
    if any(p.exists() or p.is_symlink() for p in (output, receipt, log)):
        raise ValueError("Choose new output, receipt and log paths")
    output.parent.mkdir(parents=True, exist_ok=True)
    repository = repos().get(tool)
    cwd = check_repo(args.store / tool, repository) if tool else ROOT
    env = os.environ.copy()
    # User must explicitly opt in to model weight downloads.
    if not args.allow_weights_download:
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    if tool and not args.env:
        raise ValueError("Specify a separate pre-installed Conda environment with --env")
    prefix = ["conda", "run", "--no-capture-output", "-n", args.env] if tool else []
    target = None
    if args.stage == "trellis":
        command = prefix + ["python", str(TOOLS / "unified_trellis.py"), str(src), str(output)]
        env["PYTHONPATH"] = str(cwd)
    elif args.stage == "lowpoly":
        # candidate is deliberately geometry-only, normalized and not texture-preserving
        work = output.parent / (output.stem + "-meshanything")
        work.mkdir()
        command = prefix + ["python", "main.py", "--input_path", str(src), "--out_dir",
                            str(work), "--input_type", "mesh", "--mc"]
    elif args.stage in ("skeleton", "skin", "merge"):
        if os.name == "nt":
            raise ValueError("Run UniRig adapter inside Linux/WSL")
        for path in (cwd, src, output):
            safe_unirig(path)
        if args.stage == "merge":
            if not args.target or not args.target_sha:
                raise ValueError("Merge requires --target and --target-sha for the original mesh")
            target = approved(args.target, args.target_sha)
            command = prefix + ["bash", "launch/inference/merge.sh", "--source", str(src),
                                "--target", safe_unirig(target), "--output", str(output)]
        else:
            script = "generate_skeleton.sh" if args.stage == "skeleton" else "generate_skin.sh"
            command = prefix + ["bash", "launch/inference/" + script, "--input", str(src),
                                "--output", str(output)]
    else:
        command = [args.blender, "--background", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", "--python", str(TOOLS / "unified_blender.py"),
                   "--", args.stage, str(src), str(output)]
    report = {"stage": args.stage, "status": "failed", "input_sha256": args.approved_sha,
              "repository": repository, "command": command, "quality_approved": False,
              "target_sha256": args.target_sha if target else None}
    try:
        with log.open("xb") as stream:
            subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                           check=True, timeout=args.timeout)
        if args.stage == "lowpoly":
            candidates = list(work.rglob("*_gen.obj"))
            if len(candidates) != 1:
                raise ValueError("Expected exactly one MeshAnything candidate")
            with output.open("xb") as file:
                file.write(candidates[0].read_bytes())
        if not output.is_file() or output.stat().st_size == 0:
            raise ValueError("Tool did not produce output")
        if digest(src) != args.approved_sha or (target and digest(target) != args.target_sha):
            raise ValueError("Input was modified unexpectedly")
        report.update(status="candidate_created", output_sha256=digest(output))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report["error"] = str(exc)
    exclusive_json(receipt, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "candidate_created" else 1

def measurements(path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("At least one comparable measurement required")
    result = []
    import math
    for row in rows:
        ref, actual = float(row["reference"]), float(row["actual"])
        if not all(map(math.isfinite, (ref, actual))) or ref <= 0 or actual <= 0:
            raise ValueError("Only finite positive comparable measurements")
        deviation = abs(actual - ref) / ref
        result.append(dict(name=row["name"], deviation_percent=100 * deviation,
                           passed=deviation <= .05 + 1e-12))
    return {"scope": "provided_measurements_only", "ok": all(x["passed"] for x in result), "rows": result}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", type=Path, default=DEFAULT_STORE)
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("plan", "sync", "doctor"):
        sub.add_parser(name)
    h = sub.add_parser("hash")
    h.add_argument("file", type=Path)
    m = sub.add_parser("measure")
    m.add_argument("file", type=Path)
    s = sub.add_parser("stage")
    s.add_argument("stage", choices=STAGES)
    s.add_argument("input", type=Path)
    s.add_argument("output", type=Path)
    s.add_argument("--approved-sha", required=True)
    s.add_argument("--target", type=Path)
    s.add_argument("--target-sha")
    s.add_argument("--env")
    s.add_argument("--blender", default="blender")
    s.add_argument("--allow-weights-download", action="store_true")
    s.add_argument("--timeout", type=int, default=1800)
    a = p.parse_args(argv)
    a.store = a.store.expanduser().resolve()
    try:
        if a.action == "plan":
            print(json.dumps({"repositories": list(repos().values()), "stages": list(STAGES),
                              "guide": "docs/unified-pipeline.md"}, indent=2))
        elif a.action == "sync":
            sync(a.store)
        elif a.action == "doctor":
            print(json.dumps(doctor(a.store), indent=2))
        elif a.action == "hash":
            print(digest(a.file))
        elif a.action == "measure":
            report = measurements(a.file)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0 if report["ok"] else 1
        else:
            return stage(a)
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
