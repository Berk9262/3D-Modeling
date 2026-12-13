# Werkzeuge für Blender-Charaktere

Wähle die Schritte passend zum Auftrag. Für eine fertig texturierte, geriggte Figur genügen in der Regel die Exportprüfungen in Abschnitt 4, bei Bedarf die Zweitfassung in Abschnitt 5 und für die Spieleinbindung die Godot-Prüfung in Abschnitt 6. Alle Befehle laufen vom Stammordner aus. Der Basisweg braucht Python ab 3.9. Werkzeuge und Lizenzen bleiben bei den verlinkten Originalprojekten. Die Links führen zu den als Schnittstellenreferenz verwendeten Ständen. Die tatsächlich eingesetzten Versionen gehören ins lokale Prüfprotokoll.

```sh
python tools/workflow.py pipeline plan
python tools/workflow.py prompt --stage rig
```

Der Plan läuft offline. Kein Schritt installiert etwas, startet einen Server, sendet einen Beitrag oder rendert. Verwende vertrauenswürdige lokale Programme und eigene Daten. Beispiele verwenden einen vorhandenen Arbeitsordner `.local`. Befülle den [Aufgabenvertrag](aufgabenvertrag.md) vor Beginn. Rohversuche dürfen den freigegebenen Charakter nicht überschreiben. Dokumentiere bei jeder Stufe Ausgangsstand, tatsächlichen Befund, Verbesserung und Gegenprüfung. Zeige Zwischenergebnisse als Kontur, Messwerte oder Drahtgitter. Die Schlussbilder folgen erst nach der Abnahme.

## 1. Offene Szene lesen

[Blender MCP](https://github.com/ahujasid/mcp-for-blender/tree/7bb410676253997ff174edc08a460f7e49baeeea) ist optional. Installiere das Add-on nach der Anleitung des Projekts, wenn du in einer bereits geöffneten Blender-Sitzung arbeiten willst. Aktiviere die Verbindung für diese Sitzung ausschließlich lokal. Für zusätzliche MCP-Clients empfiehlt sich `BLENDER_MCP_SAFE_MODE=1` und für deaktivierte Telemetrie `DISABLE_TELEMETRY=true`.

```sh
python tools/workflow.py pipeline scene
```

Der Befehl fragt direkt beim Blender-Add-on auf 127.0.0.1, Port 9876, ausschließlich `get_scene_info` ab. Die Objektliste kann gekürzt sein. Für den lokalen Batchbetrieb überspringst du diesen Schritt und lässt das Add-on aus.

## 2. Topologie vor UV und Rig

Nutze [AutoRemesher](https://github.com/huxingyi/autoremesher/tree/1068b15b6297fe530ff4f86a403e1b1365be322e) auf einer Rohkopie, wenn ein dichter Sculpt neue Flächenschleifen braucht. Verwende eine lokale CLI-Version mit Unterstützung für `--target-quads`. Das Beispiel setzt eine ausführbare Datei unter `.local/bin` voraus. Unter Windows den Dateinamen mit `.exe` angeben.

```sh
python tools/workflow.py pipeline remesh .local/roh.obj .local/quads.obj --contract .local/vertrag.json --exe .local/bin/autoremesher --quads 12000
```

Die Aufgabe `modell` muss offen sein. Für diesen Schritt und die Abwicklung sind nur rohe OBJ-Dateien mit dreidimensionalen Positionen, positiven Dreiecks- oder Vierecksindizes und optionalen Gruppen zulässig. Keine Materialien, Texturkoordinaten, Normalen oder Schrägstriche in den Indizes. Exportiere nur die ausgewählte Rohgeometrie. Ein OBJ kann die Herkunft aus einem gebundenen Mesh nicht nachweisen. Vermerke die Herkunft daher im Vertrag. Prüfe danach Umriss, Gelenkschleifen, offene Kanten und Volumen an der Kopie. Die Zielanzahl ist ein Richtwert. Ein Wechsel der Modellgrundlage erfordert eine Entscheidung.

## 3. Neue UVs für eine Rohkopie

[xatlas](https://github.com/jpcy/xatlas/tree/f700c7790aaa030e794b52ba7791a05c085faf0c) läuft über [xatlas-wasm](https://github.com/mode777/xatlas-wasm) in Node.js. Die portable Variante lässt sich getrennt vom Python- und Blender-Projekt installieren. Beispiel mit Node.js 24 und npm in einem eigenen Ordner.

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

Nutze die gemeinsam nutzbare Bibliothek von [meshoptimizer](https://github.com/zeux/meshoptimizer/tree/d1118a0a6d2713376923ec142158487102245a79) mit öffentlicher C-API. Beispielsweise liegt sie bei einer Windows-Installation von Blender 5.3.1 unter `blender.shared/meshoptimizer.dll`. Wähle eine vertrauenswürdige Bibliothek mit derselben Architektur wie Python.

```sh
python tools/workflow.py pipeline verify .local/figur.glb --skills .local/blender-skills/skills --blender .local/bin/blender --meshopt .local/bin/blender.shared/meshoptimizer.dll --output .local/figur_meshopt.glb
```

Der Adapter komprimiert geeignete Vertexdaten ohne Quantisierung. Er dekodiert jeden komprimierten Block zum Bytevergleich. Bilder, Indexfolgen, Bindematrizen und Animation bleiben unkomprimiert. Die separate Datei wird nur ausgegeben, wenn sie kleiner ist und der zweite Blender-Import dieselben Prüfdaten liefert. Bei einer Abweichung bleibt der Standardexport erhalten. Der Zielimporter muss [EXT_meshopt_compression](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Vendor/EXT_meshopt_compression) unterstützen. Der zweite Puffer ist ein Platzhalter. Für andere Programme nutze die normale GLB. Prüfe die Unterstützung der Kompression separat für die eingesetzte Godot-Version.

## 6. Die ausgelieferte GLB in Godot 4 prüfen

```sh
python tools/workflow.py prompt --stage godot
python tools/jolt.py init .local/Spiel
# Nach dem Export und der Einrichtung der eigenen Spielszene
python tools/godot_receipt.py .local/Spiel/figur.glb .local/import.json
python tools/jolt.py check .local/Spiel .local/jolt.json
```

Nutze für die erste Prüfung die unkomprimierte Standarddatei. Prüfe eine zur Auslieferung bestimmte Zweitfassung mit eigenem Bericht. `init` richtet Jolt Physics für neue Projekte ein. `check` startet Godot im vertrauenswürdigen Zielprojekt. Der [Leitfaden für Godot](godot-pruefung.md) erklärt den Laufzeittest und die Spielszene mit GDScript.
