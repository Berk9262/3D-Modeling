# Unreal Character Workflow

Ein offener Arbeitsablauf für Artists und KI-Assistenten, die aus Character-Sheets editierbare Blender-Modelle und geprüfte Unreal-Spielfiguren bauen. Die gemeinsame Wissenssammlung enthält konkrete Produktionsfehler, ihre Korrektur und einen Wiederholungstest. Beim Erzeugen des nächsten Prompts werden die passenden Karten direkt eingelesen.

## Mit einer Idee beginnen

Für deine erste Figur genügt ein Satz. Kopiere den [Prompt für die sechs Ansichten](prompts/sheets/01-ansichten.md) in deinen Bildassistenten. Ohne eigene Beschreibung entsteht Luma, eine einfache Motte. Mit dem gewählten Bild erstellst du anschließend ein Modellierblatt und ein Materialblatt. Für bekleidete Figuren gibt es drei eigene Vorlagen zu Grundkörper, Kleidung und Ausrüstung.

[Alle sechs Sheet-Prompts und ihre Reihenfolge](docs/sheet-start.md) · [Die drei Mottenstufen und fünf weitere Charakterbeispiele](docs/charakterreihen.md)

## Mit fertigen Sheets in Blender und Unreal starten

Im Stammordner des Repositorys mit Python 3.9 oder neuer:

```sh
python tools/workflow.py list
python tools/workflow.py prompt
python tools/workflow.py prompt --stage uv
```

Kopiere den ausgegebenen Prompt in deinen Assistenten und füge dein Character-Sheet, die gewünschte Änderung und die Zielversion von Unreal hinzu. Mit Codex kannst du auch das vollständige Repository als Skill im Ordner `~/.codex/skills/unreal-character-workflow` ablegen und `$unreal-character-workflow` aufrufen. Bei einer bestehenden Git-Arbeitskopie holt `git pull --ff-only` die neuen geprüften Karten. Eine ZIP-Installation aktualisierst du durch die neuere Repository-Version.

Ohne Assistent kannst du dieselben Prüfschritte direkt als Artist verwenden. [Produktionsablauf](SKILL.md) · [Blender, Tripo und Unreal im Detail](docs/produktion.md)

Für einen bereits importierten Charakter liefert das mitgelieferte Unreal-Python-Skript einen lokalen Prüfbericht über Skelettzuordnung, Cliplänge, Höhe und Materialslots. [Prüfung im Unreal Editor](docs/unreal-pruefung.md)

## Lokale Werkzeuge nach Arbeitsschritt

Mit `python tools/workflow.py pipeline plan` siehst du, wann Blender MCP, AutoRemesher, xatlas, Blender Agent Skills und meshoptimizer helfen. Der Prompt zeigt die zur Phase passenden Schritte. Die [Anleitung mit den fünf Projekten](docs/werkzeuge.md) erklärt Installation, Aufgabenverträge und Rückimport. Die Basistests laufen ohne zusätzliche Pakete.

```sh
python tools/workflow.py pipeline plan --stage uv
python tools/workflow.py pipeline verify .local/figur.glb
```

Der zweite Befehl prüft die UV-Fläche einer unkomprimierten GLB. Mit den optionalen Werkzeugen prüfst du den animierten Charakter in Blender und erzeugst eine separate, verlustfrei komprimierte Kopie für kompatible Programme.

## Ein Fehler, den du selbst nachstellen kannst

Zwei Teile sehen einzeln korrekt aus. Nach dem Vereinigen verschwindet das Flügelmuster in Unreal. Dieses kleine Beispiel erzeugt zwei GLBs aus denselben vier Dreiecken. Es benötigt Blender mit glTF-Exporter sowie einen frischen Ausgabeordner.

```sh
blender --background --python-exit-code 1 --python examples/uv_join.py -- .local/uv-demo
python tools/check_glb_uv.py .local/uv-demo/uv-defekt.glb
python tools/check_glb_uv.py .local/uv-demo/uv-korrigiert.glb
```

Beim ersten Export meldet der Prüfer zwei kollabierte UV-Dreiecke und beendet sich mit Code 1. Beim zweiten sind alle vier Dreiecke auf UV0 nutzbar und der Code ist 0. Unter Windows kannst du `blender` durch den Pfad zur `blender.exe` ersetzen. Der Prüfer untersucht Dreiecksflächen in einem ausgewählten UV-Kanal eines unkomprimierten GLB. Ein echter Unreal-Import und eine Aufnahme der Spielkamera ergänzen diesen technischen Test.

## Mit Aufgabenverträgen arbeiten

Jeder Fachagent bekommt einen abgegrenzten Auftrag. Ein Prüfagent analysiert das Ergebnis und kontrolliert die Verbesserung mit demselben Test. Vor großen Abweichungen entscheidet die Person. Die Agenten prüfen den Aufbau ohne Zwischenrender. Erst der vollständige, geprüfte Charakter wird gerendert.

```sh
python tools/contract.py init .local/luma.json Luma
```

Der [Aufgabenvertrag](docs/aufgabenvertrag.md) beschreibt Übergaben, Rückfragen und die Prüfung vor dem Renderstart. Das gilt auch für gefilterte Prompts. Die Zustimmung zum Teilen von Erfahrungen ist davon unabhängig.

## So lernt das Projekt aus der Community

1. Nach einer Produktion schreibt der Artist oder Assistent eine übertragbare Beobachtung in einen lokalen Entwurf. Die Werkzeugkette liest die ausdrücklich angegebene JSON-Datei.
2. Der Autor prüft den Wortlaut und sendet den Beitrag über das GitHub-Formular oder die CLI. Für regelmäßige Beiträge lässt sich die Freigabe je Arbeitskopie aktivieren und widerrufen.
3. Ein Maintainer oder ein zweiter Artist wiederholt den Test. Ein Pull Request ergänzt eine Karte unter `knowledge/` oder korrigiert eine bestehende Karte. Die CI prüft die Struktur und führt Regressionstests aus. Das fachliche Urteil wird im Pull Request festgehalten.
4. Nach dem Merge lesen aktualisierte Arbeitskopien die Karte beim nächsten Lauf automatisch ein. So bleibt sichtbar, wer welche Methode eingebracht hat und unter welchen Bedingungen sie funktioniert.

[Erfahrung auf GitHub einreichen](https://github.com/Berk9262/3D-Modeling/issues/new?template=erfahrung.yml) · [Beiträge prüfen und übernehmen](CONTRIBUTING.md)

## Umfang der ersten Version

Die Sheet-Vorlagen, Produktionsbeispiele und Wissenskarten begleiten den Weg von der Idee bis zum Spielbild. Die Karten behandeln unter anderem die Profiltiefe, den UV-Kanal nach einem Mesh-Join, die Zahl der importierten Skeletal Meshes und die Bildkontrolle von Flügeln und Niagara-Effekten. Für die Phönixmotte ist die Prüfung mit Unreal Engine 5.8.4 dokumentiert. Weitere Versionen und Zielplattformen können mit eigenen Testbelegen ergänzt werden.

Workflow, Skripte und Wissenskarten stehen unter der [MIT-Lizenz](LICENSE).
