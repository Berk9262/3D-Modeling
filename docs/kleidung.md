# Genähte Kleidung mit GarmentCode

[GarmentCode](https://github.com/maria-korosteleva/GarmentCode/tree/d449629979028123a5c4dc9e732a2ec19b7fce31) ist unter `external/GarmentCode` als Git-Submodul eingebunden. Die MIT-Lizenz und die Urheberschaft stehen [im Originalprojekt](https://github.com/maria-korosteleva/GarmentCode/blob/d449629979028123a5c4dc9e732a2ec19b7fce31/LICENSE). Der festgelegte Stand enthält pygarment 2.0.2. Die Basisschritte im Hauptprojekt bleiben unabhängig davon.

## Standard für neue Aufträge

Bei neuen und überarbeiteten Stoffteilen gehört der GarmentCode-Export zur Abnahme. Lege Vertrag und Schnittdateien pro Figur in einem privaten Ordner ab. Die Prüfung der Eingabe allein erzeugt keinen Schnittnachweis.

1. Erzeuge den Auftrag mit `python tools/contract.py init .local/vertrag.json Figur --profile organic`. Trage die Vorgaben ein und lasse den Modellauftrag offen.
2. Folge den Schritten unten. Wähle als Exportziel einen neuen Dateinamen im Ordner des Vertrags oder einem Unterordner. Der Export registriert den relativen Pfad und SHA-256 automatisch unter `clothing.patterns`. Jede Ausgabe setzt `clothing.mesh` zurück.
3. Ordne die erzeugten Bahnen den tatsächlichen Teilen im Modell zu. Trage unter `clothing.mesh` die Objektnamen, verwendeten Maße, Nahtprüfung und Grenzen der Prüfung ein. Entferne bei einem Ersatz den veralteten Eintrag aus `patterns`. Die ursprüngliche Datei bleibt erhalten.
4. Bei `seal` und `check` werden die registrierten Dateien und ihre Prüfsummen erneut geprüft. Gib sie mit dem Vertrag in gleicher Ordnerstruktur weiter. Die Zuordnung zum Netz prüft die Modellleitung vor Ort.

Bei Figuren ohne Stoff oder einer reinen Änderung am Gesicht kann das Feld `clothing` zum Beispiel so aussehen.

```json
{"mode": "outside", "patterns": {}, "mesh": "", "reason": "Nur das Gesicht wird bearbeitet."}
```

Verträge der Version 1 behalten ihr bisheriges Verhalten. Für einen neuen Kleidungsauftrag einen Version-2-Vertrag anlegen.

## 1. Schnitt ohne Installation prüfen

Starte mit dem neutralen [Mantelbeispiel](../examples/mantel.json). Der Aufruf prüft die Eingabe offline mit der Python-Standardbibliothek und schreibt keine Datei.

```sh
python tools/workflow.py pipeline garment examples/mantel.json
```

Der Mantel hat vier Bahnen. Zwei Seitennähte beginnen am Bund und enden 12 cm tiefer. Die 16 verbleibenden Kanten sind im Beispiel offen. Dazu gehören die Schlitze, Säume und der Ansatz für den späteren Bund.

- `panels_cm` enthält pro Teil eine geordnete Liste von Punkten in Zentimetern. Beginne bei `[0, 0]`. Schließe die letzte Kante automatisch, indem du den ersten Punkt nur einmal angibst. Im Beispiel liegen die Säume unterhalb der Nulllinie.
- `stitches` enthält Paare aus Teilname und Kantenindex. Kante 0 führt von Punkt 0 zu Punkt 1. Die letzte Kante führt zum Ursprung zurück. Verwende jede Kante höchstens einmal. Der Adapter unterstützt gerade Kanten mit maximal 0,01 cm Längendifferenz je Nahtpaar.
- GarmentCode dreht bei normalen Nähten die erste Kante für das Vernähen um. Deshalb verläuft Kante 1 des Vorderteils vom Bund zum Schlitz und Kante 3 des Rückenteils vom Schlitz zum Bund. Kontrolliere die zugeordneten Punktpaare in `seam_vertex_pairs`. Gleiche Längen allein garantieren die richtige Richtung noch nicht.
- Miss für eigene Kleidung Bund, Zugabe, Saum, Überdeckung und Bewegungsraum an der Figur. Kopiere das Beispiel in den privaten Figurenordner und ersetze die Maße. Nutze bei geschwungenen Teilen, Abnähern oder Raffung die vollständige GarmentCode-API.

## 2. Werkzeug lokal einrichten

Führe die Befehle im Git-Klon des Hauptprojekts aus. Ein GitHub-Quellarchiv enthält die Dateien des Submoduls nicht. Das folgende Beispiel nutzt Python 3.12 in einer getrennten Umgebung.

```sh
git submodule update --init --depth 1 external/GarmentCode
git submodule status external/GarmentCode
python -m venv .local/garment-env
```

Unter Windows in PowerShell aktiviert `& .\.local\garment-env\Scripts\Activate.ps1` die Umgebung. Unter Linux und macOS verwende `. .local/garment-env/bin/activate`. Ohne Aktivierung lässt sich direkt der Python-Interpreter aus diesem Verzeichnis verwenden.

```sh
python -m pip install -r requirements-garment.txt
```

Die Abhängigkeiten decken den Python-Import und die Schnittausgabe ab. CairoSVG kann eine lokale Cairo-Laufzeit benötigen. Unter Linux ist dies etwa das Paket `libcairo2` auf Debian. Siehe auch [Installation beim Originalprojekt](https://github.com/maria-korosteleva/GarmentCode/blob/d449629979028123a5c4dc9e732a2ec19b7fce31/docs/Installation.md). Für ein Update des Hauptprojekts danach den Befehl für das Submodul erneut ausführen. Vermeide `--remote`, damit der vereinbarte Stand erhalten bleibt.

## 3. Schnitt für Blender ausgeben

Verwende einen eigenen [Aufgabenvertrag](aufgabenvertrag.md) im Figurenordner. Bei einem neuen Auftrag zunächst `python tools/contract.py init .local/vertrag.json Figur --profile organic` ausführen und `inputs`, `protected` und die Modellaufgabe ausfüllen. Für den Export muss `modell` offen oder in Nacharbeit sein. Ersetze die Beispielpfade durch deine privaten Pfade.

```sh
python tools/workflow.py pipeline garment examples/mantel.json .local/Schnitt.json --contract .local/vertrag.json
```

Der Export erstellt echte GarmentCode-Panels und Nahtregeln, ruft `Component.assembly()` auf und prüft das Ergebnis. Er schreibt das flache Schnittmuster mit `panels` und `stitches` ausschließlich in eine neue JSON-Datei. Der Bericht enthält die Prüfsumme. Eine fertige 3D-Passform, Körperkollision oder Simulation ist ein eigener Arbeitsschritt.

## 4. Vom Schnitt zum bewegten Stoff

| Phase | Prüfung an der Figur |
| --- | --- |
| Referenz | Außenkontur, verdeckte Lagen, asymmetrische Länge und Zuordnung der Körperseiten festhalten. |
| Modell | Eine Bahn auf einer Arbeitskopie anlegen. Maße von cm auf m umrechnen. Die gepaarten Kanten mit gleicher Unterteilung und korrekter Richtung verbinden. Offene Schlitze frei lassen. |
| UV und Material | UV0 mit Raster prüfen. Falls der Shader ein Gewebe benötigt, die flachen Schnittkoordinaten als zweiten UV-Kanal erhalten. Den Fadenlauf in Bewegung und aus Spielentfernung ansehen. |
| Rig | Den Bund am Körper verankern. Geschlossene Nähte gemeinsam gewichten. Alle Clips einschließlich der Übergänge auf Nahtabstand und Durchdringung von Beinen, Taschen und Rüstung prüfen. Mittelwert und schlechtesten Frame je Clip sowie das Messverfahren angeben. |
| Godot | Die exportierte GLB, die aktive Jolt-Physik und die Figurkontakte separat prüfen. Beim Abschluss die Nahaufnahme und die Spielkamera vergleichen. Festhalten, welche Wirkung der Shader erzeugt und welche Bewegung im Rig liegt. |

Wenn nur eine bereits geriggte Figur vorliegt, zuerst die bestehende Passform prüfen. Die neue Schnittvariante bleibt auf einer Kopie. Ohne GarmentCode kannst du die geprüften Punkte und Kantenpaare manuell in Blender umsetzen. Dokumentiere diesen Weg im Auftrag.

Zum echten Exporttest nach der Einrichtung in PowerShell `$env:TEST_GARMENTCODE='1'` setzen, in einer POSIX-Shell `export TEST_GARMENTCODE=1`. Danach `python -m unittest discover -s tests -p test_garment.py -v` ausführen. Die normalen Tests benötigen weder das Submodul noch das Zusatzpaket.
