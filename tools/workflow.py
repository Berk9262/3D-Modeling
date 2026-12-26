"""Gemeinsames Wissen lesen, prüfen und freigegebene Beiträge einreichen."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import pipeline
import pipeline_v2

ROOT = Path(__file__).resolve().parents[1]
REPO = "Berk9262/3D-Modeling"
STAGES = ("referenz", "modell", "uv", "material", "rig", "godot", "vfx")
SHEETS = {
    "figur": ("01-ansichten", "02-modellierdetails", "03-material-und-effekte"),
    "kleidung": ("01-koerper", "02-kleidung", "03-ausruestung"),
}
FIELDS = ("id", "title", "stage", "versions", "context", "symptom", "fix", "check", "evidence", "limits")
LABELS = ("ID", "Titel", "Phase", "Versionen", "Geltungsbereich", "Beobachtung", "Korrektur", "Wiederholungstest", "Beleg", "Grenze")
LOCAL = ROOT / ".local"


def load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Doppeltes Feld: {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def validate(card):
    if not isinstance(card, dict) or set(card) != set(FIELDS):
        raise ValueError("Erwartete Felder: " + ", ".join(FIELDS))
    for key in FIELDS:
        value = card[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 1600:
            raise ValueError(f"{key} benötigt Text mit maximal 1600 Zeichen.")
        if any(ord(c) < 32 for c in value) or value != value.strip():
            raise ValueError(f"Unerwartetes Leer- oder Steuerzeichen in {key}.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", card["id"]) or len(card["id"]) > 72:
        raise ValueError("Die ID benötigt kurze Kleinbuchstaben, Zahlen und Bindestriche.")
    if card["stage"] not in STAGES or len(card["title"]) > 100:
        raise ValueError("Unbekannte Phase oder Titel über 100 Zeichen.")
    return card


def library():
    cards = []
    for path in sorted((ROOT / "knowledge").glob("*.json")):
        card = validate(load(path))
        if path.stem != card["id"]:
            raise ValueError(f"Dateiname und ID stimmen bei {path.name} nicht überein.")
        cards.append(card)
    if not cards:
        raise ValueError("Die Wissenssammlung enthält keine Karten.")
    return cards


def markdown(card):
    return "\n\n".join(f"**{label}**\n\n{card[key]}" for key, label in zip(FIELDS, LABELS))


def share(card):
    payload = json.dumps(card, ensure_ascii=False, sort_keys=True).encode()
    fingerprint = hashlib.sha256(payload).hexdigest()[:16]
    marker = f"EW-{fingerprint}"
    cmd = ["gh", "issue", "list", "--repo", REPO, "--state", "all", "--search",
           f'"{marker}" in:title', "--json", "title,url"]
    try:
        prior = json.loads(subprocess.run(cmd, check=True, capture_output=True, encoding="utf-8").stdout)
    except FileNotFoundError as exc:
        raise SystemExit("Zum Senden GitHub CLI (gh) installieren und mit gh auth login anmelden "
                         "oder das Formular in CONTRIBUTING.md verwenden. Kein Beitrag gesendet.") from exc
    for item in prior:
        if f"[{marker}]" in item["title"]:
            print(item["url"])
            return
    body = markdown(card) + "\n\n### Karte für die Prüfung\n\n```json\n" + json.dumps(
        card, ensure_ascii=False, indent=2) + "\n```\n"
    subprocess.run(["gh", "issue", "create", "--repo", REPO,
                    "--title", f"[Erfahrung] {card['title']} [{marker}]", "--body-file", "-"],
                   input=body.encode("utf-8"), check=True)


def quality_prompt(stage=None):
    guide = (ROOT / "docs" / "qualitaet.md").read_text(encoding="utf-8")
    sections = {}
    for block in guide.split("\n## ")[1:]:
        title, _, body = block.partition("\n")
        if title in sections or not body.strip():
            raise ValueError(f"Qualitätsstandard: doppelter oder leerer Abschnitt {title}")
        sections[title] = body.strip()
    for title in ("Anwendung", *STAGES):
        if title not in sections:
            raise ValueError(f"Qualitätsstandard: Abschnitt {title} fehlt")
    phases = (stage,) if stage else STAGES
    return "\n\n".join(["## Qualitätsprüfung", sections["Anwendung"]] + [
        f"### Prüfung für {phase}\n\n{sections[phase]}" for phase in phases
    ]).replace("](aufgabenvertrag.md)", "](docs/aufgabenvertrag.md)")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("check")
    pipeline.register(sub.add_parser("pipeline", help="Lokale Blender- und Mesh-Werkzeuge"), STAGES)
    pipeline_v2.register(sub.add_parser("v2", help="Pipeline 2.0 Qualitätsgates und Planung"))
    sheet = sub.add_parser("sheet", help="Eine kopierbare Bildvorlage mit ihren benötigten Referenzen anzeigen")
    sheet.add_argument("nummer", choices=("01", "02", "03"))
    sheet.add_argument("--reihe", choices=SHEETS, default="figur")
    for name in ("list", "prompt"):
        sub.add_parser(name).add_argument("--stage", choices=STAGES)
    new = sub.add_parser("new")
    new.add_argument("--out", type=Path, default=LOCAL / "erkenntnis.json")
    consent = sub.add_parser("consent")
    consent.add_argument("choice", choices=("on", "off", "status"))
    for name in ("preview", "finish", "share"):
        cmd = sub.add_parser(name)
        cmd.add_argument("file", type=Path)
        if name == "share":
            cmd.add_argument("--submit", action="store_true", help="Diesen Beitrag öffentlich als Issue senden")
    args = cli.parse_args()
    if args.action == "v2":
        return pipeline_v2.run(args)
    if args.action == "pipeline":
        return pipeline.run(args)
    if args.action == "sheet":
        name = SHEETS[args.reihe][int(args.nummer) - 1]
        print((ROOT / "prompts" / "sheets" / f"{name}.md").read_text(encoding="utf-8").rstrip())
        return
    preference = LOCAL / "sharing.json"
    if args.action == "consent":
        if args.choice != "status":
            LOCAL.mkdir(exist_ok=True)
            preference.write_text(json.dumps({"repository": REPO, "enabled": args.choice=="on"}), encoding="utf-8")
        print(f"Freigabe für {REPO}: {sharing_enabled(preference)}")
        return
    if args.action == "new":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as dest:
            json.dump(dict.fromkeys(FIELDS, ""), dest, indent=2)
        print(args.out)
        return
    if args.action in ("preview", "finish", "share"):
        card = validate(load(args.file))
        print(markdown(card), flush=True)
        should_send = (args.action=="finish" and sharing_enabled(preference)) or (
            args.action=="share" and args.submit)
        if should_send:
            share(card)
        else:
            print("\nLokal geprüft. Zum Veröffentlichen: share DATEI --submit")
        return
    cards = library()
    if args.action == "check":
        quality_prompt()
        print(f"{len(cards)} Wissenskarten geprüft.")
        return
    selected = [c for c in cards if not args.stage or c["stage"]==args.stage]
    if args.action == "list":
        for card in selected:
            print(f"{card['stage']:8} {card['id']}  {card['title']}")
    else:
        print((ROOT / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2].strip())
        print("\n" + quality_prompt(args.stage))
        print("\n## Werkzeuge und Voraussetzungen für diese Phase")
        for entry in pipeline.plan(args.stage):
            print("- " + entry)
        print("\n## Bestätigte Erfahrungen für diesen Auftrag")
        for card in selected:
            print("\n" + markdown(card))
        if not selected:
            print("Für diese Phase liegt noch keine bestätigte Karte vor.")


def sharing_enabled(pref):
    if not pref.exists():
        return False
    return load(pref) == {"repository": REPO, "enabled": True}


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
