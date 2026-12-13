import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import jolt


class JoltTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.project = root / "Spiel mit Leerzeichen"
        self.settings = self.project / "project.godot"
        self.out = root / "Pruefung" / "jolt.json"
        self.args = ["check", str(self.project), str(self.out), "--godot", sys.executable]
        self.assertEqual(jolt.main(["init", str(self.project)]), 0)

    def test_new_project_and_existing_settings(self):
        self.assertIn('[physics]\n3d/physics_engine="Jolt Physics"', self.settings.read_text())
        self.assertEqual(jolt.main(["init", str(self.project)]), 0)
        original = b'config_version=5\n[application]\nconfig/name="Existing"\n'
        self.settings.write_bytes(original)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(jolt.main(["init", str(self.project)]), 2)
        self.assertEqual(self.settings.read_bytes(), original)

    def test_project_and_actual_backend_are_required(self):
        good = dict(configured="Jolt Physics", effective="Jolt Physics",
                    space_class="JoltPhysicsDirectSpaceState3D", landed=True)
        for change, failure in [({}, None), ({"configured": "DEFAULT"}, "jolt"),
                                ({"effective": "GodotPhysics3D"}, "jolt"),
                                ({"space_class": "PhysicsDirectSpaceState3D"}, "jolt"),
                                ({"landed": False}, "floor_contact")]:
            probe = patch.object(jolt, "inspect_project", return_value={**good, **change})
            with self.subTest(change=change), probe, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(jolt.main(self.args), 1 if failure else 0)
                data = json.loads(self.out.read_text())
                self.assertEqual(data["scope"], "project_physics")
                self.assertEqual(data["ok"], failure is None)
                if failure:
                    self.assertFalse(data["checks"][failure])

    def test_missing_probe_output_is_an_error(self):
        with patch.object(jolt.subprocess, "run") as run, contextlib.redirect_stderr(io.StringIO()):
            run.return_value.returncode = 0
            run.return_value.stdout = b"Godot Engine\n"
            self.assertEqual(jolt.main(self.args), 2)
            self.assertFalse(json.loads(self.out.read_text())["ok"])

    @unittest.skipUnless(os.getenv("GODOT"), "Set GODOT for the live backend test")
    def test_live_project_and_wrong_backend(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(jolt.main(self.args[:3]), 0)
            self.settings.write_text(jolt.project_text("Control").replace('"Jolt Physics"', '"GodotPhysics3D"'))
            self.assertEqual(jolt.main(self.args[:3]), 1)
            data = json.loads(self.out.read_text())
            self.assertTrue(data["checks"]["floor_contact"])
            self.assertFalse(data["checks"]["jolt"])
            self.assertNotEqual(data["physics"]["space_class"], jolt.SPACE)

    @unittest.skipUnless(os.getenv("GODOT"), "Set GODOT for the live settings test")
    def test_live_high_frequency_silent_project_and_local_override(self):
        config = jolt.project_text("Fast").replace("[physics]", "[physics]\ncommon/physics_ticks_per_second=240")
        config += '\n[application]\nrun/disable_stdout=true\n'
        self.settings.write_text(config)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(jolt.main(self.args[:3]), 0)
            self.assertEqual(json.loads(self.out.read_text())["physics"]["ticks_per_second"], 240)
            self.settings.write_text(config.replace('"Jolt Physics"', '"GodotPhysics3D"'))
            (self.project / "override.cfg").write_text('[physics]\n3d/physics_engine="Jolt Physics"\n')
            self.assertEqual(jolt.main(self.args[:3]), 1)
            data = json.loads(self.out.read_text())
            self.assertEqual(data["physics"]["configured"], "GodotPhysics3D")
            self.assertEqual(data["physics"]["effective"], "Jolt Physics")
            self.assertEqual(data["physics"]["space_class"], jolt.SPACE)


if __name__ == "__main__":
    unittest.main()
