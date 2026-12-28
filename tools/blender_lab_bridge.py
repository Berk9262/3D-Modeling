"""Read one saved .blend with Blender Lab's pinned data-block summary.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python blender_lab_bridge.py -- CHECKOUT INPUT.blend NEW_RECEIPT.json

Use an isolated process with trusted local assets. Disabling auto-execution
does not sandbox Blender's native parsers or prevent linked library reads.
"""
import hashlib
import json
from pathlib import Path
import sys
import types

import bpy

REVISION = "dbbf836ad4b1025f14a2b3b504c43903f39e0b04"
TOOL = "get_blendfile_summary_datablocks_for_cli"
TOOLCODE = "mcp/blmcp/tools/get_blendfile_summary_datablocks_toolcode.py"
TOOLCODE_SHA256 = "7fc2ad8d1ef87fa69acaba9f705a141e6d01430cb28908a5e69172ffc061712f"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summary_function(checkout):
    # The server's synced_blend_for_cli probes a socket and can save unsaved
    # state. Only the underlying fixed, read-only toolcode is allowed here.
    path = checkout / TOOLCODE
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != TOOLCODE_SHA256:
        raise ValueError(f"Unexpected Blender Lab toolcode. Expected revision {REVISION}")
    # Execute exactly the checked bytes; never load the checkout as a package,
    # consume a .pyc from it, or accept a function name or code from the caller.
    module = types.ModuleType("blender_lab_datablocks")
    exec(compile(payload, str(path), "exec"), module.__dict__)
    return module.main


def inspect_saved_file(checkout, source, receipt):
    if source.suffix.lower() != ".blend" or not source.is_file():
        raise ValueError("A local .blend file is required")
    summarize = summary_function(checkout)
    receipt["source_sha256"] = sha256(source)
    status = bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False, load_ui=True)
    if status != {"FINISHED"} or not source.samefile(bpy.data.filepath):
        raise RuntimeError("Blender did not open the requested file")
    stats = summarize(None)._asdict()
    if stats["status"] != "ok" or not stats["datablock_counts"].get("scenes"):
        raise RuntimeError("Blender Lab did not return a valid scene summary")
    receipt["source_sha256_after"] = sha256(source)
    if receipt["source_sha256"] != receipt["source_sha256_after"]:
        raise RuntimeError("Input file changed while reading")
    receipt["stats"] = stats


def main():
    separator = sys.argv.index("--")
    options = sys.argv[:separator]
    if (not bpy.app.background or bpy.data.filepath or "--factory-startup" not in options
            or "--disable-autoexec" not in options or bpy.context.preferences.filepaths.use_scripts_auto_execute):
        raise RuntimeError("Use a fresh background process with --factory-startup --disable-autoexec")
    checkout, source, output = map(Path, sys.argv[separator + 1:])
    if not all(path.is_absolute() for path in (checkout, source, output)):
        raise ValueError("Three absolute paths required")
    if output.suffix.lower() != ".json" or output.resolve().is_relative_to(checkout.resolve()):
        raise ValueError("Use a new JSON path outside the checkout")
    receipt = {
        "ok": False, "tool": "blender-lab", "operation": TOOL,
        "revision": REVISION, "version": "1.0.2", "license": "GPL-3.0-or-later",
        "toolcode_sha256": TOOLCODE_SHA256, "blender": bpy.app.version_string,
        "mode": "direct_offline_toolcode", "autoexec": False,
        "limitations": [
            "On-disk scene only. No live session, MCP transport or add-on tested.",
            "Counts include positive data-block collections reported by Blender, not evaluated geometry.",
            "No visibility, rig, material, render, physics or game-quality validation.",
            "Workspace state is from background Blender. Linked dependencies are not hashed.",
        ],
    }
    with output.open("x", encoding="utf-8") as stream:
        try:
            inspect_saved_file(checkout, source, receipt)
            receipt["ok"] = True
        except Exception as exc:
            receipt["error"] = str(exc)
            raise
        finally:
            json.dump(receipt, stream, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
