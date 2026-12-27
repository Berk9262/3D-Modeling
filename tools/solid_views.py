"""Graue Solid-Ansichten einer Figur als ein Kontrollblatt, auf Wunsch neben dem Sheet.

python tools/solid_views.py FIGUR.blend OUT.png --blender PFAD
python tools/solid_views.py FIGUR.glb OUT.png --blender PFAD --sheet SHEET.png --config ansichten.json
python tools/solid_views.py FIGUR.blend OUT.png --blender PFAD --mode farbe --views front,left
python tools/solid_views.py FIGUR.blend OUT.png --blender PFAD --action Lauf --frames 1,10,20

Die Bilder sind Arbeitskontrolle, kein Abschlussrender. Blender läuft ohne Fenster
mit der Workbench-Engine, ohne Lampen und ohne Materialien der Figur.

solid  ein neutrales Grau, Studiolicht, betonte Kanten und Falten
farbe  Grundfarbe oder Farbtextur je Material ohne Licht, Glanz und Glut, dunkel umrandet.
       Magenta heißt Material oder Grundfarbe fehlt. Die Ausgabe nennt die Namen.
draht  Drahtgitter über Grau. Eine GLB zeigt Dreiecke, eine .blend auch Vierecke.

Ansichten und Drehung wie in silhouette_probe.py. Modell schaut nach -Y, Z zeigt
nach oben, Drehung in Grad um Z, Bild-x = X*cos + Y*sin. Orthografisch, gleicher
Maßstab in allen Modellfeldern. Mit --sheet und --config steht der Ausschnitt des
Blattes direkt am Modellbild, je Ansicht auf gleiche Figurenhöhe und Bodenlinie gebracht.
Zeichnet das Blatt eine Ansicht in anderer Größe, stehen die Prozente am Feld. Fehlen
beim Grundkörper noch hohe Teile wie Hörner, die Endhöhe mit --height angeben.
Ohne --action wird die Ruhepose gezeigt, die auch silhouette_probe.py misst.
Kann Workbench auf dem Rechner nicht zeichnen, übernimmt Cycles. Die Ausgabe nennt
die verwendete Engine. Die Eingabedatei wird nur gelesen und danach verglichen.
Benötigt Pillow und NumPy im aufrufenden Python.
"""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

YAW = {"front": 0, "back": 180, "left": 90, "right": -90,
       "three_quarter_front": 35, "three_quarter_back": 145}
NAMES = {"front": "vorn", "back": "hinten", "left": "links", "right": "rechts",
         "three_quarter_front": "schräg vorn", "three_quarter_back": "schräg hinten"}
POSE_VIEWS = ("front", "left", "three_quarter_front")
MODES = ("solid", "farbe", "draht")
SURFACES = ("MESH", "CURVE", "SURFACE", "META", "FONT")
PAD = 14
GREY = (0.7, 0.7, 0.7, 1.0)
DARK = (0.02, 0.02, 0.02, 1.0)
MISSING = (1.0, 0.0, 1.0, 1.0)
DEFAULT = (0.8, 0.8, 0.8)  # Grundfarbe eines neuen Materials in Blender
CLEAR = ("BSDF_TRANSPARENT", "HOLDOUT")
ASCII = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


# Ab hier läuft der Code in Blender.

def visible(layer):
    """Objekte, die im Abschlussbild erscheinen. Ausgeblendete Varianten bleiben draußen."""
    if layer.exclude or layer.collection.hide_render:
        return set()
    found = {o for o in layer.collection.objects if not o.hide_render}
    return found.union(*(visible(child) for child in layer.children))


def bind_action(name):
    """Nur diese Aktion abspielen. Reste der vorigen Pose vorher zurücksetzen."""
    import bpy
    from mathutils import Matrix

    action = bpy.data.actions.get(name)
    if action is None:
        raise ValueError(f"Aktion {name} fehlt. Vorhanden: "
                         + (", ".join(sorted(a.name for a in bpy.data.actions)) or "keine"))
    rigs = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    for rig in rigs:
        rig.data.pose_position = "POSE"
        for bone in rig.pose.bones:
            bone.matrix_basis = Matrix()
    users = {}
    for data in [*bpy.data.objects, *bpy.data.shape_keys]:
        anim = data.animation_data
        slot = next((s for s in getattr(action, "slots", ())
                     if s.identifier[2:] == data.name and s.target_id_type == data.id_type), None)
        if anim:
            strips = [s for track in anim.nla_tracks for s in track.strips if s.action == action]
            slot = slot or next((s.action_slot for s in strips if hasattr(s, "action_slot")), None)
            if slot or strips or anim.action == action:
                users[data] = slot or getattr(anim, "action_slot", None)
            anim.use_nla = False
        elif slot:
            users[data] = slot
    if not any(rig in users for rig in rigs):
        users.update(dict.fromkeys(rigs))
    if not users:
        raise ValueError(f"Aktion {name} bewegt kein Objekt der Datei")
    for data, slot in users.items():
        anim = data.animation_data or data.animation_data_create()
        anim.action = action
        if hasattr(anim, "action_slot"):
            slot = slot or anim.action_slot or next(iter(anim.action_suitable_slots), None)
            if slot:
                anim.action_slot = slot
    return action


def freeze(deps, wanted):
    """Ausgewertete Kopien wie im Export. Modifikatoren und Pose sind darin fest."""
    import bpy
    import numpy as np

    objects, points = [], []
    for inst in deps.object_instances:
        obj = inst.object
        owner = inst.parent if inst.is_instance else obj
        if owner.original not in wanted or not inst.show_self or obj.type not in SURFACES:
            continue
        mesh = bpy.data.meshes.new_from_object(obj, preserve_all_data_layers=True, depsgraph=deps)
        if not mesh.polygons:
            bpy.data.meshes.remove(mesh)
            continue
        for i, slot in enumerate(obj.material_slots):
            if i < len(mesh.materials) and slot.material:
                mesh.materials[i] = slot.material.original
        copy = bpy.data.objects.new("Stand", mesh)
        copy.matrix_world = inst.matrix_world
        copy["quelle"] = obj.original.name
        co = np.empty(len(mesh.vertices)*3)
        mesh.vertices.foreach_get("co", co)
        matrix = np.array(inst.matrix_world)
        points.append(co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])
        objects.append(copy)
    if not objects:
        raise ValueError("Keine sichtbaren Flächen. Renderausblendung und --objects prüfen")
    points = np.concatenate(points)
    if not np.isfinite(points).all():
        raise ValueError("Ungültige Punktkoordinaten")
    return objects, points


def follow(socket, groups=()):
    """Quelle eines Eingangs, auch durch Umleitungen und Node-Gruppen. Ohne Verbindung er selbst."""
    while socket.is_linked:
        link = socket.links[0]
        node, key, inner = link.from_node, link.from_socket.identifier, None
        if node.type == "REROUTE":
            inner = node.inputs[0]
        elif node.type == "GROUP" and node.node_tree:
            out = next((n for n in node.node_tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output), None)
            inner = next((s for s in out.inputs if s.identifier == key), None) if out else None
            groups = *groups, node
        elif node.type == "GROUP_INPUT" and groups:
            *groups, outer = groups
            inner = next((s for s in outer.inputs if s.identifier == key), None)
        if inner is None:
            return link.from_socket, groups
        socket = inner
    return socket, groups


def color_inputs(material):
    """Farbeingänge der sichtbaren Shader mit ihren Node-Gruppen, dazu ob das Material durchsichtig ist."""
    out = next((n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    todo, found, clear = [(out.inputs["Surface"], ())] if out else [], [], False
    while todo:
        source, groups = follow(*todo.pop(0))
        if not source.is_output:
            continue
        node = source.node
        alpha = node.inputs.get("Alpha")
        clear |= node.type in CLEAR or bool(alpha and (alpha.is_linked or alpha.default_value < 1))
        color = node.inputs.get("Base Color") or node.inputs.get("Color")
        if color and node.type not in CLEAR:
            found.append((source, color, groups))
        elif not color:
            todo.extend((s, groups) for s in node.inputs if s.type == "SHADER")
    return found, clear


def plain(material, color):
    """Material durch eine einzige reine Farbe ersetzen. Sie leuchtet in Cycles ohne Lampen."""
    material.diffuse_color = color
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    shader = tree.nodes.new("ShaderNodeEmission")
    shader.inputs["Color"].default_value = color
    tree.links.new(shader.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    return tree, shader


def mark_missing(objects):
    """Flächen ohne Material magenta färben. Rückgabe sind die Namen der Objekte."""
    import bpy
    import numpy as np

    material = bpy.data.materials.new("Ohne Material")
    plain(material, MISSING)
    names = set()
    for obj in objects:
        slots = obj.data.materials
        if not slots:
            slots.append(None)
        used = np.empty(len(obj.data.polygons), dtype=np.int32)
        obj.data.polygons.foreach_get("material_index", used)
        for i in set(used.clip(0, len(slots)-1).tolist()):
            if slots[i] is None:
                slots[i] = material
                names.add(obj["quelle"])
    return names


def flat_colors(materials, engine):
    """Materialien auf reine Farbe umstellen. Rückgabe sind die passende Engine und Hinweise."""
    colors, hints = {}, {}

    def hint(text, material):
        hints.setdefault(text, set()).add(material.name)

    for material in sorted(materials, key=lambda m: m.name):
        if not material.node_tree or not getattr(material, "use_nodes", True):
            plain(material, tuple(material.diffuse_color))
            continue
        found, clear = color_inputs(material)
        if clear:
            hint("Durchsichtige Stellen zeigt diese Ansicht nicht verlässlich", material)
        if not found:
            hint("Keine Grundfarbe gefunden, magenta gezeigt", material)
            plain(material, MISSING)
            continue
        source = follow(*found[0][1:])[0]
        node = source.node
        colors[material] = found, source
        if len(found) > 1 or source.is_output and node.type != "RGB" and not (
                node.type == "TEX_IMAGE" and source.identifier == "Color" and node.image
                and not node.inputs["Vector"].is_linked):
            hint("Cycles, weil Workbench diese Farbknoten nicht zeigt", material)
            engine = "CYCLES"
        elif node.type != "TEX_IMAGE" and max(abs(a-b) for a, b in zip(source.default_value, DEFAULT)) < 1e-3:
            hint("Noch im Standardgrau von Blender", material)
    for material, (found, source) in colors.items():
        if engine == "CYCLES":
            shine(found)
            continue
        # Workbench zeigt das Bild des aktiven Texturknotens, ohne Bild die Anzeigefarbe.
        shown, node = material.node_tree.nodes.new("ShaderNodeTexImage"), source.node
        material.node_tree.nodes.active = shown
        if node.type == "TEX_IMAGE":
            shown.image, shown.interpolation, shown.extension = node.image, node.interpolation, node.extension
            shown.image.alpha_mode = "NONE"
        else:
            material.diffuse_color = tuple(source.default_value)
    return engine, [f"{text}: {listed(names)}" for text, names in hints.items()]


def shine(found):
    """Jeden Shader an seiner Stelle durch reine Farbe ersetzen, damit Cycles ohne Lampen auskommt."""
    for source, color, _ in found:
        tree = source.id_data
        light = tree.nodes.new("ShaderNodeEmission")
        light.inputs["Color"].default_value = color.default_value
        if color.is_linked:
            tree.links.new(color.links[0].from_socket, light.inputs["Color"])
        for target in [link.to_socket for link in source.links]:
            tree.links.new(light.outputs[0], target)


def listed(names):
    names = sorted(names)
    return ", ".join(names[:12]) + (f" und {len(names)-12} weitere" if len(names) > 12 else "")


def clay():
    """Ein graues Material für Cycles. Helligkeit aus der Neigung zur Kamera, Falten dunkler."""
    import bpy

    material = bpy.data.materials.new("Grau")
    tree, shader = plain(material, GREY)
    normal = tree.nodes.new("ShaderNodeNewGeometry")
    turn = tree.nodes.new("ShaderNodeVectorTransform")
    turn.vector_type, turn.convert_from, turn.convert_to = "NORMAL", "WORLD", "CAMERA"
    dot = tree.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (-0.35, 0.65, -0.67)  # Cycles: Kamera blickt entlang +Z
    bright = tree.nodes.new("ShaderNodeMapRange")
    bright.inputs["From Min"].default_value = -0.6
    bright.inputs["To Min"].default_value, bright.inputs["To Max"].default_value = 0.03, 0.6
    fold = tree.nodes.new("ShaderNodeAmbientOcclusion")
    fold.samples = 4
    product = tree.nodes.new("ShaderNodeMath")
    product.operation = "MULTIPLY"
    tree.links.new(normal.outputs["Normal"], turn.inputs[0])
    tree.links.new(turn.outputs[0], dot.inputs[0])
    tree.links.new(dot.outputs["Value"], bright.inputs["Value"])
    tree.links.new(bright.outputs[0], product.inputs[0])
    tree.links.new(fold.outputs["AO"], product.inputs[1])
    tree.links.new(product.outputs[0], shader.inputs["Color"])
    return material, fold


def wires(objects, thickness):
    import bpy

    lines = []
    for obj in objects:
        line = bpy.data.objects.new("Draht", obj.data.copy())
        line.data.transform(obj.matrix_world)
        line.data.materials.clear()
        mod = line.modifiers.new("Draht", "WIREFRAME")
        mod.thickness, mod.use_even_offset = thickness, False
        line.color = DARK
        lines.append(line)
    return lines


def worker(job_path):
    import bpy
    from mathutils import Matrix
    import numpy as np

    folder = Path(job_path).parent
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    source = job["source"]
    if source.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=source, load_ui=False, use_scripts=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=source)
    widgets = {b.custom_shape for o in bpy.data.objects if o.type == "ARMATURE" for b in o.pose.bones}
    wanted = visible(bpy.context.view_layer.layer_collection) - widgets
    if job["objects"]:
        names = set(job["objects"])
        missing = names - set(bpy.data.objects.keys()) - set(bpy.data.collections.keys())
        if missing:
            raise ValueError("Objekt oder Sammlung fehlt: " + ", ".join(sorted(missing)))
        group = {o for c in bpy.data.collections if c.name in names for o in c.all_objects}
        wanted = {o for o in wanted if o.name in names or o in group}

    # Eigene Szene, damit Renderoptionen und Sichtbarkeit der Datei nicht hineinspielen.
    stage = bpy.data.scenes.new("Pose")
    for obj in wanted | {o for o in bpy.data.objects if o.type == "ARMATURE"}:
        obj.hide_viewport = False
        stage.collection.objects.link(obj)
    frames = [None]
    if job["action"]:
        action = bind_action(job["action"])
        start, end = action.frame_range
        frames = job["frames"] or sorted({round(start + (end-start)*i/4) for i in range(5)})
    else:
        for armature in bpy.data.armatures:
            armature.pose_position = "REST"
    layer = stage.view_layers[0]
    states = []
    for frame in frames:
        stage.frame_set(bpy.context.scene.frame_current if frame is None else frame)
        layer.update()
        with bpy.context.temp_override(scene=stage, view_layer=layer):
            states.append(freeze(bpy.context.evaluated_depsgraph_get(), wanted))

    everything = np.concatenate([points for _, points in states])
    low, high = everything.min(axis=0), everything.max(axis=0)
    size = high - low
    if size[2] <= 0:
        raise ValueError("Figur ohne Höhe")
    # Alle Felder sind gleich groß. Das breiteste Modell- oder Blattbild gibt die Breite vor.
    spans = {}
    for name, yaw in job["views"].items():
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        x, depth = everything @ (c, s, 0), everything @ (s, -c, 0)
        spans[name] = c, s, x.min(), x.max(), depth.min(), depth.max()
    figure = job["height"] or float(size[2])
    width = max([job["sheet_width"]*figure] + [v[3]-v[2] for v in spans.values()])
    height = max(size[2], figure)
    scale = (job["size"] - 2*PAD) / max(width, height)

    scene = bpy.data.scenes.new("Kontrollbild")
    render, shading = scene.render, scene.display.shading
    render.resolution_x = math.ceil(width*scale) + 2*PAD
    render.resolution_y = math.ceil(height*scale) + 2*PAD
    render.film_transparent = True
    render.image_settings.file_format, render.image_settings.color_mode = "PNG", "RGBA"
    scene.view_settings.view_transform = "Standard"
    camera = bpy.data.objects.new("Kamera", bpy.data.cameras.new("Kamera"))
    camera.data.type, camera.data.sensor_fit = "ORTHO", "HORIZONTAL"
    camera.data.ortho_scale = render.resolution_x / scale
    scene.collection.objects.link(camera)
    scene.camera = camera

    mode, engine, notes = job["mode"], job["engine"], []
    solids = [o for objects, _ in states for o in objects]
    count = len(states[0][0])
    materials = {m for o in solids for m in o.data.materials if m}
    if mode == "farbe":
        engine, notes = flat_colors(materials, engine)
        missing = mark_missing(solids)
        if missing:
            notes.insert(0, "Ohne Material, magenta gezeigt: " + listed(missing))
    if mode == "draht":
        for obj in solids:
            obj.color = GREY
        states = [(objects + wires(objects, 1.4/scale), points) for objects, points in states]
    for objects, _ in states:
        for obj in objects:
            scene.collection.objects.link(obj)
    if engine == "WORKBENCH":
        render.engine = "BLENDER_WORKBENCH"
        shading.light = "FLAT" if mode == "farbe" else "STUDIO"
        shading.color_type = {"solid": "SINGLE", "farbe": "TEXTURE", "draht": "OBJECT"}[mode]
        shading.single_color = GREY[:3]
        shading.show_shadows = shading.show_object_outline = shading.show_specular_highlight = False
        shading.show_cavity = mode == "solid"
        shading.cavity_type = "BOTH"
        scene.display.matcap_ssao_distance = 0.08*size[2]
    else:
        render.engine = "CYCLES"
        scene.cycles.samples, scene.cycles.use_denoising = 12, False
        scene.cycles.max_bounces = 0
        grey, fold = clay()
        fold.inputs["Distance"].default_value = 0.08*size[2]
        dark = bpy.data.materials.new("Dunkel")
        plain(dark, DARK)
        for obj in scene.collection.objects:
            if obj.type == "MESH" and mode != "farbe":
                obj.data.materials.clear()
                obj.data.materials.append(dark if obj.modifiers else grey)

    reach = float(max(size))
    for number, (objects, _) in enumerate(states):
        for state, _ in states:
            for obj in state:
                obj.hide_render = state is not objects
        for name, (c, s, left, right, near, far) in spans.items():
            # Kameraachsen: rechts (c, s, 0), oben Z, Blick entlang (-s, c, 0).
            # Bodenlinie immer PAD Pixel über der Unterkante.
            middle = float(left + right)/2
            z = float(low[2]) + (render.resolution_y/2 - PAD)/scale
            back = float(far) + reach
            camera.matrix_world = Matrix(((c, 0, s, c*middle + s*back), (s, 0, -c, s*middle - c*back),
                                          (0, 1, 0, z), (0, 0, 0, 1)))
            camera.data.clip_start, camera.data.clip_end = reach/10, float(far-near) + 2*reach
            render.filepath = str(folder/f"{number}-{name}.png")
            bpy.ops.render.render(write_still=True, scene=scene.name)
    result = dict(engine="Workbench" if engine == "WORKBENCH" else "Cycles", notes=notes, frames=frames,
                  objects=count, size=[float(v) for v in size], height=figure,
                  px_per_m=float(scale), blender=bpy.app.version_string)
    (folder/"result.json").write_text(json.dumps(result), encoding="utf-8")


# Ab hier läuft der Code im aufrufenden Python.

def run_blender(blender, job, folder):
    """Ein Lauf in einem eigenen Prozess. Ein Absturz der Grafik bleibt darauf begrenzt."""
    folder.mkdir()
    (folder/"job.json").write_text(json.dumps(job), encoding="utf-8")
    command = [blender, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
               "--python", str(Path(__file__).resolve()), "--", "solid-worker", str(folder/"job.json")]
    process = subprocess.run(command, timeout=600, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    if (folder/"error.txt").is_file():
        raise ValueError((folder/"error.txt").read_text(encoding="utf-8"))
    tail = (process.stdout + process.stderr)[-1500:]
    if process.returncode or not (folder/"result.json").is_file():
        raise RuntimeError(f"Blender-Abbruch {process.returncode}: {tail}")
    from PIL import Image
    result = json.loads((folder/"result.json").read_text(encoding="utf-8"))
    result["images"] = {}
    for number, frame in enumerate(result["frames"]):
        for name in job["views"]:
            with Image.open(folder/f"{number}-{name}.png") as image:
                image = image.convert("RGBA")
            if not image.getchannel("A").getbbox():
                raise RuntimeError("Leeres Bild: " + name)
            result["images"][number, name] = image
    return result


def render_views(source, blender, views, mode="solid", size=700, action=None, frames=None,
                 objects=None, height=None, sheet_width=0, engine="auto"):
    """Einzelbilder als RGBA. Nur wenn Workbench scheitert, ein zweiter Lauf mit Cycles."""
    job = dict(source=str(Path(source).resolve(strict=True)), views=views, mode=mode, size=size,
               action=action, frames=frames, objects=objects, height=height, sheet_width=sheet_width)
    failed = ""
    with tempfile.TemporaryDirectory(prefix="solid-") as work:
        for name in ("WORKBENCH", "CYCLES") if engine == "auto" else (engine.upper(),):
            try:
                result = run_blender(blender, dict(job, engine=name), Path(work).resolve()/name)
            except (RuntimeError, OSError) as exc:
                failed += f"{name}: {exc}\n"
                continue
            if failed:
                result["notes"].append("Workbench konnte hier nicht zeichnen, daher Cycles")
            return result
    raise ValueError("Kein Bild möglich.\n" + failed)


def crops(sheet, config):
    """Ausschnitte des Blattes, darin der Rahmen der Figur, und die Drehwinkel der Konturprüfung."""
    import io
    from PIL import Image
    from contract import unique
    from silhouette_probe import masks_from_png

    data = sheet.read_bytes()
    config = json.loads(config.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    boxes = {name: entry[1] for name, entry in masks_from_png(data, config).items()}
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGB")
    panels = {name: image.crop(config["views"][name]["box"]) for name in boxes}
    return panels, boxes, {name: entry["yaw"] for name, entry in config["views"].items()}


def drawn_size(boxes):
    """Ansichten, die das Blatt mehr als 5 % größer oder kleiner zeichnet als die übrigen."""
    from statistics import median

    usual = median(d-t for _, t, _, d in boxes.values())
    change = {name: 100*(d-t)/usual - 100 for name, (_, t, _, d) in boxes.items()}
    return {name: f"{abs(v):.0f} % {'größer' if v > 0 else 'kleiner'} gezeichnet"
            for name, v in change.items() if round(abs(v)) > 5}


def place_crop(panel, box, factor, size):
    """Blattausschnitt auf Figurenhöhe bringen, Boden und Mitte wie im Modellbild."""
    from PIL import Image

    left, _, right, bottom = box
    cell = Image.new("RGB", size, panel.getpixel((0, 0)))
    panel = panel.resize((max(1, round(panel.width*factor)), max(1, round(panel.height*factor))),
                         Image.Resampling.LANCZOS)
    cell.paste(panel, (round(size[0]/2 - factor*(left+right)/2), round(size[1] - PAD - factor*bottom)))
    return cell


def contact_sheet(result, title, panels=None, boxes=None, outline=False):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    def write(x, y, text, points):
        try:
            font = ImageFont.load_default(points)
        except TypeError:  # Pillow vor 10.1
            font = ImageFont.load_default()
        # Die eingebaute Schrift kennt keine Umlaute.
        draw.text((x, y), text.translate(ASCII), fill=(20, 20, 20), font=font)

    views = list(dict.fromkeys(name for _, name in result["images"]))
    frames, images = result["frames"], result["images"]
    width, height = next(iter(images.values())).size
    figure = result["height"]*result["px_per_m"]
    blocks = {name: [] for name in views}
    other = drawn_size(boxes) if panels else {}
    for name in views:
        if panels:
            _, top, _, bottom = boxes[name]
            blocks[name].append(("Blatt" + (", hier " + other[name] if name in other else ""),
                                 place_crop(panels[name], boxes[name], figure/(bottom-top), (width, height))))
        for number, frame in enumerate(frames):
            cell = Image.new("RGB", (width, height), (236, 236, 236))
            alpha = images[number, name].getchannel("A")
            if outline:  # sonst verschwinden helle Teile im Hintergrund
                cell.paste((60, 60, 60), mask=alpha.filter(ImageFilter.MaxFilter(5)))
            cell.paste(images[number, name], mask=alpha)
            blocks[name].append(("Modell" if frame is None else f"Bild {frame}", cell))
    # Querformat untereinander, Hochformat nebeneinander. Posen immer als Spalte je Ansicht.
    stacked = len(frames) > 1 or width >= height
    count = len(next(iter(blocks.values())))
    columns = len(views) if len(views) <= 3 or len(frames) > 1 else (len(views)+1)//2
    label, gap, head = 24, 12, 34
    step = (width, height+label) if stacked else (width+2, 0)
    block = (width, count*(height+label)) if stacked else (count*(width+2), height+label)
    rows = -(-len(views)//columns)
    page = Image.new("RGB", (columns*(block[0]+gap)+gap, head+rows*(block[1]+gap)), "white")
    draw = ImageDraw.Draw(page)
    write(gap, 7, title, 16)
    for i, name in enumerate(views):
        x = gap + (i % columns)*(block[0]+gap)
        y = head + (i//columns)*(block[1]+gap)
        for j, (text, cell) in enumerate(blocks[name]):
            left, top = x + j*step[0]*(not stacked), y + j*step[1]
            write(left+4, top+3, f"{name} ({NAMES[name]}) · {text}", 14)
            page.paste(cell, (left, top+label))
            # Boden und Figurenhöhe als Linien durch beide Bilder.
            for line in (height-PAD, height-PAD-figure):
                line = top + label + round(line)
                draw.line((left, line, left+width-1, line), fill=(205, 120, 60))
    return page


def names(text):
    return [part.strip() for part in text.split(",") if part.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, metavar="FIGUR", help=".blend oder .glb")
    parser.add_argument("output", type=Path, metavar="OUT.png", help="neue Bilddatei")
    parser.add_argument("--blender", default="blender", help="Pfad zum Blender-Programm")
    parser.add_argument("--mode", choices=MODES, default="solid")
    parser.add_argument("--views", type=names, help="Auswahl mit Komma, sonst alle sechs, bei Posen drei")
    parser.add_argument("--size", type=int, default=700, help="längste Kante eines Feldes in Pixeln")
    parser.add_argument("--sheet", type=Path, help="Sheet als PNG, zusammen mit --config")
    parser.add_argument("--config", type=Path, help="ansichten.json der Konturprüfung")
    parser.add_argument("--action", help="Name der Aktion statt der Ruhepose")
    parser.add_argument("--frames", type=names, help="Bilder der Aktion mit Komma, sonst fünf verteilte")
    parser.add_argument("--objects", type=names, help="nur diese Objekte oder Sammlungen, mit Komma")
    parser.add_argument("--height", type=float,
                        help="Höhe der fertigen Figur in Metern, solange hohe Anbauteile noch fehlen")
    parser.add_argument("--engine", choices=("auto", "workbench", "cycles"), default="auto")
    args = parser.parse_args()
    try:
        from contract import digest, require

        views = args.views or list(POSE_VIEWS if args.action else YAW)
        require(set(views) <= set(YAW), "Unbekannte Ansicht. Möglich: " + ", ".join(YAW))
        require(args.source.suffix.lower() in (".blend", ".glb"), "FIGUR als .blend oder .glb angeben")
        require(args.output.suffix.lower() == ".png" and not args.output.exists(),
                "Für jeden Vergleich eine neue PNG-Datei wählen")
        require(bool(args.sheet) == bool(args.config), "--sheet und --config gehören zusammen")
        require(args.action or not args.frames, "--frames braucht --action")
        require(200 <= args.size <= 2000, "--size zwischen 200 und 2000")
        require(args.height is None or 0 < args.height < math.inf, "--height größer als 0 angeben")
        blender = shutil.which(args.blender)
        require(blender, f"Blender fehlt: {args.blender}. Pfad mit --blender angeben")
        before = digest(args.source)
        yaw, reference, extent = YAW, (), {}
        if args.sheet:
            *reference, yaw = crops(args.sheet, args.config)
            boxes = reference[1]
            extent = dict(sheet_width=max((boxes[v][2]-boxes[v][0])/(boxes[v][3]-boxes[v][1]) for v in views))
        result = render_views(args.source, blender, {v: yaw[v] for v in views}, args.mode, args.size,
                              args.action, [int(f) for f in args.frames] if args.frames else None,
                              args.objects, args.height, engine=args.engine, **extent)
        require(digest(args.source) == before, "Die Eingabedatei hat sich während des Laufs geändert")
        pose = f"Aktion {args.action}" if args.action else "Ruhepose"
        x, y, z = result["size"]
        page = contact_sheet(result, f"{args.source.name} · {args.mode} · {pose} · Höhe {z:.3g} m · "
                             f"Engine {result['engine']}", *reference, outline=args.mode == "farbe")
        if args.sheet:
            result["notes"] += [f"Ansicht {name} ist im Blatt {text}. Im Bild ausgeglichen, kein Fehler am Modell"
                                for name, text in drawn_size(boxes).items() if name in views]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as file:
            page.save(file, format="PNG")
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(f"Bild: {args.output} ({page.width} x {page.height})")
    print(f"Engine: {result['engine']}, Blender {result['blender']}, {args.mode}, {pose}")
    for note in result["notes"]:
        print("Hinweis: " + note)
    print(f"Modell: {result['objects']} Objekte, Breite {x:.4g} m, Tiefe {y:.4g} m, Höhe {z:.4g} m")
    print("Ansehen, größte Abweichung benennen, korrigieren, erneut ansehen. Eingabe unverändert.")


if __name__ == "__main__":
    if "bpy" in sys.modules and sys.argv[-2:-1] == ["solid-worker"]:
        try:
            worker(sys.argv[-1])
        except ValueError as error:  # Fehler am Auftrag, kein Grafikproblem
            (Path(sys.argv[-1]).parent/"error.txt").write_text(str(error), encoding="utf-8")
            sys.exit(1)
    else:
        main()
