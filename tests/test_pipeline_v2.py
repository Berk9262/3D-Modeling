import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import pipeline_v2 as v2
import godot_receipt
import contract
from test_godot_receipt import sample


def sheet():
    return dict(views=list(v2.VIEWS), scale="common", projection="orthographic",
                measurements=[dict(id="height", landmark="ground to head",
                                   values=dict.fromkeys(v2.VIEWS, 100)),
                              dict(id="span", landmark="outer arms", values={"front":90, "back":90}),
                              dict(id="depth", landmark="profile", values={"left":60, "right":60})])


def modules():
    return dict(modules=[dict(id="hull", type="rigid", collider="hull_shape"),
                         dict(id="leg", type="mechanical", collider="leg_shape")],
                connections=[dict(id="hip", modules=["hull","leg"], position_a_m=[0,0,0],
                                  position_b_m=[0.0005,0,0], axis_a=[0,1,0],axis_b=[0,-1,0])])


class V2Tests(unittest.TestCase):
    def test_pixel_outlier_and_exact_limit(self):
        d = sheet()
        d["measurements"][0]["values"]["back"] = 105
        self.assertTrue(v2.pixel_check(d)["ok"])
        d["measurements"][0]["values"]["back"] = 106
        self.assertFalse(v2.pixel_check(d)["ok"])
        d["measurements"][0]["values"]["back"] = float("nan")
        with self.assertRaises(ValueError):
            v2.pixel_check(d)

    def test_missing_and_perspective(self):
        d = sheet()
        del d["measurements"][0]["values"]["left"]
        self.assertFalse(v2.pixel_check(d)["ok"])
        d["projection"] = "perspective"
        with self.assertRaises(ValueError):
            v2.pixel_check(d)

    def test_height_alone_cannot_pass(self):
        data = sheet()
        data["measurements"] = data["measurements"][:1]
        self.assertFalse(v2.pixel_check(data)["ok"])

    def test_dimension_pairs_and_custom_labels(self):
        data = sheet()
        width = data["measurements"][1]
        width.update(id="outer arms, px", dimension="width")
        self.assertTrue(v2.pixel_check(data)["ok"])
        width["values"] = {"left":90, "right":90}
        self.assertFalse(v2.pixel_check(data)["ok"])

    def test_exact_five_and_over(self):
        row = sheet()
        row["measurements"][1]["values"] = {"front":390, "back":410}
        self.assertTrue(v2.pixel_check(row)["ok"])
        row["measurements"][1]["values"]["back"] = 411
        self.assertFalse(v2.pixel_check(row)["ok"])

    def test_two_disconnected_pairs_then_bridge(self):
        data = modules()
        for name in ("wheel", "axle"):
            data["modules"].append(dict(id=name, type="rigid", collider=name + "_shape"))
        joint = data["connections"][0]
        data["connections"].append(dict(joint, id="hub", modules=["wheel","axle"]))
        self.assertFalse(v2.module_check(data)["ok"])
        data["connections"].append(dict(joint, id="mount", modules=["axle","hull"]))
        self.assertTrue(v2.module_check(data)["ok"])

    def test_module_tolerance(self):
        d = modules()
        self.assertTrue(v2.module_check(d)["ok"])
        d["connections"][0]["position_b_m"] = [.002,0,0]
        self.assertFalse(v2.module_check(d)["ok"])
        d["connections"][0]["axis_b"] = [0,0,0]
        with self.assertRaises(ValueError):
            v2.module_check(d)

    def test_cpu_plan(self):
        for p in v2.PROFILES:
            plan = v2.plan(p)
            self.assertTrue(plan["stages"])
            self.assertNotIn("skintokens", [x["id"] for x in plan["candidates"]])
        self.assertNotIn("decimod", [x["id"] for x in v2.plan("mechanical")["candidates"]])

    def test_export_profiles(self):
        r = sample()
        r.update(bone_count=0, skinned_vertices=0, skeletons=[], clips=[])
        self.assertFalse(godot_receipt.checks(r, {})["skeleton"])
        self.assertTrue(all(godot_receipt.checks(r, {}, profile="rigid").values()))
        self.assertFalse(godot_receipt.checks(r, {}, profile="mechanical", max_triangles=0)["triangle_budget"])
        self.assertFalse(godot_receipt.checks(r, {}, profile="mechanical", clip="Walk")["animation"])

    def test_no_render_command(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"expression.rhai"
            p.write_text("box(1,1,1)")
            cmd = v2.adapter_command("geomeshy", "geomeshy", p, p.with_suffix(".glb"))
            self.assertEqual(cmd[1], "eval")
            self.assertNotIn("--png",cmd)

    def test_adapter_requires_isolation(self):
        from types import SimpleNamespace
        with self.assertRaisesRegex(ValueError, "isolated"):
            v2.execute_adapter(SimpleNamespace(isolated=False), {})

    def test_learning_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b,c = [Path(folder)/f"{x}.json" for x in "abc"]
            base = dict(fixture="cube", profile="rigid", metric="time", unit="s", test_id="same",
                        checks={"geometry":True}, value=5, agent="maker", reviewer="other")
            a.write_text(json.dumps(base))
            b.write_text(json.dumps(dict(base,value=4,checks={"geometry":False})))
            with self.assertRaises(ValueError):
                v2.learn(a,b,c)
            b.write_text(json.dumps(dict(base,value=4)))
            self.assertEqual(v2.learn(a,b,c)["status"],"local_draft")
            self.assertFalse(json.loads(c.read_text()).get("approved",False))

    def test_new_contract_requires_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"contract.json"
            source = Path(folder)/"source.blend"
            source.write_bytes(b"fixture")
            d = contract.template("module", "mechanical")
            d.update(inputs="test", protected="shape")
            d["clothing"].update(mode="outside",reason="metal")
            for t in d["tasks"].values():
                t.update(state="accepted",reviewer="other",finding="test",improvement="none",evidence="Achsabstand 0,2 mm")
            p.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,"Nachweise"):
                contract.check(p,source,seal=True)


if __name__ == "__main__":
    unittest.main()
