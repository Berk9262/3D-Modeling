# Werkzeuge für Blender-Charaktere

[Zur Installationsübersicht](../README.md#was-muss-ich-installieren)

Installiere nur die Werkzeuge für deinen Arbeitsschritt. Mit `python tools/workflow.py check` prüfst du die Wissenskarten. Mit `python tools/workflow.py pipeline verify .local/figur.glb` prüfst du eine eigene unkomprimierte GLB. Beide Befehle laufen allein mit [Python ab 3.9](https://www.python.org/downloads/).

Bei genähter Kleidung führt der [GarmentCode-Ablauf](kleidung.md) durch die Schnittprüfung, das optionale Git-Submodul, den JSON-Export und die Kontaktmessung. Mit `python tools/workflow.py pipeline garment examples/mantel.json` prüfst du das mitgelieferte Muster ohne Installation.

Für eine fertig texturierte, geriggte Figur genügen in der Regel die Exportprüfungen in Abschnitt 4, bei Bedarf die Zweitfassung in Abschnitt 5 und für die Spieleinbindung die Godot-Prüfung in Abschnitt 6. Alle Befehle laufen vom Stammordner aus. Werkzeuge und Lizenzen bleiben bei den verlinkten Originalprojekten. Die Links führen zu den als Schnittstellenreferenz verwendeten Ständen. Die tatsächlich eingesetzten Versionen gehören ins lokale Prüfprotokoll.

```sh
python tools/workflow.py pipeline plan
python tools/workflow.py prompt --stage rig
```

Der Plan läuft offline. Kein Schritt installiert etwas, startet einen Server, sendet einen Beitrag oder rendert. Verwende vertrauenswürdige lokale Programme und eigene Daten. Beispiele verwenden einen vorhandenen Arbeitsordner `.local`. Befülle den [Aufgabenvertrag](aufgabenvertrag.md) vor Beginn. Rohversuche dürfen den freigegebenen Charakter nicht überschreiben. Dokumentiere bei jeder Stufe Ausgangsstand, tatsächlichen Befund, Verbesserung und Gegenprüfung. Zeige Zwischenergebnisse als graues Solid-Bild neben dem Blatt, dazu Kontur, Messwerte oder Drahtgitter. Das erledigt [`tools/solid_views.py`](werkzeugrunde.md#form-ansehen-und-abnehmen). Bilder mit Licht und fertigen Materialien folgen erst nach der Abnahme.

## 1. Offene Szene lesen

[Blender MCP](https://github.com/ahujasid/mcp-for-blender/tree/7bb410676253997ff174edc08a460f7e49baeeea) ist optional. Für `pipeline scene` installiere das Blender-Add-on des Projekts und aktiviere es in [Blender](https://www.blender.org/download/). Der Befehl spricht das Add-on direkt an. Einen zusätzlichen MCP-Client brauchst du dafür nicht. Aktiviere die Verbindung für diese Sitzung ausschließlich lokal. Für zusätzliche MCP-Clients empfiehlt sich `BLENDER_MCP_SAFE_MODE=1` und für deaktivierte Telemetrie `DISABLE_TELEMETRY=true`.

```sh
python tools/workflow.py pipeline scene
```

Der Befehl fragt direkt beim Blender-Add-on auf 127.0.0.1, Port 9876, ausschließlich `get_scene_info` ab. Die Objektliste kann gekürzt sein. Für den lokalen Batchbetrieb überspringst du diesen Schritt und lässt das Add-on aus.

## 2. Topologie vor UV und Rig

Nutze [AutoRemesher](https://github.com/huxingyi/autoremesher/tree/1068b15b6297fe530ff4f86a403e1b1365be322e) auf einer Rohkopie, wenn ein dichter Sculpt neue Flächenschleifen braucht. Installiere eine CLI-Version mit Unterstützung für `--target-quads` oder baue sie nach der Anleitung des Projekts. Gib die ausführbare Datei mit `--exe` an. Das Beispiel setzt eine ausführbare Datei unter `.local/bin` voraus. Unter Windows den Dateinamen mit `.exe` angeben.

```sh
python tools/workflow.py pipeline remesh .local/roh.obj .local/quads.obj --contract .local/vertrag.json --exe .local/bin/autoremesher --quads 12000
```

Die Aufgabe `modell` muss offen sein. Für diesen Schritt und die Abwicklung sind nur rohe OBJ-Dateien mit dreidimensionalen Positionen, positiven Dreiecks- oder Vierecksindizes und optionalen Gruppen zulässig. Keine Materialien, Texturkoordinaten, Normalen oder Schrägstriche in den Indizes. Exportiere nur die ausgewählte Rohgeometrie. Ein OBJ kann die Herkunft aus einem gebundenen Mesh nicht nachweisen. Vermerke die Herkunft daher im Vertrag. Prüfe danach Umriss, Gelenkschleifen, offene Kanten und Volumen an der Kopie. Die Zielanzahl ist ein Richtwert. Ein Wechsel der Modellgrundlage erfordert eine Entscheidung.

## 3. Neue UVs für eine Rohkopie

[xatlas](https://github.com/jpcy/xatlas/tree/f700c7790aaa030e794b52ba7791a05c085faf0c) läuft über [xatlas-wasm](https://github.com/mode777/xatlas-wasm) in Node.js. Installiere [Node.js mit npm](https://nodejs.org/en/download) und prüfe `node --version` und `npm --version`. Das folgende Beispiel nutzt Node.js 24 und installiert das Paket in einem eigenen Ordner. Ein separater C++-Build von xatlas entfällt.

```sh
npm install --prefix .local/uv --ignore-scripts xatlas-wasm@0.2.0
python tools/workflow.py pipeline unwrap .local/quads.obj .local/uv.obj --contract .local/vertrag.json --wasm .local/uv/node_modules/xatlas-wasm/dist/index.mjs
```

Mit `--node PFAD` wählst du die Node-Datei. Aufgabe `uv` muss offen sein. Vierecke werden entlang der ersten Diagonale trianguliert. Der Adapter prüft die ursprüngliche Zuordnung aller Dreiecksecken, genau einen Atlas, den Wertebereich und die UV-Fläche. Beurteile zusätzlich Nähte, Texeldichte, Überlappungen und Verzerrung am Schachbrettmuster. Vorhandene Bakes bleiben auf ihrem ursprünglichen Mesh.

## 4. GLB prüfen und in Blender zurücklesen

```sh
python tools/workflow.py pipeline verify .local/figur.glb
```

Die integrierte Prüfung liest einen unkomprimierten GLB-2.0-Container mit eingebettetem Puffer und eingebetteten Bildern. Sie prüft Dreiecke und UV0, meldet SHA-256 sowie die Anzahl der Skins und Clips. Für eine animierte Figur entpacke zusätzlich [Blender Agent Skills](https://github.com/EL4CTEO/blender-skills/tree/ab56338e2c785a959d99fbaf31424e3dbae301fd) lokal. Gib den Ordner `skills` mit `blender-core/scripts/run_in_blender.py` und den vollständigen Pfad zum Blender-Programm an.

```sh
python tools/workflow.py pipeline verify .local/figur.glb --skills .local/blender-skills/skills --blender .local/bin/blender
```

Der Runner öffnet Blender separat für `check_export` mit `--require-pass` und verlangt UVs, Materialien, Skinning sowie Animation. Dreieckszahl und Rückimport müssen passen. Prüfe zusätzlich am eigentlichen Modell die Kontur pro Ansicht, Extremposen, Bodenhaftung und Loop. Ein Importbericht allein belegt keine visuelle Ähnlichkeit.

## 5. Zusätzliche komprimierte GLB

Nutze die gemeinsam nutzbare Bibliothek von [meshoptimizer](https://github.com/zeux/meshoptimizer/tree/d1118a0a6d2713376923ec142158487102245a79) mit öffentlicher C-API. Prüfe zuerst, ob Blender bereits eine passende Bibliothek mitbringt. Beispielsweise liegt sie bei einer Windows-Installation von Blender 5.3.1 unter `blender.shared/meshoptimizer.dll`. Andernfalls kannst du die Bibliothek nach der Projektanleitung mit der CMake-Option `-DMESHOPT_BUILD_SHARED_LIBS=ON` bauen. Übergib mit `--meshopt` die Bibliotheksdatei für dieselbe Architektur wie Python. Für die Vergleichsprüfung brauchst du auch die Werkzeuge aus Abschnitt 4.

```sh
python tools/workflow.py pipeline verify .local/figur.glb --skills .local/blender-skills/skills --blender .local/bin/blender --meshopt .local/bin/blender.shared/meshoptimizer.dll --output .local/figur_meshopt.glb
```

Der Adapter komprimiert geeignete Vertexdaten ohne Quantisierung. Er dekodiert jeden komprimierten Block zum Bytevergleich. Bilder, Indexfolgen, Bindematrizen und Animation bleiben unkomprimiert. Die separate Datei wird nur ausgegeben, wenn sie kleiner ist und der zweite Blender-Import dieselben Prüfdaten liefert. Bei einer Abweichung bleibt der Standardexport erhalten. Der Zielimporter muss [EXT_meshopt_compression](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_meshopt_compression) unterstützen. Der zweite Puffer ist ein Platzhalter. Für andere Programme nutze die normale GLB. Prüfe die Unterstützung der Kompression separat für die eingesetzte Godot-Version.

## 6. Die ausgelieferte GLB in Godot 4 prüfen

Installiere den [Godot-Editor ab Version 4.4](https://godotengine.org/download/). [Jolt Physics](https://github.com/jrouwe/JoltPhysics) ist [in Godot integriert](https://docs.godotengine.org/en/4.5/tutorials/physics/using_jolt_physics.html). Ein zusätzliches Plug-in entfällt. Falls der Editor nicht im Suchpfad liegt, gib bei `godot_receipt.py` und `jolt.py check` jeweils `--godot PFAD_ZUM_EDITOR` an. `jolt.py init` schreibt nur die Projekteinstellungen.

```sh
python tools/workflow.py prompt --stage godot
python tools/jolt.py init .local/Spiel
# Nach dem Export und der Einrichtung der eigenen Spielszene
python tools/godot_receipt.py .local/Spiel/figur.glb .local/import.json
python tools/jolt.py check .local/Spiel .local/jolt.json
```

Nutze für die erste Prüfung die unkomprimierte Standarddatei. Prüfe eine zur Auslieferung bestimmte Zweitfassung mit eigenem Bericht. `init` richtet Jolt Physics für neue Projekte ein. `check` startet Godot im vertrauenswürdigen Zielprojekt. Der [Leitfaden für Godot](godot-pruefung.md) erklärt den Laufzeittest und die Spielszene mit GDScript.

## Mehr aus Blender Agent Skills holen

Der Ordner aus Abschnitt 4 kann mehr als den Exporttest. [Blender Agent Skills](https://github.com/EL4CTEO/blender-skills/tree/ab56338e2c785a959d99fbaf31424e3dbae301fd) steht unter MIT-Lizenz und läuft ohne Blender-Fenster. Arbeite auf einer Kopie und speichere mit `--save` unter neuem Namen. Den Pfad zu Blender liest der Runner aus der Umgebungsvariable `BLENDER_EXE`.

| Aufgabe | Werkzeug | Beispiel für die Angaben nach `--` |
|---|---|---|
| Prüfbilder aus mehreren Richtungen | `review_shots` | `--mode solid --out pruefung.png` |
| Netz neu aufbauen, UVs gehen verloren | `auto_retopo` | `--objects Koerper --method quadriflow --tris 12000 --save neu.blend` |
| UV-Inseln packen, Nähte vorher setzen | `uv_pack` | `--objects Koerper --method seams --res 2048 --margin-px 8 --save uv.blend` |
| Gewichte binden | `bind_mesh` | `--armature Rig --meshes Koerper --method auto --limit 4 --save rig.blend` |
| Skelett prüfen | `rig_check` | `--armature Rig --profile game` |
| Extremposen für Zweibeiner anlegen | `stress_poses` | `--armature Rig --save posen.blend` |

```sh
python .local/blender-skills/skills/blender-core/scripts/run_in_blender.py --list
python .local/blender-skills/skills/blender-core/scripts/run_in_blender.py --blend .local/figur.blend --tool rig_check -- --armature Rig --profile game
```

`stress_poses` legt die Aktion `QA_Stress` an und meldet unter `missing_roles`, welche Knochen es nicht gefunden hat. Für Vierbeiner und Flügel baue eigene Extremposen. Sieh sie danach mit `solid_views.py --action QA_Stress --frames 10,20,30,40,50` an. Für den Vergleich mit dem Blatt nimm `solid_views.py`, denn `review_shots` benennt links und rechts anders und kennt das Blatt nicht. Prüfe jedes Ergebnis selbst, bevor du es übernimmst.

## Kandidaten im Vergleich

Diese drei Projekte sind Empfehlungen. Sie wurden hier in keiner Produktion geprüft. Der Workflow installiert und startet sie nicht.

- [openclare](https://github.com/marcgardent/openclare/tree/2da003f1c148adfd0f77f321cc8c344d0cf6a42a) baut aus Dreiecken saubere Vierecke, läuft auf der CPU und steht unter GPL-3.0. Version 1.0 ist eine Beta. Gib dieselbe Rohkopie mit derselben Zielanzahl auch an AutoRemesher. Vergleiche Umriss, Gelenkschleifen und offene Kanten, und behalte das bessere Netz. Aufruf mit `openclare remesh roh.obj quads.obj --quads 5000`.
- [OpenVibeModel](https://github.com/Somiona/OpenVibeModel/tree/401b4e6e905898565145cc15b2992b39800ac273) sammelt Arbeitswissen zu Kopf, Augen, Körper und Flügeln. Die Texte sind chinesisch. Code und Anleitungen stehen unter MIT-Lizenz. Die Beispielfigur steht unter CC BY-NC-SA 4.0 und darf nicht kommerziell genutzt werden.
- [mesh2motion-assets](https://github.com/Mesh2Motion/mesh2motion-assets/tree/5f5b23426cca0de00093cd6ac81797cf95644278) enthält fertige Skelette und Clips, unter anderem für Drache, Fuchs, Pferd und Vogel. Die Dateien stehen unter CC0. Ausnahmen sind der Ordner `3d-models/CC-SA` und das Motion-Capture-Add-on mit LGPL-3.0-Anteilen. Prüfe die Lizenz je Datei und die Gelenklage an deiner Figur.

## Weitere Projekte und Quellen

- Die [GitHub CLI](https://github.com/cli/cli) brauchst du nur zum direkten Senden von Erfahrungsberichten über `share --submit` oder ein freigegebenes `finish`. Installiere dafür [gh](https://cli.github.com/) und melde dich mit `gh auth login` an. [Beiträge im Browser](../CONTRIBUTING.md#über-den-browser) sind ohne CLI möglich.
- [actions/checkout](https://github.com/actions/checkout) läuft in der [automatischen Prüfung auf GitHub](../.github/workflows/check.yml). Lokal genügt dafür Python.
- [Dream Loop](https://github.com/achimala/dream-loop) liefert eine Methode für den Bildvergleich. [Tripo](produktion.md) ist eine optionale externe Dienstleistung. Die [glTF-Spezifikation](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_meshopt_compression) beschreibt das Kompressionsformat. Der Workflow lädt diese Quellen nicht als Software.
