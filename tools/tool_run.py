"""One private round. Route by profile and available inputs. Never replace the master."""
import argparse
import json
from pathlib import Path
import subprocess

import contract
from contract import require, read, digest
import local_tools as local

ORDER = ("pixal3d", "geomeshy", "blender-lab-mcp", "dream-loop", "decimod", "mat-baker",
         "skintokens", "assetfurnace", "assetfurnace-forensics", "meshvet")
KEYS = {"expression", "raw", "blend", "glb", "target", "silhouette_config", "views", "skin_input"}


def register(p):
    p.add_argument("contract", type=Path)
    p.add_argument("--inputs", type=Path, required=True, help="Local asset paths, no commands")
    p.add_argument("--config", type=Path, required=True, help="Trusted machine-local tool paths")
    p.add_argument("--out", type=Path)
    p.add_argument("--previous", type=Path, help="Previous silhouette.json with identical target")
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--diagnostic", action="store_true", help="Allow unqualified Meshvet versions as diagnostics")
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--isolated", action="store_true")
    p.add_argument("--execute", action="store_true")


def resolve(base, path):
    return (base.parent / path).absolute()


def one(tool, spec, cfg, inputs, args, folder, profile):
    if tool == "dream-loop":
        import dream_loop
        review = dream_loop.measure(inputs["glb"], inputs["target"], inputs["silhouette_config"],
                                    folder, resolve(args.config, spec["blender"]),
                                    args.previous, args.timeout, local.environment())
        return dict(state="measured", review=review)
    base = resolve(args.config, spec["checkout"])
    out = folder/("candidate" + local.OUTPUTS[tool]) if tool in local.OUTPUTS else None
    opts = argparse.Namespace(tool=tool, source=inputs[local.INPUTS.get(tool, "glb")],
        output=out, report=folder/"execution.json", contract=args.contract, checkout=base,
        exe=resolve(args.config, spec["exe"]), profile=profile, diagnostic=args.diagnostic,
        isolated=args.isolated, gpu=args.gpu, timeout=args.timeout,
        blender=resolve(args.config, spec["blender"]) if "blender" in spec else None,
        weights_sha256=spec.get("weights_sha256"), exe_sha256=spec.get("exe_sha256"),
        weights=resolve(args.config, spec["weights"]) if "weights" in spec else None)
    result = local.execute_adapter(opts, cfg)
    if not result["execution_ok"]:
        return dict(state="failed", exit_code=result["exit_code"], diagnosis=result.get("diagnosis"), reason=result.get("error", "see execution.json"))
    info = dict(state="diagnostic" if result["unsupported_blender"] else "executed")
    for key in ("diagnosis", "stats", "unsupported_blender", "jobs", "channels", "candidate_sha256"):
        if key in result:
            info[key] = result[key]
    if tool == "blender-lab-mcp" and spec.get("stdio_python"):
        handshake = folder/"stdio.json"
        subprocess.run([str(resolve(args.config, spec["stdio_python"])), "-I",
                        str(local.HERE/"lab_stdio_probe.py"), str(base), str(handshake)],
                       env=local.environment(), timeout=min(args.timeout, 60), check=True)
        info["stdio_tools"] = read(handshake)["count"]
    return info


def run(args):
    import pipeline_v2
    doc, config, assets = map(read, (args.contract, args.config, args.inputs))
    profile = doc["pipeline_v2"]["profile"]
    require(profile in pipeline_v2.PROFILES, "Invalid profile")
    require(isinstance(assets, dict) and assets and not set(assets)-KEYS, "Unknown or empty input set")
    require(isinstance(config, dict) and not set(config)-set(pipeline_v2.catalog()), "Unknown tool")
    require(1 <= args.timeout <= 3600, "Invalid timeout")
    inputs = {k:resolve(args.inputs, v) for k,v in assets.items()}
    if args.execute:
        require(args.out and args.isolated, "Execution requires a new --out and --isolated")
        require(all(p.exists() for p in inputs.values()), "Missing declared input")
        require(not any(args.out.resolve().is_relative_to(p.resolve()) for p in inputs.values()),
                "Output directory inside an input")
        args.out.mkdir(parents=True, exist_ok=False)
    hashes = {k:digest(p) for k,p in inputs.items() if p.is_file()}
    if "views" in inputs and args.gpu:
        views = inputs["views"].resolve(strict=True)
        hashes["views"] = {p.relative_to(views).as_posix():digest(p) for p in local.validate_views(views)}
    rows = {}
    catalog = pipeline_v2.catalog()
    for tool in ORDER:
        name = local.project(tool)
        cfg, spec = catalog[name], config.get(name)
        required = {"glb", "target", "silhouette_config"} if name == "dream-loop" else {
            local.INPUTS.get(tool, "glb")}
        if profile not in cfg["profiles"]:
            rows[tool] = dict(state="inapplicable", reason="profile")
        elif cfg["gpu"] and not args.gpu:
            rows[tool] = dict(state="inapplicable", reason="CPU mode")
        elif required - set(inputs):
            rows[tool] = dict(state="skipped", reason="missing inputs", missing=sorted(required-set(inputs)))
        elif not spec:
            rows[tool] = dict(state="skipped", reason="not configured")
        else:
            try:
                contract.validate(doc, before=cfg["stage"])
                if args.execute:
                    folder = args.out/tool
                    folder.mkdir()
                    rows[tool] = one(tool, spec, cfg, inputs, args, folder, profile)
                    rows[tool]["files"] = {p.relative_to(folder).as_posix():digest(p)
                                           for p in folder.rglob("*") if p.is_file() and p.stat().st_size}
                else:
                    rows[tool] = dict(state="planned", phase=cfg["stage"])
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
                rows[tool] = dict(state="failed", reason=str(exc))
        rows[tool]["revision"] = cfg["revision"]
    intact = all(digest(inputs[k]) == value for k,value in hashes.items() if k != "views")
    successful = {"executed", "diagnostic", "measured"}
    count = sum(r["state"] in successful for r in rows.values())
    result = dict(version=1, profile=profile, mode="execute" if args.execute else "plan",
                  inputs=hashes, source_unchanged=intact, tools=rows, completed=count,
                  render_authorized=False, quality_approved=False)
    result["execution_ok"] = (intact and (not args.execute or count > 0) and
                              not any(row["state"] == "failed" for row in rows.values()))
    if args.execute:
        with (args.out/"summary.json").open("x", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2, allow_nan=False)
    return result


def verify_summary(path, source, glb, profile, entry):
    """Bind the final round to the exact master, export, target and all its artifacts."""
    import pipeline_v2
    from dream_loop import critique

    def inside(root, key):
        require(isinstance(key, str) and key and not Path(key).is_absolute(), "Relative file required")
        p = root/key
        require(p.resolve().is_relative_to(root.resolve()) and not p.is_symlink(),
                "Tool evidence outside the job")
        return p

    summary_path = inside(path.parent, entry["report"])
    data = read(summary_path)
    require(data["mode"] == "execute" and data["execution_ok"] is True and data["source_unchanged"] is True
            and data["profile"] == profile and set(data["tools"]) == set(ORDER),
            "Final tool round incomplete or failed")
    for key, file in (("glb", glb), ("blend", source), ("target", inside(path.parent, entry["target"])),
                      ("silhouette_config", inside(path.parent, entry["silhouette_config"]))):
        require(data["inputs"][key] == digest(file), "Tool run input changed: " + key)
    catalog = pipeline_v2.catalog()
    for tool, row in data["tools"].items():
        cfg = catalog[local.project(tool)]
        require(row["revision"] == cfg["revision"], "Tool revision changed: " + tool)
        state = row["state"]
        if state == "inapplicable":
            require(profile not in cfg["profiles"] or cfg["gpu"], "Invalid tool exclusion")
            continue
        if state in ("skipped", "diagnostic"):
            require(contract.filled(entry["exceptions"].get(tool)), "Document tool limitation: " + tool)
        if state == "skipped":
            require(tool != "dream-loop", "Missing numerical reference review")
            continue
        folder = summary_path.parent/tool
        require(not folder.is_symlink(), "Invalid evidence directory")
        files = row["files"]
        for name, value in files.items():
            require(digest(inside(folder, name)) == value, "Tool artifact changed: " + name)
        if tool == "dream-loop":
            require(state == "measured" and "silhouette.json" in files, "Missing silhouette evidence")
            probe = read(folder/"silhouette.json")
            for key, field in (("input", "glb"), ("target", "target"), ("config", "silhouette_config")):
                require(probe[key+"_sha256"] == data["inputs"][field], "Stale silhouette review")
            previous = None
            if "previous_sha256" in row["review"] or "previous.json" in files:
                require(row["review"]["previous_sha256"] == files["previous.json"], "Wrong previous round")
                previous = read(folder/"previous.json")
            verdict = critique(probe, previous)
            require(verdict["state"] == row["review"]["state"] == "independent_review_required",
                    "Dream Loop correction still open")
        else:
            require(state in ("executed", "diagnostic") and "execution.json" in files,
                    "No execution trace: " + tool)
            log = read(folder/"execution.json")
            require(log["tool"] == tool and log["execution_ok"] is True and log["source_unchanged"] is True
                    and log["revision"] == cfg["revision"] and log["exit_code"] == 0,
                    "Execution mismatch: " + tool)
            if log["unsupported_blender"]:
                require(state == "diagnostic", "Unqualified Blender version")
            key = local.INPUTS.get(tool, "glb")
            if key == "views":
                require(log["views"] == data["inputs"]["views"], "Different input views")
            else:
                require(data["inputs"][key] in log["input_sha256"].values(), "Wrong tool input")
            if tool == "mat-baker":
                require(files["candidate/receipt.json"] == log["manifest_sha256"], "Bake manifest mismatch")
                bake = read(folder/"candidate/receipt.json")
                require(bake["ok"] and bake["source_sha256"] == data["inputs"]["glb"], "Wrong bake source")
                for job in bake["jobs"]:
                    for channel in job["channels"].values():
                        require(files["candidate/"+channel["file"]] == channel["sha256"], "Texture mismatch")
            elif tool in local.OUTPUTS:
                require(files["candidate"+local.OUTPUTS[tool]] == log["candidate_sha256"], "Output mismatch")
            if tool == "meshvet":
                require(log["diagnosis"]["errors"] == 0, "Meshvet errors remain")
    return digest(summary_path)
