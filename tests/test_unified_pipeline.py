import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess

spec = importlib.util.spec_from_file_location("unified_pipeline",
    Path(__file__).resolve().parents[1] / "tools/unified_pipeline.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class TestUnified(unittest.TestCase):
    def test_lock(self):
        self.assertEqual(len(p.repos()), 9)
        self.assertNotIn("TRELLIS.2", p.repos())
        self.assertNotIn("trellis", p.STAGES)
        self.assertEqual(p.repos()["3D-Modeling"]["role"], "hub")
    def test_approval(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/"file.obj"
            src.write_bytes(b"first")
            sha = p.digest(src)
            self.assertEqual(p.approved(src, sha), src)
            src.write_bytes(b"second")
            with self.assertRaises(ValueError):
                p.approved(src, sha)
    def test_measurement_limit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"measure.json"
            f.write_text(json.dumps([{"name":"height","reference":100,"actual":105}]))
            self.assertTrue(p.measurements(f)["ok"])
            f.write_text(json.dumps([{"name":"height","reference":100,"actual":105.01}]))
            self.assertFalse(p.measurements(f)["ok"])
            f.write_text(json.dumps([{"name":"height","reference":0,"actual":105}]))
            with self.assertRaises(ValueError):
                p.measurements(f)
    def test_shell_guard(self):
        for bad in ("/tmp/a b", "/tmp/a;echo", "/tmp/$(id)"):
            with self.assertRaises(ValueError):
                p.safe_unirig(bad)
    def test_no_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"a.json"
            p.exclusive_json(f, {"ok":False})
            with self.assertRaises(FileExistsError):
                p.exclusive_json(f, {"ok":True})
    def test_candidate_not_approval(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d)/"input.obj", Path(d)/"output.blend"
            src.write_bytes(b"mesh")
            def fake_run(command, **kwargs):
                dst.write_bytes(b"candidate")
            with patch.object(p.subprocess, "run", side_effect=fake_run):
                rc = p.main(["stage", "blend", str(src), str(dst),
                             "--approved-sha", p.digest(src)])
            self.assertEqual(rc, 0)
            report = json.loads(dst.with_suffix(".blend.receipt.json").read_text())
            self.assertFalse(report["quality_approved"])
            self.assertEqual(report["status"], "candidate_created")
    def test_missing_output_fails(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d)/"input.obj", Path(d)/"output.blend"
            src.write_bytes(b"mesh")
            with patch.object(p.subprocess, "run"):
                rc = p.main(["stage", "blend", str(src), str(dst),
                             "--approved-sha", p.digest(src)])
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(dst.with_suffix(".blend.receipt.json").read_text())["status"], "failed")

if __name__ == "__main__":
    unittest.main()
