import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import contract
import garment
import pipeline
import workflow


class GarmentTests(unittest.TestCase):
    def setUp(self):
        self.src = ROOT / "examples" / "mantel.json"
        self.spec = contract.read(self.src)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "Schnitt.json"
        self.contract = self.out.with_name("Auftrag.json")
        doc = contract.template("Mantel")
        doc.update(inputs="Schnitt in cm", protected="Bestehendes Modell")
        self.contract.write_text(json.dumps(doc), encoding="utf-8")
        self.args = argparse.Namespace(step="garment", src=self.src, output=self.out, contract=self.contract)

    def test_check_runs_without_optional_packages(self):
        with patch.object(garment, "assemble", side_effect=AssertionError), \
                patch.object(sys, "argv", ["workflow", "pipeline", "garment", str(self.src)]), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            workflow.main()
        report = json.loads(output.getvalue())
        self.assertEqual((report["panels"], report["stitches"], report["open_edges"]), (4, 2, 16))
        self.assertEqual(report["mode"], "check")
        self.assert_hem_alignment(report)

    def assert_hem_alignment(self, report):
        # Both sides must match waist to waist and slit to slit.
        for pair in report["seam_vertex_pairs"]:
            heights = [[self.spec["panels_cm"][key][i][1] for key, i in ends] for ends in pair]
            self.assertEqual(heights, [[-12, -12], [0, 0]])

    def test_invalid_outline(self):
        for points in ([[0, 0], [1, 0], [1, 1], [0, 0]],
                       [[0, 0], [3, 2], [0, 3], [3, 0]],
                       [[0, 0], [2, 0], [1, 0], [1, 4]],
                       [[0, 0], [float("inf"), 0], [0, 2]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                garment.validate({"panels_cm": {"A": points}, "stitches": []})

    def test_invalid_seams(self):
        for ref in (["Front_R", 1], ["Back_R", 0], ["Back_R", -1], ["Back_R", True],
                    ["Back_R", 5], ["X", 0], ["Front_L", 1]):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.spec["stitches"][0][1] = ref
                garment.validate(self.spec)

    def test_contract_and_overwrite_guard(self):
        with patch.object(garment, "assemble", side_effect=AssertionError):
            for state in ("accepted", "blocked"):
                doc = contract.read(self.contract)
                doc["tasks"]["modell"]["state"] = state
                self.contract.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "modell"):
                    pipeline.run(self.args)
            self.args.contract = None
            with self.assertRaisesRegex(ValueError, "--contract"):
                pipeline.run(self.args)
            self.assertFalse(self.out.exists())
            self.out.write_bytes(b"old")
            with self.assertRaisesRegex(ValueError, "JSON"):
                garment.export(self.src, self.out)
            self.assertEqual(self.out.read_bytes(), b"old")

    def test_missing_submodule(self):
        with patch.object(garment, "SOURCE", self.out.parent), self.assertRaisesRegex(ValueError, "submodule"):
            pipeline.run(self.args)
        self.assertFalse(self.out.exists())

    def test_receipt_rejects_empty_piece_and_unknown_edge(self):
        with self.assertRaisesRegex(ValueError, "unvollständig"):
            garment.validate_pattern({"panels": {"A": {}}, "stitches": []})
        panel = dict(vertices=[[0, 0], [3, 0], [2, -4]],
                     edges=[dict(endpoints=ends) for ends in [[0, 1], [1, 2], [2, 0]]])
        stitch = [dict(panel="A", edge=0), dict(panel="A", edge=3)]
        with self.assertRaisesRegex(ValueError, "Kante"):
            garment.validate_pattern(dict(panels={"A": panel}, stitches=[stitch]))

    def test_planning(self):
        for stage in ("referenz", "modell", "uv", "material", "rig", "godot"):
            self.assertIn("GarmentCode", " ".join(pipeline.plan(stage)))
        self.assertNotIn("GarmentCode", " ".join(pipeline.plan("vfx")))

    @unittest.skipUnless(os.environ.get("TEST_GARMENTCODE") == "1", "Optionaler GarmentCode-Export")
    def test_real_assembly(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            pipeline.run(self.args)
        report = json.loads(output.getvalue())
        self.assertEqual(report["sha256"], contract.digest(self.out))
        clothing = contract.read(self.contract)["clothing"]
        self.assertEqual(clothing["patterns"], {self.out.name: report["sha256"]})
        self.assert_hem_alignment(report)
        pattern = contract.read(self.out)
        self.assertEqual(len(pattern["stitches"]), 2)
        for seam in pattern["stitches"]:
            heights = []
            for ref in seam:
                panel = pattern["panels"][ref["panel"]]
                ids = panel["edges"][ref["edge"]]["endpoints"]
                heights.append([panel["vertices"][i][1] for i in ids])
            self.assertEqual(heights[0][::-1], heights[1])
