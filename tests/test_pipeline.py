import argparse
import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import contract
import pipeline
import workflow
import meshopt_glb


OBJ = "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.src = self.root / "sample.obj"
        self.src.write_text(OBJ, encoding="utf-8")
        self.output = self.root / "copy.obj"

    def test_plan_by_stage_without_addons(self):
        self.assertEqual(len(pipeline.plan(None)), 7)
        self.assertIn("godot_receipt.py", " ".join(pipeline.plan("godot")))
        self.assertIn("jolt.py check", " ".join(pipeline.plan("godot")))
        self.assertIn("Jolt Physics", contract.template("Test")["tasks"]["godot"]["acceptance"])
        with patch.object(sys, "argv", ["workflow", "pipeline", "plan", "--stage", "uv"]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                workflow.main()
        self.assertIn("xatlas", out.getvalue())
        self.assertNotIn("AutoRemesher", out.getvalue())

    def test_setup_hints_in_plan_and_prompt(self):
        for command in (["pipeline", "plan"], ["prompt"]):
            with patch.object(sys, "argv", ["workflow", *command, "--stage", "uv"]), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                workflow.main()
            self.assertIn("xatlas-wasm@0.2.0", out.getvalue())
            self.assertIn("Node.js", out.getvalue())
            self.assertIn("docs/werkzeuge.md", out.getvalue())
        self.assertIn("Jolt ist eingebaut", " ".join(pipeline.plan("godot")))

    def test_missing_optional_tools_explain_setup(self):
        missing = self.root / "missing"
        with patch.object(pipeline.socket, "create_connection", side_effect=ConnectionRefusedError), \
                self.assertRaisesRegex(ValueError, "Blender MCP"):
            pipeline.scene()
        with self.assertRaisesRegex(ValueError, "AutoRemesher"):
            pipeline.remesh(self.src, self.output, missing, 100)
        with self.assertRaisesRegex(ValueError, "xatlas-wasm"):
            pipeline.unwrap(self.src, self.output, "node", missing)
        with patch.object(pipeline.subprocess, "run", side_effect=FileNotFoundError), \
                self.assertRaisesRegex(ValueError, "Node.js"):
            pipeline.unwrap(self.src, self.output, "node", self.src)
        with self.assertRaisesRegex(ValueError, "Blender Agent Skills"):
            pipeline.skill_import(self.src, missing, missing)
        self.assertFalse(self.output.exists())

    def test_scene_only_reads_loopback(self):
        with patch.object(pipeline.socket, "create_connection") as connect:
            sock = connect.return_value.__enter__.return_value
            sock.recv.side_effect = [b'{"status":"success",', b'"result":{"object_count":2}}']
            self.assertEqual(pipeline.scene(), {"object_count": 2})
            connect.assert_called_once_with(("127.0.0.1", 9876), timeout=5)
            sock.sendall.assert_called_once_with(b'{"type":"get_scene_info","params":{}}')

    def test_refuse_materials_uvs_bad_indices_and_other_formats(self):
        for extra in ("mtllib a", "vt 1 0", "f 3 2 9", "v inf 0 1", "f 1 1 2", "f 1/1 2/2 3/3"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.src.write_text(OBJ + extra, encoding="utf-8")
                pipeline.geometry(self.src)
        with self.assertRaises(ValueError):
            pipeline.geometry(self.root / "character.blend")

    def test_contract_prevents_reopening_accepted_uvs_and_overwrite(self):
        d = contract.template("Beispiel")
        d.update(inputs="Blatt", protected="Rig")
        path = self.root / "contract.json"
        args = argparse.Namespace(step="unwrap", src=self.src, output=self.output, contract=path)
        with patch.object(pipeline, "unwrap") as unwrap:
            d["tasks"]["uv"]["state"] = "accepted"
            path.write_text(json.dumps(d), encoding="utf-8")
            with self.assertRaises(ValueError):
                pipeline.run(args)
            d["tasks"]["uv"]["state"] = "open"
            path.write_text(json.dumps(d), encoding="utf-8")
            self.output.write_bytes(b"keep")
            with self.assertRaises(ValueError):
                pipeline.run(args)
            self.assertEqual(self.output.read_bytes(), b"keep")
            unwrap.assert_not_called()

    def test_uv_adapter_checks_indices_and_preserves_input(self):
        module = self.root / "index.mjs"
        module.touch()
        with patch.object(pipeline.subprocess, "run") as call:
            for ids in ([0, 0, 1], [1, 0, 5], [0, 1, 2]):
                call.return_value.stdout = json.dumps(dict(indices=ids, uv=[[0, 0], [1, 0], [0, 1]]))
                if ids == [0, 1, 2]:
                    data = pipeline.unwrap(self.src, self.output, "node", module)
                    self.assertEqual(data["triangles"], 1)
                    self.assertIn("f 1/1 2/2 3/3", self.output.read_text())
                else:
                    with self.assertRaises(ValueError):
                        pipeline.unwrap(self.src, self.output, "node", module)
                    self.assertFalse(self.output.exists())
        self.assertEqual(self.src.read_text(), OBJ)

    def test_remesh_runs_in_isolation(self):
        def fake(cmd, **kwargs):
            tmp = Path(kwargs["cwd"])
            self.assertNotEqual(tmp, self.root)
            self.assertEqual(cmd[cmd.index("--target-quads") + 1], "100")
            (tmp / cmd[cmd.index("--output") + 1]).write_text(OBJ)
        with patch.object(pipeline.subprocess, "run", side_effect=fake):
            r = pipeline.remesh(self.src, self.output, Path(sys.executable), 100)
        self.assertEqual(r["faces"], 1)
        self.assertEqual(self.src.read_text(), OBJ)

    def test_variants_require_importer(self):
        args = argparse.Namespace(src=self.src, skills=None, blender=None, meshopt=Path("lib"), output=None)
        with self.assertRaises(ValueError):
            pipeline.verify(args)

    def test_uv_failure_blocks_import(self):
        args = argparse.Namespace(src=self.src, skills=Path("skills"), blender=Path("app"),
                                  meshopt=None, output=None)
        with patch.object(pipeline.check_glb_uv, "decode", return_value=({}, b"")), \
                patch.object(pipeline.check_glb_uv, "inspect", return_value=[dict(collapsed_uv=1)]), \
                patch.object(pipeline, "skill_import") as run, self.assertRaises(ValueError):
            pipeline.verify(args)
        run.assert_not_called()

    def test_compressed_copy_rejected_on_changed_import(self):
        args = argparse.Namespace(src=self.src, skills=Path("skills"), blender=Path("app"),
                                  meshopt=Path("lib"), output=self.root / "variant.glb")
        with patch.object(pipeline.check_glb_uv, "decode", return_value=({}, b"")), \
                patch.object(pipeline.check_glb_uv, "inspect", return_value=[dict(collapsed_uv=0, triangles=1)]), \
                patch.object(pipeline, "skill_import", side_effect=[dict(tris=1), dict(tris=2)]), \
                patch.object(meshopt_glb, "VertexCodec"), patch.object(meshopt_glb, "compress"), \
                self.assertRaises(ValueError):
            pipeline.verify(args)
        self.assertFalse(args.output.exists())

    def test_container_layout_preserves_uncompressed_view(self):
        doc = dict(buffers=[dict(byteLength=4100)], accessors=[],
                   bufferViews=[dict(byteLength=4096, target=34962, byteStride=16),
                                dict(buffer=0, byteLength=4, byteOffset=4096)])
        self.src.write_bytes(bytes(5000))
        out = self.root / "out.glb"
        with patch.object(meshopt_glb, "decode", return_value=(doc, bytes(4096)+b"data")), \
                patch.object(meshopt_glb, "VertexCodec") as codec:
            codec.return_value.pack.return_value = b"abc"
            meshopt_glb.compress(self.src, out, codec.return_value)
        blob = out.read_bytes()
        size, length = struct.unpack_from("<II", blob, 8)
        self.assertEqual(size, len(blob))
        saved = json.loads(blob[20:20+length])
        self.assertEqual(saved["extensionsRequired"], [meshopt_glb.EXT])
        self.assertEqual(saved["buffers"][1]["byteLength"], 4096)
        self.assertEqual(saved["bufferViews"][1]["byteOffset"], 4)
        self.assertEqual(blob[28+length:], b"abc\0data")
