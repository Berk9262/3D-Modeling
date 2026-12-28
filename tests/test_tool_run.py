import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import contract
import dream_loop
import gpu_bridge
import install_pipeline_v2
import local_tools
import pipeline_v2 as v2
import tool_run


def probe():
    return dict(input_sha256="b", target_sha256="t", config_sha256="c",
                projection="orthographic", scale="common",
                views={v:dict(iou=.85, ref_width=100, ref_height=100, width_error=5)
                       for v in v2.VIEWS})


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def synthetic_glb(path, **extra):
    info = dict(meshes=[{"primitives":[{"attributes":{}}]}], **extra)
    chunk = json.dumps(info).encode()
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20+len(chunk), len(chunk), b"JSON")+chunk)
    return path


class LoopTests(unittest.TestCase):
    def test_strict_boundaries(self):
        p = probe()
        p["views"]["three_quarter_front"]["width_error"] = 20
        self.assertEqual(dream_loop.critique(p)["gaps"], [])
        p["views"]["front"]["width_error"] = 5.01
        p["views"]["three_quarter_front"]["iou"] = .8499
        self.assertEqual(len(dream_loop.critique(p)["gaps"]), 2)
        p["views"]["front"]["ref_height"] = 111
        self.assertFalse(dream_loop.critique(p)["sheet"]["ok"])

    def test_regression_is_not_promotion(self):
        previous = probe()
        previous["views"]["front"]["iou"] = .99
        previous["input_sha256"] = "previous"
        result = dream_loop.critique(probe(), previous)
        self.assertEqual(result["regressions"], ["front"])
        self.assertEqual(result["state"], "rework")
        self.assertFalse(result["render_authorized"])
        self.assertIsNone(result["visual_score"])

    def test_reject_same_asset_and_changed_target(self):
        for changed in ({}, {"input_sha256":"a","target_sha256":"wrong"},
                        {"input_sha256":"a","config_sha256":"wrong"}):
            with self.assertRaises(ValueError):
                dream_loop.critique(probe(), dict(probe(), **changed))

    def test_local_skin_uses_no_service(self):
        def run(*args, **kw):
            opts = demo.DatasetConfig.parse(num_workers=1, datapath={"loader":"bpy_server"})
            self.assertEqual(opts, {"num_workers":0, "datapath":{"loader":"bpy"}})
            demo.post_bpy_payload("transfer", dict(export_path="out.glb"))
        demo = SimpleNamespace(run_rig=run, DatasetConfig=SimpleNamespace(parse=lambda **kw:kw))
        seen = []
        gpu_bridge.local_skin(demo, lambda **kw:seen.append(kw), Path("in.glb"), Path("out.glb"), Path("weights"))
        self.assertEqual(seen, [{"export_path":"out.glb"}])

    def test_hub_cannot_fetch_remote_code(self):
        torch = SimpleNamespace(hub=SimpleNamespace(load=lambda *args, **opts:(args,opts)))
        gpu_bridge.restrict_hub(torch)
        with self.assertRaises(ValueError):
            torch.hub.load("other", "model", trust_repo=True)
        with self.assertRaises(ValueError):
            torch.hub.download_url_to_file("https://example.invalid")


class RoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.contract = self.root/"contract.json"
        self.doc = contract.template("Fixture", "organic")
        self.doc.update(inputs="fixture", protected="shape")
        self.doc["clothing"].update(mode="outside", reason="no cloth")
        write(self.contract, self.doc)
        self.settings = write(self.root/"settings.json", {t:{"exe":"fake"} for t in v2.catalog()})
        self.glb = synthetic_glb(self.root/"model.glb")
        self.inputs = write(self.root/"inputs.json", {"glb":"model.glb"})
        parser = argparse.ArgumentParser()
        v2.register(parser)
        self.args = parser.parse_args(["run",str(self.contract),"--inputs",str(self.inputs),
                                       "--config",str(self.settings),"--out",str(self.root/"out")])

    def test_plan_never_executes(self):
        with patch("subprocess.run", side_effect=AssertionError):
            report = tool_run.run(self.args)
        self.assertEqual(len(report["tools"]),9)
        self.assertEqual(report["completed"],0)
        self.assertFalse(self.args.out.exists())
        for tool in ("decimod","geomeshy","skintokens"):
            self.assertEqual(report["tools"][tool]["state"],"inapplicable")
        for tool in ("meshvet","mat-baker","assetfurnace","assetfurnace-forensics"):
            self.assertEqual(report["tools"][tool]["state"],"planned")

    def test_isolation_and_no_empty_success(self):
        self.args.execute = True
        with self.assertRaisesRegex(ValueError,"isolated"):
            tool_run.run(self.args)
        self.args.isolated = True
        write(self.settings,{})
        self.assertFalse(tool_run.run(self.args)["execution_ok"])
        with self.assertRaises(FileExistsError):
            tool_run.run(self.args)

    def test_pending_decision_blocks_adapter(self):
        self.doc["changes"] = [dict(task="material",proposal="x",impact="y",alternative="z")]
        write(self.contract,self.doc)
        self.assertEqual(tool_run.run(self.args)["tools"]["mat-baker"]["state"],"failed")

    def test_final_round_measures_accepted_work(self):
        """Form is accepted before UV starts, so the last round always meets accepted tasks."""
        for task in ("referenz","modell","gesicht","uv","material","rig","export"):
            self.doc["tasks"][task]["state"] = "accepted"
        write(self.contract,self.doc)
        for key in ("blend","target","silhouette_config","skin_input"):
            write(self.root/key,{})
        write(self.inputs,dict(glb="model.glb",blend="blend",target="target",
                               silhouette_config="silhouette_config",skin_input="skin_input"))
        report = tool_run.run(self.args)
        for tool in ("blender-lab-mcp","dream-loop","mat-baker","assetfurnace","assetfurnace-forensics","meshvet"):
            self.assertEqual(report["tools"][tool]["state"],"planned",tool)
        self.assertTrue(report["execution_ok"])
        # New weights would change accepted work.
        self.args.gpu = True
        self.assertEqual(tool_run.run(self.args)["tools"]["skintokens"]["state"],"failed")
        self.args.gpu = False
        self.doc["changes"] = [dict(task="gesicht",proposal="x",impact="y",alternative="z")]
        write(self.contract,self.doc)
        self.assertEqual(tool_run.run(self.args)["tools"]["dream-loop"]["state"],"failed")

    def test_adapter_measures_accepted_work_but_makes_no_candidate(self):
        for task in self.doc["tasks"].values():
            task["state"] = "accepted"
        write(self.contract,self.doc)
        for tool,message in (("meshvet","checkout reached"),("skintokens","nicht zur Arbeit")):
            opts = SimpleNamespace(isolated=True,contract=self.contract,report=self.root/"log.json",
                                   checkout=self.root,profile="organic",tool=tool)
            with self.subTest(tool=tool), patch("local_tools.verify_checkout",side_effect=ValueError("checkout reached")), \
                    self.assertRaisesRegex(ValueError,message):
                local_tools.execute_adapter(opts,v2.catalog()[tool])

    def test_no_decimation_of_skinned_or_animated_models(self):
        for key in ("animations","skins"):
            synthetic_glb(self.glb,**{key:[{}]})
            with self.assertRaisesRegex(ValueError,"static"):
                local_tools.validate_source("decimod",self.glb)

    def test_geo_option_rejected(self):
        script = self.root/"model.rhai"
        script.write_text("--png")
        with self.assertRaises(ValueError):
            local_tools.adapter_command("geomeshy","geo",script)

    def test_meshvet_error_output_is_retained(self):
        def fake(cmd,**opts):
            js = dict(engine="godot",file=cmd[2],fixes_applied=[],issue_count=1,
                      issues=[dict(severity="error",rule="broken",object="mesh",detail="bad")])
            return SimpleNamespace(returncode=1, stdout=json.dumps(js), stderr="")
        opts = SimpleNamespace(isolated=True,contract=self.contract,report=self.root/"log.json",
            checkout=self.root,source=self.glb,profile="organic",tool="meshvet",timeout=10,
            exe=self.glb,exe_sha256=contract.digest(self.glb),blender=self.glb,output=None)
        with patch("local_tools.verify_checkout"), patch("local_tools.blender_version",return_value=(5,3)), \
                patch("subprocess.run",side_effect=fake):
            r=local_tools.execute_adapter(opts,v2.catalog()["meshvet"])
        self.assertFalse(r["execution_ok"])
        self.assertEqual(r["diagnosis"]["errors"],1)

    def test_contract_rechecks_target_artifacts_and_failed_coverage(self):
        p = probe()
        inputs = {}
        for key in ("blend","target","silhouette_config","glb"):
            path = self.glb if key=="glb" else write(self.root/key,{"file":key})
            inputs[key]=contract.digest(path)
        p.update(input_sha256=inputs["glb"],target_sha256=inputs["target"],config_sha256=inputs["silhouette_config"])
        report = self.root/"out"/"summary.json"
        evidence = report.parent/"dream-loop"/"silhouette.json"
        rows = {tool:dict(state="skipped",revision=v2.catalog()[local_tools.project(tool)]["revision"])
                for tool in tool_run.ORDER}
        entry = dict(report="out/summary.json",target="target",silhouette_config="silhouette_config",
                     exceptions=dict.fromkeys(rows,"synthetic test"))
        args = (self.contract,self.root/"blend",self.glb,"organic",entry)

        def record():
            rows["dream-loop"].update(state="measured",review={"state":"independent_review_required"},
                files={"silhouette.json":contract.digest(write(evidence,p))})
            write(report,dict(mode="execute",execution_ok=True,source_unchanged=True,profile="organic",
                              tools=rows,inputs=inputs))
        record()
        self.assertEqual(tool_run.verify_summary(*args),contract.digest(report))
        rows["retired-tool"] = dict(state="inapplicable",revision="old")
        record()
        self.assertEqual(tool_run.verify_summary(*args),contract.digest(report))
        write(evidence, {})
        with self.assertRaisesRegex(ValueError,"artifact"):
            tool_run.verify_summary(*args)
        p["views"]["left"]["iou"]=.79
        record()
        with self.assertRaisesRegex(ValueError,"correction"):
            tool_run.verify_summary(*args)
        write(self.root/"target",{})
        with self.assertRaisesRegex(ValueError,"input changed"):
            tool_run.verify_summary(*args)


    def test_explicit_approval_and_repeated_seal_checks(self):
        # Fictional unit fixture. No user asset or real acceptance is involved.
        doc = self.doc
        for task in doc["tasks"].values():
            task.update(state="accepted",reviewer="reviewer",finding="test",
                        improvement="test",evidence="r01/godot.json")
        source = write(self.root/"source.blend", {"fixture":True})
        target = write(self.root/"target", {"fixture":"target"})
        config = write(self.root/"panels", {"fixture":"boxes"})
        p = probe()
        p.update(input_sha256=contract.digest(self.glb),target_sha256=contract.digest(target),
                 config_sha256=contract.digest(config))
        base = self.root/"r01"
        sheet = write(base/"sheet.json",dream_loop.sheet_from_probe(p))
        write(base/"pixel.json", dict(v2.pixel_check(contract.read(sheet)),input_sha256=contract.digest(sheet)))
        write(base/"godot.json",dict(ok=True,profile="organic",sha256=contract.digest(self.glb)))
        data = doc["pipeline_v2"]
        data["evidence"] = {"pixel":dict(input="r01/sheet.json",report="r01/pixel.json"),
                            "godot":dict(input="model.glb",report="r01/godot.json")}
        data["tool_run"].update(report="r01/summary.json",target="target",silhouette_config="panels")
        self.assertRaises((ValueError, OSError),contract.check,write(self.contract,doc),source,True)
        rows = {tool:dict(state="skipped",revision=v2.catalog()[local_tools.project(tool)]["revision"])
                for tool in tool_run.ORDER}
        geometry = write(base/"dream-loop/silhouette.json",p)
        rows["dream-loop"].update(state="measured",review=dream_loop.critique(p),
                                  files={"silhouette.json":contract.digest(geometry)})
        inputs = dict(blend=contract.digest(source),glb=p["input_sha256"],target=p["target_sha256"],
                      silhouette_config=p["config_sha256"])
        data["tool_run"]["exceptions"] = dict.fromkeys(rows,"synthetic unit test only")
        report = write(base/"summary.json",dict(mode="execute",execution_ok=True,source_unchanged=True,
                                               inputs=inputs,profile="organic",tools=rows))
        contract.check(write(self.contract,doc),source,seal=True)
        contract.check(self.contract,source)
        geometry.write_text("{}")
        with self.assertRaisesRegex(ValueError,"artifact"):
            contract.check(self.contract,source)
        write(geometry,p)
        changed = contract.read(report)
        changed["tools"]["mat-baker"]["state"] = "failed"
        write(report,changed)
        with self.assertRaises((ValueError,KeyError)):
            contract.check(self.contract,source)

    def test_static_geo_recipe_and_cpu_only_decimod(self):
        checkout = self.root/"checkout"
        src = Path(__file__).resolve().parents[1]/"examples/v2-static.rhai"
        geo = local_tools.adapter_command("geomeshy","geo",src,self.glb)
        self.assertEqual(geo[1],"eval")
        self.assertNotIn("--png",geo)
        cmd = local_tools.adapter_command("decimod","blender",self.glb,self.root/"out.glb",checkout)
        self.assertIn("--disable-autoexec",cmd)
        self.assertIn("--python-exit-code",cmd)
        self.assertEqual(Path(cmd[cmd.index("--python")+1]).name,"decimod_bridge.py")

    def test_asset_config_cannot_supply_a_command(self):
        write(self.inputs,{"exe":"untrusted"})
        with self.assertRaisesRegex(ValueError,"input set"):
            tool_run.run(self.args)

    def test_pin_mismatch_blocks_execution(self):
        opts = SimpleNamespace(isolated=True,contract=self.contract,report=self.root/"log.json",
            checkout=self.root,source=self.glb,profile="organic",tool="meshvet",timeout=10,
            exe=self.glb,exe_sha256="wrong",blender=self.glb,output=None)
        with patch("local_tools.verify_checkout"), patch("subprocess.run",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"SHA256"):
                local_tools.execute_adapter(opts,v2.catalog()["meshvet"])


@unittest.skipUnless(shutil.which("git"), "Git required")
class InstallTests(unittest.TestCase):
    def test_checkout_keeps_pinned_line_endings(self):
        """Git for Windows converts text files. The pinned file hashes need the original bytes."""
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            (root/".gitconfig").write_text("[user]\nname = test\nemail = test@example.invalid\n"
                                           "[core]\nautocrlf = true\n[init]\ndefaultBranch = main\n", encoding="utf-8")
            origin = root/"origin.git"
            source = b"first\nsecond\n"
            with patch.dict(os.environ, HOME=str(root), USERPROFILE=str(root), GIT_CONFIG_NOSYSTEM="1"):
                def git(*args):
                    return subprocess.run(["git", "-C", str(origin), *args], check=True, text=True,
                                          capture_output=True).stdout.strip()
                origin.mkdir()
                git("init")
                (origin/"module.py").write_bytes(source)
                git("add", "module.py")
                git("commit", "-m", "fixture")
                cfg = dict(url=str(root/"origin"), revision=git("rev-parse", "HEAD"))
                dest = root/"upstream"/"mat-baker"
                install_pipeline_v2.fetch("mat-baker", dest, cfg)
                self.assertEqual(hashlib.sha256((dest/"module.py").read_bytes()).hexdigest(),
                                 hashlib.sha256(source).hexdigest())
                install_pipeline_v2.fetch("mat-baker", dest, cfg)
                old = root/"upstream"/"old"
                git("clone", str(origin), str(old))
                self.assertIn(b"\r\n", (old/"module.py").read_bytes())
                with self.assertRaisesRegex(ValueError, "line endings"):
                    install_pipeline_v2.fetch("mat-baker", old, cfg)


if __name__ == "__main__":
    unittest.main()
