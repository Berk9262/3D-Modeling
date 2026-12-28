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
bestanden werten. `v2 pixel` arbeitet mit angegebenen Messwerten, nicht automatisch
mit Bildern. Die 5-%-Regel gilt für alle eingetragenen vergleichbaren Maße einzeln.

### Blatt vor dem Modellieren prüfen
```sh
python tools/workflow.py v2 sheet blatt.png ansichten.json --propose
python tools/workflow.py v2 sheet blatt.png ansichten.json --report blatt.json --masks masken.png
```
Benötigt NumPy und Pillow, kein Blender und kein Modell. Das Blatt ist eine PNG-Datei
ohne Transparenz. `--propose` sucht sechs Figuren im Raster drei mal zwei und schreibt
die Maskenkonfiguration. Die Reihenfolge ist die aus [Sheet 01](../prompts/sheets/01-ansichten.md),
eine andere zeilenweise angeben: `--order front,back,left,right,three_quarter_front,three_quarter_back`.
Ob die Namen zu den Bildern passen, erkennt das Werkzeug nicht. Kästen und Reihenfolge ansehen.

Der zweite Aufruf meldet je Ansicht Maskenanteil, Höhe, Breite und Berührung des
Feldrands. Front und Rücken sowie linkes und rechtes Profil müssen gespiegelt denselben
Umriss haben. Decken sie sich nur zu einem Anteil IoU, trifft kein Modell beide zugleich
besser als (1+IoU)/2 (`upper_bound`). Ein Widerspruch ist eine Deckung unter 87 %, eine
zusammenhängende Fläche über 1,5 %, die nur eine Zeichnung zeigt, oder mehr als 5 %
Unterschied in Höhe oder Breite. `same_size_iou` und `moved_iou` zeigen, ob gleiche Größe
oder eine andere Bodenlinie die beiden Zeichnungen zusammenbringt. Hängt zum Beispiel die
Schwanzspitze hinten unter die Füße, war meist die Kamera nicht waagerecht.

Widersprüche stehen mit einem Vorschlag unter `sheet_conflicts`, der Aufruf endet dann mit
Fehlercode 1. Blatt neu zeichnen oder mit der Person entscheiden, welche Zeichnung gilt, und
das in der Maskenkonfiguration eintragen, zum Beispiel `"valid": ["front", "left"]`. Höchstens
eine Ansicht je Paar. Der Widerspruch gilt dann als entschieden (`decided`). Nicht am Modell
ausgleichen.

`masken.png` immer ansehen, die Figur muss vollständig weiß sein. Das Verfahren
`background` erkennt alles, was sich vom Hintergrund am Feldrand unterscheidet, auch bei
leichtem Verlauf, und entfernt weiche Bodenschatten. Grenzen: Körperteile in der Farbe des
Hintergrunds gehen verloren. Graue Füße ohne dunkle Kontur verschwimmen mit einem gleich
hellen Schatten, ebenso stark weichgezeichnete Blätter. Sehr dunkle Schatten bleiben stehen, direkt unter den Füßen kann ein
Rand von wenigen Pixeln bleiben. Dann den Hintergrund ändern oder `masken.png` von Hand
verbessern und mit denselben Kästen und `"segmentation": {"method": "binary"}` verwenden.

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

So vergleicht die Runde das Modell mit dem Blatt:

- **Ein Maßstab und eine Bodenlinie für alle Ansichten.** Beide richten sich nach dem
  Körper, nicht nach der höchsten oder tiefsten Spitze. Ein zu langes Horn verkleinert so
  nicht die ganze Figur, eine Kralle unter den Füßen hebt sie nicht an. Die falsche Höhe steht
  einzeln als `height_error`, ab 5 % ist sie ein Befund. `below_ground_percent` nennt, wie weit
  das Modell unter die Bodenlinie reicht, ab 2 % der Höhe ein Befund. Endet es darüber, ist das
  bis 5 % nur ein Hinweis, weil eine Kamera von oben denselben Eindruck macht. Je Ansicht wird
  nur waagerecht verschoben (`shift_px`), nie einzeln oder je Achse skaliert.
- **Örtliche Fehler.** `missing` und `extra` nennen je Ansicht die größte zusammenhängende
  Fläche, die fehlt oder übersteht, mit Anteil, Kasten in Blattpixeln und Lage im Bild. Ab
  1,5 % der Figurenfläche ist das ein Befund, auch bei guter Deckung. In Versuchen mit
  Kunstfiguren lagen eine fehlende Hand bei 1,5 %, ein Ohr oder Horn bei 2 %, ein Kopf bei
  8 bis 11 %, kleine Formabweichungen meist unter 1,2 %. Schmale Säume an der Kontur bis 2 %
  der Figurenhöhe zählen nicht. Kleinere Fehler findet nur die Sichtprüfung.
- **`overlay.png`** neben `silhouette.json` zeigt Zeichnung und Modell übereinander:
  Rot fehlt am Modell, Blau steht über. Zuerst ansehen, dann `next_step` lesen.
- **Blattfehler sind keine Modellfehler.** Sie stehen unter `sheet_conflicts` und lösen keine
  Nacharbeit aus. Die Umrisse eines Modells von vorn und hinten sind immer genau gespiegelt,
  ebenso die Profile. Widersprechen sich zwei Zeichnungen, muss das Modell deshalb nur eine
  treffen, diese aber mit den vollen Grenzwerten. Es entscheidet die Ansicht aus `valid`, sonst
  die besser passende. `judged_by` nennt sie.
- **Falsch große Zeichnung.** Weicht die gezeichnete Höhe einer Ansicht vom mittleren Wert ab,
  misst das Werkzeug zusätzlich gegen deren eigene Größe und Bodenlinie (`corrected`). Passt der
  Umriss dann, liegt der Fehler am Blatt. Passt er auch dann nicht, bleibt es ein Befund am
  Modell. Die Hauptmessung bleibt unskaliert.
- **Grenzen.** Ohne `valid` besteht auch ein Modell, das nur die falsche von zwei
  widersprüchlichen Zeichnungen trifft. Darum vor dem Modellieren entscheiden. Sind beide
  Ansichten eines Paars schräg von oben gezeichnet, stimmt ihre Form selbst nicht und auch ein
  richtiges Modell fällt durch. Dann hilft nur ein neues Blatt.
- **Dreiviertelansichten** sind Hinweise (`advisory`), weil Winkel und Perspektive einer
  Zeichnung nicht sicher bekannt sind. Mit `"three_quarter": "strict"` in der
  [Maskenkonfiguration](../examples/v2-silhouette.json) zählen sie voll.
- **Vorrunde.** Verluste bis 0,005 IoU gelten als Messrauschen. Ältere Messungen bleiben
  lesbar, ihre Werte aber für einen Vergleich neu messen.

`independent_review_required` heißt nur, dass die Umrisse passen. Render bleibt gesperrt,
bis eine unabhängige Prüfung vorliegt. Der Vertrag verlangt weiter ein `pixel.json` mit
höchstens 5 % Abweichung, auch wenn `valid` gesetzt ist. Ein widersprüchliches Blatt also
vorher berichtigen.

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
