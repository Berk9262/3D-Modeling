"""Optionale, lokale Werkzeugschritte für den Charakterworkflow."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile

import check_glb_uv
import contract


PLAN = (
    (("referenz", "modell", "uv", "material", "rig", "godot", "vfx"), "Pipeline 2.0",
     "Nutze workflow.py v2 plan --profile organic|rigid|mechanical; Details in docs/pipeline-v2.md. Experimentelle Adapter nur nach Freigabe und isoliert."),
    (("godot",), "Godot 4.4+ mit Jolt Physics",
     "Installiere für die Spieltests den Godot-Editor. Jolt ist eingebaut. "
     "Neue Projekte mit tools/jolt.py init Spiel anlegen. tools/godot_receipt.py DATEI.glb IMPORT.json "
     "prüft den Export. tools/jolt.py check Spiel JOLT.json prüft die aktive 3D-Physik im Zielprojekt. "
     "Skeleton3D, Material, UV0, Größe, Animation und Kollisionen in der Spielszene gegenprüfen."),
    (("referenz", "modell"), "Blender MCP",
     "Optional für scene. Installiere und aktiviere das Add-on in der offenen Blender-Sitzung. "
     "Der Befehl liest nur die lokale Szenenübersicht und startet keinen Server."),
    (("referenz", "modell", "uv", "material", "rig", "godot"), "GarmentCode",
     "Standard für genähte Kleidung. Mit pipeline garment die Schnittteile in cm und Nahtpaare prüfen. "
     "Schnitt exportieren und die Zuordnung in clothing.mesh nachweisen. "
     "Für den Export das Submodul external/GarmentCode und requirements-garment.txt einrichten "
     "(docs/kleidung.md). Fadenlauf, geschlossene Nähte und Kontakt in Extremposen prüfen."),
    (("modell",), "AutoRemesher",
     "Optional für remesh. Installiere die CLI mit --target-quads und gib sie mit --exe an. "
     "Nur an einer Rohkopie vor UV und Rig arbeiten. Silhouette und Gelenkloops danach prüfen."),
    (("uv",), "xatlas",
     "Optional für unwrap. Installiere Node.js mit npm und xatlas-wasm@0.2.0. "
     "Übergib dist/index.mjs mit --wasm. Nur untexturierte Rohgeometrie verwenden. Vorhandene UVs und Bakes schützen."),
    (("material", "rig", "godot", "vfx"), "Blender Agent Skills",
     "Optional für den Rückimport. Installiere Blender und entpacke blender-skills. "
     "Nutze verify mit --skills und --blender. Für die einfache GLB-Prüfung genügt Python."),
    (("rig", "godot"), "meshoptimizer",
     "Optional für eine komprimierte Zweitfassung. Verwende bei verify zusätzlich zu --skills und --blender "
     "eine passende Bibliothek mit --meshopt. Prüfe zuerst, ob Blender sie mitliefert. "
     "Original und Rückimport vergleichen."),
)


def plan(stage):
    return [f"{name} · {note}" for stages, name, note in PLAN if not stage or stage in stages]


def scene():
    # Ausschließlich die lokale Szenenübersicht abfragen.
    try:
        connection = socket.create_connection(("127.0.0.1", 9876), timeout=5)
    except OSError as exc:
        raise ValueError(f"{exc} Blender MCP auf Port 9876 nicht erreichbar. "
                         "Add-on installieren oder lokale Verbindung aktivieren (docs/werkzeuge.md, Abschnitt 1).") from exc
    with connection as conn:
        conn.sendall(b'{"type":"get_scene_info","params":{}}')
        buf = bytearray()
        while len(buf) < 1024 * 1024:
            chunk = conn.recv(16384)
            if not chunk:
                break
            buf.extend(chunk)
            try:
                reply = json.loads(buf)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(reply, dict) and reply.get("status") == "success" and isinstance(reply.get("result"), dict):
                return reply["result"]
            break
    raise ValueError("Keine gültige Szenenantwort vom lokalen Blender-Add-on.")


def geometry(src):
    if src.suffix.lower() != ".obj":
        raise ValueError("Nur eine ungebundene OBJ-Rohkopie verwenden.")
    verts, faces = [], []
    for line in src.read_text(encoding="utf-8-sig").splitlines():
        parts = line.partition("#")[0].split()
        if not parts:
            continue
        if parts[0] == "v" and len(parts) == 4:
            v = tuple(map(float, parts[1:]))
            if not all(map(math.isfinite, v)):
                raise ValueError("Ungültige Koordinaten.")
            verts.append(v)
        elif parts[0] == "f" and len(parts) in (4, 5) and all(t.isdecimal() for t in parts[1:]):
            ids = [int(t)-1 for t in parts[1:]]
            if min(ids) < 0 or max(ids) >= len(verts) or len(set(ids)) != len(ids):
                raise ValueError("Ungültige Flächenindizes.")
            faces.append(ids)
        elif parts[0] not in ("o", "g", "s"):
            raise ValueError("Nur rohe v/f-Daten ohne UVs, Normalen oder Materialien zulässig.")
    if not faces:
        raise ValueError("Keine Flächen.")
    return verts, faces


def tool_file(path, hint):
    if not path.is_file():
        raise ValueError(f"Werkzeugdatei fehlt oder ist nicht zugänglich: {path}. {hint} Siehe docs/werkzeuge.md.")
    return path.resolve(strict=True)


def unwrap(src, output, node, wasm):
    verts, faces = geometry(src)
    tri = [(f[0], f[k], f[k+1]) for f in faces for k in range(1, len(f)-1)]
    adapter = Path(__file__).with_name("xatlas.mjs")
    module = tool_file(wasm, "xatlas-wasm@0.2.0 installieren und --wasm auf dist/index.mjs setzen.")
    try:
        proc = subprocess.run([node, str(adapter), str(module)],
                              input=json.dumps(dict(vertices=verts, triangles=tri)),
                              stdout=subprocess.PIPE, encoding="utf-8", timeout=600, check=True)
    except FileNotFoundError as exc:
        raise ValueError("Node.js mit npm installieren oder --node angeben (docs/werkzeuge.md, Abschnitt 3).") from exc
    data = json.loads(proc.stdout)
    uv, indices = data["uv"], data["indices"]
    if len(indices) != 3*len(tri) or any(type(i) is not int or not 0 <= i < len(uv) for i in indices):
        raise ValueError("Ungültige UV-Indizes.")
    for u, v in uv:
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError("Ungültige UV-Koordinaten.")
    for i in range(0, len(indices), 3):
        a, b, c = (uv[k] for k in indices[i:i+3])
        if abs((b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1])) < 1e-12:
            raise ValueError("Kollabierte UV-Flächen.")
    with output.open("x", encoding="utf-8") as dest:
        for v in verts:
            print("v", *v, file=dest)
        for u, v in uv:
            print("vt", u, v, file=dest)
        for i, vs in enumerate(tri):
            print("f", *(f"{v+1}/{indices[3*i+k]+1}" for k, v in enumerate(vs)), file=dest)
    return dict(vertices=len(verts), uv_vertices=len(uv), triangles=len(tri), collapsed_uv=0)


def remesh(src, output, exe, target):
    if not 1 <= target <= 10000000:
        raise ValueError("Ungültige Zielanzahl.")
    verts, faces = geometry(src)
    # Nur die geprüften Zahlen übergeben, keine Dateiverweise oder OBJ-Direktiven.
    with tempfile.TemporaryDirectory() as where:
        base = Path(where)
        with (base / "in.obj").open("w", encoding="ascii") as f:
            for v in verts:
                print("v", *v, file=f)
            for face in faces:
                print("f", *(i+1 for i in face), file=f)
        cli = tool_file(exe, "AutoRemesher mit --target-quads installieren und die CLI mit --exe angeben.")
        subprocess.run([str(cli), "--input", "in.obj", "--output", "out.obj",
                        "--report", "report.txt", "--target-quads", str(target)],
                       cwd=where, check=True, stdout=sys.stderr, timeout=1800)
        new_v, new_f = geometry(base / "out.obj")
        with output.open("xb") as dest:
            dest.write((base / "out.obj").read_bytes())
    return dict(vertices=len(new_v), faces=len(new_f), quads=sum(len(f) == 4 for f in new_f))


def skill_import(src, skills, blender):
    runner = tool_file(skills / "blender-core/scripts/run_in_blender.py",
                       "Blender Agent Skills entpacken und den Ordner skills mit --skills angeben.")
    editor = tool_file(blender, "Blender installieren und die Programmdatei mit --blender angeben.")
    env = dict(os.environ, BLENDER_EXE=str(editor), PYTHONUTF8="1")
    run = subprocess.run([sys.executable, "-B", str(runner), "--tool", "check_export",
                          "--require-pass", "--", "--file", str(src.resolve(strict=True)),
                          "--require", "uv", "materials", "skin", "animation"],
                         env=env, capture_output=True, encoding="utf-8", timeout=600)
    if run.returncode:
        raise ValueError("Rückimport fehlgeschlagen. " + (run.stderr or run.stdout)[-1400:])
    result = json.loads(run.stdout)
    if result.get("pass") is not True or not result.get("imported"):
        raise ValueError("Keine bestandene Rückimportprüfung.")
    return result["imported"]


def verify(args):
    src = args.src
    if bool(args.skills) != bool(args.blender) or (args.meshopt and not args.skills):
        raise ValueError("--skills und --blender gemeinsam angeben, für --meshopt sind beide nötig.")
    if bool(args.meshopt) != bool(args.output):
        raise ValueError("--meshopt LIB und --output KOPIE.glb gemeinsam angeben.")
    if args.output and (args.output.exists() or args.output.suffix.lower() != ".glb"):
        raise ValueError("Einen neuen GLB-Dateinamen wählen.")
    doc, _ = check_glb_uv.decode(src)
    if any('uri' in im for im in doc.get('images', [])):
        raise ValueError("Nur eingebettete Bilder verwenden.")
    rows = check_glb_uv.inspect(src, 0)
    if any(r["collapsed_uv"] for r in rows):
        raise ValueError("Kollabierte UV-Dreiecke.")
    result = dict(sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                  uv0=rows, triangles=sum(r["triangles"] for r in rows),
                  skins=len(doc.get("skins", [])), clips=len(doc.get("animations", [])))
    if args.skills:
        result["import"] = skill_import(src, args.skills, args.blender)
        if result["import"]["tris"] != result["triangles"]:
            raise ValueError("Dreieckszahl beim Rückimport verändert.")
    if args.meshopt:
        from meshopt_glb import VertexCodec, compress
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "preview.glb"
            try:
                codec = VertexCodec(args.meshopt)
            except OSError as exc:
                raise ValueError(f"{exc} meshoptimizer konnte nicht geladen werden. "
                                 "Bibliothek und --meshopt prüfen (docs/werkzeuge.md, Abschnitt 5).") from exc
            data = compress(src, candidate, codec)
            check = skill_import(candidate, args.skills, args.blender)
            if check != result["import"]:
                raise ValueError("Rückimporte weichen ab. Keine Kopie ausgegeben.")
            data.update(sha256=hashlib.sha256(candidate.read_bytes()).hexdigest(),
                        original_bytes=src.stat().st_size, identical_import=True)
            with candidate.open("rb") as f, args.output.open("xb") as out:
                shutil.copyfileobj(f, out)
            result["meshopt"] = data
    return result


def register(parser, stages):
    steps = parser.add_subparsers(dest="step", required=True)
    steps.add_parser("plan").add_argument("--stage", choices=stages)
    steps.add_parser("scene", help="Szenenübersicht vom lokalen MCP-Add-on lesen")
    p = steps.add_parser("garment", help="Kleidung prüfen und optional mit GarmentCode ausgeben")
    p.add_argument("src", type=Path, help="Schnittteile in cm und Nahtpaare")
    p.add_argument("output", type=Path, nargs="?", help="Neuer JSON-Schnitt, ohne Ziel nur Eingabe prüfen")
    p.add_argument("--contract", type=Path, help="Für den Export geöffneter Modellauftrag")
    for step in ("remesh", "unwrap"):
        p = steps.add_parser(step)
        p.add_argument("src", type=Path)
        p.add_argument("output", type=Path)
        p.add_argument("--contract", type=Path, required=True)
        if step == "remesh":
            p.add_argument("--exe", type=Path, required=True)
            p.add_argument("--quads", type=int, required=True)
        else:
            p.add_argument("--node", default="node")
            p.add_argument("--wasm", type=Path, required=True, help="xatlas-wasm/dist/index.mjs")
    p = steps.add_parser("verify")
    p.add_argument("src", type=Path)
    for name in ("blender", "skills", "meshopt", "output"):
        p.add_argument("--" + name, type=Path)


def run(args):
    try:
        if args.step == "plan":
            print("Installation je Arbeitsschritt in docs/werkzeuge.md. Der Plan installiert nichts.")
            print("\n".join(plan(args.stage)))
            return
        if args.step == "scene":
            result = scene()
        elif args.step == "garment":
            import garment
            if args.output is not None:
                if not args.contract:
                    raise ValueError("Der GarmentCode-Export benötigt --contract für den Modellauftrag.")
                doc = contract.read(args.contract)
                contract.validate(doc, before="modell")
                if doc["version"] == 2:
                    contract.require(doc["clothing"]["mode"] == "GarmentCode",
                                     "GarmentCode ist für diesen Auftrag nicht aktiv")
                    contract.pattern_key(args.contract, args.output)
            result = garment.export(args.src, args.output)
            if args.output is not None and doc["version"] == 2:
                contract.register_pattern(args.contract, doc, args.output, result["sha256"])
        elif args.step == "verify":
            result = verify(args)
        else:
            task = "uv" if args.step == "unwrap" else "modell"
            contract.validate(contract.read(args.contract), before=task)
            if args.output.exists() or args.output.suffix.lower() != ".obj":
                raise ValueError("Einen neuen OBJ-Dateinamen wählen.")
            if args.step == "unwrap":
                result = unwrap(args.src, args.output, args.node, args.wasm)
            else:
                result = remesh(args.src, args.output, args.exe, args.quads)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (KeyError, TypeError, IndexError, struct.error, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Werkzeugprüfung unvollständig. {exc}") from exc
