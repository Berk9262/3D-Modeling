# Blender und Godot 4 · Character Workflow

Ein offener Arbeitsablauf für Artists und KI-Assistenten, die aus Character-Sheets editierbare Blender-Modelle und Spielfiguren für Godot 4 bauen. Die gemeinsame Wissenssammlung enthält konkrete Produktionsfehler, ihre Korrektur und einen Wiederholungstest. Beim Erzeugen des nächsten Prompts werden die passenden Karten direkt eingelesen.

## Qualitätsstandard für jede Figur

Wähle im [Methodenkatalog](docs/methoden.md) passende Verfahren für deinen Stil und dein Zielgerät. Der [Qualitätsstandard mit Beispielprotokoll](docs/qualitaet.md) zeigt, wie du das Ergebnis prüfst. Mit `python tools/workflow.py prompt --stage rig` erhältst du zum Beispiel die Prüfungen für Fußkontakt, Waffenanker und Bewegungsübergänge. Ohne `--stage` erscheinen alle sieben Phasen.

## Was muss ich installieren?

**Für die Prompts, Wissenskarten und die einfache GLB-Prüfung genügt [Python ab 3.9](https://www.python.org/downloads/).** Dafür brauchst du keine zusätzlichen Python-Pakete und musst kein fremdes Repository klonen. Die [Sheet-Vorlagen](docs/sheet-start.md) kannst du direkt im Browser lesen.

| Was möchtest du tun? | Was brauchst du dafür? |
| --- | --- |
| Figuren modellieren und als GLB exportieren | [Blender](https://www.blender.org/download/) mit glTF-Exporter |
| Spielfiguren importieren und die Physik prüfen | [Godot 4.4 oder neuer](https://godotengine.org/download/) mit **eingebauter Jolt Physics**. Eine separate Jolt-Installation entfällt. |
| Eine offene Blender-Szene auslesen | Optional das Add-on [Blender MCP](https://github.com/ahujasid/mcp-for-blender) |
| Genähte Kleidung aus Schnittteilen aufbauen | [GarmentCode als Submodul einrichten](docs/kleidung.md). Die Eingabeprüfung funktioniert bereits ohne Zusatzpakete. |
| Die Topologie einer Rohkopie neu aufbauen | Optional die Kommandozeilenversion von [AutoRemesher](https://github.com/huxingyi/autoremesher) |
| Neue UVs für eine Rohkopie erzeugen | Optional [Node.js mit npm](https://nodejs.org/en/download) und [xatlas-wasm](https://github.com/mode777/xatlas-wasm). Das Paket enthält die benötigte [xatlas](https://github.com/jpcy/xatlas)-Funktionalität. |
| Eine animierte GLB automatisch in Blender zurücklesen | Optional [Blender Agent Skills](https://github.com/EL4CTEO/blender-skills) und Blender |
| Zusätzlich eine komprimierte GLB prüfen | Zum automatischen Rückimport kommt die Bibliothek [meshoptimizer](https://github.com/zeux/meshoptimizer) hinzu. |

**[Einrichtung und Befehle je Werkzeug](docs/werkzeuge.md)** · Mit `python tools/workflow.py pipeline plan --stage uv` siehst du zum Beispiel die Voraussetzungen für UVs. Der Plan installiert nichts.

Für Beiträge über die Kommandozeile brauchst du eine angemeldete [GitHub CLI](https://cli.github.com/). Alternativ kannst du [das Formular im Browser](CONTRIBUTING.md#über-den-browser) verwenden.

## Mit einer Idee beginnen

Für deine erste Figur genügt ein Satz. Kopiere den [Prompt für die sechs Ansichten](prompts/sheets/01-ansichten.md) in deinen Bildassistenten. Ohne eigene Beschreibung entsteht Luma, eine einfache Motte. Mit dem gewählten Bild erstellst du anschließend ein Modellierblatt und ein Materialblatt. Für bekleidete Figuren gibt es drei eigene Vorlagen zu Grundkörper, Kleidung und Ausrüstung.

[Alle sechs Sheet-Prompts und ihre Reihenfolge](docs/sheet-start.md) · [Die drei Mottenstufen und fünf weitere Charakterbeispiele](docs/charakterreihen.md)

## Mit fertigen Sheets in Blender und Godot 4 starten

Diese Befehle laufen mit Python ab Version 3.9 im Stammordner des Repositorys.

```sh
python tools/workflow.py list
python tools/workflow.py prompt
python tools/workflow.py prompt --stage uv
python tools/workflow.py prompt --stage godot
```

Kopiere den ausgegebenen Prompt in deinen Assistenten und füge dein Character-Sheet, die gewünschte Änderung und die verwendete Godot-4-Version hinzu. Mit Codex kannst du auch das vollständige Repository als Skill im Ordner `~/.codex/skills/godot-character-workflow` ablegen und `$godot-character-workflow` aufrufen. Bei einer bestehenden Git-Arbeitskopie holt `git pull --ff-only` die neuen geprüften Karten. Eine ZIP-Installation aktualisierst du durch die neuere Repository-Version.

Ohne Assistent kannst du dieselben Prüfschritte direkt als Artist verwenden. [Produktionsablauf](SKILL.md) · [Blender, Tripo und Godot im Detail](docs/produktion.md)

## Die Spielfassung in Godot mit Jolt Physics prüfen

Für neue 3D-Charaktere verwenden wir [Jolt Physics](https://github.com/jrouwe/JoltPhysics) über das [eingebaute Modul von Godot ab 4.4](https://docs.godotengine.org/en/4.5/tutorials/physics/using_jolt_physics.html). Die Physik wird im Spielprojekt eingestellt. Die GLB enthält das Modell, Rig, Texturen und Animationen.

```sh
python tools/jolt.py init .local/Spiel --name MeineFigur
# Exportiere die GLB nach .local/Spiel/figur.glb und richte die Spielszene ein.
python tools/godot_receipt.py .local/Spiel/figur.glb .local/import.json
python tools/jolt.py check .local/Spiel .local/jolt.json
```

Bei bestehenden Projekten entfällt `init`. Führe `check` nur in vertrauenswürdigen Projekten aus. Der erste Bericht prüft den isolierten GLB-Import, der zweite die aktive Physik und einen Bodenkontakt im Zielprojekt. Prüfe Bewegung und Landung der Figur anschließend in der [Spielszene](docs/godot-pruefung.md).

## Animationen mit Biomechanik und Kontaktprüfung

[Animationsgate 2.1](docs/animations-biomechanics.md): Motion Brief pro Clip, IK/FK-Bake, Bewegungsmessung und isolierte Godot-Laufzeitprüfung. [A/B-Test mit Messbeleg](docs/animation-ab-test.md).

## Kleidung aus Schnittteilen

Prüfe mit `python tools/workflow.py pipeline garment examples/mantel.json` vier asymmetrische Mantelbahnen und ihre Nahtpaare. Für eigene Kleidung kannst du die Punkte in Zentimetern anpassen und mit [GarmentCode](https://github.com/maria-korosteleva/GarmentCode) als Schnittmuster ausgeben. Die [Anleitung für Kleidung](docs/kleidung.md) führt vom Einrichten des Submoduls bis zur Prüfung der animierten Nähte in Blender und Godot.

## Lokale Werkzeuge nach Arbeitsschritt

Mit `python tools/workflow.py pipeline plan` siehst du, wann GarmentCode, Blender MCP, AutoRemesher, xatlas, Blender Agent Skills und meshoptimizer helfen. Der Prompt zeigt die zur Phase passenden Schritte. Die [Anleitung für die optionalen Werkzeuge](docs/werkzeuge.md) erklärt Installation, Aufgabenverträge und Rückimport. Die Basistests laufen ohne zusätzliche Pakete.

```sh
python tools/workflow.py pipeline plan --stage uv
python tools/workflow.py pipeline verify .local/figur.glb
```

Der zweite Befehl prüft die UV-Fläche einer unkomprimierten GLB. Mit den optionalen Werkzeugen prüfst du den animierten Charakter in Blender und erzeugst eine separate, verlustfrei komprimierte Kopie für kompatible Programme.

## Ein Fehler, den du selbst nachstellen kannst

Zwei Teile sehen einzeln korrekt aus. Nach dem Vereinigen fehlt beim Export ein Teil der UV-Koordinaten. Dieses kleine Beispiel erzeugt zwei GLBs aus denselben vier Dreiecken. Es benötigt Blender mit glTF-Exporter sowie einen frischen Ausgabeordner.

```sh
blender --background --python-exit-code 1 --python examples/uv_join.py -- .local/uv-demo
python tools/check_glb_uv.py .local/uv-demo/uv-defekt.glb
python tools/check_glb_uv.py .local/uv-demo/uv-korrigiert.glb
```

Beim ersten Export meldet der Prüfer zwei kollabierte UV-Dreiecke und beendet sich mit Code 1. Beim zweiten sind alle vier Dreiecke auf UV0 nutzbar und der Code ist 0. Unter Windows kannst du `blender` durch den Pfad zur `blender.exe` ersetzen. Der Prüfer untersucht Dreiecksflächen in einem ausgewählten UV-Kanal eines unkomprimierten GLB. Ein Import in Godot 4 und eine Aufnahme der Spielkamera ergänzen diesen technischen Test.

## Mit Aufgabenverträgen arbeiten

Jeder Fachagent bekommt einen abgegrenzten Auftrag. Ein Prüfagent analysiert das Ergebnis und kontrolliert die Verbesserung mit demselben Test. Vor großen Abweichungen entscheidet die Person. Nach jeder Baustufe vergleichen die Agenten graue Solid-Bilder mit dem Blatt und korrigieren die größte Abweichung. Erst wird die Form abgenommen, dann folgen UV, Material, Rig und Animation. Bilder mit Licht und fertigen Materialien entstehen erst am vollständigen, geprüften Charakter.

```sh
python tools/contract.py init .local/luma.json Luma --profile organic
python tools/solid_views.py Luma.blend .local/r01/koerper.png --blender PFAD --sheet ansichten.png --config ansichten.json
```

`organic` steht für Lebewesen, `rigid` für starre Teile und `mechanical` für bewegliche Technik. Der zweite Befehl legt jede Ansicht des Modells direkt an die passende Ansicht des Blatts, bei gleicher Figurenhöhe. Zeichnet das Blatt eine Ansicht kleiner als die übrigen, steht das dabei.

Der [Aufgabenvertrag](docs/aufgabenvertrag.md) beschreibt Übergaben, Rückfragen und die Prüfung vor dem Renderstart. Das gilt auch für gefilterte Prompts. Die Zustimmung zum Teilen von Erfahrungen ist davon unabhängig.

## So lernt das Projekt aus der Community

1. Nach einer Produktion schreibt der Artist oder Assistent eine übertragbare Beobachtung in einen lokalen Entwurf. Die Werkzeugkette liest die ausdrücklich angegebene JSON-Datei.
2. Der Autor prüft den Wortlaut und sendet den Beitrag über das GitHub-Formular oder die CLI. Für regelmäßige Beiträge lässt sich die Freigabe je Arbeitskopie aktivieren und widerrufen.
3. Ein Maintainer oder ein zweiter Artist wiederholt den Test. Ein Pull Request ergänzt eine Karte unter `knowledge/` oder korrigiert eine bestehende Karte. Die CI prüft die Struktur und führt Regressionstests aus. Das fachliche Urteil wird im Pull Request festgehalten.
4. Nach dem Merge lesen aktualisierte Arbeitskopien die Karte beim nächsten Lauf automatisch ein. So bleibt sichtbar, wer welche Methode eingebracht hat und unter welchen Bedingungen sie funktioniert.

[Erfahrung auf GitHub einreichen](https://github.com/Berk9262/3D-Modeling/issues/new?template=erfahrung.yml) · [Beiträge prüfen und übernehmen](CONTRIBUTING.md)

## Welche Erfahrungen sind übertragbar?

Die Produktionsbeispiele zeigen, wie sich Profiltiefe, UVs und die Lesbarkeit von Effekten prüfen lassen. Frühere Ergebnisse gelten für die dort genannten Modelle und Programmversionen. Dokumentiere für jede neue GLB den eigenen Test in Godot 4 mit Versionsangabe und den noch offenen Punkten.

Workflow, Skripte und Wissenskarten stehen unter der [MIT-Lizenz](LICENSE).

## Pipeline 2.0 (CPU-first)

Neue Profilaufträge verwenden die [lokale Werkzeugrunde](docs/werkzeugrunde.md) und die [technische Abnahme](docs/pipeline-v2.md). Der Lauf wählt die eingerichteten Werkzeuge anhand von Modelltyp und Eingaben. Dream Loop vergleicht sechs Konturen mit dem Ziel und der Vorversion. Der vollständige Ablauf bleibt ohne bezahlte API und ohne TRELLIS.2 im CPU-Pfad nutzbar. Die bisherigen Einzelbefehle und Altverträge bleiben verfügbar.
