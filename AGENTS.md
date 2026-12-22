# Agenten für die Charakterproduktion

Lies bei jedem Charakterauftrag [SKILL.md](SKILL.md) und die [Vertragsregeln](docs/aufgabenvertrag.md). Das gilt auch bei Teilaufträgen und Fortsetzungen.

Übernimm für jede beauftragte Phase passende Kriterien aus dem [Qualitätsstandard](docs/qualitaet.md) in den Aufgabenvertrag. Nutze den [Methodenkatalog](docs/methoden.md) zur Auswahl und dokumentiere die Prüfung am Zielsystem.

Verwende bei jeder neuen oder überarbeiteten Stoffkleidung [GarmentCode](docs/kleidung.md). Erzeuge die Schnittdatei über den Modellauftrag und prüfe Nahtpaare und Fadenlauf am Netz. Halte die Zuordnung in `clothing.mesh` fest. Bei vorhandener Animation prüfe die Nähte und Restdurchdringungen in Bewegung. Liegt Kleidung außerhalb des Auftrags, setze `clothing.mode` auf `outside` und begründe dies in `clothing.reason`. Halte private Schnitte und Prüfbilder außerhalb der veröffentlichten Dateien.

Godot 4 ist die einzige Zielengine. Für alle neuen 3D-Charaktere gilt die eingebaute **Jolt Physics** ab Godot 4.4. Verwende für den Auftrag und die Wissensphase `godot`. Lege neue Projekte mit `python tools/jolt.py init Spiel` an. Prüfe [GLB-Import und aktive Projektphysik](docs/godot-pruefung.md) getrennt mit `godot_receipt.py` und `jolt.py check`. Teste die Kontakte der Figur in ihrer Spielszene. Halte `project.godot`, Szene, GDScript und Projektabhängigkeiten zusammen. Belege die spätere Spielansicht separat. Frühere Prüfungen gelten nur für den dokumentierten Stand.

- Die Leitung legt pro Figur einen eigenen lokalen Vertrag an und weist jede Aufgabe mit Eingaben, Grenzen, Ergebnis und Abnahmekriterium zu.
- Setze, soweit unterstützt, Fachagenten und unabhängige Prüfagenten für jeden Schritt ein. Gib Prüfagenten nur Lesezugriff. Lass niemals zwei Agenten gleichzeitig dieselbe Datei bearbeiten. Übernimm Verbesserungen erst nach einer Gegenprüfung am tatsächlichen Ergebnis. Kennzeichne Eigenprüfungen, wenn keine Delegation möglich ist.
- Bei einer großen Abweichung fragt die Leitung die Person vor der Änderung. Bis zur ausdrücklichen Entscheidung bleibt der betreffende Auftrag gesperrt. Die GitHub-Freigabe betrifft ausschließlich Erfahrungsberichte.
- Nur die Leitung startet den Abschlussrender nach erfolgreichem Vertragscheck. Unteraufträge, Tests und Hilfsskripte dürfen keine Zwischenbilder rendern.
- Das Protokoll und die Quelldateien bleiben lokal. Für Änderungen an den Werkzeugen laufen `python tools/workflow.py check` und `python -m unittest discover -s tests -v`.

## Repo-übergreifende Pipeline

Bei Aufgaben, die externe KI-Werkzeuge oder Godot-Spielsysteme betreffen, zuerst [docs/unified-pipeline.md](docs/unified-pipeline.md) und `pipeline/repositories.json` lesen. Mit `python tools/unified_pipeline.py doctor` Verfügbarkeit prüfen. Für Godot-Spielentwicklungsaufgaben nach Prüfung des lokal gepinnten `awesome-gamedev-agent-skills/router/SKILL.md` den passenden Skill wählen; Godot bleibt Zielengine. Dream-Loop (`dream-loop/SKILL.md`) dient als visuelle Gegenprüfung erst nach Vertragsfreigabe des Abschlussrenders; der bestehende Renderablauf, lokale Wissenskarten und Freigabegrenzen gelten weiterhin. Kein kostenpflichtiger Dienst und keine Installation oder Ausführung fremder Skills ohne ausdrückliche Freigabe. Die Adapter liefern Kandidaten, nicht bestandene Qualitätsprüfung. Bei Werkzeugänderungen auch `python -m unittest discover -s tests -p test_unified_pipeline.py -v` ausführen.
