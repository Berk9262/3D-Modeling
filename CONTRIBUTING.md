# Eine Erfahrung beitragen

Eine gute Karte hilft beim nächsten konkreten Modell. Beschreibe, woran du das Problem erkannt hast, welche Änderung geholfen hat und wie jemand anderes sie überprüfen kann. Für subjektive Urteile helfen Ansicht, Beleuchtung und der beabsichtigte Stil. Nenne für die Phase `godot` die geprüfte Godot-4-Version, das GLB-Importverfahren und den Test in der Szene. Kennzeichne ältere Ergebnisse mit der tatsächlich verwendeten Umgebung.

## Über den Browser

Öffne das [Formular für Produktionserfahrungen](https://github.com/Berk9262/3D-Modeling/issues/new?template=erfahrung.yml). Eigene Skizzen, neu erstellte Minimalbeispiele und anonymisierte Messwerte sind gute Belege. Prüfe vor dem Senden, dass du alle Angaben und Anhänge veröffentlichen darfst. Beschränke deinen Beitrag auf die Beobachtung und die nötigen Testdaten.

## Aus einem lokalen Arbeitsablauf

```sh
python tools/workflow.py new --out .local/mein-test.json
python tools/workflow.py preview .local/mein-test.json
python tools/workflow.py share .local/mein-test.json --submit
```

Fülle zwischen dem ersten und zweiten Befehl die zehn Felder aus. Gültige Phasen sind `referenz`, `modell`, `uv`, `material`, `rig`, `godot` und `vfx`. Beispiele stehen im Ordner `knowledge/`. Das Senden über die CLI verwendet deine angemeldete GitHub CLI (`gh`). GitHub erhält den angezeigten Text plus dieselben Felder als JSON und zeigt deinen GitHub-Namen beim Issue. Vor erneutem Senden sucht die CLI nach dem Fingerabdruck des identischen Beitrags.

### Freiwillig am Projektende senden

Wer regelmäßig beitragen möchte, aktiviert für diese Arbeitskopie eine Freigabe. Danach kann ein Assistent den Abschlussbefehl nach einem neuen, selbst erstellten und zur Veröffentlichung bestimmten Erfahrungsbericht ausführen.

```sh
python tools/workflow.py consent on
python tools/workflow.py finish .local/mein-test.json
python tools/workflow.py consent off
```

Ohne Freigabe liefert `finish` eine lokale Vorschau. `consent status` zeigt den aktuellen Zustand. Die Freigabe gilt für künftig an `finish` übergebene Karten und genau das benannte Repository. Der Widerruf wirkt für zukünftige Aufrufe. Bereits veröffentlichte Issues bleiben auf GitHub. Eine fehlgeschlagene Übertragung lässt den lokalen Entwurf erhalten.

## Vom Issue zur gemeinsamen Methode

1. Suche nach vorhandenen Karten zur Ursache. Verknüpfe doppelte Beobachtungen und dokumentiere abweichende Versionen.
2. Wiederhole die angegebenen Schritte oder lasse eine zweite Person den Befund bestätigen. Halte Ergebnis, Version und Grenzen im Issue oder Pull Request fest. Eine offene Vermutung bleibt im Issue.
3. Übernimm die Karte als `knowledge/<id>.json` in einem Branch. Die ID ist ein dauerhafter, kleingeschriebener Name. Bei einer Präzisierung derselben Methode behalte die ID.
4. Starte `python tools/workflow.py check`, `python -m unittest discover -s tests -v` und `python tools/workflow.py prompt --stage PHASE`. Prüfe, wie die neue Methode die Entscheidung eines Artists verändert.
5. Verlinke das Issue im Pull Request. Nach fachlicher Prüfung und Merge steht die Änderung über Git allen zur Verfügung. Benenne bei widersprüchlichen Ergebnissen die jeweiligen Einsatzbereiche. Git-Historie und Pull Request halten frühere Fassungen nachvollziehbar.

Beiträge zum Repository erfolgen unter der MIT-Lizenz des Projekts. Für fremde Vorlagen verlinke die Originalquelle.
