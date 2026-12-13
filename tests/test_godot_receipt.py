"""Independent of Godot installation. CLI and validation tests for simulated probe data."""
import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import godot_receipt as receipt


def sample():
    return dict(engine="4.5", meshes=1, surfaces=1, vertices=3, triangles=1, skeletons=[["Root"]],
                physics=dict(configured="Jolt Physics", effective="Jolt Physics",
                             space_class="JoltPhysicsDirectSpaceState3D"),
                uv_vertices=3, normal_vertices=3, skinned_vertices=3, bad_binds=0, bad_weights=0,
                height_m=1.5, materials=[{"channels":{"albedo":{"width":128, "height":128}}}],
                missing_materials=0, texture_count=1,
                clips=[dict(name="Idle", seconds=2.0, skeleton_tracks=1)])


def binary(doc):
    payload = json.dumps(doc).encode()
    payload += b" " * (-len(payload) % 4)
    return struct.pack("<4sIII4s", b"glTF", 2, 20+len(payload), len(payload), b"JSON") + payload


class GodotReceiptTests(unittest.TestCase):
    def test_temporary_editor_lock(self):
        with patch.object(Path, "unlink", side_effect=[PermissionError(), None]) as remove, patch.object(receipt.time, "sleep"):
            receipt.remove_editor_copy(Path("godot.exe"))
            self.assertEqual(remove.call_count, 2)
        with patch.object(Path, "unlink", side_effect=PermissionError()), patch.object(receipt.time, "sleep"):
            with self.assertRaises(PermissionError):
                receipt.remove_editor_copy(Path("godot.exe"))

    def test_return_codes_and_checks(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(receipt, "probe", return_value=sample()):
            glb = Path(folder) / "model.glb"
            out = Path(folder) / "check.json"
            glb.write_bytes(binary({"images":[{"bufferView": 0}]}))
            args = [str(glb), str(out), "--godot", sys.executable, "--clip", "Idle", "--seconds", "2"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(receipt.main(args+["--bones","1"]), 0)
                data = json.loads(out.read_text(encoding="utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["scope"], "isolated_import")
                self.assertTrue(data["checks"]["jolt"])
                self.assertEqual(data["sha256"], receipt.hashlib.sha256(glb.read_bytes()).hexdigest())
                self.assertEqual(receipt.main(args+["--bones","2"]), 1)
                self.assertFalse(json.loads(out.read_text(encoding="utf-8"))["checks"]["skeleton"])
            glb.write_bytes(b"bad")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(receipt.main(args), 2)
                self.assertFalse(json.loads(out.read_text(encoding="utf-8"))["ok"])

    def test_invalid_rig_uv_clip_and_texture(self):
        data = sample()
        data.update(bone_count=1, bad_binds=1, uv_vertices=2, bad_weights=1, texture_count=0)
        checks = receipt.checks(data, {"images":[{}]}, clip="Walk", height=1.6)
        for key in ("weights","uv","animation","textures","height"):
            self.assertFalse(checks[key])

    def test_import_needs_runtime_physics_evidence(self):
        data = sample()
        data["bone_count"] = 1
        data["physics"]["space_class"] = "GodotPhysicsDirectSpaceState3D"
        self.assertFalse(receipt.checks(data, {})["jolt"])
        del data["physics"]
        self.assertFalse(receipt.checks(data, {})["jolt"])

    def test_external_references_rejected_before_launch(self):
        for kind in ("buffers", "images"):
            with self.assertRaises(ValueError):
                receipt.glb_info(binary({kind:[{"uri":"external.bin"}]}))


if __name__ == "__main__":
    unittest.main()
