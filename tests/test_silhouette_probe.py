import copy
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import silhouette_probe as probe

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None


def example():
    return json.loads((ROOT / "examples/v2-silhouette.json").read_text(encoding="utf-8"))


class ConfigTests(unittest.TestCase):
    def test_example(self):
        probe.validate(example(), 1536, 1024)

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
class GeometryTests(unittest.TestCase):
    def test_center_selection_and_binary_masks(self):
        rgb = np.full((7, 7, 3), 255, dtype=np.uint8)
        rgb[0, 0] = 0
        rgb[2:5, 2:5] = 0
        self.assertEqual(probe.segment(rgb, example()["segmentation"]).sum(), 9)
        self.assertEqual(probe.segment(rgb, {"method": "binary"}).sum(), 39)
        rgb[0, 0] = 128
        with self.assertRaises(ValueError):
            probe.segment(rgb, {"method": "binary"})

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
        self.assertEqual(result["px_per_m"], 10)
        self.assertEqual(front["model_width"], 120)
        self.assertEqual(side["model_width"], 10)
        self.assertLess(front["iou"], 0.1)
        self.assertGreater(side["iou"], 0.75)
        with self.assertRaises(ValueError):
            probe.compare(verts*0, tris, masks, config["views"])
