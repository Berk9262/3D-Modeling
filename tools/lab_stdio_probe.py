"""Offline handshake with the pinned Blender Lab server. No Blender or tool calls."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

REVISION = "dbbf836ad4b1025f14a2b3b504c43903f39e0b04"
SERVER_SHA256 = "e5879e59889638d4391713b923b46a4a0b5c5e2c1c194a3bb3528047c5331acd"
DOC_MODULES = {"search_api_docs", "search_manual_docs", "get_python_api_docs"}
SUMMARY = "get_blendfile_summary_datablocks_for_cli"

# Run the official entry point in a fresh interpreter. Do not expose a generic
# client or an arbitrary request parameter. The audit hook is a guard for the
# known server and trusted installed dependencies, not an OS sandbox.
START = """
import sys
def guard(event, args):
    if event in {"socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo",
                 "socket.gethostbyname", "subprocess.Popen", "os.system", "os.exec"}:
        raise PermissionError("Blocked during local stdio probe: " + event)
sys.addaudithook(guard)
sys.path.insert(0, sys.argv.pop(1))
import blmcp
sys.exit(blmcp.main())
"""


def stage(checkout, root):
    """Copy only authenticated Python sources and prompt data; no bytecode or plugins."""
    base = checkout / "mcp"
    digest = hashlib.sha256()
    for path in sorted((base / "blmcp").rglob("*")):
        if path.suffix not in (".py", ".yml"):
            continue
        rel = path.relative_to(base)
        data = path.read_bytes()
        digest.update(rel.as_posix().encode() + b"\0" + hashlib.sha256(data).digest())
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if digest.hexdigest() != SERVER_SHA256:
        raise ValueError(f"Unexpected Blender Lab server sources, expected revision {REVISION}")


async def handshake(process):
    async def send(body):
        process.stdin.write((json.dumps({"jsonrpc": "2.0", **body}) + "\n").encode())
        await process.stdin.drain()

    async def receive(request_id):
        line = await process.stdout.readline()
        if not line:
            raise RuntimeError("Server exited before replying. Check the installed dependencies.")
        reply = json.loads(line)
        if reply.get("jsonrpc") != "2.0" or reply.get("id") != request_id or "result" not in reply:
            raise RuntimeError(f"Invalid MCP response for request {request_id}")
        return reply["result"]

    await send({"id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "offline-inventory", "version": "1.0"}}})
    hello = await receive(1)
    if hello["serverInfo"]["name"] != "blender-mcp" or "tools" not in hello["capabilities"]:
        raise RuntimeError("Unexpected server identity or capabilities")
    await send({"method": "notifications/initialized"})
    await send({"id": 2, "method": "tools/list", "params": {}})
    listing = await receive(2)
    if listing.get("nextCursor"):
        raise RuntimeError("Incomplete tool list")
    names = sorted(t["name"] for t in listing["tools"])
    if SUMMARY not in names:
        raise RuntimeError("Expected read-only CLI summary is missing")
    # Stdio transport shutdown is EOF, not another RPC request.
    process.stdin.close()
    await process.stdin.wait_closed()
    if await process.wait() != 0:
        raise RuntimeError("Server failed during shutdown")
    return {"server_info": hello["serverInfo"], "protocol": hello["protocolVersion"],
            "tools": names, "count": len(names), "exit_code": process.returncode}


async def probe(root):
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR") if k in os.environ}
    env.update(HOME=str(root), USERPROFILE=str(root), TMPDIR=str(root))
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-B", "-c", START, str(root), "--transport", "stdio",
        cwd=root, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        limit=2 ** 20)
    try:
        return await asyncio.wait_for(handshake(process), timeout=30)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Use an isolated environment with mcp>=1.2,<2, PyYAML and docutils. "
        "Only initialize, notifications/initialized and tools/list are sent, followed by EOF."))
    parser.add_argument("checkout", type=Path, help="Local Blender Lab checkout or unpacked archive")
    parser.add_argument("receipt", type=Path, help="New JSON report outside the checkout")
    args = parser.parse_args()
    if args.receipt.suffix.lower() != ".json" or args.receipt.resolve().is_relative_to(args.checkout.resolve()):
        parser.error("Choose a new JSON path outside the checkout")
    receipt = {"ok": False, "scope": "stdio_inventory_only", "tool_calls": 0,
               "revision": REVISION, "server_source_sha256": SERVER_SHA256,
               "package_version": "1.0.2"}
    with args.receipt.open("x", encoding="utf-8") as output:
        try:
            with tempfile.TemporaryDirectory() as work:
                stage(args.checkout, Path(work))
                receipt.update(asyncio.run(probe(Path(work))))
            if not DOC_MODULES.issubset(receipt["tools"]):
                raise RuntimeError("Unexpected documentation tool inventory")
            receipt["ok"] = True
        except Exception as exc:
            receipt["error"] = str(exc) or type(exc).__name__
            print(receipt["error"], file=sys.stderr)
        finally:
            json.dump(receipt, output, indent=2)
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
