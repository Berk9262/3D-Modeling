# Aufgabenvertrag für eine Figur

Die Leitung koordiniert die Agenten, sammelt Belege und spricht mit der auftraggebenden Person. Ein Fachagent bearbeitet nur seinen vereinbarten Bereich. Ein Prüfagent liest das Ergebnis unabhängig und meldet Befunde zurück. Beide dürfen mehrere Schritte begleiten. Bei Einzelbetrieb steht ausdrücklich „Eigenprüfung“ im Feld `reviewer`.

## Einen Auftrag beginnen

```sh
python tools/contract.py init .local/luma.json Luma --profile organic
```

`--profile` wählt die Prüfungen. `organic` steht für Lebewesen, `rigid` für starre Teile, `mechanical` für bewegliche Technik. Ohne Profil entsteht ein Vertrag ohne Konturmessung, Werkzeugrunde, Godot-Nachweis und Prüfung der Nachweisdateien. Der Befehl weist darauf hin. Bestehende Verträge ohne Profil bleiben gültig.

Neue Verträge verwenden Version 2 und sehen [GarmentCode](kleidung.md) als Standard für Stoffkleidung vor. Der Schnitt-Export trägt die Prüfsumme in `clothing.patterns` ein. Halte in `clothing.mesh` nach dem letzten Export die Zuordnung zum Modell und die Ergebnisse der Nahtprüfung fest. Bei Arbeiten ohne Stoffänderung setze `clothing.mode` auf `outside`, lasse `patterns` leer und gib in `clothing.reason` den Grund an. Gespeicherte Verträge der Version 1 bleiben lesbar.

Lege für jede Figur eine eigene Datei an. Der Befehl überschreibt keine bestehende Datei. Trage unter `inputs` die gültigen Referenzen und unter `protected` unveränderliche Eigenschaften ein. Die Vorlage enthält neun Aufgaben. Konkretisiere je Aufgabe `agent`, `scope`, `deliverable` und `acceptance`. Alle Agenten bekommen dieselben verbindlichen Vorgaben. Die Leitung pflegt die Datei, damit parallele Aufgaben keine Einträge überschreiben.

```sh
python tools/contract.py before .local/luma.json modell
```

Vor Beginn und nach einer neu erkannten größeren Abweichung den betreffenden Auftrag prüfen. Nur bei Erfolg arbeiten. Abhängige Schritte warten auf ihren geprüften Eingang. Unabhängige Arbeiten dürfen weiterlaufen. Sind frühere Schritte der festen Reihenfolge noch offen, nennt der Befehl sie bei Profilverträgen als Hinweis. Jede Übergabe enthält Quelle und Stand, Befund, konkrete Korrektur oder Begründung für den unveränderten Stand sowie das Resultat des Wiederholungstests.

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
| `evidence` | Pfad zu einer vorhandenen, nicht leeren Datei im Vertragsordner oder ein Messwert mit Zahl in mindestens 15 Zeichen |
| `state` | `open` für neue Arbeit, `rework` für Nacharbeit, `accepted` nach bestandener Wiederholungsprüfung |

Bei Profilverträgen prüfen `seal` und `check`, ob der Beleg jeder abgenommenen Aufgabe existiert. Pfade gelten relativ zum Vertragsordner. Ein Beispiel lautet `r01/koerper.png, Kopfbreite 0,82 m, Blatt 0,81 m`. Das Werkzeug prüft nur die Datei. Ob sie die Abnahme stützt, beurteilt der Prüfagent.

Bei mehreren Teilschritten die Belege im referenzierten Prüfbericht je Schritt festhalten. `outside` ist ausschließlich für nachweislich nicht beauftragte Zusatzleistungen zulässig. Referenz, Modell, Gesicht und Materialien bleiben Pflicht. Der Schlüssel für die Importaufgabe und die zugehörige Wissensphase lautet `godot`. Hinterlege für neue Figuren die [Berichte zu GLB-Import und Jolt Physics](godot-pruefung.md), die Godot-Version, die tatsächlich getestete Szene und den Kontaktversuch mit der Figur. Nur ein extern blockierter Godot-Test darf als `blocked` mit Grund und offenem Test protokolliert werden. Das ermöglicht die finale Blender-Ausgabe und lässt die Engine-Abnahme offen. Ein Fehler im Charakter ist stets Nacharbeit.

## Nach jeder Baustufe hinsehen

Die Reihenfolge steht fest. Erst die Form abnehmen (`modell`, `gesicht`), dann `uv`, dann `material`, dann `rig` und zuletzt die Animation. Setze keine Details auf eine Form, die noch nicht abgenommen ist. Ändert sich die Form danach, öffnen sich die folgenden Aufgaben wieder.

Nach Grundkörper, Kopf, Anbauteilen, UV und Rig-Posen erstellt der Fachagent graue Solid-Bilder neben dem Blatt.

```sh
python tools/solid_views.py Luma.blend .local/r01/koerper.png --blender PFAD --sheet ansichten.png --config ansichten.json
python tools/solid_views.py Luma.blend .local/r01/lauf.png --blender PFAD --action Lauf --frames 1,8,16
python tools/silhouette_probe.py Luma.glb ansichten.png ansichten.json .local/r01/kontur.json --blender PFAD --overlay .local/r01/kontur.png
```

1. Sieh das Bild an. Vergleiche Umriss, Proportionen, Kopfform und Ansatzpunkte mit dem Blatt.
2. Benenne die größte Abweichung und trage sie unter `finding` ein.
3. Korrigiere sie und erstelle ein neues Bild unter neuem Namen. Beide Bilder dienen als Beleg.
4. Gehe erst weiter, wenn keine große Abweichung bleibt.

Solange hohe Teile wie Hörner oder Flügel fehlen, gib die spätere Gesamthöhe mit `--height` in Metern an. Sonst wirkt der Körper neben dem Blatt zu groß. `--mode farbe` zeigt die Grundfarben ohne Licht für den Materialabgleich, `--mode draht` das Netz. Magenta in der Farbansicht heißt, dass Material oder Grundfarbe fehlt. Lies auch die Hinweise in der Ausgabe. Steht am Blattfeld „kleiner gezeichnet“, weicht dort die Zeichnung ab, nicht das Modell. Alle Bilder bleiben lokal.

## Nur am Ende rendern

Erlaubt sind während der Arbeit Graubild, Drahtgitter, flache Farbansicht, Konturbild, Messungen und technische Rückimporte. Vor dem Vertragscheck verboten bleiben Bilder mit Licht und fertigen Materialien sowie Animationsrender. Das gilt auch für Hilfsskripte. Sichere die vollständige Figur mit gepackten Ressourcen. Binde den geprüften Vertrag einmal an diese Quelle.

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
