"""Opt-in real Cycles integration test. MAT_BAKER_CHECKOUT points at the pinned checkout."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

BRIDGE = Path(__file__).resolve().parents[1] / "tools" / "mat_baker_bridge.py"
CHECKOUT = os.environ.get("MAT_BAKER_CHECKOUT")
BLENDER = shutil.which(os.environ.get("BLENDER", "blender"))


def triangle():
    """One UV triangle with a 1px embedded red PNG and scalar PBR channels."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))
    data = struct.pack("<15f", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1) + png
    doc = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}], "buffers": [{"byteLength": len(data)}],
        "bufferViews": [{"buffer": 0, "byteOffset": i, "byteLength": size}
                        for i, size in ((0, 36), (36, 24), (60, len(png)))],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
                       "min": [0, 0, 0], "max": [1, 1, 0]},
                      {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"}],
        "images": [{"bufferView": 2, "mimeType": "image/png"}], "textures": [{"source": 0}],
        "materials": [{"name": "../red", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                       "metallicFactor": .5, "roughnessFactor": .75}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
    }
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    data += bytes(-len(data) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, len(meta) + len(data) + 28, len(meta), b"JSON")
            + meta + struct.pack("<I4s", len(data), b"BIN\0") + data)


@unittest.skipUnless(BLENDER and CHECKOUT, "Set MAT_BAKER_CHECKOUT and provide Blender with Cycles")
class MatBakerBridgeTests(unittest.TestCase):
    def test_texture_copy_and_refusal_to_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            src, dst = folder / "test.glb", folder / "maps"
            original = triangle()
            src.write_bytes(original)
            cmd = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code",
                   "1", "--python", BRIDGE, "--", Path(CHECKOUT).resolve(), src, dst]
            result = subprocess.run(cmd, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout[-1500:] + result.stderr[-1500:])
            receipt = (dst / "receipt.json").read_bytes()
            info = json.loads(receipt)
            self.assertTrue(info["ok"])
            self.assertEqual(info["source_sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual([job["triangles"] for job in info["jobs"]], [1])
            channels = info["jobs"][0]["channels"]
            self.assertEqual(set(channels), {"basecolor", "metallic", "roughness", "orm"})
            for item in channels.values():
                path = (dst / item["file"]).resolve()
                self.assertTrue(path.is_relative_to(dst))
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
            self.assertNotEqual(subprocess.run(cmd, capture_output=True, timeout=90).returncode, 0)
            self.assertEqual((dst / "receipt.json").read_bytes(), receipt)
            self.assertEqual(src.read_bytes(), original)
            self.assertEqual(set(folder.iterdir()), {src, dst})
