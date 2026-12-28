"""Parse read-only diagnostics from pinned tools. Never grant quality approval."""
import json
import math
from pathlib import Path
import re

from contract import unique


def _require(condition, label):
    if not condition:
        raise ValueError(f"Invalid mesh diagnostic: {label}")


def _count(value, minimum=0):
    _require(type(value) is int and value >= minimum, "count")
    return value


def _finite(text):
    number = float(text)
    _require(math.isfinite(number), "non-finite number")
    return number


def _health(stdout, source):
    # mesh_health prints comma-grouped counts and exits 0 even for open meshes.
    keys = ("vertices", "faces", "components", "boundary edges", "non-manifold edges",
            "dangling bnd verts", "watertight", "winding consistent", "volume")
    lines = stdout.splitlines()
    _require(len(lines) == len(keys)+1 and lines[0] == "=== " + source.name, "header or length")
    stats = {}
    for key, line in zip(keys, lines[1:]):
        match = re.fullmatch(r"\s*" + re.escape(key) + r"\s+(\S+)", line)
        _require(match, key)
        value = match[1]
        if key == "volume":
            _require(re.fullmatch(r"-?\d+\.\d+", value), key)
            value = _finite(value)
        elif key in ("watertight", "winding consistent"):
            _require(value in ("True", "False"), key)
            value = value == "True"
        else:
            _require(re.fullmatch(r"(?:0|[1-9]\d{0,2}(?:,\d{3})*)", value), key)
            value = _count(int(value.replace(",", "")), int(key in keys[:3]))
        stats[key.replace("-", "_").replace(" ", "_")] = value
    stats["dangling_boundary_verts"] = stats.pop("dangling_bnd_verts")
    return stats


def _meshvet(data, source):
    _require(isinstance(data, dict) and data.get("file") == str(source.resolve()), "input path")
    _require(data.get("engine") == "godot" and "error" not in data, "engine or worker failure")
    _require(data.get("fixes_applied") == [], "expected check only")
    issues = data.get("issues")
    _require(isinstance(issues, list) and _count(data.get("issue_count")) == len(issues), "issues")
    for item in issues:
        _require(isinstance(item, dict) and item.get("severity") in ("error", "warning"), "severity")
        _require(all(isinstance(item.get(k), str) and item[k].strip()
                     for k in ("rule", "object", "detail")), "issue fields")
        _require(item["rule"] != "asset_error", "asset error")
    errors = sum(item["severity"] == "error" for item in issues)
    return dict(engine="godot", issue_count=len(issues), errors=errors,
                warnings=len(issues)-errors, issues=issues)


def _forensics(data, source):
    _require(isinstance(data, list) and len(data) == 1, "one GLB report expected")
    report = data[0]
    _require(isinstance(report, dict) and report.get("file") == str(source), "input path")
    geometry, materials, textures = (report.get(k) for k in ("geometry", "materials", "textures"))
    _require(isinstance(geometry, dict) and geometry, "geometry")
    _require(isinstance(materials, list) and isinstance(textures, dict), "materials and textures")
    _require(all(isinstance(m, dict) and isinstance(m.get("textures"), list) and
                 all(isinstance(t, str) for t in m["textures"]) for m in materials), "texture slots")
    _require(all(isinstance(g, dict) for g in geometry.values()), "geometry records")
    # Primitive boundaries often coincide with material seams. Never describe
    # their sum as a whole-model hole count.
    return dict(geometry_count=len(geometry), material_count=len(materials),
                texture_bindings=len(textures),
                texture_channels=sorted({t for m in materials for t in m["textures"]}),
                faces=sum(_count(g.get("faces"), 1) for g in geometry.values()),
                vertices=sum(_count(g.get("vertices"), 1) for g in geometry.values()))


def parse_report(tool: str, stdout: str, source: Path) -> dict:
    """Parse full stdout before truncation, using the exact staged input path.

    The caller separately verifies exit code, source hashes and tool versions.
    A valid report may contain errors and is never a production acceptance.
    """
    if tool == "assetfurnace":
        stats = _health(stdout, source)
    else:
        _require(tool in ("meshvet", "assetfurnace-forensics"), "unknown tool")
        data = json.loads(stdout, object_pairs_hook=unique, parse_float=_finite, parse_constant=_finite)
        stats = (_meshvet if tool == "meshvet" else _forensics)(data, source)
    return dict(diagnostic_only=True, **stats)
