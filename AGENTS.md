# Agenten für die Charakterproduktion

Lies bei jedem Charakterauftrag [SKILL.md](SKILL.md) und die [Vertragsregeln](docs/aufgabenvertrag.md). Das gilt auch bei Teilaufträgen und Fortsetzungen.

- Die Leitung legt pro Figur einen eigenen lokalen Vertrag an und weist jede Aufgabe mit Eingaben, Grenzen, Ergebnis und Abnahmekriterium zu.
- Setze, soweit unterstützt, Fachagenten und unabhängige Prüfagenten für jeden Schritt ein. Gib Prüfagenten nur Lesezugriff. Lass niemals zwei Agenten gleichzeitig dieselbe Datei bearbeiten. Übernimm Verbesserungen erst nach einer Gegenprüfung am tatsächlichen Ergebnis. Kennzeichne Eigenprüfungen, wenn keine Delegation möglich ist.
- Bei einer großen Abweichung fragt die Leitung die Person vor der Änderung. Bis zur ausdrücklichen Entscheidung bleibt der betreffende Auftrag gesperrt. Die GitHub-Freigabe betrifft ausschließlich Erfahrungsberichte.
- Nur die Leitung startet den Abschlussrender nach erfolgreichem Vertragscheck. Unteraufträge, Tests und Hilfsskripte dürfen keine Zwischenbilder rendern.
- Das Protokoll und die Quelldateien bleiben lokal. Für Änderungen an den Werkzeugen laufen `python tools/workflow.py check` und `python -m unittest discover -s tests -v`.
