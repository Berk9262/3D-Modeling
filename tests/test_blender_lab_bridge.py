"""Opt-in Blender Lab integration against an existing trusted local .blend."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BRIDGE = Path(__file__).resolve().parents[1] / "tools" / "blender_lab_bridge.py"
CHECKOUT = os.environ.get("BLENDER_LAB_CHECKOUT")
SOURCE = os.environ.get("BLENDER_LAB_FIXTURE")
BLENDER = shutil.which(os.environ.get("BLENDER", "blender"))


@unittest.skipUnless(BLENDER and CHECKOUT and SOURCE, "Set BLENDER_LAB_CHECKOUT and BLENDER_LAB_FIXTURE")
class BlenderLabBridgeTests(unittest.TestCase):
    def invoke(self, checkout, receipt):
        return subprocess.run(
            [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
             "--python", BRIDGE, "--", checkout, Path(SOURCE).resolve(), receipt],
            capture_output=True, timeout=90,
        )

    def test_summary_is_read_only(self):
        before = hashlib.sha256(Path(SOURCE).read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "summary.json"
            result = self.invoke(Path(CHECKOUT).resolve(), output)
            self.assertEqual(result.returncode, 0, result.stdout[-1500:] + result.stderr[-1500:])
            original = output.read_bytes()
            info = json.loads(original)
            self.assertTrue(info["ok"])
            self.assertEqual(info["source_sha256"], before)
            self.assertEqual(info["source_sha256_after"], before)
            self.assertGreater(info["stats"]["datablock_counts"]["scenes"], 0)
            self.assertNotEqual(self.invoke(Path(CHECKOUT).resolve(), output).returncode, 0)
            self.assertEqual(output.read_bytes(), original)
        self.assertEqual(hashlib.sha256(Path(SOURCE).read_bytes()).hexdigest(), before)

    def test_wrong_module_rejected_before_loading(self):
        with tempfile.TemporaryDirectory() as work:
            checkout = Path(work) / "modified"
            module = checkout / "mcp/blmcp/tools/get_blendfile_summary_datablocks_toolcode.py"
            module.parent.mkdir(parents=True)
            module.write_text("raise RuntimeError('unexpected load')", encoding="utf-8")
            receipt = Path(work) / "failure.json"
            self.assertNotEqual(self.invoke(checkout, receipt).returncode, 0)
            info = json.loads(receipt.read_bytes())
            self.assertFalse(info["ok"])
            self.assertIn("Unexpected Blender Lab toolcode", info["error"])
