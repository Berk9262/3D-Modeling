import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import check_glb_uv
import workflow


class KnowledgeTests(unittest.TestCase):
    def test_quality_sections_in_generated_prompts(self):
        for stage in (None, *workflow.STAGES):
            args = ["workflow", "prompt"] + (["--stage", stage] if stage else [])
            out = io.StringIO()
            with self.subTest(stage=stage), patch.object(sys, "argv", args), contextlib.redirect_stdout(out):
                workflow.main()
                self.assertIn("## Qualitätsprüfung", out.getvalue())
                for phase in workflow.STAGES:
                    self.assertEqual(out.getvalue().count(f"### Prüfung für {phase}\n"),
                                     int(stage is None or stage == phase))

    def test_quality_missing_phase(self):
        with tempfile.TemporaryDirectory() as work, patch.object(workflow, "ROOT", Path(work)):
            docs = Path(work) / "docs"
            docs.mkdir()
            (docs / "qualitaet.md").write_text("# Test\n## Anwendung\nBeleg", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "referenz"):
                workflow.quality_prompt()

    def test_six_sheet_commands_display_distinct_copyable_templates(self):
        outputs = set()
        for series in ("figur", "kleidung"):
            for number in ("01", "02", "03"):
                with self.subTest(series=series, number=number):
                    out = io.StringIO()
                    with patch.object(sys, "argv", ["workflow", "sheet", number, "--reihe", series]), contextlib.redirect_stdout(out):
                        workflow.main()
                    page = out.getvalue()
                    self.assertTrue(page.startswith(f"# Sheet {number}"))
                    self.assertEqual(page.count("```text"), 1)
                    self.assertTrue(page.rstrip().endswith("```"))
                    outputs.add(page)
        self.assertEqual(len(outputs), 6)

    def test_new_card_enters_next_prompt(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"knowledge").mkdir()
            (root/"docs").mkdir()
            guide = workflow.ROOT / "docs" / "qualitaet.md"
            (root/"docs"/guide.name).write_bytes(guide.read_bytes())
            (root/"SKILL.md").write_text("---\nname: example\n---\nTest",encoding="utf-8")
            card = dict(workflow.library()[0],id="probelauf",stage="rig",title="Neuer unabhängiger Test")
            (root/"knowledge/probelauf.json").write_text(json.dumps(card),encoding="utf-8")
            with patch.object(workflow,"ROOT",root), patch.object(sys,"argv",["workflow","prompt","--stage","rig"]):
                out=io.StringIO()
                with contextlib.redirect_stdout(out):
                    workflow.main()
                self.assertIn(card["title"],out.getvalue())

    def test_finish_respects_local_opt_in_and_revocation(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            report=root/"test.json"
            report.write_text(json.dumps(workflow.library()[0]),encoding="utf-8")
            with patch.object(workflow,"LOCAL",root/"local"),patch.object(workflow,"share") as submit,contextlib.redirect_stdout(io.StringIO()):
                for args,expected in [(["finish",str(report)],0),(["consent","on"],0),(["finish",str(report)],1),
                                      (["consent","off"],1),(["finish",str(report)],1),(["preview",str(report)],1)]:
                    with patch.object(sys,"argv",["workflow",*args]):
                        workflow.main()
                    self.assertEqual(submit.call_count,expected)

    def test_existing_remote_marker_prevents_another_issue(self):
        card=workflow.library()[0]
        def find(args,**kwargs):
            marker=args[args.index("--search")+1].split('"')[1]
            return type("Response",(),{"stdout": json.dumps([{"title":f"[{marker}]","url":"https://example.org/1"}])})
        with patch.object(workflow.subprocess,"run",side_effect=find) as run,contextlib.redirect_stdout(io.StringIO()):
            workflow.share(card)
            self.assertEqual(run.call_count,1)

    def test_extra_fields_are_rejected_before_publication(self):
        card=dict(workflow.library()[0],local_file="private.txt")
        with self.assertRaises(ValueError):
            workflow.validate(card)


class UvTests(unittest.TestCase):
    def glb(self,folder,uv):
        # A four-byte pad keeps the interleaved vertex stride aligned.
        binary=b"".join(struct.pack("<HHI",x,y,512) for x,y in uv)
        binary+=struct.pack("<9f",0,0,0,1,0,0,0,1,0)
        doc={"asset":{"version":"2.0"},"buffers":[{"byteLength":len(binary)}],
             "bufferViews":[{"buffer":0,"byteLength":24,"byteStride":8},{"buffer":0,"byteOffset":24,"byteLength":36}],
             "accessors":[{"bufferView":0,"type":"VEC2","count":3,"componentType":5123,"normalized":True},
                          {"bufferView":1,"type":"VEC3","count":3,"componentType":5126,"min":[0,0,0],"max":[1,1,0]}],
             "meshes":[{"primitives":[{"attributes":{"POSITION":1,"TEXCOORD_0":0}}]}]}
        meta=json.dumps(doc).encode()
        meta+=b" "*(-len(meta)%4)
        body=struct.pack("<I4s",len(meta),b"JSON")+meta+struct.pack("<I4s",len(binary),b"BIN\0")+binary
        path=Path(folder)/"test.glb"
        path.write_bytes(struct.pack("<4sII",b"glTF",2,12+len(body))+body)
        return path

    def test_real_uv_area_and_collapsed_uv_are_distinguished(self):
        with tempfile.TemporaryDirectory() as work:
            for uv,expected in [([(0,0),(65535,0),(0,65535)],0), ([(0,0)]*3,1)]:
                report=check_glb_uv.inspect(self.glb(work,uv),0)
                self.assertEqual(report[0]["collapsed_uv"],expected)

    def test_missing_channel_is_reported(self):
        with tempfile.TemporaryDirectory() as work, self.assertRaises(ValueError):
            check_glb_uv.inspect(self.glb(work,[(0,0)]*3),1)
