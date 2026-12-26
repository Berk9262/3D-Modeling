# Pipeline 2.0 – CPU-first, experimentelle Werkzeuge getrennt

Der bestehende Blender/Godot-Workflow bleibt der stabile Pfad. Die neuen lokalen
Python-Prüfer sind ohne Zusatzpakete nutzbar. Externe Werkzeuge erzeugen getrennte Kandidaten und Diagnosen. Kein automatischer Download von Modellen,
kein Cloud-Dienst, keine bezahlte API, kein automatisches Zusammenführen.

## 1. Auftrag und Planung
```sh
python tools/workflow.py v2 plan --profile organic
python tools/workflow.py v2 plan --profile mechanical
python tools/contract.py init .local/vertrag.json Moorlaeufer --profile mechanical
```
Profile: organic (Skelett/Gewichte), rigid (starre Props), mechanical (getrennte
bewegliche Baugruppen). Mischmodelle in getrennten Prüfpaketen erfassen; die
organische Teilprüfung darf nicht durch ein starres Profil ersetzt werden.
Nur bei explizit verfügbarem VRAM `--gpu` verwenden. Plan weist Fachrollen zu;
Leitung koordiniert die bestehenden Verträge und unabhängige Prüfer. Eigenprüfung
kennzeichnen. Kein Agent darf sein Ergebnis selbst als unabhängig geprüft ausgeben.
Bestehende GarmentCode-, xatlas-, AutoRemesher-, meshoptimizer- und Jolt-Pfade bleiben.

## 2. Referenz
Sechs Ansichten: Front, Back, Left, Right, 3/4 Front, 3/4 Back. Gleiche neutrale
Pose, Kameraskala und orthografische Projektion. Daten nicht nachträglich je Achse
skalieren. Höhe und vergleichbare Landmarken messen; Breite Front ist nicht
Tiefe Profil. Details, verdeckte Punkte, Materialzonen und Seitenzuordnung
separat dokumentieren. Unmessbare Punkte markieren, fehlende Nachweise nicht als
bestanden werten. Der Prüfer arbeitet mit angegebenen Messwerten, nicht automatisch
mit Bildern. Die 5-%-Regel gilt für alle eingetragenen vergleichbaren Maße einzeln.

```sh
python tools/workflow.py v2 pixel examples/v2-pixel.json --report .local/pixel.json
```
Formel: 200 × (max−min)/(max+min). Keine mittlere Abweichung als Ersatz.
Drei eigene Messreihen sind Pflicht. Verwende als id oder als zusätzliches Feld
`dimension` bei freien Bezeichnungen jeweils `height` (alle sechs Ansichten),
`width` (nur front/back, alternativ id `span`) und `depth` (nur left/right).
Ältere freie IDs ohne dimension bitte ergänzen und neu prüfen. Weitere
Detailmaße werden ebenfalls einzeln geprüft. Fehlende oder falsch zugeordnete
Reihen erscheinen in `missing_dimensions`. Die Software prüft die deklarierten
Maße, die richtige Auswahl der Messpunkte bleibt eine eigene Sichtprüfung.
Dreiviertelansichten nur für nicht perspektivisch verkürzte Maße verwenden.

## 3. Grundform, Detail, Module
Anatomie: erst Körpervolumen, dann symmetrische Grundform (wenn Referenz symmetrisch),
dann einzelne Details; asymmetrische Anbauten nicht spiegeln. Mechanik: getrennte
benannte Teile, definierter Metermaßstab, Boden/Forward und Sockets. GeoMeshy eval
kann einfache Grundkörper erzeugen; build erzeugt automatisch ein PNG und ist vor
Abnahme verboten. Blender bleibt die editierbare Masterquelle.
```sh
python tools/workflow.py v2 modules examples/v2-modules.json --report .local/modules.json
```
Eine Baugruppe pro Datei. Alle Module müssen über Gelenke vom ersten Modul aus
erreichbar sein. Getrennte Teilgruppen erscheinen in `unreachable_from_first`.
Globale Socket-Koordinaten in Metern, gemeinsame ungerichtete Drehachse,
max. 1 mm und 1°. Kollisionskörper-ID je Teil. Die Eingabe muss am tatsächlichen
Modell erhoben werden. Dieser Prüfer belegt keine physikalischen Kontakte oder
Kollisionsfreiheit; diese separat in Godot über Bewegung testen.

## 4. Werkzeugrunde

Für jeden neuen Profilauftrag den [Ablauf mit Einrichtung und Ergebnisprüfung](werkzeugrunde.md) verwenden.
Die [Quellenliste](pipeline-v2-tools.json) hält Revisionen, Lizenzen und Hardwareanforderungen fest.
Nur die für das Profil und die Eingaben passenden Werkzeuge starten. Die technische
Dream-Loop-Runde liefert die sechs Konturen und das Maßblatt für den Pixel-Checker.
Unabhängige Prüfung und gegebenenfalls zusätzliche Landmarken bleiben erforderlich.

## 5. Export und Abnahme
```sh
python tools/workflow.py pipeline verify .local/figur.glb
python tools/godot_receipt.py .local/figur.glb .local/import.json --profile mechanical --max-triangles 10000
python tools/jolt.py check .local/Spiel .local/jolt.json
```
Importprofil trennt Skelett- und Gewichtspflichten; mechanische Clips dürfen
Node-Tracks statt Skelett-Tracks besitzen, wenn ein Clip beauftragt/enthalten ist.
Godot-Receipt ist kein Spieltest. UV-Überlappung, Material-Bakes, Deformation,
Bewegungszyklen, Kollision, Leistungsbudget und Modulanzahl separat nachweisen.
Vertrag `pipeline_v2.evidence` mit relativen Dateien zum Vertragsordner ausfüllen:
```json
{"pixel":{"input":"sheet.json","report":"pixel.json"},"modules":{"input":"modules.json","report":"modules-report.json"},"godot":{"input":"figur.glb","report":"import.json"}}
```
Für organic/rigid entfällt modules. Die Quellen, Eingaben und Nachweise
werden beim seal gehasht, Pixel-/Socket-Werte erneut gerechnet, der Receipt
an die exakte GLB und das Profil gebunden. Der modellierende Agent muss die
Zuordnung zur Blender-Quelle und die tatsächlichen Laufzeitprüfungen im Vertrag
belegen; der Hash allein beweist weder Herkunft noch Messwahrheit.
`contract.py seal` und `check` wie bisher; bei Änderungen erneut abnehmen.
Erst danach Abschlussrender. Alte Verträge bleiben unverändert gültig.

## 6. Lernen
`workflow.py v2 learn baseline.json candidate.json .local/draft.json` akzeptiert
nur gleiche fixture/profile/metric/unit/test_id, dieselben Prüfschlüssel,
alle Kandidatengates true, eine kleinere Metrik und unterschiedliche
agent/reviewer. Kein automatischer Wissenseintrag. Der Entwurf enthält Hashes
der Benchmarks. Wiederholbarkeit und echten unabhängigen Review anschließend
durch Menschen prüfen; nur bestätigte Erkenntnis mit bestehendem
`workflow.py new/preview/finish` nach Zustimmung als Wissenskarte aufnehmen.

## 7. Reproduzierbarer Engine-Smoke-Test
`python examples/v2-smoke.py --blender /path/to/blender --godot /path/to/godot`
erzeugt synthetische Würfel und ein animiertes Modul in einem temporären
Ordner, importiert sie unter beiden Profilen und testet die Ablehnung eines
ungeriggten Modells als organic. Keine Renderbilder, kein Originalasset.

Der [Prüfstand der Werkzeugrunde](werkzeugrunde.md#prüfstand) dokumentiert die lokal ausgeführten Schritte und die Grenzen der Tests.
