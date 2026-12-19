# Gemeinsame Blender → Godot → Codex Pipeline

Diese Erweiterung verbindet die zehn Repositories über einen versionierten
Quellcode-Lock, isolierte Werkzeugumgebungen, geprüfte Dateihandoffs und die
bestehenden Aufgabenverträge. Sie ist kein monolithisches KI-Modell. Die Forks
bleiben unverändert. Kein kostenpflichtiger API-Aufruf, kein automatisches
Veröffentlichen von Modellen/Erfahrungen und kein automatisches Installieren
oder Ausführen fremder Skills.

## Architektur und Zuständigkeiten

| Repository | Aufgabe | Übergabe |
|---|---|---|
| 3D-Modeling | Zentraler Orchestrator, Aufgabenvertrag, Wissenskarten, UV-/Importprüfung | Sheets, GLB, Berichte |
| awesome-gamedev-agent-skills | Codex-Router für Godot, Game Loop/Playtests | Agentenplan, Spieltest |
| dream-loop | Visueller Kritiker nach technischer Freigabe | Abschlussbild und Befund |
| TRELLIS.2 | Optionales Bild-zu-3D | Roh-GLB mit PBR |
| MeshAnythingV2 | Optionaler Low-Poly-Kandidat oder LOD | Normalisiertes OBJ ohne Originalmaterial |
| UniRig | Optionales Skelett, Skinning, Merge | FBX, dann GLB |
| JoltPhysics | Referenzquellcode; Godot 4.4+ nutzt eingebautes Jolt | Physikbericht |
| recastnavigation | Referenzquellcode; Godot nutzt eingebaute Recast-Navigation | NavMesh und Pfadbericht |
| Effekseer | Effekt-Editor; stabile kompatible Version wählen (master ist Entwicklung) | .efkefc und Ressourcen |
| EffekseerForGodot4 | GDExtension im Godot-Projekt | Emitter, Effektressourcen, Playtest |

Die im Lock erfassten Commits sind der überprüfte Ausgangspunkt, **kein**
Kompatibilitäts- oder Sicherheitszertifikat. Release-Binaries und Modellgewichte
sind separat zu versionieren und zu prüfen. Jolt/Recast-Forks werden nicht in
Godot hineinkompiliert. Blender ist der Master für finale Form, Maße, UV,
Material, Rig und Animation. TRELLIS generiert aus einem Einzelbild, nicht aus
einem pixelgenauen Sechsansichten-Satz.

## Start

Im Stammordner dieses Repositories mit Python 3.9+:

    python tools/unified_pipeline.py plan
    python tools/unified_pipeline.py doctor
    python tools/unified_pipeline.py sync

Der letzte Befehl klont die neun Abhängigkeiten auf die fixierten Commits,
überschreibt keine bestehenden Checkouts und installiert keine Dependencies.
Windows nutzt standardmäßig D:\Claude\Claude\repositories; unter Linux/WSL
kann `--store /mnt/d/Claude/Claude/repositories` **vor** dem Unterbefehl
gesetzt werden. Ein nicht erreichbares Repository stoppt den Pull; kein TLS-Bypass.
Bevor du Submodule nachinstallierst, prüfe .gitmodules und die jeweiligen Lizenzen:
Trellis und EffekseerForGodot4 benötigen ggf. `git submodule update --init --recursive`
im jeweiligen Checkout. Nachträgliche Versionswechsel müssen bewusst im Lock
aktualisiert und neu geprüft werden. Der Hub selbst wechselt nie den Branch.

## Getrennte Umgebungen

Aus den README-Dateien der fixierten Projekte:

- TRELLIS.2: Linux (Windows allenfalls WSL nach Kompatibilitätstest), NVIDIA
  mindestens 24 GB VRAM, CUDA 12.4 empfohlen, Conda-Umgebung trellis2.
  Siehe setup.sh und upstream README für die konkreten Optionen.
- MeshAnythingV2: getestet auf Ubuntu 22, CUDA 11.8; eigene Conda-Umgebung
  MeshAnythingV2 mit Python 3.10.13 und PyTorch 2.1.1. Maximal ca. 1600
  Flächen laut README, daher kein 10k-High/Mid-Poly-Retopo-Ersatz.
- UniRig: Python 3.11, PyTorch >=2.3.1 laut README, CUDA-abhängige
  Erweiterungen. Eigene Conda-Umgebung UniRig. Die Bash-Skripte benötigen
  einfache Linux-Pfade ohne Leerzeichen/Sonderzeichen; nicht gleichzeitig
  in derselben UniRig-Arbeitskopie laufen lassen.
- Blender 4.x, Godot 4.4+ für Jolt; für EffekseerForGodot4 die konkrete
  Plugin-/Godot-Version aus dem Release abgleichen (neuere Releases können
  Godot 4.6 voraussetzen). Plugin-Build siehe Dev/Cpp/build.py im Fork.
  Bevorzuge eine geprüfte passende Release-Binärdatei, nicht den Entwicklungsbranch.
- Codex: zunächst die festgeschriebenen SKILL.md-Dateien im lokalen Checkout
  lesen und auf Kommandos, Berechtigungen, externe Dienste und Lizenz prüfen.
  Erst nach bewusster Freigabe relevante Skills projektlokal installieren.
  Router nur für Spielentwicklung; der bestehende Character-Workflow hat
  Vorrang bei Modellierung. Keine bezahlten Dienste aktivieren.

Die GPU-Adapter verwenden separate bereits eingerichtete Umgebungen
(`--env NAME`). Standardmäßig werden Hugging-Face-Downloads offline
geschaltet; `--allow-weights-download` erlaubt ausdrücklich Modellgewichte
herunterzuladen, aber keine kostenpflichtige API. Nicht als Netzwerksandbox verstehen.

## Ablauf je Kreatur

1. Vier getrennte Sheets: 6 Ansichten auf einem Blatt, Modellierdetails,
   Material/UV, Grundformen/Einzelteile. Front, Back, Left, Right, 3/4 Front,
   3/4 Back. Gleiche Bodenlinie, Pose und Maßstab. Geometrisch vergleichbare
   Maße <=5 % Abweichung. Verdecktes nicht erfinden.
2. Vertrag mit `python tools/contract.py init .local/vertrag.json FIGUR`,
   bestehende Prüfungen und Wissenskarten mit `workflow.py prompt`. Bei
   komplexen Formen erst Grundkörper/Mirror, dann separate Anbauten.
3. Rohmodell: optional TRELLIS aus einem freigegebenen Einzelbild oder
   direkt in Blender bauen. Vor Topologie die Proportionen prüfen.
4. MeshAnything nur für bewusst einfache LODs. Eingabe OBJ mit +Y als
   Up-Achse, keine Materialerhaltung versprochen. Output ist normalisiert.
   In Blender Maßstab, Silhouette, Gelenke, UV und Texturbake aus dem
   Original erneut prüfen. Kein automatischer Ersatz der Masterdatei.
5. UniRig: erst Skelett, in Blender korrigieren/freigeben; danach Skinning
   und Merge mit dem ursprünglichen Mesh. Für starre Assets kein UniRig.
   Mechanische Teile als separate Objekte mit Gelenkachsen/Montagepunkten.
   Bestehender godot_receipt.py ist nur für geriggte Figuren geeignet;
   starre/mechanische Module brauchen einen eigenen Prüfpfad.
6. Blender: UV-/Materialkontrolle, Normalen, Farbräume, Animation
   (Idle, Walk/Run, Attack, Hit, Death je nach Auftrag), Gelenke, Fußkontakt,
   Trefferframe und Export in separate GLB. Keine Zwischenrender.
7. Godot: Import und Jolt-Bodenkontakt, NavMesh-Bake und Pfad, Effekseer
   über Plugin, Trefferereignis mit Audio/VFX synchronisieren. Test mit
   echten Assets, mehrere Gegner, Spielkamera und Zielhardware.
8. Erst nach Vertragsfreigabe Abschlussrender und Dream-Loop-Gegenprüfung:
   gleiche Kamera, Pose und Beleuchtung. Bei Abweichung neue getrennte
   Revision, vor erneutem Abschlussrender erneut Vertrag prüfen.
   Keine eigenmächtige Stiländerung. Gute Befunde in lokale Wissenskarten,
   erst nach separater Freigabe extern teilen.

## Ausführbare Adapter

Jede Stufe verlangt den SHA-256 des Inputs als expliziten Handoff; dieser
Hash ist **keine** visuelle Freigabe. Die Leitung bestätigt die fachliche
Prüfung separat im bestehenden Aufgabenvertrag. Für ein neues Ergebnis
immer einen neuen Pfad verwenden. Log und JSON-Receipt enthalten Kommando,
Input-/Output-Hash und Status; candidate_created ist niemals Qualitäts-PASS.

    python tools/unified_pipeline.py hash .local/front.png
    python tools/unified_pipeline.py stage trellis .local/front.png .local/raw.glb --env trellis2 --approved-sha INPUT_SHA
    python tools/unified_pipeline.py stage blend .local/raw.glb .local/master-v1.blend --approved-sha INPUT_SHA
    python tools/unified_pipeline.py stage export .local/master-v1.blend .local/mesh.glb --approved-sha INPUT_SHA

INPUT_SHA jeweils durch den Hash der tatsächlichen, geprüften Eingabe ersetzen.
Unter Windows Blender bei Bedarf mit --blender PFAD angeben.

Optional LOD:

    python tools/unified_pipeline.py stage obj .local/mesh.glb .local/mesh.obj --approved-sha INPUT_SHA
    python tools/unified_pipeline.py stage lowpoly .local/mesh.obj .local/lod.obj --env MeshAnythingV2 --approved-sha INPUT_SHA

Optional Rigging (Linux/WSL):

    python tools/unified_pipeline.py stage skeleton .local/mesh.glb .local/skeleton.fbx --env UniRig --approved-sha INPUT_SHA
    # Skelett in Blender prüfen/korrigieren. Exportiere reviewed.fbx.
    python tools/unified_pipeline.py stage skin .local/reviewed.fbx .local/skin.fbx --env UniRig --approved-sha INPUT_SHA
    python tools/unified_pipeline.py stage merge .local/skin.fbx .local/rig.glb --env UniRig --approved-sha INPUT_SHA --target .local/mesh.glb --target-sha MESH_SHA

Für den 5%-Check eine JSON-Liste mit vergleichbaren, bereits gemessenen Werten
in derselben Einheit erstellen (keine gemischten perspektivischen Längen):

    [{"name":"Körperhöhe","reference":180,"actual":177}]

    python tools/unified_pipeline.py measure .local/measures.json

Das prüft nur die übergebenen Werte, keine automatische Bilderkennung.
Die bestehenden Werkzeuge prüfen UV und Godot-Import:

    python tools/workflow.py pipeline verify .local/figur.glb
    python tools/jolt.py init .local/Spiel --name Beispiel
    python tools/godot_receipt.py .local/figur.glb .local/import.json
    python tools/jolt.py check .local/Spiel .local/jolt.json

Navigation-Fixture (absoluten Pfad zum Skript und Bericht verwenden):

    godot --headless --path .local/Spiel --script ABSOLUTE_PATH/tools/unified_navigation.gd --quit-after 120 -- ABSOLUTE_REPORT.json

Das Fixture backt eine ebene Fläche, sucht einen Pfad zwischen zwei Punkten
und protokolliert separat, ob die Effekseer-Klasse registriert ist. Kein
Nachweis für Hindernisse oder tatsächliche Effektausgabe. Für den Spieltest
EffekseerForGodot4-Plugin passend zur Engine installieren, Effekt mit
Effekseer exportieren, Ressourcen im Projekt importieren, EffekseerEmitter3D
am Attack-Anker platzieren und erst im Trefferframe auslösen. Start, Ende,
Wiederholung, Abbruch und Bildzeit messen. Bei fehlender Erweiterung
Godot-Partikel als getrennte Alternative zulassen, nicht als Effekseer-PASS.

## Teststatus dieser Erweiterung

- Python-Regressionen: sieben Tests (Lock, Handoff, 5%-Grenze,
  Shell-Zeichen, Überschreiben, falsches PASS, fehlender Output).
- Blender 4.3.2: Testdreieck OBJ → BLEND → GLB lokal ausgeführt.
- Godot 4.8: synthetischer Recast-NavMesh-Bake, 2 Polygone, 2 Pfadpunkte,
  Endpunkte bei (-2, 0.2, -2) und (2, 0.2, 2); PASS für das Fixture.
  Effekseer-Klasse in dieser Umgebung nicht registriert.
- GPU-Inferenz, Gewichte, lokale Installation auf dem Nutzer-PC,
  Effekseer-Playback, echte Charakteranimationen und Dream-Loop:
  **offen**, nicht als bestanden behauptet.
- Vollständige bestehende Regressionssuite: nicht lokal ausgeführt, weil
  der vollständige Git-Checkout in der Testumgebung am TLS-Zugriff scheiterte.
  Nach Checkout `python tools/workflow.py check` und
  `python -m unittest discover -s tests -v` ausführen.
- Bestehender Jolt-Probe aus dem Hub zusätzlich in der synthetischen
  Godot-4.8-Testszene ausgeführt: JoltPhysicsDirectSpaceState3D aktiv,
  60 Physikticks/s, Bodenkontakt PASS, Endhöhe 0,5000005 m bei Soll 0,5 m.
  Kein Nachweis für eine tatsächliche Figur oder ein konkretes Spiel.

### Effekseer-Laufzeitprobe

In einem vertrauenswürdigen Projekt mit installiertem Plugin und bereits importiertem Effekt:

    godot --headless --path .local/Spiel --script ABSOLUTE_PATH/tools/unified_vfx.gd --quit-after 120 -- res://effects/hit.efkefc ABSOLUTE_REPORT.json

Prüft Registrierung, importierte Ressourcenklasse sowie play/stop/is_playing. In der Testumgebung ohne Plugin gab die Probe korrekt `ok: false` und `EffekseerForGodot4 not loaded` aus. Ein positiver Laufzeittest mit Effekt und sichtbare Wirkung sind offen. API: https://effekseer.github.io/Help_Godot/v4/en/api-reference.html
