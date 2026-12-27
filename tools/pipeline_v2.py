"""Offline production planner and strict, versioned quality gates (no rendering)."""
import argparse
import json
import math
from pathlib import Path

import contract
import local_tools
from local_tools import adapter_command, execute_adapter

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs" / "pipeline-v2-tools.json"
PROFILES = ("organic", "rigid", "mechanical")
VIEWS = ("front", "back", "left", "right", "three_quarter_front", "three_quarter_back")


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected finite number")
    return value


def positive(value):
    if number(value) <= 0:
        raise ValueError("Expected positive measurement")
    return value


def pixel_check(data):
    """Only compare homologous measurements already in a common pixel scale."""
    if set(data["views"]) != set(VIEWS) or len(data["views"]) != 6:
        raise ValueError("Six distinct views required")
    if data["scale"] != "common" or data["projection"] != "orthographic":
        raise ValueError("No independent rescaling or perspective width comparisons")
    rows = []
    ids = set()
    required = {"height": set(VIEWS), "width": {"front", "back"}, "depth": {"left", "right"}}
    complete = set()
    for row in data["measurements"]:
        name = row["id"]
        views = row["values"]
        if not isinstance(name, str) or not name.strip() or name in ids:
            raise ValueError("Missing or repeated measure ID")
        ids.add(name)
        if not isinstance(views, dict) or len(views) < 2 or not set(views) <= set(VIEWS):
            raise ValueError("At least two known comparable views are required")
        if not isinstance(row.get("landmark"), str) or not row["landmark"].strip():
            raise ValueError("Define homologous landmarks")
        dimension = row.get("dimension", "width" if name == "span" else name)
        if dimension in required and set(views) == required[dimension]:
            complete.add(dimension)
        vals = [positive(v) for v in views.values()]
        lo, hi = min(vals), max(vals)
        deviation = 200 * ((1-lo/hi)/(1+lo/hi))
        rows.append(dict(id=name, deviation_percent=deviation, ok=deviation <= 5.0 + 1e-12))
    if not rows:
        raise ValueError("Missing measurement evidence")
    covered = set().union(*(set(row["values"]) for row in data["measurements"]))
    missing = sorted(set(required) - complete)
    return dict(ok=all(r["ok"] for r in rows) and not missing,
                missing_dimensions=missing,
                threshold_percent=5, covered_views=sorted(covered), measures=rows,
                scope="declared landmarks only; not automatic image or camera validation")


def vector(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected 3D vector")
    return [number(x) for x in value]


def module_check(data):
    """Check declared module/socket measurements, not inferred engine collision state."""
    ids = set()
    for module in data["modules"]:
        name = module["id"]
        if not isinstance(name, str) or not name.strip() or name in ids:
            raise ValueError("Invalid module ID")
        ids.add(name)
        if module["type"] not in ("rigid", "mechanical", "organic"):
            raise ValueError("Unknown module type")
        if not isinstance(module["collider"], str) or not module["collider"].strip():
            raise ValueError("Collider identifier required")
    if not ids:
        raise ValueError("No modules")
    rows, seen = [], set()
    neighbors = {module: set() for module in ids}
    for joint in data["connections"]:
        pair = joint["modules"]
        if not isinstance(pair, list) or len(pair) != 2 or not contract.filled(joint["id"]):
            raise ValueError("Expected named joint with two module IDs")
        a, b = pair
        if a == b or a not in ids or b not in ids:
            raise ValueError("Unknown/self connection")
        key = tuple(sorted((a, b))) + (joint["id"],)
        if key in seen:
            raise ValueError("Duplicate connection")
        seen.add(key)
        neighbors[a].add(b)
        neighbors[b].add(a)
        p, q = (vector(joint[k]) for k in ("position_a_m", "position_b_m"))
        u, v = (vector(joint[k]) for k in ("axis_a", "axis_b"))
        dot = sum(x*y for x,y in zip(u,v)) / (positive(math.hypot(*u))*positive(math.hypot(*v)))
        angle = math.degrees(math.acos(min(1, abs(dot))))
        distance = math.dist(p,q)
        rows.append(dict(id=joint["id"], position_error_m=distance, axis_error_deg=angle,
                         ok=distance <= 0.001 and angle <= 1))
    connected = set()
    pending = [data["modules"][0]["id"]]
    while pending:
        module = pending.pop()
        if module not in connected:
            connected.add(module)
            pending.extend(neighbors[module] - connected)
    return dict(ok=bool(rows) and connected == ids and all(r["ok"] for r in rows),
                unreachable_from_first=sorted(ids - connected),
                connections=rows, scope="declared socket coordinates; runtime collision test separate")


def catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def plan(profile, gpu=False):
    stages = [
        ("referenz", "Referenz/Pixel", "pixel-check; 6 Ansichten, gleiche Skala"),
        ("modell", "Anatomie" if profile == "organic" else "Mechanik", "Blender Python, Grundform vor Details"),
        ("gesicht", "Formprüfung", "Messpunkte, Silhouette, Solid/Drahtgitter"),
        ("uv", "Topologie/UV", "AutoRemesher/xatlas nur auf Rohkopie"),
        ("material", "Material", "PBR, Farbräume, optionale Bakes"),
        ("rig", "Animation", "Skinning/Extremposen" if profile == "organic" else "Sockets, Achsen und Kollisionen"),
        ("export", "Qualitätsprüfung", "GLB, UV, Budget, unveränderte Quelle"),
        ("godot", "Engine", "Profilimport und Jolt-Laufzeittest"),
        ("vfx", "Effekte", "Anker und Zustände"),
    ]
    return dict(profile=profile, stages=[dict(task=t, specialist=r, reviewer="independent", gate=g)
                for t,r,g in stages], candidates=[dict(id=k, **v) for k,v in catalog().items()
                if profile in v["profiles"] and (gpu or not v["gpu"])],
                render="only after contract seal/check", promotion="reviewed measured regression evidence only")


def sha(path):
    return contract.digest(path)


def check_evidence(path, source, expected):
    report = contract.read(path)
    if report.get("ok") is not True or report.get("sha256") != sha(source) or report.get("profile") != expected:
        raise ValueError("Evidence failed, stale, or wrong profile")
    return report


def learn(baseline, candidate, output):
    """Local draft only; candidate must pass same gates and improve a metric."""
    a, b = (contract.read(p) for p in (baseline, candidate))
    for k in ("fixture", "profile", "metric", "unit", "test_id"):
        if not a.get(k) or a[k] != b.get(k):
            raise ValueError("Incomparable benchmarks: " + k)
    if not isinstance(a.get("checks"), dict) or not a["checks"] or set(a["checks"]) != set(b["checks"]):
        raise ValueError("Same nonempty check set required")
    if not all(v is True for v in b["checks"].values()) or not number(b["value"]) < number(a["value"]):
        raise ValueError("No demonstrated improvement (lower is better)")
    if not b.get("reviewer") or b.get("reviewer") == b.get("agent") or not b.get("agent"):
        raise ValueError("Independent reviewer required")
    with output.open("x", encoding="utf-8") as f:
        json.dump(dict(status="local_draft", baseline_sha256=sha(baseline),
                       candidate_sha256=sha(candidate), benchmark=b), f, indent=2)
    return dict(status="local_draft", approved=False)


def register(parser):
    sub = parser.add_subparsers(dest="v2_step", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--profile", choices=PROFILES, default="organic")
    p.add_argument("--gpu", action="store_true")
    for name in ("pixel", "modules"):
        p = sub.add_parser(name)
        p.add_argument("input", type=Path)
        p.add_argument("--report", type=Path)
    p = sub.add_parser("learn")
    for name in ("baseline", "candidate", "output"):
        p.add_argument(name, type=Path)
    import tool_run
    tool_run.register(sub.add_parser("run", help="Local profile-aware tool round"))
    import sheet_check
    sheet_check.register(sub.add_parser("sheet", help="Ansichtenblatt vor dem Modellieren prüfen"))
    p = sub.add_parser("adapter")
    p.add_argument("tool", choices=tuple(local_tools.OUTPUTS) + local_tools.DIAGNOSTICS)
    p.add_argument("source", type=Path)
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--checkout", type=Path)
    p.add_argument("--blender", type=Path)
    p.add_argument("--weights", type=Path)
    p.add_argument("--weights-sha256")
    p.add_argument("--exe-sha256")
    p.add_argument("--diagnostic", action="store_true")
    p.add_argument("--profile", choices=PROFILES, required=True)
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--execute", action="store_true", help="Execute explicitly reviewed local tool")
    p.add_argument("--isolated", action="store_true", help="Confirm an offline disposable VM without credentials")
    p.add_argument("--contract", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--timeout", type=int, default=600)


def run(args):
    step = args.v2_step
    if step == "run":
        import tool_run
        result = tool_run.run(args)
    elif step == "sheet":
        import sheet_check
        result = sheet_check.run(args)
    elif step == "plan":
        result = plan(args.profile, args.gpu)
    elif step in ("pixel", "modules"):
        result = (pixel_check if step == "pixel" else module_check)(contract.read(args.input))
        result["input_sha256"] = sha(args.input)
        if args.report:
            with args.report.open("x", encoding="utf-8") as f:
                json.dump(result, f, indent=2, allow_nan=False)
    elif step == "learn":
        result = learn(args.baseline, args.candidate, args.output)
    else:
        cfg = catalog()[local_tools.project(args.tool)]
        if args.profile not in cfg["profiles"] or cfg["gpu"] and not args.gpu:
            raise ValueError("Tool not eligible for profile/hardware")
        if args.tool in ("geomeshy","decimod","skintokens","pixal3d"):
            if not args.output or args.output.exists() or args.output.suffix != ".glb":
                raise ValueError("Separate new GLB output required")
        if args.tool not in ("meshvet", "geomeshy") and not args.checkout:
            raise ValueError("Pinned reviewed checkout required")
        if args.tool in ("blender-lab-mcp", "mat-baker") and (not args.output or args.output.exists()):
            raise ValueError("Choose a new output directory for maps or JSON file for Lab")
        if args.tool == "meshvet" and not args.blender:
            raise ValueError("Blender 5.3+ path required")
        result = dict(status="planned_not_executed", argv=adapter_command(
            args.tool, args.exe, args.source, args.output, args.checkout, args.blender, args.weights),
            required_revision=cfg["revision"], isolated_environment_required=True)
        if args.execute:
            if not 1 <= args.timeout <= 3600:
                raise ValueError("Timeout must be 1..3600 seconds")
            result = execute_adapter(args, cfg)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result.get("ok") is False or result.get("execution_ok") is False else 0
