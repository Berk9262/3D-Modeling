import contextlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import figur_pruefung
import material_quality
import rig_quality
import uv_quality

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None

COLOR = (90, 120, 70)
# Rumpf und zwei Beine: Mitte, Größe, Unterteilung
BOXES = (((0, .55, 0), (.4, .3, .6), (6, 5, 8)), ((.12, .22, 0), (.12, .44, .12), (3, 14, 3)),
         ((-.12, .22, 0), (.12, .44, .12), (3, 14, 3)))
JOINTS = (("Wurzel", None, (0, 0, 0)), ("Rumpf", 0, (0, .55, 0)), ("Fuss_L", 0, (.12, .05, 0)),
          ("Fuss_R", 0, (-.12, .05, 0)))


class Builder:
    """Kleiner GLB-Schreiber für die Tests."""

    def __init__(self):
        self.doc = {"asset": {"version": "2.0"}, "bufferViews": [], "accessors": []}
        self.data = bytearray()

    def view(self, raw, **extra):
        self.data.extend(b"\0"*(-len(self.data) % 4))
        self.doc["bufferViews"].append(dict(buffer=0, byteOffset=len(self.data), byteLength=len(raw), **extra))
        self.data.extend(raw)
        return len(self.doc["bufferViews"])-1

    def array(self, values, kind="<f4", component=5126, **extra):
        values = np.asarray(values, kind)
        shape = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[values.reshape(len(values), -1).shape[1]]
        self.doc["accessors"].append(dict(bufferView=self.view(values.tobytes()), componentType=component,
                                          count=len(values), type=shape, **extra))
        return len(self.doc["accessors"])-1

    def save(self, path):
        self.data.extend(b"\0"*(-len(self.data) % 4))
        self.doc["buffers"] = [{"byteLength": len(self.data)}]
        head = json.dumps(self.doc).encode()
        head += b" "*(-len(head) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28+len(head)+len(self.data))
                         + struct.pack("<I4s", len(head), b"JSON")+head
                         + struct.pack("<I4s", len(self.data), b"BIN\0")+self.data)


def png(color, noise=10, size=256):
    pixels = np.random.default_rng(3).normal(0, noise, (size, size, 1))+np.array(color, float)
    target = io.BytesIO()
    Image.fromarray(pixels.clip(0, 255).astype(np.uint8)).save(target, "PNG")
    return target.getvalue()


def geometry():
    """Geschlossene Quader. Jede Seite ist eine UV-Insel gleicher Dichte mit Rand."""
    faces = []
    for number, (center, size, cuts) in enumerate(BOXES):
        for axis in range(3):
            u, v = (axis+1) % 3, (axis+2) % 3
            for side in (-1, 1):
                a, b = np.meshgrid(np.linspace(0, 1, cuts[u]+1), np.linspace(0, 1, cuts[v]+1), indexing="ij")
                p = np.zeros((a.size, 3))
                p[:, axis], p[:, u], p[:, v] = side/2, a.ravel()-.5, b.ravel()-.5
                i = np.arange(a.size).reshape(a.shape)
                quad = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
                tri = np.concatenate([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])
                faces.append(dict(box=number, pos=p*size+center, tri=tri if side > 0 else tri[:, ::-1],
                                  flat=np.stack([a.ravel()*size[u], b.ravel()*size[v]], 1)))
    # Einfache Regalpackung. Der Maßstab sinkt, bis alles in die Kachel passt.
    order, pad, scale = sorted(faces, key=lambda f: -f["flat"][:, 1].max()), .012, 1.0
    while True:
        x, y, row = pad, pad, 0
        for face in order:
            w, h = face["flat"].max(axis=0)*scale
            if x+w+pad > 1:
                x, y, row = pad, y+row+pad, 0
            face["uv"] = face["flat"]*scale+(x, y)
            x, row = x+w+pad, max(row, h)
        if y+row+pad <= 1:
            return faces
        scale *= .97


def walk(steps=24, slide=False):
    """Laufzyklus am Ort. In der Standphase zieht der Fuß gleichmäßig nach hinten."""
    phase = np.arange(steps+1)/steps
    tracks = []
    for shift in (0, .5):
        q = (phase+shift) % 1
        s = np.where(q <= .5, 0, (q-.5)/.5)
        stand = q/.5
        if slide:
            stand = stand+.3*np.sin(2*np.pi*stand)
        z = np.where(q <= .5, .1-.2*stand, -.1+.2*(s-np.sin(2*np.pi*s)/(2*np.pi)))
        tracks.append(np.stack([np.zeros_like(z), .03*np.sin(np.pi*s)**2, z], axis=1))
    return phase, tracks


def half(path, copies, fold=False):
    """Halbe Kuppel mit Kopien wie aus dem Mirror-Modifier. An der Mittellinie sind Position und UV gleich."""
    a, b = (g.ravel() for g in np.meshgrid(np.linspace(0, 1, 13), np.linspace(0, 1, 13), indexing="ij"))
    i = np.arange(len(a)).reshape(13, 13)
    quad = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
    tri = np.concatenate([quad[:, [0, 1, 2]], quad[:, [0, 2, 3]]])
    u = np.where(fold & (a > .8), 1.6-a, a)
    make = Builder()
    make.doc.update(images=[{"mimeType": "image/png", "bufferView": make.view(png(COLOR))}], textures=[{"source": 0}],
                    materials=[{"name": "Fell", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}])
    pos = [np.stack([side*a, b, .3*np.cos(a)*np.cos(b)], 1) for side in copies]
    faces = [(tri if side > 0 else tri[:, ::-1])+n*len(a) for n, side in enumerate(copies)]
    make.doc.update(nodes=[{"mesh": 0}], scenes=[{"nodes": [0]}], meshes=[{"name": "Kuppel", "primitives": [dict(
        material=0, indices=make.array(np.concatenate(faces).ravel(), "<u2", 5123), attributes=dict(
            POSITION=make.array(np.concatenate(pos)),
            TEXCOORD_0=make.array(np.tile(np.stack([u, b], 1)*.9+.05, (len(copies), 1)))))]}])
    make.save(path)


def colored(path, *patches):
    """Quadratische Flächen mit eigenem Material: Name, sRGB-Farbe, Kantenlänge."""
    make = Builder()
    make.doc.update(materials=[], meshes=[], nodes=[])
    for number, (name, color, size) in enumerate(patches):
        rgb = material_quality.to_linear(color).tolist()
        make.doc["materials"].append(
            {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*rgb, 1], "metallicFactor": 0}})
        pos = np.array([(0, 0, number), (1, 0, number), (1, 1, number), (0, 1, number)])*(size, size, 1)
        make.doc["meshes"].append({"name": name, "primitives": [dict(
            material=number, attributes=dict(POSITION=make.array(pos)),
            indices=make.array([0, 1, 2, 0, 2, 3], "u1", 5121))]})
        make.doc["nodes"].append({"mesh": number})
    make.doc["scenes"] = [{"nodes": list(range(len(patches)))}]
    make.save(path)


def figure(path, uv=None, weights=None, color=COLOR, material=None, clip=None, name="Laufen", slide=False,
           normal=None, noise=10):
    """Schreibt die Testfigur. Die Funktionen uv, weights und clip bauen gezielt Fehler ein."""
    make, faces = Builder(), geometry()
    pbr = {"metallicFactor": 0, "roughnessFactor": .8}
    if color is not None:
        pbr["baseColorTexture"] = {"index": 0}
        make.doc.update(images=[{"name": "farbe", "mimeType": "image/png", "bufferView": make.view(png(color, noise))}],
                        textures=[{"source": 0}])
    entry = {"name": "Lack", "pbrMetallicRoughness": pbr}
    if normal:
        make.doc["images"].append({"name": "normale", "mimeType": "image/png", "bufferView": make.view(png(normal))})
        make.doc["textures"].append({"source": 1})
        entry["normalTexture"] = {"index": 1}
    entry.update(material or {})
    make.doc["materials"] = [entry]
    if uv:
        uv(faces)
    primitives = []
    for number in range(len(BOXES)):
        parts = [f for f in faces if f["box"] == number]
        starts = np.cumsum([0]+[len(f["pos"]) for f in parts])
        pos = np.concatenate([f["pos"] for f in parts])
        loads = np.zeros((len(pos), 4))
        loads[:, 0] = 1
        if number:
            loads[:, 1] = np.clip((.36-pos[:, 1])/.3, 0, 1)
            loads[:, 0] -= loads[:, 1]
        joints = np.tile([1, 1+number if number else 0, 0, 0], (len(pos), 1))
        if weights:
            loads = weights(number, pos, loads)
        primitives.append(dict(material=0, attributes=dict(
            POSITION=make.array(pos), TEXCOORD_0=make.array(np.concatenate([f["uv"] for f in parts])),
            JOINTS_0=make.array(joints, "u1", 5121), WEIGHTS_0=make.array(loads)),
            indices=make.array(np.concatenate([f["tri"]+s for f, s in zip(parts, starts)]).ravel(), "<u2", 5123)))
    make.doc["meshes"] = [{"name": "Tier", "primitives": primitives}]
    inverse = np.tile(np.eye(4), (4, 1, 1))
    nodes = []
    for i, (joint, parent, head) in enumerate(JOINTS):
        inverse[i, 3, :3] = [-v for v in head]  # spaltenweise abgelegt
        nodes.append({"name": joint, "translation": list(head)})
        if parent is not None:
            nodes[parent].setdefault("children", []).append(i)
    make.doc.update(nodes=[*nodes, {"name": "Tier", "mesh": 0, "skin": 0}], scene=0, scenes=[{"nodes": [0, 4]}],
                    skins=[{"joints": [0, 1, 2, 3], "inverseBindMatrices": make.array(inverse.reshape(4, 16))}])
    times, tracks = walk(slide=slide)
    moves = {("Fuss_L", "translation"): np.array(JOINTS[2][2])+tracks[0],
             ("Fuss_R", "translation"): np.array(JOINTS[3][2])+tracks[1]}
    if clip:
        times, moves = clip(times, moves)
    index, names = make.array(times), [j[0] for j in JOINTS]
    make.doc["accessors"][index].update(min=[float(min(times))], max=[float(max(times))])
    make.doc["animations"] = [dict(
        name=name, samplers=[dict(input=index, output=make.array(v)) for v in moves.values()],
        channels=[dict(sampler=i, target=dict(node=names.index(j), path=p)) for i, (j, p) in enumerate(moves)])]
    make.save(path)


@unittest.skipIf(np is None, "NumPy und Pillow für die Figurprüfung installieren")
class FigureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.glb = self.base/"figur.glb"

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = figur_pruefung.main([str(self.glb), "--report", str(self.base/"r.json"), *map(str, args)])
        self.output = out.getvalue()+err.getvalue()
        if code == 2:
            return code, None
        report = json.loads((self.base/"r.json").read_text(encoding="utf-8"))
        self.levels = {}
        for item in report["findings"]:
            self.levels.setdefault(item["code"], []).append(item["level"])
        self.assertEqual(code, int("problem" in sum(self.levels.values(), [])))
        return code, report

    def assert_problem(self, code, *args):
        self.assertEqual(self.run_tool(*args)[0], 1, self.output)
        self.assertIn("problem", self.levels.get(code, []), self.output)

    def test_good_figure_passes_with_palette_and_image(self):
        figure(self.glb)
        palette = self.base/"palette.json"
        palette.write_text(json.dumps({"materials": {"Lack": {"rgb": COLOR}}}), encoding="utf-8")
        code, report = self.run_tool("--palette", palette, "--uv-image", self.base/"uv.png")
        self.assertEqual((code, report["counts"]["hinweis"]), (0, 0), self.output)
        self.assertEqual(report["limits"]["uv_overlap"], list(uv_quality.LIMITS["uv_overlap"]))
        uv, clip = report["uv"][0], report["rig"]["clips"][0]
        self.assertEqual((uv["islands"], uv["overlap"], uv["texture_size"]), (18, 0, [256, 256]))
        self.assertAlmostEqual(uv["stretch_p95"], 1, places=2)
        self.assertLess(report["material"]["palette"][0]["delta_e"], 1)
        self.assertEqual(report["rig"]["feet"], ["Fuss_L", "Fuss_R"])
        self.assertAlmostEqual(clip["travel"]["speed_m_s"], .4, places=2)
        self.assertLess(clip["feet"]["Fuss_L"]["slide_mm"], 1)
        with Image.open(self.base/"uv.png") as picture:
            self.assertGreater(picture.width, 600)
        self.assertIn("Kein Grenzwert für Probleme überschritten", self.output)

    def test_overlap_stack_stretch_collapse_and_outside(self):
        def overlap(faces):
            faces[1]["uv"] = faces[0]["uv"]+(.05, .03)
        figure(self.glb, uv=overlap)
        self.assert_problem("uv_overlap", "--only", "uv")

        def stack(faces):
            for left, right in zip(faces[6:12], faces[12:]):
                right["uv"] = left["uv"]
        figure(self.glb, uv=stack)
        self.assert_problem("uv_stacked", "--only", "uv")
        self.assertNotIn("uv_overlap", self.levels)
        self.run_tool("--only", "uv", "--stacked-ok")
        self.assertEqual(self.levels["uv_stacked"], ["info"])

        def squeeze(faces):
            for face in faces[:6]:
                face["uv"] = (face["uv"]-face["uv"][0])*(.1, 1)+face["uv"][0]
        figure(self.glb, uv=squeeze)
        self.assert_problem("uv_stretch_p95", "--only", "uv")

        def crush(faces):
            faces[2]["uv"] = np.full_like(faces[2]["uv"], .5)
        figure(self.glb, uv=crush)
        self.assert_problem("uv_collapsed", "--only", "uv")

        def outside(faces):
            faces[4]["uv"] = faces[4]["uv"]+(3, 0)
        figure(self.glb, uv=outside)
        self.assert_problem("uv_outside", "--only", "uv")
        self.assertNotIn("uv_overlap", self.levels)
        self.run_tool("--only", "uv", "--tiled", "Lack")
        self.assertEqual(self.levels["uv_outside"], ["info"])

    def test_mirrored_half_is_a_stack(self):
        half(self.glb, (1, -1))
        code, report = self.run_tool("--only", "uv", "--uv-image", self.base/"uv.png")
        self.assertEqual((code, self.levels), (1, {"uv_stacked": ["problem"]}), self.output)
        self.assertEqual((report["uv"][0]["islands"], report["uv"][0]["overlap"], report["uv"][0]["folded"]), (2, 0, 0))
        with Image.open(self.base/"uv.png") as picture:
            pixels = np.asarray(picture.convert("RGB")).reshape(-1, 3)
        self.assertGreater((np.abs(pixels-(40, 175, 95.)).max(axis=1) < 3).mean(), .1)
        self.assertEqual(self.run_tool("--only", "uv", "--stacked-ok")[0], 0, self.output)
        self.assertEqual(self.levels["uv_stacked"], ["info"])

        # Eine echte Faltung bleibt ein Fehler, einzeln und in beiden Hälften.
        half(self.glb, (1,), fold=True)
        self.assert_problem("uv_folded", "--only", "uv", "--stacked-ok")
        half(self.glb, (1, -1), fold=True)
        self.assert_problem("uv_folded", "--only", "uv", "--stacked-ok")
        self.assertEqual(self.levels["uv_stacked"], ["info"])

    def test_density_and_gap(self):
        def shrink(faces):
            for face in faces[6:]:
                face["uv"] = (face["uv"]-face["uv"][0])*.2+face["uv"][0]
        figure(self.glb, uv=shrink)
        self.assert_problem("uv_density_spread", "--only", "uv")

        def touch(faces):
            shift = faces[0]["uv"].max(axis=0)[0]-faces[1]["uv"].min(axis=0)[0]+.0005
            faces[1]["uv"] = faces[1]["uv"]+(shift, faces[0]["uv"].min(axis=0)[1]-faces[1]["uv"].min(axis=0)[1])
            for face in faces[2:]:
                face["uv"] = face["uv"]*.3+(.02, .65)
        figure(self.glb, uv=touch)
        self.assert_problem("uv_gap", "--only", "uv")

    def test_materials(self):
        palette = self.base/"palette.json"
        entries = {"Lack": {"rgb": COLOR}, "Stoff": {"rgb": [200, 190, 170]}}
        palette.write_text(json.dumps({"materials": entries}), encoding="utf-8")
        figure(self.glb, color=(160, 60, 60))
        self.assert_problem("mat_palette", "--only", "material", "--palette", palette)
        self.assertIn("mat_single", self.levels)
        report = json.loads((self.base/"r.json").read_text(encoding="utf-8"))
        self.assertGreater(report["material"]["palette"][0]["delta_e"], 30)
        self.assertEqual(report["material"]["palette"][1]["materials"], [])

        figure(self.glb, color=None, material={"pbrMetallicRoughness": {"baseColorFactor": [.8, .8, .8, 1]}})
        self.assert_problem("mat_default", "--only", "material")
        self.assertEqual(self.levels["mat_metallic"], ["hinweis"])  # Fehlender Wert bedeutet in glTF 1.

        figure(self.glb, normal=(120, 100, 60))
        self.assert_problem("mat_normal", "--only", "material")
        figure(self.glb, normal=(128, 128, 255), color=(0, 0, 0), noise=0)
        self.assert_problem("mat_uniform", "--only", "material")
        self.assertNotIn("mat_normal", self.levels)

    def test_duplicate_and_unmeasured_materials(self):
        palette = self.base/"palette.json"
        write = lambda **entries: palette.write_text(json.dumps({"materials": entries}), encoding="utf-8")
        write(Fell=dict(rgb=COLOR))
        colored(self.glb, ("Fell", COLOR, 1), ("Fell.001", (230, 20, 220), .4), ("Horn", (20, 160, 170), .4))
        self.assert_problem("mat_palette", "--only", "material", "--palette", palette)
        self.assertIn("Fell.001", self.output)
        self.assertEqual(self.levels["mat_unmeasured"], ["hinweis"])
        colored(self.glb, ("Fell", COLOR, 1), ("Fell.001", COLOR, .4), ("Fell_Bauch", (20, 160, 170), .4))
        write(Fell=dict(rgb=COLOR), Fell_Bauch=dict(rgb=[20, 160, 170]))
        code, report = self.run_tool("--only", "material", "--palette", palette)
        self.assertEqual([c["materials"] for c in report["material"]["palette"]], [["Fell", "Fell.001"], ["Fell_Bauch"]])
        self.assertEqual((code, self.levels["mat_palette"]), (0, ["gut", "gut"]))
        self.assertNotIn("mat_unmeasured", self.levels)

    def test_small_parts_need_an_explicit_share(self):
        palette = self.base/"palette.json"
        entries = {"Fell": {"rgb": COLOR}, "Auge": {"rgb": [20, 160, 170]}}
        colored(self.glb, ("Fell", COLOR, 1), ("Auge", (20, 160, 170), .1))
        palette.write_text(json.dumps({"materials": entries}), encoding="utf-8")
        self.assertEqual(self.run_tool("--only", "material", "--palette", palette)[0], 0, self.output)
        self.assertEqual(sorted(self.levels["mat_palette"]), ["gut", "info"])
        entries["Auge"]["min_share"] = .02
        palette.write_text(json.dumps({"materials": entries}), encoding="utf-8")
        self.assert_problem("mat_palette", "--only", "material", "--palette", palette)
        self.assertIn("min_share", self.output)
        # Ohne passenden Namen bleibt eine kleine Fundstelle ein Hinweis, eine fehlende Farbe ein Problem.
        for color, level in (((20, 160, 170), "hinweis"), ((220, 20, 20), "problem")):
            palette.write_text(json.dumps({"materials": {"Stein": {"rgb": color}}}), encoding="utf-8")
            self.run_tool("--only", "material", "--palette", palette)
            self.assertEqual(self.levels["mat_palette"], [level], self.output)

    def test_weights(self):
        def missing(number, pos, loads):
            if number == 1:
                loads[pos[:, 1] < .05] = 0
            return loads
        figure(self.glb, weights=missing)
        self.assert_problem("rig_unweighted", "--only", "rig")
        figure(self.glb, weights=lambda number, pos, loads: loads*.8)
        self.assert_problem("rig_weight_sum", "--only", "rig")

        def hard(number, pos, loads):
            if number:
                loads[:, 1] = pos[:, 1] < .2
                loads[:, 0] = 1-loads[:, 1]
            return loads
        figure(self.glb, weights=hard)
        _, report = self.run_tool("--only", "rig")
        self.assertIn(self.levels["stress_stretch"][0], ("hinweis", "problem"))
        self.assertIn(report["rig"]["stress"][0]["mesh"], ("Tier[1]", "Tier[2]"))
        self.assertGreater(report["rig"]["stress"][0]["stretch_p95"], 2)

    def test_moving_joint_without_skin(self):
        def on_body(*legs):
            def change(number, pos, loads):
                if number in legs:
                    loads[:] = (1, 0, 0, 0)
                return loads
            return change
        figure(self.glb, weights=on_body(1, 2))
        self.assert_problem("rig_follow", "--only", "rig")
        self.assertNotIn("foot_none", self.levels)
        self.assertNotIn("clip_ok", self.levels)
        self.assert_problem("foot_empty", "--only", "rig", "--feet", "Fuss_L", "Fuss_R")
        figure(self.glb, weights=on_body(2))
        self.assert_problem("rig_follow", "--only", "rig")
        _, report = self.run_tool("--only", "rig")
        self.assertEqual([f["where"] for f in report["findings"] if f["code"] == "rig_follow"], ["Fuss_R"])
        self.assertEqual(report["rig"]["feet"], ["Fuss_L"])

        # Ein leeres Gelenk, das sich nicht selbst bewegt, bleibt ohne Problem.
        def still(times, moves):
            return times, {("Rumpf", "translation"): np.stack([0*times, .55+.03*np.sin(np.pi*times), 0*times], 1)}
        figure(self.glb, weights=on_body(1, 2), clip=still, name="Angriff")
        self.assertEqual(self.run_tool("--only", "rig")[0], 0, self.output)
        self.assertEqual(self.levels["foot_empty"], ["hinweis"])
        self.assertNotIn("rig_follow", self.levels)
        # Beine mit Punkten, aber ohne Bewegung.
        figure(self.glb, clip=still)
        self.assert_problem("foot_move", "--only", "rig")

    def test_single_wrong_point_is_found(self):
        def stray(number, pos, loads):
            if number == 1:
                loads[np.linalg.norm(pos-pos[(pos[:, 1] > .35) & (pos[:, 1] < .43)][0], axis=1) < 1e-6] = (0, 1, 0, 0)
            return loads

        def swing(times, moves):
            z = .25*np.sin(np.pi*times)
            return times, {("Fuss_L", "translation"): np.array(JOINTS[2][2])+np.stack([0*z, 0*z, z], 1)}
        boxes = BOXES[:1]+tuple((c, s, tuple(4*n for n in cuts)) for c, s, cuts in BOXES[1:])
        with mock.patch(f"{__name__}.BOXES", boxes):
            figure(self.glb, clip=swing, name="Angriff")
            code, report = self.run_tool("--only", "rig")
            self.assertEqual((code, report["counts"]["hinweis"]), (0, 0), self.output)
            figure(self.glb, clip=swing, name="Angriff", weights=stray)
            self.assert_problem("deform_spike", "--only", "rig")
        self.assertEqual(self.levels["stress_spike"], ["problem"])
        clip = json.loads((self.base/"r.json").read_text(encoding="utf-8"))["rig"]["clips"][0]
        self.assertEqual((clip["spike_points"], clip["spike_bones"]), (1, ["Fuss_L", "Rumpf"]))
        self.assertLess(clip["stretch_p999"], 3)  # Das Perzentil allein übersieht den Punkt.

    def test_clips(self):
        def open_loop(times, moves):
            moves["Fuss_L", "translation"][-1] += (0, 0, .15)
            return times, moves
        figure(self.glb, clip=open_loop)
        self.assert_problem("clip_loop", "--only", "rig")
        figure(self.glb, clip=open_loop, name="Angriff")
        self.run_tool("--only", "rig")
        self.assertNotIn("clip_loop", self.levels)
        self.assert_problem("clip_loop", "--only", "rig", "--loop", "Angriff")

        figure(self.glb, clip=lambda t, m: (t[:-1], {k: v[:-1] for k, v in m.items()}))
        _, report = self.run_tool("--only", "rig")
        self.assertTrue(report["rig"]["clips"][0]["loop_one_frame"])
        self.assertEqual(self.levels["clip_loop"], ["hinweis"])

        figure(self.glb, clip=lambda t, m: (t+1/24, m))
        self.assert_problem("clip_start", "--only", "rig")
        figure(self.glb, clip=lambda t, m: (t, {k: np.tile(v[:1], (len(v), 1)) for k, v in m.items()}))
        self.run_tool("--only", "rig")
        self.assertEqual(self.levels["clip_dead"], ["hinweis"])

        def bounce(times, moves):
            moves["Rumpf", "translation"] = np.stack([0*times, .55+.1*np.sin(np.pi*times), 0*times], axis=1)
            return times, moves
        figure(self.glb, clip=bounce)
        self.assert_problem("clip_seam", "--only", "rig")

        def twist(times, moves):
            half = np.pi*np.sin(np.pi*times)/2
            moves["Fuss_L", "rotation"] = np.stack([0*half, np.sin(half), 0*half, np.cos(half)], axis=1)
            return times, moves
        figure(self.glb, clip=twist, name="Drehen")
        self.assert_problem("deform_volume", "--only", "rig")

    def test_feet(self):
        figure(self.glb, slide=True)
        self.assert_problem("foot_slide", "--only", "rig")
        figure(self.glb)
        self.assert_problem("foot_slide", "--only", "rig", "--speed", "1.2")
        code, report = self.run_tool("--only", "rig", "--feet", "Fuss_R", "--speed", ".4")
        self.assertEqual((code, report["rig"]["feet"]), (0, ["Fuss_R"]))
        self.assert_problem("foot_sink", "--only", "rig", "--ground", ".05")
        self.assertEqual(self.run_tool("--only", "rig", "--feet", "Pfote")[0], 2)
        self.assertIn("Fuss_L", self.output)

    def test_speed_per_clip_and_direction(self):
        def attack(times, moves):
            half = .1*np.sin(np.pi*times)
            return times, {("Rumpf", "rotation"): np.stack([0*half, np.sin(half), 0*half, np.cos(half)], axis=1)}
        figure(self.glb, clip=attack, name="Angriff")
        self.assertEqual(self.run_tool("--only", "rig", "--speed", ".4")[0], 0, self.output)
        self.assertEqual(self.levels["speed_unused"], ["hinweis"])
        self.assert_problem("foot_slide", "--only", "rig", "--speed", "Angriff=0.4")
        figure(self.glb)
        self.assertEqual(self.run_tool("--only", "rig", "--speed", "Laufen=0,4")[0], 0, self.output)
        self.assert_problem("foot_slide", "--only", "rig", "--speed", ".4", "Laufen=1.2")
        for bad in (["Gehen=1"], ["x="], ["schnell"], [".4", ".5"], ["nan"]):
            self.assertEqual(self.run_tool("--only", "rig", "--speed", *bad)[0], 2, bad)

        def travel(speed):
            def change(times, moves):
                moves["Wurzel", "translation"] = np.stack([0*times, 0*times, speed*times], axis=1)
                return times, moves
            return change
        figure(self.glb, clip=travel(.4))
        for option in ((), ("--speed", ".4")):
            self.assertEqual(self.run_tool("--only", "rig", *option)[0], 0, self.output)
        self.assert_problem("clip_pace", "--only", "rig", "--speed", ".8")
        figure(self.glb, clip=travel(1))
        self.assert_problem("foot_slide", "--only", "rig")

        backwards = lambda times, moves: (times, {k: v[::-1] for k, v in moves.items()})
        figure(self.glb, clip=backwards)
        self.assert_problem("foot_backwards", "--only", "rig")
        figure(self.glb, clip=backwards, name="Laufen_rueckwaerts")
        self.assertEqual(self.run_tool("--only", "rig")[0], 0, self.output)

    def test_limits_and_invalid_input(self):
        figure(self.glb)
        limits = self.base/"grenzen.json"
        limits.write_text('{"uv_coverage": [0.99, 0.98]}', encoding="utf-8")
        before = dict(uv_quality.LIMITS)
        self.assert_problem("uv_coverage", "--limits", limits)
        self.assertEqual(uv_quality.LIMITS, before)
        # Ohne zweiten Wert bleibt es überall beim Hinweis.
        limits.write_text(json.dumps({n: [0.0001, None] for n in ("rig_follow", "deform_spike", "clip_pace",
                                                                  "foot_backwards")}), encoding="utf-8")
        self.assertNotEqual(self.run_tool("--only", "rig", "--limits", limits)[0], 2, self.output)
        for text in ('{"unbekannt": [1, 2]}', '{"uv_gap": 3}', "[]", "{", '{"foot_move": [0.1, null]}',
                     '{"uv_coverage": [0.2, 0.4]}', '{"uv_overlap": [0.2, 0.1]}'):
            limits.write_text(text, encoding="utf-8")
            self.assertEqual(self.run_tool("--limits", limits)[0], 2)
        palette = self.base/"palette.json"
        for data in ({}, {"materials": {"A": {"rgb": [1, 2]}}}, {"materials": {"A": {"rgb": [1, 2, 300]}}}):
            palette.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(self.run_tool("--palette", palette)[0], 2)
        raw = self.glb.read_bytes()
        for broken in (b"", raw[:200], b"glTF"+raw[8:], raw[:-8]):
            self.glb.write_bytes(broken)
            self.assertEqual(self.run_tool()[0], 2)
        self.glb.unlink()
        self.assertEqual(self.run_tool()[0], 2)

    def test_strided_normalised_static_mesh(self):
        """Verschachtelte Puffer und normalisierte Ganzzahlen, ohne Skin und Textur."""
        make = Builder()
        rows = np.zeros(4, dtype=[("pos", "<f4", 3), ("uv", "<u2", 2), ("color", "u1", 4)])
        rows["pos"] = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        rows["uv"] = [(0, 65535), (65535, 65535), (65535, 0), (0, 0)]
        rows["color"] = 255
        view = make.view(rows.tobytes(), byteStride=rows.dtype.itemsize)
        make.doc["accessors"] = [
            dict(bufferView=view, componentType=5126, count=4, type="VEC3"),
            dict(bufferView=view, byteOffset=12, componentType=5123, normalized=True, count=4, type="VEC2"),
            dict(bufferView=view, byteOffset=16, componentType=5121, normalized=True, count=4, type="VEC4")]
        make.doc.update(meshes=[dict(name="Tafel", primitives=[dict(
            attributes=dict(POSITION=0, TEXCOORD_0=1, COLOR_0=2), indices=make.array([0, 1, 2, 3], "u1", 5121),
            mode=6)])], nodes=[dict(mesh=0, scale=[2, 2, 2])], scenes=[dict(nodes=[0])])
        make.save(self.glb)
        code, report = self.run_tool()
        self.assertEqual(code, 1)
        self.assertEqual(self.levels["mat_missing"], ["problem"])
        self.assertEqual(report["uv"][0]["density_px_per_m"], 1024)  # 2048 px auf 2 m
        self.assertAlmostEqual(report["uv"][0]["coverage"], 1)
        self.assertEqual(report["rig"]["height_m"], 2)

    def test_limits_are_documented(self):
        text = (ROOT/"docs/figurpruefung.md").read_text(encoding="utf-8")
        for module in (uv_quality, material_quality, rig_quality):
            for name in module.LIMITS:
                self.assertIn(f"`{name}`", text)


@unittest.skipIf(np is None, "NumPy und Pillow für die Farbmessung installieren")
class PaletteTests(unittest.TestCase):
    def test_reference_pairs(self):
        # Veröffentlichte Prüfwerte von Sharma, Wu und Dalal für CIEDE2000.
        for a, b, expected in (((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
                               ((50, 2.49, -.001), (50, -2.49, .0011), 7.2195),
                               ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644)):
            self.assertAlmostEqual(float(material_quality.ciede2000(a, b)), expected, places=4)

    def test_measure_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            sheet = np.full((60, 120, 3), 230, np.uint8)
            sheet[10:50, 10:50] = COLOR
            sheet[10:50, 60:100] = (20, 160, 170)
            source, target = Path(folder)/"blatt.png", Path(folder)/"neu/palette.json"
            Image.fromarray(sheet).save(source)
            command = ["palette", str(source), "--out", str(target), "--box", "Lack", "12", "12", "40", "40",
                       "--box", "Papier", "102", "5", "118", "50"]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(material_quality.main(command), 0)
            self.assertIn("Blattrand", out.getvalue().splitlines()[1])
            self.assertNotIn("Blattrand", out.getvalue().splitlines()[0])
            palette = material_quality.check_palette(json.loads(target.read_text(encoding="utf-8")))
            self.assertEqual(palette["Lack"]["rgb"], list(COLOR))
            self.assertFalse(palette["Lack"]["strict"])

            # Eigene Werte überstehen eine neue Messung.
            data = json.loads(target.read_text(encoding="utf-8"))
            data["materials"]["Lack"].update(max_delta_e=7, min_share=.3, rgb=[1, 2, 3])
            target.write_text(json.dumps(data), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                material_quality.main(command[:-6])
            self.assertIn("Papier", out.getvalue())  # Name ohne Kasten wird genannt.
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["materials"],
                             {"Lack": dict(rgb=list(COLOR), max_delta_e=7, min_share=.3)})
            target.write_text("{}", encoding="utf-8")
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                material_quality.main(command)
            self.assertEqual(target.read_text(encoding="utf-8"), "{}")
            for box in (("0", "0", "2", "2"), ("0", "0", "500", "20"), ("a", "0", "20", "20")):
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    material_quality.main(["palette", str(source), "--box", "X", *box])


if __name__ == "__main__":
    unittest.main()
