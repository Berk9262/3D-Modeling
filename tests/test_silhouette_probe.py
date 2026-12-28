import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import silhouette_probe as probe

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    np = None

CHROMA = {"method": "chroma_or_dark_center", "chroma_gt": 42, "max_rgb_lt": 134}


def example():
    return json.loads((ROOT / "examples/v2-silhouette.json").read_text(encoding="utf-8"))


def ellipsoids(parts):
    """Triangles for named parts, each with center and radii. Faces -Y, Z up."""
    turn, tilt = np.linspace(0, 2*np.pi, 16, endpoint=False), np.linspace(0, np.pi, 10)
    unit = np.array([(np.cos(a)*np.sin(b), np.sin(a)*np.sin(b), np.cos(b)) for b in tilt for a in turn])
    quads = np.array([(i*16+j, i*16+(j+1) % 16) for i in range(9) for j in range(16)])
    faces = np.concatenate([np.column_stack((quads, quads[:, 0]+16)),
                            np.column_stack((quads[:, 1], quads[:, 1]+16, quads[:, 0]+16))])
    parts = list(parts.values())
    return (np.concatenate([unit*size + center for center, size in parts]),
            np.concatenate([faces + len(unit)*i for i in range(len(parts))]))


def beast(**changes):
    """Asymmetric synthetic figure: long tail, one raised and one hanging wing."""
    parts = dict(body=((0, 0, 1), (.36, .8, .36)), head=((0, -1, 1.45), (.26, .36, .28)),
                 tail=((.1, 1.3, .9), (.12, .75, .12)), horn=((0, -1, 1.85), (.06, .06, .25)),
                 wing_left=((.8, .2, 1.4), (.6, .3, .1)), wing_right=((-.55, .2, .9), (.4, .3, .1)))
    for x in (-.25, .25):
        for y in (-.5, .5):
            parts[f"leg{x}{y}"] = ((x, y, .4), (.13, .14, .42))
    parts.update(changes)
    return ellipsoids({k: v for k, v in parts.items() if v})


def project(xyz, faces, yaw, pixels=160, size=(560, 420)):
    """The test's own orthographic drawing, independent of the tool, centered in its panel."""
    angle = np.deg2rad(yaw)
    x, z = (xyz @ [np.cos(angle), np.sin(angle), 0])*pixels, xyz[:, 2]*pixels
    x += size[0]/2 - (x.min()+x.max())/2
    z = size[1]-30 - (z-z.min())
    grid = Image.new("1", size)
    draw = ImageDraw.Draw(grid)
    for face in faces:
        draw.polygon([(x[i], z[i]) for i in face], fill=1)
    return np.asarray(grid)


def panels(figure, **pixels):
    """Six masks as compare() expects them and a matching config in a 3 x 2 grid.

    A view given with its own scale is drawn too small or too large, for example right=140.
    """
    config, masks = example(), {}
    for name, view in config["views"].items():
        column, row = view["box"][0]//512, view["box"][1]//512
        view["box"] = [560*column, 420*row, 560*(column+1), 420*(row+1)]
        mask = project(*figure, view["yaw"], pixels.get(name, 160))
        masks[name] = (mask, probe.bounds(mask))
    return masks, config["views"]


class ConfigTests(unittest.TestCase):
    def test_example(self):
        probe.validate(example(), 1536, 1024)

    def test_example_fits_the_sheet_prompt(self):
        """Top: front, three-quarter front, left. Bottom: back, three-quarter back, right."""
        boxes = {name: view["box"] for name, view in example()["views"].items()}
        order = ("front", "three_quarter_front", "left", "back", "three_quarter_back", "right")
        self.assertEqual([boxes[name] for name in order],
                         [[512*c, 512*r, 512*c+512, 512*r+512] for r in (0, 1) for c in (0, 1, 2)])

    def test_segmentation_settings(self):
        config = example()
        for good in ({"method": "binary"}, CHROMA, {"method": "background", "distance_gt": 24}):
            probe.validate(dict(config, segmentation=good), 1536, 1024)
        for bad in ({"method": "background", "distance_gt": 0}, {"method": "background", "chroma_gt": 3},
                    {"method": "other"}, dict(CHROMA, chroma_gt=300), None):
            with self.assertRaises(ValueError):
                probe.validate(dict(config, segmentation=bad), 1536, 1024)
        del config["three_quarter"]
        probe.validate(config, 1536, 1024)
        probe.validate(dict(config, valid=["back", "left"]), 1536, 1024)
        for bad in (dict(three_quarter="maybe"), dict(valid=["front", "back"]), dict(valid="front"),
                    dict(valid=["three_quarter_front"]), dict(valid=[["front"]])):
            with self.assertRaises(ValueError):
                probe.validate(dict(config, **bad), 1536, 1024)

    def test_invalid_views(self):
        config = example()
        for changed in ({"yaw": 0}, {"yaw": 170}, {"yaw": float("nan")},
                        {"box": [-1, 0, 100, 200]}, {"box": [0, 1, 30, 50]},
                        {"scale": 1.1}):
            candidate = copy.deepcopy(config)
            candidate["views"]["three_quarter_front"].update(changed)
            with self.assertRaises(ValueError):
                probe.validate(candidate, 1536, 1024)
        del config["views"]["left"]
        with self.assertRaises(ValueError):
            probe.validate(config, 1536, 1024)


@unittest.skipIf(np is None, "Install NumPy and Pillow to test silhouette geometry")
class SegmentationTests(unittest.TestCase):
    def test_center_selection_and_binary_masks(self):
        rgb = np.full((7, 7, 3), 255, dtype=np.uint8)
        rgb[0, 0] = 0
        rgb[2:5, 2:5] = 0
        self.assertEqual(probe.segment(rgb, CHROMA).sum(), 9)
        self.assertEqual(probe.segment(rgb, {"method": "binary"}).sum(), 39)
        rgb[0, 0] = 128
        with self.assertRaises(ValueError):
            probe.segment(rgb, {"method": "binary"})

    def test_components_join_across_rows(self):
        mask = np.array([[1, 0, 1, 0, 0], [1, 0, 1, 0, 1], [1, 1, 1, 0, 0], [0, 0, 0, 1, 0]], dtype=bool)
        labels, sizes = probe.label(mask, diagonal=False)
        self.assertEqual(sorted(sizes[1:]), [1, 1, 7])
        self.assertEqual(labels[0, 0], labels[0, 2])
        self.assertEqual(sorted(probe.label(mask)[1][1:]), [1, 8])
        self.assertEqual(probe.label(np.zeros((3, 4), dtype=bool))[1].sum(), 0)

    def drawing(self, base=(226, 224, 225), slope=0, shadow=.5):
        """Dark two-legged figure with pale belly, outlined claws and a crystal, and its true mask."""
        shapes = [("ellipse", (120, 90, 280, 290), (70, 72, 96)), ("rectangle", (130, 240, 175, 360), (70, 72, 96)),
                  ("rectangle", (225, 240, 270, 360), (70, 72, 96)), ("ellipse", (155, 140, 245, 260), (176, 173, 175)),
                  ("ellipse", (118, 340, 178, 370), (60, 58, 62)), ("ellipse", (222, 340, 282, 370), (60, 58, 62)),
                  ("ellipse", (120, 342, 176, 368), (150, 146, 149)), ("ellipse", (224, 342, 280, 368), (150, 146, 149)),
                  ("polygon", (180, 60, 200, 20, 220, 60), (150, 215, 225))]
        figure, truth = Image.new("RGB", (400, 420)), Image.new("L", (400, 420))
        for kind, points, color in shapes:
            getattr(ImageDraw.Draw(figure), kind)(points, fill=color)
            getattr(ImageDraw.Draw(truth), kind)(points, fill=255)
        ground = Image.new("L", (400, 420))
        ImageDraw.Draw(ground).ellipse((70, 352, 330, 384), fill=int(255*shadow))
        ground = np.asarray(ground.filter(ImageFilter.GaussianBlur(9)))[:, :, None] / 255
        back = (np.array(base) + slope*np.linspace(-1, 1, 420)[:, None, None]) * (1-ground)
        truth = np.asarray(truth) > 0
        picture = np.where(truth[:, :, None], np.asarray(figure), np.broadcast_to(back, (420, 400, 3)))
        return Image.fromarray(picture.astype(np.uint8)), truth

    def test_background_keeps_pale_parts_and_drops_the_shadow(self):
        for options in ({}, {"slope": 14}, {"base": (150, 190, 165)}, {"shadow": 0}):
            picture, truth = self.drawing(**options)
            mask = probe.segment(np.asarray(picture), {"method": "background"})
            with self.subTest(options):
                self.assertGreater((mask & truth).sum()/(mask | truth).sum(), .97)
                self.assertTrue(mask[200, 200])       # belly
                self.assertTrue(mask[30:50, 200].all())  # detached crystal
                self.assertGreater(mask[truth & (np.arange(420)[:, None] > 342)].mean(), .97)  # claws
                self.assertFalse(mask[300:360, 185:215].any())  # gap between the legs
                self.assertFalse(mask[374:, :].any())
                self.assertFalse(mask[:, :100].any())

    def test_background_does_not_depend_on_the_resolution(self):
        """An enlarged sheet has softer edges per pixel and must not lose belly or claws."""
        picture, truth = self.drawing()
        picture = picture.filter(ImageFilter.GaussianBlur(.7))
        for factor in (2, 4):
            size = (400*factor, 420*factor)
            mask = probe.segment(np.asarray(picture.resize(size, Image.BICUBIC)), {"method": "background"})
            known = np.asarray(Image.fromarray(truth).resize(size))
            with self.subTest(factor):
                self.assertGreater((mask & known).sum()/(mask | known).sum(), .96)
                self.assertGreater(mask[known & (np.arange(420*factor)[:, None] > 342*factor)].mean(), .97)

    def test_background_ignores_dust_and_letters(self):
        picture, _ = self.drawing(shadow=0)
        clean = probe.segment(np.asarray(picture), {"method": "background"})
        ImageDraw.Draw(picture).text((20, 20), "Front", fill=(20, 20, 20))
        self.assertTrue((probe.segment(np.asarray(picture), {"method": "background"}) == clean).all())


@unittest.skipIf(np is None, "Install NumPy and Pillow to test silhouette geometry")
class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.masks, cls.views = panels(beast())

    def measure(self, layers=None, **changes):
        return probe.compare(*beast(**changes), self.masks, self.views, layers)

    def test_asymmetric_figure_matches_its_own_projection(self):
        xyz, faces = beast()
        result = probe.compare(xyz+[3, -2, 1], faces, self.masks, self.views)
        self.assertEqual(result["scale_ratio"], 1)
        for name, row in result["views"].items():
            with self.subTest(name):
                self.assertGreaterEqual(row["iou"], .97)
                self.assertLess(row["width_error"], 1)
                self.assertEqual(row["missing"]["area_percent"]+row["extra"]["area_percent"], 0)

    def test_long_horn_does_not_shrink_the_body(self):
        result = self.measure(horn=((0, -1, 1.95), (.06, .06, .35)))
        self.assertAlmostEqual(result["scale_ratio"], 1.1, delta=.015)
        self.assertAlmostEqual(result["height_error"], 9.1, delta=1)
        self.assertGreater(result["px_per_m"], result["px_per_m_by_height"])
        for row in result["views"].values():
            self.assertGreater(row["iou"], .95)
            self.assertLess(row["width_error"], 2)

    def test_spike_below_the_feet_does_not_lift_the_figure(self):
        result = self.measure(claw=((.25, -.5, -.02), (.02, .02, .12)))
        self.assertAlmostEqual(result["below_ground_percent"], 5.7, delta=.6)
        self.assertLess(abs(result["height_error"]), 1)
        for row in result["views"].values():
            self.assertGreater(row["iou"], .95)
        # Legs that are too short leave the body in place as well
        short = {f"leg{x}{y}": ((x, y, .5), (.13, .14, .32)) for x in (-.25, .25) for y in (-.5, .5)}
        result = self.measure(**short)
        self.assertAlmostEqual(result["below_ground_percent"], -9.5, delta=1)
        self.assertEqual(result["views"]["left"]["missing"]["position"].split()[0], "unten")

    def test_wrongly_sized_drawing_is_measured_a_second_time(self):
        """The result itself stays unscaled, the second one tells the drawing from the model."""
        for options in (dict(right=140), dict(left=140, right=140), dict(left=140, right=140, three_quarter_front=140)):
            result = probe.compare(*beast(), *panels(beast(), **options))
            with self.subTest(options):
                for name, row in result["views"].items():
                    if row["iou"] < .9:
                        self.assertEqual(row["corrected"]["cause"], "size")
                    self.assertGreater(row.get("corrected", row)["iou"], .96)
                self.assertLess(abs(result["height_error"]), 1)
        self.assertNotIn("corrected", self.measure()["views"]["right"])
        result = probe.compare(*beast(tail=None), *panels(beast(), left=140, right=140))
        self.assertGreater(result["views"]["left"]["corrected"]["missing"]["area_percent"], 5)

    def test_wrong_proportion_is_still_rejected(self):
        xyz, faces = beast()
        for factors, view in (((1.2, 1, 1), "front"), ((1, 1.2, 1), "left"), ((1, 1, .8), "front")):
            result = probe.compare(xyz*factors, faces, self.masks, self.views)
            with self.subTest(factors):
                self.assertGreater(result["views"][view]["width_error"], 5)
                self.assertLess(result["views"][view]["iou"], .85)

    def test_missing_part_is_located(self):
        """The other views must stay aligned although the outline box has changed."""
        result = self.measure(tail=None)
        patch = result["views"]["left"]["missing"]
        self.assertGreater(patch["area_percent"], 5)
        self.assertEqual(patch["position"], "rechts")
        left, top, right, bottom = self.views["left"]["box"]
        self.assertTrue(left < patch["box"][0] < patch["box"][2] < right)
        self.assertTrue(top < patch["box"][1] < patch["box"][3] < bottom)
        self.assertEqual(result["views"]["right"]["missing"]["position"], "links")
        self.assertLess(result["views"]["left"]["extra"]["area_percent"], 1)
        self.assertGreater(result["views"]["front"]["iou"], .95)

        result = self.measure(head=None, horn=None)
        self.assertLess(result["height_error"], -20)
        for name, position in (("front", "oben"), ("left", "oben links"), ("right", "oben rechts")):
            self.assertGreater(result["views"][name]["missing"]["area_percent"], 5)
            self.assertEqual(result["views"][name]["missing"]["position"], position)

    def test_extra_part_is_located(self):
        result = self.measure(pack=((0, .1, 1.6), (.2, .3, .3)))
        self.assertGreater(result["views"]["left"]["extra"]["area_percent"], 3)
        self.assertEqual(result["views"]["left"]["extra"]["position"], "oben")
        self.assertEqual(result["views"]["left"]["missing"]["area_percent"], 0)

    def test_overlay_marks_missing_and_extra(self):
        layers = {}
        self.measure(layers, tail=None, pack=((0, .1, 1.6), (.2, .3, .3)))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"overlay.png"
            probe.overlay(Image.new("RGB", (1680, 840), "white"), layers, path)
            with Image.open(path) as picture:
                red, _, blue = np.moveaxis(np.asarray(picture).astype(int), 2, 0)
            self.assertGreater((red-blue > 90).sum(), 3000)
            self.assertGreater((blue-red > 90).sum(), 1000)
            with self.assertRaises(FileExistsError):
                probe.overlay(Image.new("RGB", (1680, 840)), layers, path)

    def test_no_per_view_rescaling_or_crop_clipping(self):
        config = example()
        config["segmentation"] = {"method": "binary"}
        sheet = np.zeros((20, 120), dtype=np.uint8)
        for i, panel in enumerate(config["views"].values()):
            panel["box"] = [20*i, 0, 20*(i+1), 20]
            sheet[5:15, 20*i+5:20*i+15] = 255
        data = io.BytesIO()
        Image.fromarray(sheet).save(data, format="PNG")
        masks = probe.masks_from_png(data.getvalue(), config)
        verts = np.array([[x, y, z] for x in (0, 12) for y in (0, 1) for z in (0, 1)])
        tris = np.array([[0, 1, 5], [0, 5, 4], [0, 1, 3], [0, 3, 2]])
        result = probe.compare(verts, tris, masks, config["views"])
        front, side = (result["views"][name] for name in ("front", "left"))
        self.assertAlmostEqual(result["px_per_m_by_height"], 9)  # ten rows, nine steps
        self.assertAlmostEqual(front["model_width"]-1, 12*result["px_per_m"], places=1)
        self.assertAlmostEqual(side["model_width"]-1, result["px_per_m"], places=1)
        self.assertLess(front["iou"], 0.2)
        self.assertGreater(front["width_error"], 150)
        with self.assertRaises(ValueError):
            probe.compare(verts*0, tris, masks, config["views"])


if __name__ == "__main__":
    unittest.main()
