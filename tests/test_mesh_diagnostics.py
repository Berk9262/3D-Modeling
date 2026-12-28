import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mesh_diagnostics import parse_report


SOURCE = Path("example.glb").resolve()
TEXT = """=== example.glb
  vertices                 3,418
  faces                    6,348
  components                 122
  boundary edges              12
  non-manifold edges           0
  dangling bnd verts           0
  watertight               False
  winding consistent        True
  volume                -3.00408
"""


class DiagnosticTests(unittest.TestCase):
    def test_findings_do_not_imply_approval(self):
        report = parse_report("assetfurnace", TEXT, SOURCE)
        self.assertEqual(report["faces"], 6348)
        self.assertFalse(report["watertight"])
        self.assertEqual(report["volume"], -3.00408)
        self.assertTrue(report["diagnostic_only"])
        self.assertNotIn("ok", report)

    def test_reject_incomplete_or_unexpected_output(self):
        for bad in (TEXT[:-20], TEXT + "=== repaired", TEXT.replace("example", "other"),
                    TEXT.replace("6,348", "63,48"), TEXT.replace("-3.00408", "nan")):
            with self.assertRaises(ValueError):
                parse_report("assetfurnace", bad, SOURCE)

    def test_meshvet_issues_and_binding(self):
        issue = dict(rule="missing_uv", object="Arm", detail="No UV", severity="warning")
        data = dict(file=str(SOURCE), engine="godot", fixes_applied=[], issue_count=1, issues=[issue])
        report = parse_report("meshvet", json.dumps(data), SOURCE)
        self.assertEqual((report["errors"], report["warnings"]), (0, 1))
        for change in (dict(engine="unity"), dict(issue_count=True), dict(file="other.glb"),
                       dict(fixes_applied=["applied transform"]), dict(error="import failed"),
                       dict(issues=[dict(issue, severity="unknown")])):
            with self.assertRaises(ValueError):
                parse_report("meshvet", json.dumps({**data, **change}), SOURCE)

    def test_forensics_sums_primitives_without_inferring_holes(self):
        primitive = dict(faces=4, vertices=12, boundary_edges=6)
        data = dict(file=str(SOURCE), geometry=dict(a=primitive, b=primitive),
                    materials=[dict(textures=["baseColor"])], textures={"a.baseColorTexture": "128x128"})
        report = parse_report("assetfurnace-forensics", json.dumps([data]), SOURCE)
        self.assertEqual((report["faces"], report["texture_channels"]), (8, ["baseColor"]))
        self.assertNotIn("boundary_edges", report)
        for malformed in ([data, data], [dict(data, geometry={})], [dict(data, file="other.glb")]):
            with self.assertRaises(ValueError):
                parse_report("assetfurnace-forensics", json.dumps(malformed), SOURCE)
