"""Prüft UV, Material, Rig und Animation direkt an der exportierten GLB. Benötigt NumPy und Pillow.

python tools/figur_pruefung.py figur.glb --report .local/figur.json --palette .local/palette.json --uv-image .local/uv.png

Exitcode 0 ohne Problem, 1 bei Problemen, 2 bei ungültiger Eingabe. Grenzwerte: docs/figurpruefung.md.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import textwrap

AREAS = {"uv": "UV", "material": "Material", "rig": "Rig", "animation": "Animation"}
LEVELS = {"problem": "PROBLEM", "hinweis": "Hinweis", "gut": "gut", "info": "info"}


def load(path):
    from contract import unique

    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def set_limits(path, modules):
    """Ersetzt Startwerte projektweise: {"uv_coverage": [0.4, 0.2]}."""
    changes = load(path) if path else {}
    if not isinstance(changes, dict):
        raise ValueError("Grenzwerte als Objekt mit NAME: [Hinweis, Problem] angeben.")
    limits = {name: (m, m.LIMITS[name]) for m in modules for name in m.LIMITS}
    for name, pair in changes.items():
        if name not in limits:
            raise ValueError(f"Unbekannter Grenzwert {name}. Bekannt: {', '.join(sorted(limits))}")
        valid = isinstance(pair, list) and len(pair) == 2 and all(
            type(v) in (int, float) and math.isfinite(v) for v in pair if v is not None)
        if not valid or pair[0] is None:
            raise ValueError(f"{name}: zwei Zahlen [Hinweis, Problem] erwartet.")
        # Die Reihenfolge sagt, ob große oder kleine Werte schlecht sind.
        note, bad = limits[name][1]
        falling = bad is not None and note > bad
        ordered = pair[1] is not None and pair[0] > pair[1] if falling else pair[1] is None or pair[0] <= pair[1]
        if not ordered:
            raise ValueError(f"{name}: {'kleine' if falling else 'große'} Werte sind schlecht, die Grenze für den "
                             f"Hinweis muss {'über' if falling else 'unter'} der für das Problem liegen.")
        limits[name][0].LIMITS[name] = tuple(pair)
    return {name: list(m.LIMITS[name]) for name, (m, _) in limits.items()}


def read_speeds(items):
    """Aus 0.8 oder GEHEN=0.8 wird {Clip: Vorschub}. Der Schlüssel None gilt für alle erkannten Laufclips."""
    speeds = {}
    for item in items or ():
        name, _, value = item.rpartition("=")
        try:
            speed = float(value.replace(",", "."))
        except ValueError:
            speed = math.nan
        if not math.isfinite(speed) or ("=" in item and not name) or (name or None) in speeds:
            raise ValueError(f"--speed {item}: eine Zahl in m/s oder CLIP=ZAHL erwartet, jeden Clip nur einmal.")
        speeds[name or None] = speed
    return speeds


def inspect(path, args):
    import glb_reader
    import material_quality
    import rig_quality
    import uv_quality
    import animation_profile

    modules = (uv_quality, material_quality, rig_quality)
    saved = [dict(m.LIMITS) for m in modules]
    try:
        report = dict(limits=set_limits(args.limits, modules))
        palette = material_quality.check_palette(load(args.palette)) if args.palette else None
        glb = glb_reader.read(path)
        findings = []
        motion_files = getattr(args, "motion_profile", None) or []
        if motion_files and "rig" not in args.only:
            raise ValueError("--motion-profile benötigt --only rig oder die Standardprüfung")
        profiles = {}
        speeds = read_speeds(args.speed)
        loops = args.loop
        for profile_file in motion_files:
            profile, sha = animation_profile.read(profile_file)
            name = profile["clip_name"]
            if name in profiles:
                raise ValueError(f"Motion-Brief doppelt: {name}")
            if name in speeds and not math.isclose(speeds[name], profile["speed_m_s"]):
                raise ValueError(f"--speed widerspricht Motion-Brief {name}")
            if None in speeds and not math.isclose(speeds[None], profile["speed_m_s"]):
                raise ValueError(f"--speed widerspricht Motion-Brief {name}")
            if loops is not None and (name in loops) != profile["loop"]:
                raise ValueError(f"--loop widerspricht Motion-Brief {name}")
            if args.ground is not None and not math.isclose(args.ground, profile["ground_m"]):
                raise ValueError(f"--ground widerspricht Motion-Brief {name}")
            if args.feet and any(profile["bone_mapping"][c["role"]] not in args.feet for c in profile["contacts"]):
                raise ValueError(f"--feet widerspricht Motion-Brief {name}")
            profiles[name] = (profile, sha)
            if profile["locomotion_type"] in ("walk", "run", "crawl"):
                speeds[name] = profile["speed_m_s"]
        report["figure"] = dict(
            triangles=sum(len(p.tri) for p in glb.parts), parts=len(glb.parts), materials=len(glb.materials),
            joints=sum(map(len, glb.skin_slots)), clips=[c.name for c in glb.clips])
        if "uv" in args.only:
            report["uv"], new = uv_quality.inspect(
                glb, grid=args.grid, size=args.texture_size, tiled=args.tiled, stacked_ok=args.stacked_ok,
                untextured_ok=args.untextured_ok, image=args.uv_image)
            findings += new
        if "material" in args.only:
            report["material"], new = material_quality.inspect(glb, palette)
            findings += new
        if "rig" in args.only:
            report["rig"], new = rig_quality.inspect(
                glb, feet=args.feet, speeds=speeds, ground=args.ground, loops=loops, motion_profiles=profiles)
            findings += new
            if profiles:
                report["motion_profiles"] = report["rig"].pop("motion_profiles")
    finally:
        for module, limits in zip(modules, saved):
            module.LIMITS.update(limits)
    order = list(LEVELS)
    findings.sort(key=lambda f: (list(AREAS).index(f["area"]), order.index(f["level"])))
    report["findings"] = findings
    report["counts"] = {level: sum(f["level"] == level for f in findings) for level in LEVELS}
    report["ok"] = not report["counts"]["problem"]
    return report


def grouped(findings):
    """Gleiche Clipbefunde einmal zeigen, mit dem stärksten Fall und den übrigen Clips dahinter."""
    groups = {}
    for number, item in enumerate(findings):
        key = (item["code"], item["level"]) if item["area"] == "animation" else number
        groups.setdefault(key, []).append(item)
    for items in groups.values():
        worst = max(items, key=lambda f: abs(f.get("value") or 0))
        yield worst, [f["where"].replace("Clip ", "") for f in items if f is not worst]


def table(name, report, width=110):
    """Kurze Übersicht: Stand, Ort, Messwert und darunter die Maßnahme."""
    from glb_reader import number

    figure = report["figure"]
    size = f", {report['rig']['height_m']:.2f} m hoch".replace(".", ",") if "rig" in report else ""
    lines = [f"{name}: {figure['triangles']:,} Dreiecke".replace(",", ".")
             + f", {number(figure['materials'], 'Material', 'Materialien')}, "
             f"{number(figure['joints'], 'Gelenk', 'Gelenke')}, {number(len(figure['clips']), 'Clip', 'Clips')}{size}"]
    area = None
    for item, others in grouped(report["findings"]):
        if item["area"] != area:
            area = item["area"]
            lines += ["", AREAS[area]]
        lines += textwrap.wrap(f"{item['where']}: {item['text']}", width, initial_indent=f"  {LEVELS[item['level']]:8} ",
                               subsequent_indent=" "*11)
        if others:
            more = ", ".join(others[:6])+(f" und {len(others)-6} weitere" if len(others) > 6 else "")
            lines += textwrap.wrap("Ebenso: "+more, width, initial_indent=" "*11, subsequent_indent=" "*19)
        if item["action"]:
            lines += textwrap.wrap("Tun: "+item["action"], width, initial_indent=" "*11, subsequent_indent=" "*16)
    counts = report["counts"]
    lines += ["", f"Ergebnis: {number(counts['problem'], 'Problem', 'Probleme')}, "
              f"{number(counts['hinweis'], 'Hinweis', 'Hinweise')}. "
              + ("Kein Grenzwert für Probleme überschritten." if report["ok"] else "Bitte beheben und erneut prüfen.")]
    return "\n".join(lines)


def plain(value):
    """NumPy-Zahlen und Tupel für JSON umwandeln."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if hasattr(value, "item"):
        value = value.item()
    return round(value, 6) if isinstance(value, float) else value


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("glb", type=Path)
    cli.add_argument("--report", type=Path, help="JSON-Bericht mit allen Messwerten")
    cli.add_argument("--palette", type=Path, help="Blattfarben aus material_quality.py palette")
    cli.add_argument("--uv-image", type=Path, help="PNG mit UV-Layout und eingefärbter Verzerrung")
    cli.add_argument("--only", nargs="+", choices=("uv", "material", "rig"), default=("uv", "material", "rig"),
                     help="Nur diese Bereiche prüfen, rig umfasst die Clips")
    cli.add_argument("--texture-size", type=int, default=2048, help="Angenommene Größe ohne Textur, Standard 2048")
    cli.add_argument("--grid", type=int, default=1024, help="Messraster der UV-Fläche, Standard 1024")
    cli.add_argument("--stacked-ok", action="store_true", help="Deckungsgleiche UV-Inseln sind gewollt")
    cli.add_argument("--untextured-ok", action="store_true", help="UV-Befunde ohne Textur nur als Info melden")
    cli.add_argument("--tiled", nargs="+", default=(), metavar="MATERIAL", help="Materialien mit gewollter Wiederholung")
    cli.add_argument("--feet", nargs="+", metavar="GELENK", help="Fußgelenke, sonst Erkennung am Namen")
    cli.add_argument("--speed", nargs="+", metavar="[CLIP=]M/S",
                     help="Vorschub in m/s nach +Z, je Clip mit Gehen=0.8. Ohne Namen für alle Laufclips, "
                          "sonst aus den Standphasen geschätzt")
    cli.add_argument("--ground", type=float, help="Bodenhöhe in m, sonst tiefster Punkt der Ruhelage")
    cli.add_argument("--loop", nargs="+", metavar="CLIP", help="Clips mit Schleife, sonst Erkennung am Namen")
    cli.add_argument("--limits", type=Path, help='JSON mit eigenen Grenzwerten, zum Beispiel {"uv_coverage": [0.4, 0.2]}')
    cli.add_argument("--motion-profile", type=Path, action="append", help="Validierter Motion Brief je Clip; wiederholbar")
    args = cli.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # Ältere Windows-Konsolen kennen nicht jedes Zeichen.
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        print("NumPy und Pillow fehlen: python -m pip install numpy pillow", file=sys.stderr)
        return 2
    try:
        if not 128 <= args.grid <= 4096 or not 16 <= args.texture_size <= 16384:
            raise ValueError("--grid von 128 bis 4096 und --texture-size von 16 bis 16384 angeben.")
        read_speeds(args.speed)
        if args.ground is not None and not math.isfinite(args.ground):
            raise ValueError("--ground braucht eine endliche Zahl.")
        targets = [p.resolve() for p in (args.report, args.uv_image) if p]
        inputs = {p.resolve() for p in (args.glb, args.palette, args.limits, *(args.motion_profile or [])) if p}
        if inputs & set(targets) or len(set(targets)) != len(targets):
            raise ValueError("Bericht und UV-Bild brauchen eigene Dateinamen.")
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
        report = dict(file=args.glb.name, sha256=hashlib.sha256(args.glb.read_bytes()).hexdigest(),
                      **inspect(args.glb, args))
        if args.report:
            args.report.write_text(json.dumps(plain(report), ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                   encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Figurprüfung nicht abgeschlossen: {exc}", file=sys.stderr)
        return 2
    print(table(args.glb.name, report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
