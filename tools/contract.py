"""Lokale Aufgabenverträge für die Figurenproduktion. Python 3.9+, ohne Netzwerk."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

# Auftrag, Änderungsbereich, Ergebnis, Abnahmekriterium
TASKS = {
    "referenz": ("Referenzanalyse", "Vorgaben und Annahmen", "Maßblatt",
                 "Ansichten, Maße, Erkennungsmerkmale und Widersprüche erfasst"),
    "modell": ("Modellierung", "Körper und Anbauteile", "Editierbare Geometrie",
               "Teilzahl, Profil, Anschlüsse und Topologie geprüft. Graubilder je Baustufe neben dem Blatt "
               "angesehen, größte Abweichung korrigiert"),
    "gesicht": ("Formprüfung", "Gesicht und Silhouette", "Vergleich der Messpunkte",
                "Augen, Ausdruck und Außenkontur aus mehreren Richtungen abgeglichen. Form abgenommen, "
                "bevor UV und Material beginnen"),
    "uv": ("UV-Prüfung", "UV-Kanäle", "UV-Bericht",
           "Benötigte UVs auch nach dem Zusammenfügen nutzbar"),
    "material": ("Materialgestaltung", "Oberflächen", "Materialbelegung",
                 "Farbzonen, Texturen, Farbräume und Materialslots geprüft. Flache Farbansicht mit dem Blatt "
                 "verglichen"),
    "rig": ("Animation", "Skelett, Gewichte und Clips", "Bewegungsprüfung",
            "Extremposen, Kontakt und Schleifenübergang geprüft. Graubilder der Posen angesehen"),
    "vfx": ("Effekte", "Effektobjekte und Steuerung", "Schaltbare Effekte",
            "Anker, Zustände und Exportgrenzen geprüft"),
    "export": ("Exportprüfung", "Spielfassung als Kopie", "Geprüfter Export",
               "Geometrie, Maßstab, Materialien und Animation nach Rückimport geprüft"),
    "godot": ("Godot-Prüfung", "Import und Projektphysik", "Importbericht und Projektbericht",
               "GLB, Skelett, Höhe, Material und ggf. Cliplänge geprüft. Jolt Physics im Zielprojekt "
               "zur Laufzeit bestätigt, Bodentest und figurbezogene Kontakte dokumentiert"),
}
# Reihenfolge der Arbeit. Auf einer nicht abgenommenen Form wird nichts verfeinert.
ORDER = ("referenz", "modell", "gesicht", "uv", "material", "rig")


def template(character, profile=None, motion_required=False):
    tasks = {}
    for key, (role, scope, output, criterion) in TASKS.items():
        tasks[key] = dict(agent=role, scope=scope, deliverable=output, acceptance=criterion,
                          state="open", reviewer="", finding="", improvement="", evidence="")
    doc = dict(version=2, character=character, inputs="", protected="", tasks=tasks, changes=[],
                clothing={"mode": "GarmentCode", "patterns": {}, "mesh": ""})
    if profile:
        doc["pipeline_v2"] = dict(profile=profile, evidence={}, tool_run={
            "report": "", "target": "", "silhouette_config": "", "exceptions": {}})
    if motion_required:
        doc["motion"] = dict(required=True, profiles={}, input="", report="")
    return doc


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def evidenced(key, text, contract):
    """Ein Nachweis ist eine vorhandene Datei im Vertragsordner oder ein Messwert in Worten."""
    contract = contract.resolve()
    folder = contract.parent
    parts = [p.strip("\"'`()[]<>.,:") for p in re.split(r"[\s,;|]+", text)]
    for name in [text.strip(), *parts]:
        try:
            path = (folder / name.replace("\\", "/")).resolve()
            if name and folder in path.parents and path != contract and path.is_file() and path.stat().st_size:
                return
        except (OSError, ValueError):
            continue
    missing = [p for p in parts if re.search(r"\w\.(png|jpe?g|webp|mp4|json|txt|md|log|csv|glb|blend)$", p, re.I)]
    require(not missing, f"{key}: Nachweisdatei fehlt oder ist leer: " + ", ".join(missing)
            + ". Pfad relativ zum Vertragsordner angeben")
    require(len(text.strip()) >= 15 and re.search(r"\d", text),
            f"{key}: Prüfnachweis zu ungenau. Vorhandene Datei im Vertragsordner nennen, zum Beispiel "
            "r01/solid.png, oder den Messwert mit Zahl in mindestens 15 Zeichen beschreiben")


def validate(doc, before=None, path=None, measure=False):
    """Prüfe vor Arbeitsbeginn den Auftrag, vor Abnahme zusätzlich die Ergebnisse.

    measure gilt für Werkzeuge, die nur lesen. Sie dürfen auch Abgenommenes nachmessen.
    """
    require(isinstance(doc, dict) and type(doc.get("version")) is int
            and doc["version"] in (1, 2), "Unbekannter Vertrag")
    if doc["version"] == 2:
        clothing = doc.get("clothing")
        require(isinstance(clothing, dict) and clothing.get("mode") in ("GarmentCode", "outside")
                and isinstance(clothing.get("patterns"), dict), "Kleidungsauftrag fehlt")
        patterns = clothing["patterns"]
        if clothing["mode"] == "outside":
            require(not patterns and filled(clothing.get("reason")),
                    "Ausnahme für Kleidung begründen und keine Schnitte eintragen")
        elif not before:
            require(patterns and filled(clothing.get("mesh")),
                    "GarmentCode-Schnitt und Zuordnung am Mesh fehlen")
        for name, sha in patterns.items():
            require(filled(name) and filled(sha) and len(sha) == 64
                    and all(c in "0123456789abcdef" for c in sha), "Ungültiger Schnittnachweis")
    for field in ("character", "inputs", "protected"):
        require(filled(doc.get(field)), f"Vertrag ohne {field}")
    tasks = doc.get("tasks")
    require(isinstance(tasks, dict) and set(tasks) == set(TASKS), "Aufgabenliste unvollständig")
    require(before is None or before in TASKS, "Unbekannte Aufgabe")
    if "motion" in doc and before in (None, "rig"):
        motion = doc["motion"]
        require(isinstance(motion, dict) and {"required", "profiles", "input", "report"} <= set(motion) <= {"required", "profiles", "input", "report", "runtime"}
                and type(motion["required"]) is bool and isinstance(motion["profiles"], dict),
                "Ungültiger Motion-Vertrag")
        require(not motion["required"] or bool(motion["profiles"]), "Motion Brief vor Animation registrieren")
        if path:
            for name, sha in motion["profiles"].items():
                input_path = path.parent / name
                require(pattern_key(path, input_path) == name and name.endswith(".json"), "Motion Brief außerhalb des Vertrags")
                from animation_profile import read as read_motion
                _, actual = read_motion(input_path)
                require(actual == sha, "Motion Brief verändert; erneut registrieren und prüfen")
        if before is None and (motion["required"] or motion["profiles"]):
            require(filled(motion["input"]) and filled(motion["report"]), "Motion-Nachweis fehlt")
            require(tasks["rig"].get("state") == "accepted", "Motion-Rig muss abgenommen sein")

    changes = doc.get("changes")
    require(isinstance(changes, list), "Änderungsliste fehlt")
    for change in changes:
        require(isinstance(change, dict) and change.get("task") in tuple(TASKS)
                and all(filled(change.get(k)) for k in ("proposal", "impact", "alternative")),
                "Änderung ohne Aufgabe, Vorschlag, Auswirkung oder Alternative")
        if before and change["task"] != before:
            continue
        require(change.get("decision") in ("approved", "rejected") and filled(change.get("reply")),
                f"{change['task']}: Nutzerentscheidung fehlt")
        require(change["decision"] == "approved" or change.get("applied") is False,
                "Abgelehnte Änderung darf nicht umgesetzt sein")
        if not before:
            require(change.get("applied") is (change["decision"] == "approved"),
                    "Umsetzung und Nutzerentscheidung stimmen nicht überein")
    for key, task in tasks.items():
        if before and key != before:
            continue
        require(isinstance(task, dict), f"{key}: Vertrag fehlt")
        fields = ("agent", "scope", "deliverable", "acceptance")
        require(all(filled(task.get(k)) for k in fields), f"{key}: Auftrag unvollständig")
        if before:
            require(task.get("state") in ("open", "rework") + ("accepted",)*measure,
                    f"{key}: nicht zur Arbeit geöffnet")
            continue
        state = task.get("state")
        require(state in ("accepted", "outside", "blocked"), f"{key}: Abnahme fehlt")
        require(all(filled(task.get(k)) for k in ("reviewer", "finding", "improvement", "evidence")),
                f"{key}: Analyse, Verbesserung oder Prüfnachweis fehlt")
        if state == "accepted" and "pipeline_v2" in doc and path:
            evidenced(key, task["evidence"], path)
        if state == "outside":
            require(key not in ("referenz", "modell", "gesicht", "material"),
                    f"{key}: Grundprüfung ist erforderlich")
        if state == "blocked":
            require(key == "godot", f"{key}: offene Charakterarbeit")
            print("Godot ausstehend. Nur die fertige Blender-Figur ist prüfbar.", file=sys.stderr)


def digest(path):
    require(path.is_file() and path.stat().st_size > 0, f"Datei fehlt oder ist leer: {path}")
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def unique(pairs):
    values = dict(pairs)
    require(len(values) == len(pairs), "Doppelter Schlüssel im Vertrag")
    return values


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def pattern_key(path, output):
    root = path.resolve().parent
    try:
        key = output.resolve().relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("Schnitt im Vertragsordner oder einem Unterordner speichern") from exc
    require(output.resolve() != path.resolve() and key != ".", "Separate Schnittdatei wählen")
    return key


def register_pattern(path, doc, output, sha):
    """Ein erfolgreicher Export eröffnet die Prüfung der Stoffzuordnung erneut."""
    require(read(path) == doc, "Vertrag wurde während des Exports bearbeitet")
    validate(doc, before="modell")
    require(doc["version"] == 2 and doc["clothing"]["mode"] == "GarmentCode",
            "GarmentCode ist für diesen Auftrag nicht aktiv")
    key = pattern_key(path, output)
    require(sha == digest(output), "Schnitt wurde nach dem Export verändert")
    doc["clothing"]["patterns"][key] = sha
    doc["clothing"]["mesh"] = ""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save_motion(path, doc):
    """Atomic replacement within the contract directory; never touch source asset."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        target = Path(tmp.name)
    try:
        target.write_text(json.dumps(doc, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        os.replace(target, path)
    finally:
        target.unlink(missing_ok=True)


def register_motion_plan(path, spec):
    from animation_profile import read as read_motion
    doc = read(path)
    require(doc["tasks"]["rig"].get("state") in ("open","rework"), "Rig-Aufgabe für Motion Brief öffnen")
    key = pattern_key(path, spec)
    require(key.endswith(".json"), "Motion Brief muss JSON sein")
    p, sha = read_motion(spec)
    motion = doc.setdefault("motion", dict(required=True, profiles={}, input="", report=""))
    for existing in motion["profiles"]:
        if existing != key:
            other,_ = read_motion(path.parent/existing)
            require(other["clip_name"] != p["clip_name"], "Zwei Motion Briefs für denselben Clip")
    motion["profiles"][key] = sha
    motion["input"] = motion["report"] = ""
    motion.pop("runtime", None)
    save_motion(path, doc)


def verify_motion(path, doc, source=None, final=False):
    """Recompute the profile-driven and preexisting rig gate on exactly the named GLB."""
    from animation_profile import read as read_motion
    import glb_reader
    import rig_quality
    motion = doc["motion"]
    glb_path, report_path = (path.parent / motion[key] for key in ("input","report"))
    require(pattern_key(path, glb_path)==motion["input"] and pattern_key(path, report_path)==motion["report"],
            "Motion-Nachweise innerhalb Vertragsordner erforderlich")
    require(glb_path.suffix.lower()==".glb" and report_path.suffix.lower()==".json" and
            glb_path.resolve()!=report_path.resolve() and (source is None or report_path.resolve()!=source.resolve()),
            "Separate GLB und JSON erforderlich")
    proof=read(report_path);sha=digest(glb_path)
    require(proof.get("ok") is True and proof.get("sha256")==sha,"Motion-Prüfung fehlgeschlagen oder GLB geändert")
    profiles={}
    for name, expected in motion["profiles"].items():
        spec_path=path.parent/name
        require(pattern_key(path,spec_path)==name and name.endswith(".json"),"Motion Brief außerhalb des Vertrags")
        actual, hash_value=read_motion(spec_path)
        require(hash_value==expected,"Motion Brief verändert")
        require(actual["clip_name"] not in profiles,"Motion Clip doppelt")
        profiles[actual["clip_name"]]=(actual,hash_value)
    rows=proof.get("motion_profiles",[])
    require(len(rows)==len(profiles) and {r.get("clip"):r.get("profile_sha256") for r in rows}==
            {name:v[1] for name,v in profiles.items()} and all(r.get("ok") is True for r in rows),
            "Motion-Prüfbericht deckt nicht alle bestätigten Motion Briefs ab")
    speeds={k:p["speed_m_s"] for k,(p,_) in profiles.items() if p["locomotion_type"] in ("walk","run","crawl")}
    result, findings=rig_quality.inspect(glb_reader.read(glb_path),speeds=speeds,motion_profiles=profiles)
    require(not any(f["level"]=="problem" for f in findings),"Motion-Wiederholungsprüfung fehlgeschlagen")
    require({r["clip"]:r["clip_sha256"] for r in result["motion_profiles"]}==
            {r["clip"]:r["clip_sha256"] for r in rows},"Motion-Clip-Nachweis verändert")
    if "pipeline_v2" in doc and "godot" in doc["pipeline_v2"]["evidence"]:
        require((path.parent/doc["pipeline_v2"]["evidence"]["godot"]["input"]).resolve()==glb_path.resolve(),
                "Motion und Godot müssen dieselbe GLB prüfen")
    receipt = dict(input=sha, report=digest(report_path), profiles=dict(motion["profiles"]))
    runtime = motion.get("runtime", {})
    require(isinstance(runtime, dict), "Ungültige Motion-Runtime-Nachweise")
    if final and motion["required"] and doc.get("pipeline_v2", {}).get("profile") == "organic":
        require(set(runtime)==set(profiles), "Godot-Motion-Nachweise für jeden Clip erforderlich")
    if runtime:
        import godot_motion_receipt
        receipt["runtime"] = {}
        for clip, name in runtime.items():
            require(clip in profiles, "Unbekannter Runtime-Clip")
            runtime_path=path.parent/name
            require(pattern_key(path,runtime_path)==name and name.endswith(".json"), "Runtime-Nachweis außerhalb des Vertrags")
            data=read(runtime_path)
            spec, spec_sha=profiles[clip]
            require(data.get("ok") is True and data.get("scope")=="isolated_godot_playback_flat_code_or_root"
                    and data.get("sha256")==sha and data.get("profile_sha256")==spec_sha
                    and all(godot_motion_receipt.checks(data,spec).values()),
                    "Godot-Motion-Nachweis fehlgeschlagen oder veraltet")
            receipt["runtime"][clip]=digest(runtime_path)
    return receipt


def register_motion_proof(path, glb, report):
    doc=read(path)
    require(doc["tasks"]["rig"].get("state") in ("open","rework"), "Rig-Aufgabe für Motion Nachweis öffnen")
    require("motion" in doc and doc["motion"]["profiles"], "Motion Brief zuerst registrieren")
    doc["motion"]["input"]=pattern_key(path,glb)
    doc["motion"]["report"]=pattern_key(path,report)
    doc["motion"].pop("runtime",None)
    verify_motion(path,doc)
    save_motion(path,doc)


def register_motion_runtime(path, report):
    doc=read(path)
    require(doc["tasks"]["rig"].get("state") in ("open","rework"), "Rig-Aufgabe für Runtime-Nachweis öffnen")
    require("motion" in doc and filled(doc["motion"]["report"]), "Motion-Nachweis zuerst registrieren")
    key=pattern_key(path,report)
    require(key.endswith(".json"), "Runtime-Nachweis muss JSON sein")
    clip=read(report).get("clip")
    require(filled(clip), "Runtime-Clip fehlt")
    doc["motion"].setdefault("runtime",{})[clip]=key
    verify_motion(path,doc)
    save_motion(path,doc)


def check(path, source, seal=False):
    """Bindet die Abnahme an genau diese Quelldatei und diesen Vertrag."""
    record = path.with_suffix(path.suffix + ".ready")
    require(source.resolve() not in (path.resolve(), record.resolve()), "Separate Quelle angeben")
    doc = read(path)
    validate(doc, path=path)
    if doc["version"] == 2:
        for key, sha in doc["clothing"]["patterns"].items():
            output = path.parent / key
            require(pattern_key(path, output) == key and output.resolve() != source.resolve()
                    and output.suffix.lower() == ".json" and digest(output) == sha,
                    f"GarmentCode-Schnitt verändert oder ungültig {key}")
            import garment
            garment.validate_pattern(read(output))
    proof = dict(contract=digest(path), source=digest(source))
    if doc.get("motion",{}).get("profiles"):
        proof["motion"] = verify_motion(path,doc,source,final=True)
    if "pipeline_v2" in doc:
        import pipeline_v2
        config = doc["pipeline_v2"]
        profile = config["profile"]
        require(profile in pipeline_v2.PROFILES, "Unbekanntes Prüfprofil")
        required = {"pixel", "godot"} | ({"modules"} if profile == "mechanical" else set())
        require(set(config["evidence"]) == required, "Pipeline-2.0-Nachweise unvollständig")
        proof["pipeline_v2"] = {}
        for key in sorted(required):
            entry = config["evidence"][key]
            report = path.parent / entry["report"]
            measured = path.parent / entry["input"]
            require(pattern_key(path, report) == entry["report"] and
                    pattern_key(path, measured) == entry["input"], "Nachweise im Vertragsordner halten")
            require(report.resolve() != measured.resolve() and report.resolve() != source.resolve(),
                    "Separate Nachweisdateien nötig")
            data = read(report)
            require(data.get("ok") is True, f"{key}: Prüfung nicht bestanden")
            if key == "godot":
                pipeline_v2.check_evidence(report, measured, profile)
                require(measured.suffix.lower() == ".glb", "Godot-Nachweis benötigt GLB")
            else:
                require(data.get("input_sha256") == digest(measured), f"{key}: Eingabe verändert")
                recomputed = (pipeline_v2.pixel_check if key == "pixel" else pipeline_v2.module_check)(read(measured))
                require(recomputed["ok"] is True, f"{key}: Wiederholungsprüfung fehlgeschlagen")
            proof["pipeline_v2"][key] = dict(report=digest(report), input=digest(measured))
        require(doc["tasks"]["godot"]["state"] == "accepted", "Pipeline 2.0 fordert Godot-Abnahme")

        # Legacy contracts without a round remain readable.
        if "tool_run" in config:
            import tool_run
            proof["tool_run"] = tool_run.verify_summary(
                path, source, path.parent/config["evidence"]["godot"]["input"], profile, config["tool_run"])

    if seal:
        record.write_text(json.dumps(proof), encoding="utf-8")
    else:
        require(record.is_file() and read(record) == proof,
                "Abnahme fehlt oder Stand verändert. Betroffene Aufgaben erneut prüfen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "before", "seal", "check", "motion-plan", "motion-proof", "motion-runtime"):
        cmd = sub.add_parser(name)
        cmd.add_argument("contract", type=Path)
        if name == "init":
            cmd.add_argument("character")
            cmd.add_argument("--profile", choices=("organic", "rigid", "mechanical"))
            cmd.add_argument("--motion-required", action="store_true", help="Motion Brief für beauftragte Animation verpflichtend")
        elif name == "before":
            cmd.add_argument("task", choices=TASKS)
        elif name == "motion-plan":
            cmd.add_argument("spec", type=Path)
        elif name == "motion-proof":
            cmd.add_argument("glb", type=Path);cmd.add_argument("report", type=Path)
        elif name == "motion-runtime":
            cmd.add_argument("report", type=Path)
        else:
            cmd.add_argument("source", type=Path)
    args = parser.parse_args()
    path = args.contract
    if args.action == "init":
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:
            json.dump(template(args.character, args.profile, args.motion_required), file, indent=2, ensure_ascii=False)
        print(path)
        if not args.profile:
            print("Hinweis: Vertrag ohne Prüfprofil angelegt. Konturmessung, Werkzeugrunde, Godot-Nachweis und "
                  "die Prüfung der Nachweisdateien fehlen darin.\nFür eine neue Figur unter neuem Dateinamen: "
                  f'python tools/contract.py init NEU.json "{args.character}" --profile organic '
                  "(rigid für starre, mechanical für bewegliche Technik)", file=sys.stderr)
    elif args.action == "before":
        doc = read(path)
        validate(doc, before=args.task, path=path)
        print("Auftrag geprüft:", args.task)
        earlier = ORDER[:ORDER.index(args.task)] if args.task in ORDER and "pipeline_v2" in doc else ()
        still_open = [key for key in earlier if doc["tasks"][key].get("state") not in ("accepted", "outside")]
        if still_open:
            print("Hinweis: Noch nicht abgenommen: " + ", ".join(still_open)
                  + ". Erst Form, dann UV, Material, Rig und Animation.", file=sys.stderr)
    elif args.action == "motion-plan":
        register_motion_plan(path,args.spec);print("Motion Brief registriert.")
    elif args.action == "motion-proof":
        register_motion_proof(path,args.glb,args.report);print("Motion Nachweis registriert.")
    elif args.action == "motion-runtime":
        register_motion_runtime(path,args.report);print("Godot-Motion-Nachweis registriert.")
    else:
        check(path, args.source, seal=args.action == "seal")
        print("Stand gebunden." if args.action == "seal" else "Abschlussrender für diese Quelle freigegeben.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
