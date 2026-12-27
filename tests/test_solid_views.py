import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import silhouette_probe as probe
import solid_views as solid

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")

# Vorn liegt bei -Y. Nur auf der linken Körperseite (+X) steht ein Horn.
MODEL = """
import sys
import bpy
from mathutils import Matrix
folder = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
parts = dict(Rumpf=((0, 0, .6), (.35, .7, .3)), Kopf=((0, -.9, .8), (.22, .28, .2)),
             Horn=((.15, -.85, 1.2), (.05, .05, .25)), Schwanz=((0, 1.1, .5), (.08, .5, .08)),
             Bein=((-.2, .3, .15), (.1, .1, .15)))
image = bpy.data.images.new("Karte", 4, 4)
image.pixels = [0, 1, 0, 1]*16
image.pack()
for name, (place, size) in parts.items():
    bpy.ops.mesh.primitive_cube_add(size=2, location=place)
    obj = bpy.context.object
    obj.name = name
    obj.data.transform(Matrix.Diagonal((*size, 1)))
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (1, 0, 0, 1)
    if name == "Kopf":
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    obj.data.materials.append(material)
bpy.ops.object.armature_add(location=(0, -.6, .8))
rig = bpy.context.object
head = bpy.data.objects["Kopf"]
group = head.vertex_groups.new(name=rig.data.bones[0].name)
group.add(range(8), 1, "REPLACE")
head.modifiers.new("Rig", "ARMATURE").object = rig
bone = rig.pose.bones[0]
for frame, height in ((1, 0), (11, 1)):
    bone.location = (0, height, 0)  # Knochen steht senkrecht
    bone.keyframe_insert("location", frame=frame)
rig.animation_data.action.name = "Strecken"
bpy.ops.export_scene.gltf(filepath=folder + "/tier.glb", export_animations=False)
bpy.ops.mesh.primitive_cube_add(size=9)
bpy.context.object.name = "Boden"
bpy.context.object.hide_render = True
bpy.context.scene.frame_set(11)
bpy.ops.wm.save_as_mainfile(filepath=folder + "/tier.blend")
"""

# Eine Reihe Würfel, je Würfel ein Materialaufbau. In der Front stehen sie von links nach rechts.
COLORS = """
import sys
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
RED, GREEN, BLUE = (1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1)

def nodes(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    return material, tree, next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), \\
        next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")

def mix(name, first, color):
    material, tree, shader, out = nodes(name)
    shader.inputs["Base Color"].default_value = color
    node, other = tree.nodes.new("ShaderNodeMixShader"), tree.nodes.new(first)
    node.inputs[0].default_value = 1
    tree.links.new(other.outputs[0], node.inputs[1])
    tree.links.new(shader.outputs[0], node.inputs[2])
    tree.links.new(node.outputs[0], out.inputs[0])
    return material

def group(name, tree, color=None):
    material, outer, shader, out = nodes(name)
    node = outer.nodes.new("ShaderNodeGroup")
    node.node_tree = tree
    if color:
        node.inputs["Ton"].default_value = color
    outer.links.new(node.outputs[0], out.inputs[0])
    return material

def haut(name, exposed):
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    tree.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    shader, out = tree.nodes.new("ShaderNodeBsdfPrincipled"), tree.nodes.new("NodeGroupOutput")
    tree.links.new(shader.outputs[0], out.inputs[0])
    if exposed:
        tree.interface.new_socket("Ton", in_out="INPUT", socket_type="NodeSocketColor")
        tree.links.new(tree.nodes.new("NodeGroupInput").outputs["Ton"], shader.inputs["Base Color"])
    return tree, shader

image = bpy.data.images.new("Karte", 4, 4)
image.pixels = [0, 0, 1, 1]*16
image.pack()
fest, shader = haut("Fest", False)
shader.inputs["Base Color"].default_value = RED
bild, shader = haut("Bild", False)
texture = bild.nodes.new("ShaderNodeTexImage")
texture.image = image
bild.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
offen, shader = haut("Offen", True)
leer = nodes("Leer")
leer[1].links.clear()
materials = [mix("Alpha", "ShaderNodeBsdfTransparent", GREEN), group("GruppeFest", fest), group("GruppeBild", bild),
             group("GruppeRot", offen, RED), group("GruppeBlau", offen, BLUE), nodes("Neu")[0], leer[0],
             None, None]  # Teil7 mit leerem Platz, Teil8 ganz ohne
if sys.argv[-1] == "misch":
    materials.append(mix("Misch", "ShaderNodeEmission", GREEN))
for i, material in enumerate(materials):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(i, 0, .5))
    bpy.context.object.name = f"Teil{i}"
    if material or i % 2:
        bpy.context.object.data.materials.append(material)
bpy.ops.wm.save_as_mainfile(filepath=f"{sys.argv[-2]}/{sys.argv[-1]}.blend")
"""


class CommandTests(unittest.TestCase):
    def test_same_views_as_silhouette_probe(self):
        self.assertEqual(tuple(solid.YAW), probe.VIEWS)
        self.assertEqual({k: solid.YAW[k] for k in probe.CARDINAL}, probe.CARDINAL)
        example = json.loads((ROOT/"examples/v2-silhouette.json").read_text(encoding="utf-8"))
        self.assertEqual({k: v["yaw"] for k, v in example["views"].items()}, solid.YAW)

    def test_wrong_calls_stop_before_blender(self):
        with tempfile.TemporaryDirectory() as work:
            model, old = Path(work)/"figur.glb", Path(work)/"alt.png"
            model.write_bytes(b"glb")
            old.write_bytes(b"png")
            new = str(Path(work)/"neu.png")
            for args, message in (([str(old), new], "blend oder .glb"), ([str(model), str(old)], "neue PNG"),
                                  ([str(model), new, "--views", "top"], "Unbekannte Ansicht"),
                                  ([str(model), new, "--sheet", str(old)], "gehören zusammen"),
                                  ([str(model), new, "--frames", "1"], "--action"),
                                  ([str(model), new, "--blender", str(Path(work)/"fehlt")], "Blender fehlt")):
                with self.subTest(message=message), patch.object(sys, "argv", ["solid_views", *args]), \
                        patch.object(solid, "run_blender", side_effect=AssertionError), \
                        contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                    solid.main()
                self.assertIn(message, err.getvalue())
            self.assertFalse(Path(new).exists())

    def test_cycles_only_after_workbench_failure(self):
        tried = []

        def run(blender, job, folder):
            tried.append(job["engine"])
            if job["engine"] == "WORKBENCH":
                raise RuntimeError("no GPU")
            return dict(engine="Cycles", notes=[])

        with patch.object(solid, "run_blender", side_effect=run):
            result = solid.render_views(__file__, "blender", {"front": 0})
        self.assertEqual(tried, ["WORKBENCH", "CYCLES"])
        self.assertIn("Workbench konnte", result["notes"][0])
        with patch.object(solid, "run_blender", side_effect=ValueError("Aktion fehlt")) as failed, \
                self.assertRaisesRegex(ValueError, "Aktion fehlt"):
            solid.render_views(__file__, "blender", {"front": 0})
        self.assertEqual(failed.call_count, 1)


@unittest.skipIf(np is None, "NumPy und Pillow fehlen")
class LayoutTests(unittest.TestCase):
    def test_crop_shares_height_ground_and_middle(self):
        panel = Image.new("RGB", (200, 150), "white")
        panel.paste((0, 0, 200), (30, 20, 70, 120))  # 40 breit, 100 hoch
        cell = np.asarray(solid.place_crop(panel, (30, 20, 70, 120), 2, (400, 260))).astype(int)
        y, x = np.where(cell[:, :, 0] < 128)
        self.assertEqual((y.max()+1, y.max()+1-y.min()), (260-solid.PAD, 200))
        self.assertEqual((x.min(), x.max()+1), (160, 240))

    def test_page_puts_sheet_and_model_together(self):
        images = {(0, name): Image.new("RGBA", (300, 120), (90, 90, 90, 255)) for name in ("front", "left")}
        result = dict(images=images, frames=[None], height=1.0, px_per_m=92)
        panel = Image.new("RGB", (80, 60), "blue")
        reference = dict.fromkeys(("front", "left"), panel), dict.fromkeys(("front", "left"), (10, 10, 70, 50))
        page = solid.contact_sheet(result, "Höhe", *reference)
        colors = np.asarray(page).reshape(page.height, page.width, 3)
        column = colors[:, 12+150]
        blue = np.where((column == (0, 0, 255)).all(axis=1))[0]
        grey = np.where((column == 90).all(axis=1))[0]
        self.assertLess(blue.max(), grey.min())
        self.assertLess(page.height, solid.contact_sheet(dict(result, frames=[1, 2], images={
            (i, name): image for i in (0, 1) for (_, name), image in images.items()}), "Pose", *reference).height)

    def test_every_drawing_gets_the_height_of_the_model(self):
        """Eine kleiner gezeichnete Ansicht darf nicht wie ein zu großes Modell aussehen."""
        boxes = dict(front=(20, 10, 60, 90), back=(20, 10, 60, 90), left=(20, 26, 60, 90), right=(20, 7, 60, 90))
        panels = {}
        for name, box in boxes.items():
            panels[name] = Image.new("RGB", (80, 100), "white")
            panels[name].paste((0, 0, 200), box)
        images = {(0, name): Image.new("RGBA", (300, 188), (90, 90, 90, 255)) for name in boxes}
        page = np.asarray(solid.contact_sheet(dict(images=images, frames=[None], height=2.0, px_per_m=80),
                                              "Blatt", panels, boxes)).astype(int)
        blue = (page[:, :, 2] > 150) & (page[:, :, 0] < 60)
        heights = [blue[:, x].sum() for x in (12+150, 12+312+150)]  # zwei Spalten, je zwei Ansichten
        self.assertTrue(all(abs(h-2*160) <= 4 for h in heights), heights)  # ohne die zwei Linien
        self.assertEqual(solid.drawn_size(boxes), dict(left="20 % kleiner gezeichnet"))

    def test_pale_parts_stay_visible_in_the_color_view(self):
        image = Image.new("RGBA", (100, 100))
        image.paste((231, 231, 231, 255), (30, 30, 70, 70))
        result = dict(images={(0, "front"): image}, frames=[None], height=1.0, px_per_m=50)
        dark = [(np.asarray(solid.contact_sheet(result, "Farbe", outline=line).crop((40, 80, 90, 135))).max(axis=2)
                 < 90).any() for line in (False, True)]
        self.assertEqual(dark, [False, True])


@unittest.skipIf(np is None or not BLENDER, "NumPy, Pillow und Blender (Pfad in BLENDER) nötig")
class BlenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name).resolve()
        (cls.root/"model.py").write_text(MODEL, encoding="utf-8")
        subprocess.run([BLENDER, "-b", "--factory-startup", "--python", str(cls.root/"model.py"), "--",
                        str(cls.root)], check=True, capture_output=True, timeout=120)

    def views(self, name="tier.blend", **options):
        options = dict(dict(views=solid.YAW, size=240), **options)
        return solid.render_views(self.root/name, BLENDER, **options)

    def measure(self, images, order):
        """Freigestellte Bilder als Maskenblatt gegen die GLB messen."""
        width, height = images[0, "front"].size
        page = Image.new("L", (6*width, height))
        config = dict(segmentation={"method": "binary"}, views={})
        for i, (name, yaw) in enumerate(solid.YAW.items()):
            page.paste(images[0, order[name]].getchannel("A").point(lambda a: 255*(a > 127)), (i*width, 0))
            config["views"][name] = dict(box=[i*width, 0, (i+1)*width, height], yaw=yaw)
        page.save(self.root/"masken.png")
        (self.root/"masken.json").write_text(json.dumps(config), encoding="utf-8")
        return probe.probe(self.root/"tier.glb", self.root/"masken.png", self.root/"masken.json",
                           Path(BLENDER))["views"]

    def test_views_match_the_silhouette_probe(self):
        result = self.views(size=500)
        self.assertEqual(result["engine"], "Workbench")
        self.assertAlmostEqual(result["size"][2], 1.45, places=3)  # ohne ausgeblendeten Boden, Ruhepose
        rows = self.measure(result["images"], {name: name for name in solid.YAW})
        other = dict(zip(solid.YAW, ("back", "front", "right", "left", "three_quarter_back", "three_quarter_front")))
        swapped = self.measure(result["images"], other)
        for name in solid.YAW:
            with self.subTest(view=name):
                self.assertGreater(rows[name]["iou"], .94)
                self.assertGreater(rows[name]["iou"], swapped[name]["iou"]+.1)
        # Kopf links im linken Profil, Horn in der Front rechts im Bild
        left, front = (np.asarray(result["images"][0, name].getchannel("A")) > 127 for name in ("left", "front"))
        self.assertLess(np.where(left[solid.PAD+4])[0].mean(), left.shape[1]/2)
        self.assertGreater(np.where(front[solid.PAD+4])[0].mean(), front.shape[1]/2)

    def test_flat_colors_and_action(self):
        image = np.asarray(self.views(mode="farbe", views={"front": 0})["images"][0, "front"]).astype(int)
        opaque = image[image[:, :, 3] == 255][:, :3]
        self.assertTrue(((opaque[:, 0] > 200) & (opaque[:, 1] < 60)).any())  # Rumpf rot
        self.assertTrue(((opaque[:, 1] > 200) & (opaque[:, 0] < 60)).any())  # Kopftextur grün
        moved = self.views(views={"front": 0}, action="Strecken", frames=[1, 11])
        self.assertEqual(moved["frames"], [1, 11])
        self.assertGreater(moved["size"][2], 1.9)
        first, last = (np.asarray(moved["images"][i, "front"].getchannel("A")) for i in (0, 1))
        self.assertGreater(np.abs(first.astype(int)-last).max(), 200)
        with self.assertRaisesRegex(ValueError, "Vorhanden: Strecken"):
            self.views(views={"front": 0}, action="Lauf")

    def test_flat_colors_follow_transparency_and_groups(self):
        (self.root/"colors.py").write_text(COLORS, encoding="utf-8")
        for name in ("farben", "misch"):
            subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                            str(self.root/"colors.py"), "--", str(self.root), name],
                           check=True, capture_output=True, timeout=120)
        red, green, blue, magenta = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 255)
        expected = [green, red, blue, red, blue, (231, 231, 231), magenta, magenta, magenta]
        for file, engine in (("farben", "auto"), ("farben", "cycles"), ("misch", "auto")):
            with self.subTest(file=file, engine=engine):
                result = self.views(file+".blend", mode="farbe", views={"front": 0}, engine=engine, size=500)
                image = np.asarray(result["images"][0, "front"]).astype(int)
                step = result["px_per_m"]
                wanted = expected + [green]*(file == "misch")
                middle = image[image.shape[0]//2, :, :3]
                row = [middle[round(solid.PAD+(i+.5)*step)] for i in range(len(wanted))]
                self.assertLess(np.abs(np.array(row)-wanted).max(), 6, (row, wanted))
                notes = "\n".join(result["notes"])
                for text in ("Ohne Material, magenta gezeigt: Teil7, Teil8", "Grundfarbe gefunden, magenta gezeigt: Leer",
                             "Standardgrau von Blender: Neu", "nicht verlässlich: Alpha"):
                    self.assertIn(text, notes)
                self.assertEqual(result["engine"], "Workbench" if (file, engine) == ("farben", "auto") else "Cycles")
                self.assertEqual("Farbknoten nicht zeigt: Misch" in notes, file == "misch")

    def test_command_keeps_the_input_and_reports_the_engine(self):
        source, output = self.root/"tier.blend", self.root/"cycles.png"
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        done = subprocess.run([sys.executable, str(ROOT/"tools/solid_views.py"), str(source), str(output),
                               "--blender", BLENDER, "--views", "left", "--size", "200", "--mode", "draht",
                               "--engine", "cycles"], capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(b"Engine: Cycles", done.stdout)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
        with Image.open(output) as page:
            self.assertGreater(len(page.convert("L").getcolors()), 20)


if __name__ == "__main__":
    unittest.main()
