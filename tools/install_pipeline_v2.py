"""Stage pinned external source into a separate directory; no build/install execution."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import pipeline_v2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=tuple(pipeline_v2.catalog()))
    parser.add_argument("--root", type=Path, default=Path(".local/upstream"))
    parser.add_argument("--fetch", action="store_true", help="Explicit consent to Git source download")
    args = parser.parse_args()
    tool = pipeline_v2.catalog()[args.tool]
    dest = args.root.resolve()/args.tool
    print(json.dumps(dict(tool=tool, destination=str(dest), action="source-only"), indent=2))
    if not args.fetch:
        return
    if not tool["revision"]:
        raise ValueError("No verified pin; choose a reviewed release manually")
    if dest.exists():
        raise ValueError("Refusing to overwrite an existing checkout")
    dest.mkdir(parents=True)
    subprocess.run(["git", "init", str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "fetch", "--depth=1", tool["url"]+".git",
                    tool["revision"]], check=True, timeout=600)
    subprocess.run(["git", "-C", str(dest), "-c", "core.hooksPath=" + str(dest/".disabled-hooks"),
                    "checkout", "--detach", "FETCH_HEAD"], check=True)
    actual = subprocess.check_output(["git", "-C", str(dest), "rev-parse", "HEAD"], text=True).strip()
    if actual != tool["revision"]:
        raise ValueError("Revision mismatch")
    print("Source checked out. No dependencies installed or code run.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
