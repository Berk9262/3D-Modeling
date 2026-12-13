"""Lokale Aufgabenverträge für die Figurenproduktion. Python 3.9+, ohne Netzwerk."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

# Auftrag, Änderungsbereich, Ergebnis, Abnahmekriterium
TASKS = {
    "referenz": ("Referenzanalyse", "Vorgaben und Annahmen", "Maßblatt",
                 "Ansichten, Maße, Erkennungsmerkmale und Widersprüche erfasst"),
    "modell": ("Modellierung", "Körper und Anbauteile", "Editierbare Geometrie",
               "Teilzahl, Profil, Anschlüsse und Topologie geprüft"),
    "gesicht": ("Formprüfung", "Gesicht und Silhouette", "Vergleich der Messpunkte",
                "Augen, Ausdruck und Außenkontur aus mehreren Richtungen abgeglichen"),
    "uv": ("UV-Prüfung", "UV-Kanäle", "UV-Bericht",
           "Benötigte UVs auch nach dem Zusammenfügen nutzbar"),
    "material": ("Materialgestaltung", "Oberflächen", "Materialbelegung",
                 "Farbzonen, Texturen, Farbräume und Materialslots geprüft"),
    "rig": ("Animation", "Skelett, Gewichte und Clips", "Bewegungsprüfung",
            "Extremposen, Kontakt und Schleifenübergang geprüft"),
    "vfx": ("Effekte", "Effektobjekte und Steuerung", "Schaltbare Effekte",
            "Anker, Zustände und Exportgrenzen geprüft"),
    "export": ("Exportprüfung", "Spielfassung als Kopie", "Geprüfter Export",
               "Geometrie, Maßstab, Materialien und Animation nach Rückimport geprüft"),
    "godot": ("Godot-Prüfung", "Import und Projektphysik", "Importbericht und Projektbericht",
               "GLB, Skelett, Höhe, Material und ggf. Cliplänge geprüft. Jolt Physics im Zielprojekt "
               "zur Laufzeit bestätigt, Bodentest und figurbezogene Kontakte dokumentiert"),
}


def template(character):
    tasks = {}
    for key, (role, scope, output, criterion) in TASKS.items():
        tasks[key] = dict(agent=role, scope=scope, deliverable=output, acceptance=criterion,
                          state="open", reviewer="", finding="", improvement="", evidence="")
    return dict(version=1, character=character, inputs="", protected="", tasks=tasks, changes=[])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def validate(doc, before=None):
    """Prüfe vor Arbeitsbeginn den Auftrag, vor Abnahme zusätzlich die Ergebnisse."""
    require(isinstance(doc, dict) and doc.get("version") == 1, "Unbekannter Vertrag")
    for field in ("character", "inputs", "protected"):
        require(filled(doc.get(field)), f"Vertrag ohne {field}")
    tasks = doc.get("tasks")
    require(isinstance(tasks, dict) and set(tasks) == set(TASKS), "Aufgabenliste unvollständig")
    require(before is None or before in TASKS, "Unbekannte Aufgabe")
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
            require(task.get("state") in ("open", "rework"), f"{key}: nicht zur Arbeit geöffnet")
            continue
        state = task.get("state")
        require(state in ("accepted", "outside", "blocked"), f"{key}: Abnahme fehlt")
        require(all(filled(task.get(k)) for k in ("reviewer", "finding", "improvement", "evidence")),
                f"{key}: Analyse, Verbesserung oder Prüfnachweis fehlt")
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


def check(path, source, seal=False):
    """Bindet die Abnahme an genau diese Quelldatei und diesen Vertrag."""
    record = path.with_suffix(path.suffix + ".ready")
    require(source.resolve() not in (path.resolve(), record.resolve()), "Separate Quelle angeben")
    validate(read(path))
    proof = dict(contract=digest(path), source=digest(source))
    if seal:
        record.write_text(json.dumps(proof), encoding="utf-8")
    else:
        require(record.is_file() and read(record) == proof,
                "Abnahme fehlt oder Stand verändert. Betroffene Aufgaben erneut prüfen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "before", "seal", "check"):
        cmd = sub.add_parser(name)
        cmd.add_argument("contract", type=Path)
        if name == "init":
            cmd.add_argument("character")
        elif name == "before":
            cmd.add_argument("task", choices=TASKS)
        else:
            cmd.add_argument("source", type=Path)
    args = parser.parse_args()
    path = args.contract
    if args.action == "init":
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:
            json.dump(template(args.character), file, indent=2, ensure_ascii=False)
        print(path)
    elif args.action == "before":
        validate(read(path), before=args.task)
        print("Auftrag geprüft:", args.task)
    else:
        check(path, args.source, seal=args.action == "seal")
        print("Stand gebunden." if args.action == "seal" else "Abschlussrender für diese Quelle freigegeben.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
