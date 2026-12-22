# Aufgabenvertrag für eine Figur

Die Leitung koordiniert die Agenten, sammelt Belege und spricht mit der auftraggebenden Person. Ein Fachagent bearbeitet nur seinen vereinbarten Bereich. Ein Prüfagent liest das Ergebnis unabhängig und meldet Befunde zurück. Beide dürfen mehrere Schritte begleiten. Bei Einzelbetrieb steht ausdrücklich „Eigenprüfung“ im Feld `reviewer`.

## Einen Auftrag beginnen

```sh
python tools/contract.py init .local/luma.json Luma
```

Neue Verträge verwenden Version 2 und sehen [GarmentCode](kleidung.md) als Standard für Stoffkleidung vor. Der Schnitt-Export trägt die Prüfsumme in `clothing.patterns` ein. Halte in `clothing.mesh` nach dem letzten Export die Zuordnung zum Modell und die Ergebnisse der Nahtprüfung fest. Bei Arbeiten ohne Stoffänderung setze `clothing.mode` auf `outside`, lasse `patterns` leer und gib in `clothing.reason` den Grund an. Gespeicherte Verträge der Version 1 bleiben lesbar.

Lege für jede Figur eine eigene Datei an. Der Befehl überschreibt keine bestehende Datei. Trage unter `inputs` die gültigen Referenzen und unter `protected` unveränderliche Eigenschaften ein. Die Vorlage enthält neun Aufgaben. Konkretisiere je Aufgabe `agent`, `scope`, `deliverable` und `acceptance`. Alle Agenten bekommen dieselben verbindlichen Vorgaben. Die Leitung pflegt die Datei, damit parallele Aufgaben keine Einträge überschreiben.

```sh
python tools/contract.py before .local/luma.json modell
```

Vor Beginn und nach einer neu erkannten größeren Abweichung den betreffenden Auftrag prüfen. Nur bei Erfolg arbeiten. Abhängige Schritte warten auf ihren geprüften Eingang. Unabhängige Arbeiten dürfen weiterlaufen. Jede Übergabe enthält Quelle und Stand, Befund, konkrete Korrektur oder Begründung für den unveränderten Stand sowie das Resultat des Wiederholungstests.

## Kleine Korrektur oder Rückfrage?

Eine UV-Naht schließen oder falsch gewichtete Punkte innerhalb der vereinbarten Form korrigieren darf der Fachagent selbst. Die Prüfung wiederholt denselben Test. Ein geändertes Gesicht, eine zusätzliche Platte, der Umbau eines freigegebenen Skeletts oder ein anderes Exportziel erfordern eine Entscheidung, sofern diese Änderung noch nicht beauftragt ist. Im Zweifel zuerst nachfragen.

Die Leitung setzt die Aufgabe auf `rework`, trägt den Vorschlag in `changes` ein und fragt konkret, etwa „Die Seitenansicht zeigt vier Platten, die Front drei. Eine vierte Platte verbreitert die Haube. Soll ich sie ergänzen oder die bestätigten drei beibehalten?“ Ein Eintrag vor der Antwort sieht so aus.

```json
{
  "task": "modell",
  "proposal": "Vierte Platte ergänzen",
  "impact": "Breitere Haube und zusätzlicher Anschluss",
  "alternative": "Drei bestätigte Platten beibehalten",
  "decision": "pending",
  "reply": "",
  "applied": false
}
```

Bei einer ausdrücklichen Antwort die Entscheidung als `approved` oder `rejected` und den konkreten Wortlaut unter `reply` dokumentieren. Eine Freigabe gilt nur für den genannten Vorschlag. Bei Ablehnung bleibt `applied` falsch. Bei Zustimmung erst die Änderung ausführen, anschließend `applied` auf wahr setzen. Keine Antwort bedeutet weiterhin `pending`. Automatische Beiträge an GitHub ändern daran nichts.

## Aufgabe abnehmen

| Feld | Eintrag |
|---|---|
| `reviewer` | Prüfagent oder kenntlich gemachte Eigenprüfung |
| `finding` | Tatsächlicher Befund am gelieferten Stand |
| `improvement` | Gezielte Korrektur oder Begründung, warum keine nötig war |
| `evidence` | Messwert, Testausgabe oder Pfad zum überprüften Nachweis |
| `state` | `open` für neue Arbeit, `rework` für Nacharbeit, `accepted` nach bestandener Wiederholungsprüfung |

Bei mehreren Teilschritten die Belege im referenzierten Prüfbericht je Schritt festhalten. `outside` ist ausschließlich für nachweislich nicht beauftragte Zusatzleistungen zulässig. Referenz, Modell, Gesicht und Materialien bleiben Pflicht. Der Schlüssel für die Importaufgabe und die zugehörige Wissensphase lautet `godot`. Hinterlege für neue Figuren die [Berichte zu GLB-Import und Jolt Physics](godot-pruefung.md), die Godot-Version, die tatsächlich getestete Szene und den Kontaktversuch mit der Figur. Nur ein extern blockierter Godot-Test darf als `blocked` mit Grund und offenem Test protokolliert werden. Das ermöglicht die finale Blender-Ausgabe und lässt die Engine-Abnahme offen. Ein Fehler im Charakter ist stets Nacharbeit.

## Nur am Ende rendern

Während der Arbeit dienen Messungen, Drahtgitter, Solid-Ansicht, Datenprüfungen und technische Rückimporte zur Kontrolle. Auch Hilfsskripte erzeugen keine Zwischenrender. Sichere die vollständige Figur mit gepackten Ressourcen. Binde den geprüften Vertrag einmal an diese Quelle.

```sh
python tools/contract.py seal .local/luma.json Luma.blend
```

Starte die Endausgabe nur bei Exitcode 0 des unmittelbar vorgeschalteten Checks. In einem Blender-Python-Skript lässt sich derselbe Check direkt vor dem Öffnen der geprüften Datei aufrufen.

```python
from pathlib import Path
import sys
import bpy

sys.path.insert(0, str(Path("tools").resolve()))
from contract import check

source = Path("Luma.blend").resolve()
check(Path(".local/luma.json"), source)
bpy.ops.wm.open_mainfile(filepath=str(source))
bpy.ops.render.render(write_still=True)
```

Die CLI-Variante lautet `python tools/contract.py check .local/luma.json Luma.blend`. Nach Änderungen an Quelle oder Vertrag scheitert der Check. Betroffene Aufgaben erneut öffnen, prüfen und erst danach neu binden. Bei externen Ressourcen einen vollständigen, unveränderlichen Stand als Eingabe bündeln. Die Datei `.ready` speichert Prüfsummen von Vertrag und Quelle. Sie belegt die Übereinstimmung der Dateien. Die Leitung prüft die tatsächlichen Befunde und die Herkunft der Nutzerentscheidung. Das Werkzeug startet keine Agenten und greift nicht in manuelle Blender-Befehle ein.

Die abschließende Sichtprüfung erfasst auch Spielgröße, Licht, extreme Posen und Bildränder. Fehler öffnen die betroffenen Aufgaben erneut. Ersetze danach nur die nötigen Endausgaben.
