# Werkzeugrunde pro Modell

Die Leitung startet für jeden neuen Profilauftrag einen lokalen Durchgang. Die Fachagenten prüfen die Ergebnisse vor der Übernahme in die Masterdatei. Das [Verzeichnis der Projekte](pipeline-v2-tools.json) enthält Git-Stände, Code-Lizenzen und Hardware. Modellgewichte und weitere Abhängigkeiten gesondert prüfen. Das Repository enthält Adapter, die lokale [Dream-Loop-Adaption](../external/dream-loop/README.md) und Tests. Fremde Programme und große Gewichte bleiben getrennt.

## Einmalig einrichten

Für die gemeinsame CPU-Umgebung Python 3.11 bis 3.13, Git, Rust stable inklusive Cargo und Linker, Blender mit Cycles sowie für die Spielprüfung Godot 4.4+ mit Jolt bereitstellen. Meshvet sieht Blender ab 5.3 vor. Bei älteren Versionen ist ausschließlich eine ausdrücklich angeforderte Diagnose möglich.

```sh
python tools/install_pipeline_v2.py all
python tools/install_pipeline_v2.py all --fetch
python tools/prepare_cpu.py
python tools/prepare_cpu.py --install
```

1. Der erste Aufruf zeigt die ausgewählten Quellen. Der zweite lädt sie nach `.local/upstream`. Es gibt keinen automatischen Update-Pfad. Dream Loop ist bereits lokal adaptiert. Ein vorhandener Checkout muss zur Revision passen.
2. Quellen und Abhängigkeiten in einer Einwegarbeitsumgebung prüfen. Nur der letzte Befehl erzeugt die CPU-Umgebung. Er benötigt Netzwerk für Paketquellen und Cargo, installiert Python-Wheels mit transitiven Abhängigkeiten, baut die Meshvet-CLI und GeoMeshy und schreibt `.local/cpu/tools.json` sowie `installed.txt`. Ein vorhandenes Ziel wird nicht überschrieben. `--dest` legt einen anderen Ort fest. Die Hauptpakete sind versioniert, die transitiven Versionen sind keine vollständige Sperrdatei.
3. Für vorhandene Installationen alternativ `python tools/install_pipeline_v2.py all --write-config .local/cpu/tools.json --geomeshy PFAD --meshvet PFAD --mesh-python PFAD --stdio-python PFAD --blender PFAD` verwenden. Nur eigene geprüfte Programme angeben. Die SHA-256-Werte binden die ausgewählten lokalen Dateien ab Einrichtung. Sie belegen weder den Build noch den gesamten Inhalt einer installierten Umgebung. Ohne `--stdio-python` entfällt die Abfrage des Serverinventars. Unter Windows dieselben Pfade auf die jeweiligen EXE-Dateien richten.
4. Vor der Verarbeitung das Netzwerk der Laufzeitumgebung sperren. Keine Tokens, fremden Arbeitsdaten oder unkontrollierten Dateien bereitstellen. `--isolated` bestätigt diese Umgebung, erzeugt selbst keine Sandbox. Nur der Betreiber legt die Konfigurationsdatei fest. Sie darf keine Befehle aus Assetpaketen oder Modellanweisungen übernehmen.

## Form ansehen und abnehmen

Die Werkzeugrunde misst eine fertige Stufe. Sie ersetzt den Blick auf das Modell nicht. Der Fachagent erstellt nach Grundkörper, Kopf, Anbauteilen, UV und Rig-Posen graue Solid-Bilder neben dem Blatt, sieht sie an, benennt die größte Abweichung und korrigiert sie. Erst danach beginnt die nächste Stufe. Die Reihenfolge lautet Form, UV, Material, Rig, Animation.

```sh
python tools/solid_views.py .local/job/figur.blend .local/job/r01-koerper.png --blender PFAD --sheet .local/job/ansichten.png --config .local/job/ansichten.json
```

Das Werkzeug nutzt dieselben Ansichtsnamen und dieselbe Konfiguration wie die Konturmessung. Es zeigt das Modell in allen Ansichten im selben Maßstab und lässt die Eingabedatei unverändert. Jeder Blattausschnitt wird auf die Höhe des Modells gebracht. Zeichnet das Blatt eine Ansicht mehr als 5 % größer oder kleiner als die übrigen, steht das am Feld und in der Ausgabe. Das ist ein Fehler der Zeichnung, ändere deshalb nicht das Modell. Die Konturmessung rechnet mit einem gemeinsamen Maßstab für das ganze Blatt und bewertet eine solche Ansicht schlechter. Blender läuft dabei ohne Fenster mit der Workbench-Engine. Startet sie nicht, entstehen die Bilder mit Cycles und einem grauen Material. Die Ausgabe nennt die verwendete Engine. `python tools/solid_views.py --help` zeigt alle Optionen.

## Ein Modell prüfen

Im Beispiel liegen die Arbeitsdateien unter `.local/job`. Das Python der vorbereiteten Umgebung ist unter Linux `.local/cpu/venv/bin/python`, unter Windows `.local\cpu\venv\Scripts\python.exe`. Die folgenden Befehle setzen eine aktivierte Umgebung voraus.

```sh
python tools/workflow.py v2 plan --profile organic
python tools/contract.py init .local/job/vertrag.json Figur --profile organic
```

Im Vertrag `inputs` und `protected` sowie den Kleidungsauftrag gemäß [Vertragsregeln](aufgabenvertrag.md) ausfüllen. Den Fachagenten und den unabhängigen Prüfer zuweisen. Die messenden Werkzeuge Dream Loop, Blender Lab, Mat-Baker, AssetFurnace und Meshvet laufen an offenen und an abgenommenen Aufgaben. Sie ändern das Modell nicht. GeoMeshy, Decimod und SkinTokens erzeugen neue Kandidaten und brauchen eine Aufgabe auf `open` oder `rework`. Eine offene Nutzerentscheidung sperrt alle Werkzeuge der betroffenen Aufgabe. Vor der Arbeit die Phasen wie bisher einzeln mit `contract.py before` prüfen. Neue Bauteile und Varianten separat beurteilen, bevor sie in die Spielfassung einfließen.

Die [Beispiel-Eingaben](../examples/v2-inputs.json) als `.local/job/inputs.json` vorbereiten. Pfade gelten relativ zu dieser JSON-Datei. Die [Maskenkonfiguration](../examples/v2-silhouette.json) als `ansichten.json` an das konkrete Blatt anpassen. Die sechs Rechtecke schließen die rechte und untere Grenze aus. Modellrichtung −Y, Z nach oben, ein gemeinsamer Höhenmaßstab je Modell. Für ein Blatt mit gleichmäßigem Hintergrund `"segmentation":{"method":"background"}` aus dem Beispiel verwenden. Damit zählt alles zur Figur, was sich vom Hintergrund abhebt. Die ältere Farbsegmentierung ohne diese Angabe erfasst nur die mit der Feldmitte verbundene Fläche. Für unruhige Hintergründe eine Tafel mit weißen Masken auf Schwarz und `"method":"binary"` nutzen. Die Masken mit `python tools/workflow.py v2 sheet` prüfen und ansehen, bevor gemessen wird. Beschriftung, Boden und Effekte dürfen die Kontur nicht verfälschen. Perspektivisch verkürzte Maße separat beurteilen.

```sh
python tools/workflow.py v2 run .local/job/vertrag.json --inputs .local/job/inputs.json --config .local/cpu/tools.json
python tools/workflow.py v2 run .local/job/vertrag.json --inputs .local/job/inputs.json --config .local/cpu/tools.json --execute --isolated --out .local/job/r01
```

Ohne `--execute` wird nur die Auswahl geplant. Auf Blender unter 5.3 zusätzlich `--diagnostic` für Meshvet angeben und die Einschränkung im Vertrag festhalten. Pro Korrektur einen neuen Ordner verwenden. Beim zweiten Durchgang `--out .local/job/r02 --previous .local/job/r01/dream-loop/silhouette.json` angeben. Referenz und Messkonfiguration unverändert halten. Für ein geändertes Ziel eine neue Reihe beginnen.

| Projekt | Eingabeschlüssel | Ergebnis und Grenze |
|---|---|---|
| GeoMeshy | `expression` | Starre und mechanische Grundform als GLB aus `eval`. `build` erzeugt ein Bild und ist gesperrt. [Ringbeispiel](../examples/v2-static.rhai) |
| Decimod | `raw` | Separate statische GLB unter Profil `rigid`. Kein Rig, keine Morphs, keine Animation. Optimierung und CPU-Bake mit maximal 10.000 Dreiecken, 1.024 Pixeln und 32 Samples. Keine Online-Abfrage oder UVPM. |
| Blender Lab MCP | `blend` | Die native Datablock-Zusammenfassung liest die gespeicherte Szene mit deaktivierter Skriptausführung. Optionaler MCP-Handshake über stdio mit Werkzeugliste. Keine aktive Blender-Sitzung, keine Socket-Freigabe oder KI-Codeausführung. |
| Dream Loop | `glb`, `target`, `silhouette_config` | Rückimport in Ruhepose, numerische Projektion, sechs IoUs, Maßblatt und Korrekturbedarf. Visuelle Kritik durch unabhängige Prüfer erst nach technischer Abnahme. |
| Mat-Baker | `glb` | CPU-Texturen pro Materialplatz unter `candidate/`. 512 Pixel, UV0, ORM mit AO-Standard 1. Farben und Kanäle prüfen und gesondert zuweisen. Die GLB selbst bleibt unverändert. |
| AssetFurnace | `glb` | `mesh_health.py` und `glb_forensics.py` prüfen Topologie, Material- und Texturbelegung. Keine Reparatur oder Installation des gesamten KI-Projekts. |
| Meshvet | `glb` | Nur `check` mit Godot-Profil. Fehlermeldungen bleiben im Bericht. Eigenes Budget und die tatsächliche Spielszene separat testen. |
| SkinTokens | `skin_input` | Organische GLB-Kopie, experimenteller Transfer mit lokalem Parser. Keine Gradio-Oberfläche und kein separater HTTP-Dienst. |

Die Werkzeuge lesen ausschließlich ihre vorgesehenen Eingaben. Ein Kandidat wird nie automatisch zum Ausgangsmodell eines anderen Schritts. Zum Beispiel nach Prüfung der GeoMeshy-GLB ihren Pfad in einem weiteren Lauf als `raw` für Decimod eintragen. Bewegliche Teile getrennt halten. Für Einzelprüfungen siehe `python tools/workflow.py v2 adapter --help`. Bei GeoMeshy und Meshvet die geprüfte Programmsumme mit `--exe-sha256` angeben. Für Mat-Baker ist `--output` ein neuer Ordner, für Blender Lab eine neue JSON-Datei.

## Abnahme und Wiederholung

`summary.json` erfasst jede Auswahl, fehlende Eingaben, diagnostische Ergebnisse, Fehler und Prüfsummen. `execution_ok` bezieht sich nur auf die ausgeführten Prozesse. Die Leitung wertet zusätzlich die Befunde und den Zustand `review.state` aus. Bei `rework` die betroffene Geometrie korrigieren und dieselbe Messung wiederholen. Keine Mittelwerte als Freigabe. Die Grenzen sind mindestens 0,85 IoU je entscheidender Richtung, höchstens 1,5 % der Figurenfläche als zusammenhängende Abweichung und maximal 5 % je vergleichbarem Maß. Widersprechen sich zwei Zeichnungen, stehen sie unter `sheet_conflicts`, und die Ansicht aus `valid` entscheidet. Die Regeln stehen in [Pipeline 2.0, Abschnitt 4](pipeline-v2.md#4-werkzeugrunde). Zuerst `overlay.png` ansehen. Die numerische Konturprüfung bewertet keine Materialien, Gesichtszüge oder Bewegung.

Beispiel im Abschnitt `pipeline_v2` des Vertrags nach Durchgang 2, mit einer begründeten Einschränkung bei älterem Blender.

```json
{
  "profile": "organic",
  "evidence": {
    "pixel": {"input":"r02/dream-loop/sheet.json","report":"r02/dream-loop/pixel.json"},
    "godot": {"input":"figur.glb","report":"import.json"}
  },
  "tool_run": {
    "report":"r02/summary.json",
    "target":"ansichten.png",
    "silhouette_config":"ansichten.json",
    "exceptions":{"meshvet":"Lokales Blender unter 5.3, Ergebnis nur diagnostisch. Separate Exportprüfung dokumentiert."}
  }
}
```

Für Mechanik zusätzlich `modules` eintragen. Für jedes `skipped` oder `diagnostic` die Einschränkung unter der jeweiligen Kennung begründen und Ersatzprüfungen dokumentieren. Profilfremde Schritte und abgeschaltete GPU-Experimente sind `inapplicable`. Ein fehlgeschlagener Lauf oder eine offene Konturkorrektur kann nicht durch diese Begründung freigegeben werden. Im letzten Lauf die endgültige .blend und .glb gemeinsam angeben. Form, UV, Material und Rig sind dann schon abgenommen und bleiben es. Lasse `expression`, `raw` und `skin_input` in dieser Runde weg, sonst scheitert sie an den abgenommenen Aufgaben, und begründe das Auslassen unter `exceptions`. Dann [Godot-Import, Jolt, Spieltest und Freigabe](pipeline-v2.md) durchführen. `seal` und `check` prüfen für neu erstellte Profilverträge auch das Protokoll und die gespeicherten Dateien. Persönliche Ergebnisse bleiben unter `.local`. Keine Übernahme ins gemeinsame Wissen ohne unabhängige Prüfung und Zustimmung.

## Optionale GPU-Umgebung

Die CPU-Installation lädt keine Modelle. Einziges GPU-Experiment ist SkinTokens. Den Code nur gezielt über `python tools/install_pipeline_v2.py skintokens --fetch` holen. Das Projekt braucht eine eigene isolierte Python-Umgebung, passende CUDA-Bibliotheken und separat lizenzierte, vertrauenswürdige lokale Gewichte. Vorhandene Gewichte und sämtliche Modell-Caches vor dem Einsatz unabhängig prüfen. Der Netzwerkzugang muss gesperrt bleiben. Ohne lokale Abhängigkeiten abbrechen.

Erst nach Prüfung einen Eintrag in der lokalen Konfiguration unter `skintokens` ergänzen. Felder sind `checkout`, `exe` (Python), `weights` und `weights_sha256`. Optional `exe_sha256` für den Interpreter. Dazu passende Eingaben und explizit `--gpu` übergeben.

SkinTokens erfordert Python ab 3.11, NVIDIA mit mindestens 14 GiB und CUDA ab 12.1. `weights` bezeichnet die geprüfte Checkpointdatei. Gewichtungen und Extremposen am Rückimport separat kontrollieren.

Die Prüfsumme der Checkpointdatei gehört in `weights_sha256`. Nur gegen einen unabhängig geprüften Stand vergleichen. Der Adapter bleibt bis zum echten Inferenztest experimentell.

## Prüfstand

Am 26.12.2026 wurden mit Blender 4.3.2 und Godot 4.8 die folgenden lokalen Fälle geprüft.

- Organischer Testexport mit 5.916 Dreiecken. 13 Materialplätze und 53 separate PNG-Kanäle. Beide AssetFurnace-Prüfer liefen. Die Original-GLB enthielt keine Texturbilder. Meshvet meldete keine Probleme, lief jedoch unter der vorgesehenen Blender-Version. Eine offene Testfläche ohne UV lieferte erwartungsgemäß Warnungen.
- Blender Lab meldete lokal eine Armatur und ein Mesh. Der Server listete über stdio 26 Werkzeuge. Kein Test des interaktiven Add-ons. Die sechs Messwerte stimmten mit der unabhängigen Vorprüfung überein. Beide Schrägansichten lagen unter 85 %. Keine Renderfreigabe.
- Statischer Ring aus GeoMeshy mit 13.824 Dreiecken. Decimod erzeugte eine GLB mit 7.250 Dreiecken und eingebetteten Texturen. Der separate Godot-Import bestand. Für die Freigabe fehlen Prüfungen mit Produktionsmodellen und auf der Zielhardware.
- SkinTokens wurde auf Schnittstelle und Eingabegrenzen geprüft. Keine CUDA-Inferenz und keine Aussage zur Modellqualität.
