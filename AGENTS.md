# Agenten für die Charakterproduktion

Lies bei jedem Charakterauftrag [SKILL.md](SKILL.md) und die [Vertragsregeln](docs/aufgabenvertrag.md). Das gilt auch bei Teilaufträgen und Fortsetzungen.

Übernimm für jede beauftragte Phase passende Kriterien aus dem [Qualitätsstandard](docs/qualitaet.md) in den Aufgabenvertrag. Nutze den [Methodenkatalog](docs/methoden.md) zur Auswahl und dokumentiere die Prüfung am Zielsystem.

Verwende bei jeder neuen oder überarbeiteten Stoffkleidung [GarmentCode](docs/kleidung.md). Erzeuge die Schnittdatei über den Modellauftrag und prüfe Nahtpaare und Fadenlauf am Netz. Halte die Zuordnung in `clothing.mesh` fest. Bei vorhandener Animation prüfe die Nähte und Restdurchdringungen in Bewegung. Liegt Kleidung außerhalb des Auftrags, setze `clothing.mode` auf `outside` und begründe dies in `clothing.reason`. Halte private Schnitte und Prüfbilder außerhalb der veröffentlichten Dateien.

Godot 4 ist die einzige Zielengine. Für alle neuen 3D-Charaktere gilt die eingebaute **Jolt Physics** ab Godot 4.4. Verwende für den Auftrag und die Wissensphase `godot`. Lege neue Projekte mit `python tools/jolt.py init Spiel` an. Prüfe [GLB-Import und aktive Projektphysik](docs/godot-pruefung.md) getrennt mit `godot_receipt.py` und `jolt.py check`. Teste die Kontakte der Figur in ihrer Spielszene. Halte `project.godot`, Szene, GDScript und Projektabhängigkeiten zusammen. Belege die spätere Spielansicht separat. Frühere Prüfungen gelten nur für den dokumentierten Stand.

- Die Leitung legt pro Figur einen eigenen lokalen Vertrag an und weist jede Aufgabe mit Eingaben, Grenzen, Ergebnis und Abnahmekriterium zu.
- Setze, soweit unterstützt, Fachagenten und unabhängige Prüfagenten für jeden Schritt ein. Gib Prüfagenten nur Lesezugriff. Lass niemals zwei Agenten gleichzeitig dieselbe Datei bearbeiten. Übernimm Verbesserungen erst nach einer Gegenprüfung am tatsächlichen Ergebnis. Kennzeichne Eigenprüfungen, wenn keine Delegation möglich ist.
- Bei einer großen Abweichung fragt die Leitung die Person vor der Änderung. Bis zur ausdrücklichen Entscheidung bleibt der betreffende Auftrag gesperrt. Die GitHub-Freigabe betrifft ausschließlich Erfahrungsberichte.
- Arbeite in fester Reihenfolge. Erst die Form abnehmen, dann UV, dann Material, dann Rig, dann Animation. Kein Detail auf eine Form, die nicht abgenommen ist.
- Nach jeder Baustufe (Grundkörper, Kopf, Anbauteile, UV, Rig-Posen) erstellt der Fachagent mit `python tools/solid_views.py` graue Solid-Bilder neben dem Blatt. Er sieht sie an, benennt die größte Abweichung und korrigiert sie vor dem nächsten Schritt. Das Konturbild aus `tools/silhouette_probe.py --overlay` gehört dazu. Für den Materialabgleich ist die flache Farbansicht erlaubt.
- Nur die Leitung startet den Abschlussrender nach erfolgreichem Vertragscheck. Vorher rendert niemand Bilder mit Licht und fertigen Materialien oder Animationen, auch kein Test und kein Hilfsskript.
- Das Protokoll und die Quelldateien bleiben lokal. Für Änderungen an den Werkzeugen laufen `python tools/workflow.py check` und `python -m unittest discover -s tests -v`.

## Pipeline 2.0

Für neue Aufträge [Pipeline 2.0](docs/pipeline-v2.md) lesen und Profilvertrag anlegen. Externe Tool-Pläne sind keine ausgeführten Belege. Nutze CPU-Standard und unabhängige Prüfung. Zur Ansicht dienen Graubild, flache Farbansicht und Konturbild, keine beleuchteten Vorschau-Render.

Für jeden neuen Modellauftrag die [Werkzeugrunde](docs/werkzeugrunde.md) als Standard verwenden. Zuerst mit dem Profil planen, dann vor der Formabnahme und als Schlussrunde am fertigen Stand die eingerichteten, passenden Werkzeuge mit `python tools/workflow.py v2 run` auf Arbeitskopien im isolierten Offline-System ausführen. Abgenommene Aufgaben bleiben dafür abgenommen. Für Folgerunden denselben Referenzstand und `--previous` verwenden. Die Leitung wertet `summary.json` und die Messwerte aus. Bei `rework` korrigieren und erneut testen. Keine selbstständige Übernahme von Varianten, kein Ersetzen der Quelle. Fehlende Programme, ausgenommene Schritte und experimentelle Ergebnisse im Vertrag benennen. Weder ein erfolgreicher Prozess noch ein grüner Import gibt das Rendering frei.
