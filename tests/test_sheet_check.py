import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"), str(ROOT/"tests")]
import dream_loop
import sheet_check
import silhouette_probe as probe
from test_silhouette_probe import beast, np, panels, project

if np is not None:
    from PIL import Image, ImageFilter


def measured(**row):
    """Messung eines passenden Modells zu einem widerspruchsfreien Blatt."""
    view = dict(iou=.95, width_error=1, ref_width=200, ref_height=300,
                missing=dict(area_percent=0, box=None, position=""),
                extra=dict(area_percent=0, box=None, position=""))
    empty = dict(area_percent=0.0, box=None, position="")
    drawn = dict(width=200, height=300, mask_percent=30, border=[], opening=dict(area_percent=0.0, position=""))
    pair = dict(iou=.97, upper_bound=.985, same_size_iou=.97, unmirrored_iou=.8, only_first=empty, only_second=empty)
    return json.loads(json.dumps(dict(  # eigene Kopie je Ansicht
        input_sha256="b", target_sha256="t", config_sha256="c", projection="orthographic", scale="common",
        measure=3, three_quarter="advisory", height_error=0, scale_at_edge=False,
        views={name: dict(view, **row) for name in probe.VIEWS},
        drawings=dict(views=dict.fromkeys(probe.VIEWS, drawn),
                      pairs={name: dict(pair, views=list(pair_views)) for name, pair_views in probe.PAIRS.items()}))))


class CritiqueTests(unittest.TestCase):
    def test_matching_model_needs_an_independent_review(self):
        result = dream_loop.critique(measured())
        self.assertEqual(result["state"], "independent_review_required")
        self.assertEqual(result["gaps"]+result["advisory"]+result["sheet_conflicts"], [])
        self.assertFalse(result["render_authorized"])
        self.assertIsNone(result["visual_score"])

    def test_large_local_fault_is_a_gap_despite_good_iou(self):
        data = measured()
        data["views"]["front"].update(iou=.92, missing=dict(area_percent=8.2, box=[1, 2, 3, 4], position="oben"))
        result = dream_loop.critique(data)
        self.assertEqual(result["state"], "rework")
        self.assertEqual([(g["view"], g["metric"], g["position"]) for g in result["gaps"]],
                         [("front", "missing_region", "oben")])
        self.assertIn("Front: oben fehlt eine Fläche von 8,2 %", result["next_step"])

    def test_wrong_height_is_one_finding(self):
        result = dream_loop.critique(dict(measured(), height_error=9.5))
        self.assertEqual([g["metric"] for g in result["gaps"]], ["height_error_percent"])
        self.assertIn("9,5 % höher", result["next_step"])
        self.assertEqual(dream_loop.critique(dict(measured(), height_error=-4))["gaps"], [])

    def test_sheet_conflict_does_not_ask_for_model_rework(self):
        data = measured()
        data["views"]["back"]["ref_height"] = data["drawings"]["views"]["back"]["height"] = 330
        result = dream_loop.critique(data)
        self.assertFalse(result["sheet"]["ok"])
        self.assertEqual(result["state"], "independent_review_required")
        self.assertEqual([(c["metric"], c["views"]) for c in result["sheet_conflicts"]], [("height", ["back"])])
        self.assertIn("Rücken 330 px", result["sheet_conflicts"][0]["explanation"])

    def test_contradicting_pair_is_judged_by_one_view(self):
        data = measured()
        data["drawings"]["pairs"]["left_right"].update(iou=.7, upper_bound=.85, unmirrored_iou=.6)
        data["views"]["right"]["iou"] = .7
        result = dream_loop.critique(data)
        self.assertEqual((result["state"], result["judged_by"]), ("independent_review_required", {"right": "left"}))
        self.assertEqual([(c["metric"], c["views"]) for c in result["sheet_conflicts"]],
                         [("contour", ["left", "right"]), ("drawing", ["right"])])
        self.assertIn("Nicht am Modell ausgleichen", result["next_step"])
        data["views"]["left"]["iou"] = .84  # Die entscheidende Ansicht behält die volle Grenze.
        result = dream_loop.critique(data)
        self.assertEqual((result["state"], [g["view"] for g in result["gaps"]]), ("rework", ["left"]))
        data["views"]["left"]["iou"] = .95
        data["views"]["front"]["iou"] = .84  # Das andere Paar auch.
        self.assertEqual(dream_loop.critique(data)["state"], "rework")

    def test_named_drawing_decides(self):
        data = measured()
        data["drawings"]["pairs"]["left_right"].update(iou=.7, upper_bound=.85, unmirrored_iou=.6)
        data["views"]["left"]["iou"] = .7
        self.assertEqual(dream_loop.critique(dict(data, valid=["left"]))["state"], "rework")
        result = dream_loop.critique(dict(data, valid=["right"]))
        self.assertEqual((result["state"], result["judged_by"]), ("independent_review_required", {"left": "right"}))
        self.assertTrue(all(c["decided"] for c in result["sheet_conflicts"]))
        self.assertIn("Es gilt die Ansicht Rechtes Profil", result["sheet_conflicts"][0]["explanation"])
        self.assertEqual(result["next_step"], "Unabhängige Sichtprüfung beauftragen.")
        self.assertTrue(sheet_check.review(data["drawings"], ["right"])["ok"])
        self.assertFalse(sheet_check.review(data["drawings"], ["front"])["ok"])

    def test_small_difference_between_drawings_is_no_conflict(self):
        for share, ok in ((1.0, True), (1.5, True), (1.6, False)):
            drawings = measured()["drawings"]
            drawings["pairs"]["front_back"]["only_first"].update(area_percent=share, position="oben")
            result = sheet_check.review(drawings)
            with self.subTest(share):
                self.assertEqual(result["ok"], ok)
                self.assertEqual([c["metric"] for c in result["sheet_conflicts"]], [] if ok else ["contour_region"])

    def test_part_below_the_ground_line_is_named(self):
        result = dream_loop.critique(dict(measured(), below_ground_percent=5.7))
        self.assertEqual([g["metric"] for g in result["gaps"]], ["below_ground_percent"])
        self.assertIn("5,7 % der Höhe unter die Bodenlinie", result["next_step"])
        self.assertEqual(dream_loop.critique(dict(measured(), below_ground_percent=1))["gaps"], [])
        result = dream_loop.critique(dict(measured(), below_ground_percent=-3))  # Auch eine Kamera von oben
        self.assertEqual((result["state"], len(result["advisory"])), ("independent_review_required", 1))
        self.assertEqual(dream_loop.critique(dict(measured(), below_ground_percent=-6))["state"], "rework")

    def test_three_quarter_views_are_advisory_unless_strict(self):
        data = measured()
        data["views"]["three_quarter_front"]["iou"] = .6
        result = dream_loop.critique(data)
        self.assertEqual(result["state"], "independent_review_required")
        self.assertEqual([a["view"] for a in result["advisory"]], ["three_quarter_front"])
        self.assertEqual(result["weakest"], "front")
        result = dream_loop.critique(dict(data, three_quarter="strict"))
        self.assertEqual((result["state"], result["weakest"]), ("rework", "three_quarter_front"))

    def test_regression_tolerance(self):
        previous = dict(measured(), input_sha256="a")
        for loss, state in ((.004, "independent_review_required"), (.006, "rework")):
            data = measured()
            data["views"]["front"]["iou"] -= loss
            self.assertEqual(dream_loop.critique(data, previous)["state"], state)
        data = measured()
        data["views"]["three_quarter_back"]["iou"] = .9
        result = dream_loop.critique(data, previous)
        self.assertEqual((result["state"], result["regressions"]), ("independent_review_required", []))
        self.assertEqual(result["advisory"][0]["metric"], "iou_delta")
        del previous["measure"]  # Ältere Messung, Werte nicht vergleichbar
        data["views"]["front"]["iou"] = .9
        result = dream_loop.critique(data, previous)
        self.assertEqual(result["state"], "independent_review_required")
        self.assertIn("neu messen", result["next_step"])

    def test_rounds_measured_before_stay_readable_and_strict(self):
        views = {v: dict(iou=.85, ref_width=100, ref_height=100, width_error=5) for v in probe.VIEWS}
        old = dict(input_sha256="b", target_sha256="t", config_sha256="c",
                   projection="orthographic", scale="common", views=views)
        self.assertEqual(dream_loop.critique(old)["state"], "independent_review_required")
        views["three_quarter_front"]["iou"] = .84
        self.assertEqual(dream_loop.critique(old)["state"], "rework")
        views["three_quarter_front"]["iou"] = .85
        views["front"]["ref_height"] = 111
        self.assertEqual([c["metric"] for c in dream_loop.critique(old)["sheet_conflicts"]], ["height"])


@unittest.skipIf(np is None, "Install NumPy and Pillow to test the sheet check")
class SheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.figure = beast()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def sheet(self, order=sheet_check.ORDER, **changes):
        """Gezeichnetes Blatt aus einer Kunstfigur, mit weichem Bodenschatten."""
        width, height = 380, 290
        board = np.empty((2*height, 3*width, 3), dtype=np.uint8)
        for i, name in enumerate(order):
            entry = dict(dict(yaw=sheet_check.ANGLES[name], pixels=90), **changes.get(name, {}))
            mask = project(*self.figure, entry["yaw"], entry["pixels"], (width, height))
            rows, columns = np.arange(height)[:, None], np.arange(width)[None]
            bottom = probe.bounds(mask)[3]
            shadow = np.clip(1-((columns-width/2)/150)**2-((rows-bottom)/14)**2, 0, 1)*110
            shadow = np.asarray(Image.fromarray(shadow.astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)))/255
            panel = np.array([224, 222, 223])*(1-shadow[:, :, None])
            panel[mask] = (90, 70, 60)
            y, x = height*(i//3), width*(i % 3)
            board[y:y+height, x:x+width] = panel
        path = self.root/"blatt.png"
        Image.fromarray(board).save(path)
        return path

    def check(self, path, **options):
        config = sheet_check.propose(path.read_bytes(), **options)
        return sheet_check.review(probe.drawings(probe.masks_from_png(path.read_bytes(), config)))

    def test_proposal_and_consistent_sheet(self):
        path = self.sheet()
        config = sheet_check.propose(path.read_bytes())
        probe.validate(config, 1140, 580)
        for i, name in enumerate(sheet_check.ORDER):
            left, top, right, bottom = config["views"][name]["box"]
            self.assertTrue(left <= 380*(i % 3)+190 < right and top <= 290*(i//3)+145 < bottom)
            self.assertEqual(config["views"][name]["yaw"], sheet_check.ANGLES[name])
        result = self.check(path)
        self.assertEqual(result["sheet_conflicts"], [])
        self.assertTrue(result["ok"])
        for pair in result["pairs"].values():
            self.assertGreater(pair["iou"], .97)
            self.assertAlmostEqual(pair["upper_bound"], (1+pair["iou"])/2)

    def test_other_order(self):
        order = ("front", "back", "left", "right", "three_quarter_front", "three_quarter_back")
        path = self.sheet(order)
        self.assertTrue(self.check(path, order=order)["ok"])
        self.assertFalse(self.check(path)["ok"])
        with self.assertRaisesRegex(ValueError, "genau einmal"):
            sheet_check.propose(path.read_bytes(), order[:5]+("front",))

    def test_smaller_view_is_named(self):
        result = self.check(self.sheet(right=dict(pixels=72)))
        found = {c["metric"]: c for c in result["sheet_conflicts"]}
        self.assertEqual(set(found), {"height", "depth", "contour"})
        self.assertEqual(found["height"]["views"], ["right"])
        self.assertIn("Rechtes Profil ist also vor allem zu klein", found["contour"]["explanation"])
        self.assertGreater(result["pairs"]["left_right"]["same_size_iou"], .95)
        self.assertNotIn("Kamerahöhe", found["contour"]["explanation"])

    def test_part_hanging_below_the_feet_points_to_the_camera(self):
        """Von schräg oben hängt der Schwanz in der Rückansicht unter die Füße."""
        masks, _ = panels(beast())
        lowered = project(*beast(tip=((.1, 1.9, -.06), (.1, .1, .12))), 180)
        masks["back"] = (lowered, probe.bounds(lowered))
        found = {c["metric"]: c for c in sheet_check.conflicts(probe.drawings(masks))}
        self.assertIn("contour", found)
        self.assertIn("in der Ansicht Rücken hängt also ein Teil unter die Füße".lower(),
                      found["contour"]["explanation"].lower())
        self.assertIn("Kamerahöhe", found["contour"]["explanation"])
        self.assertIn("nach unten", found["contour"]["explanation"])

    def judge(self, model, **pixels):
        masks, views = panels(self.figure, **pixels)
        data = dict(probe.compare(*model, masks, views), drawings=probe.drawings(masks), three_quarter="advisory",
                    input_sha256="b", target_sha256="t", config_sha256="c")
        return dream_loop.critique(data)

    def test_exact_model_is_not_blamed_for_the_sheet(self):
        """Ein oder zwei zu kleine Profile sind Sache des Blattes, Modellfehler bleiben welche."""
        for pixels in (dict(right=144), dict(right=136), dict(left=144, right=144), dict(left=136, right=136)):
            result = self.judge(self.figure, **pixels)
            with self.subTest(pixels):
                self.assertEqual((result["state"], result["gaps"]), ("independent_review_required", []))
                self.assertEqual({v for c in result["sheet_conflicts"] if c["metric"] == "drawing"
                                  for v in c["views"]}, set(pixels))
                self.assertIn("height", [c["metric"] for c in result["sheet_conflicts"]])
                self.assertEqual(result["judged_by"], {"right": "left"} if len(pixels) == 1 else {})
        # Unter 5 % meldet die Blattprüfung nichts, das Modell trifft trotzdem keine Schuld.
        result = self.judge(self.figure, left=153, right=153)
        self.assertEqual((result["state"], [c["metric"] for c in result["sheet_conflicts"]]),
                         ("independent_review_required", ["drawing", "drawing"]))
        for fault in (dict(tail=None), dict(pack=((0, .1, 1.6), (.2, .3, .3)))):
            result = self.judge(beast(**fault), left=140, right=140)
            with self.subTest(fault):
                self.assertEqual(result["state"], "rework")
                self.assertTrue({"left", "right"} <= {g["view"] for g in result["gaps"]})

    def test_profiles_facing_the_same_way(self):
        result = self.check(self.sheet(right=dict(yaw=90)))
        self.assertIn("mirroring", [c["metric"] for c in result["sheet_conflicts"]])
        self.assertTrue(any("dieselbe Richtung" in c["explanation"] for c in result["sheet_conflicts"]))

    def test_cut_off_view(self):
        path = self.sheet()
        config = sheet_check.propose(path.read_bytes())
        config["views"]["front"]["box"][1] = 110
        result = sheet_check.review(probe.drawings(probe.masks_from_png(path.read_bytes(), config)))
        border = [c for c in result["sheet_conflicts"] if c["metric"] == "border"]
        self.assertEqual([c["views"] for c in border], [["front"]])
        self.assertIn("oben", border[0]["explanation"])

    def test_touching_views_need_manual_boxes(self):
        path = self.root/"voll.png"
        board = np.full((400, 900, 3), 230, dtype=np.uint8)
        board[50:350, 50:850] = 60
        Image.fromarray(board).save(path)
        with self.assertRaisesRegex(ValueError, "von Hand"):
            sheet_check.propose(path.read_bytes())

    def test_command_writes_config_report_and_reusable_masks(self):
        sheet = self.sheet()
        config, report, masks = (self.root/n for n in ("ansichten.json", "bericht.json", "masken.png"))
        command = [sys.executable, str(ROOT/"tools/workflow.py"), "v2", "sheet", str(sheet)]
        options = dict(capture_output=True, encoding="utf-8", errors="replace")
        shown = subprocess.run([*command, str(config), "--propose"], **options)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertEqual(json.loads(shown.stdout), json.loads(config.read_text(encoding="utf-8")))
        done = subprocess.run([*command, str(config), "--report", str(report), "--masks", str(masks)], **options)
        self.assertEqual(done.returncode, 0, done.stderr)
        saved = json.loads(report.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        binary = dict(json.loads(config.read_text(encoding="utf-8")), segmentation={"method": "binary"})
        again = probe.drawings(probe.masks_from_png(masks.read_bytes(), binary))
        self.assertEqual(json.loads(json.dumps(again["views"])), saved["views"])
        self.assertNotEqual(subprocess.run(command, **options).returncode, 0)


if __name__ == "__main__":
    unittest.main()
