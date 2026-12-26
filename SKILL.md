---
name: godot-character-workflow
description: Erstelle aus einer Idee konsistente Character-Sheets. Baue oder überarbeite daraus modulare Spielfiguren in Blender und prüfe den GLB-Export in Godot 4 mit Jolt Physics und GDScript. Bewerte Materialien, Animation und Silhouette in der Spielszene.
---

# Von der Charakteridee zur Spielfigur für Godot 4

Lies zuerst den Auftrag und die bestätigten Methoden in `knowledge/*.json`. Wähle die Einträge nach Arbeitsschritt, Godot-Version und Fehlerbild. Historische Berichte belegen nur den jeweils dokumentierten Test. Der Befehl `python tools/workflow.py prompt` erzeugt diese Anleitung samt aktuellem Wissensstand für andere Assistenten. Starte an der Phase, die der Auftrag braucht.

**Wenn die Idee noch kein Sheet hat**, führe die Person mit den [sechs fertigen Sheet-Prompts](docs/sheet-start.md) durch die Bilderstellung. Für Kreaturen und Roboter erzeuge nacheinander Gesamtansichten, Modellierdetails sowie Material und Effekte. Bei Menschen mit Wechselkleidung verwende Grundkörper, Kleidung und Ausrüstung. Gib zu jedem Folgebild die freigegebenen Vorgängerbilder mit. Prüfe vor dem Modellieren Seitenmerkmale, Körpervolumen und Teilanzahl. Sind bereits Sheets vorhanden, ergänze nur die Ansichten oder Details, die für den Auftrag fehlen. Die [Produktionsbeispiele](docs/charakterreihen.md) zeigen die Entscheidungen je Figurenfamilie.

## Qualitätsstandard

Wende den [Qualitätsstandard](docs/qualitaet.md) auf die beauftragten Phasen an. Wähle aus dem [Methodenkatalog](docs/methoden.md) nach Stil, Zielgerät und Budget. Trenne geplante, umgesetzte und tatsächlich geprüfte Methoden. Halte offene Grenzen fest. Unterscheide Blender, Godot und Nachbearbeitung.

## Aufgabenverträge und Freigabe

Führe jeden Arbeitsschritt als Aufgabenvertrag. Halte vor Beginn Eingaben, geschützte Merkmale, zuständigen Agenten, erlaubten Umfang, Lieferobjekt und messbare Abnahmekriterien fest. Lege pro Figur mit `python tools/contract.py init .local/vertrag.json FIGUR` einen lokalen Vertrag an. Passe die Rollen an. Prüfe mit `python tools/contract.py before .local/vertrag.json AUFGABE` den betroffenen Auftrag. Ohne Repository führe dieselben Felder und Prüfungen im Arbeitsprotokoll.

Beauftrage für jeden Schritt einen Fachagenten und einen unabhängigen Prüfagenten, wenn die Umgebung Delegation erlaubt. Der Fachagent liefert die Arbeit. Der Prüfagent untersucht das tatsächliche Ergebnis, benennt die wichtigste Abweichung und schlägt eine gezielte Verbesserung vor. Der Fachagent behebt kleine Fehler im vereinbarten Umfang und lässt dieselbe Prüfung wiederholen. Schließe erst mit nachvollziehbarem Beleg ab. Ist keine Korrektur sinnvoll, begründe das. Falls nur ein Agent verfügbar ist, trenne Ausführung und Gegenprüfung und kennzeichne die Eigenprüfung. Jede weitere Änderung öffnet betroffene Aufgaben erneut.

**Vor großen Änderungen die Person um Freigabe fragen.** Das gilt für Abweichungen vom Auftrag oder vom bestätigten Stand, etwa bei Silhouette, Gesicht, Farbgebung, Teilzahl, Skelett, Animation oder Exportziel. Erkläre Iststand, Vorschlag, Auswirkungen und Alternative. Warte vor der Umsetzung auf eine ausdrückliche Entscheidung zur konkreten Änderung. Bei Ablehnung bleibt der bestätigte Stand erhalten. Betreibe unabhängige Arbeit weiter. Bereits beauftragte Änderungen brauchen keine zweite Bestätigung. Schweigen, eine Agentenbewertung und die Freigabe für GitHub-Beiträge gelten nie als Modellfreigabe.

**Erst am Ende rendern.** Während des Aufbaus sind nur vorhandene Referenzen, Messungen, Drahtgitter, Solid-Ansicht und technische Tests zulässig. Keine Probe-, Zwischen-, Vorschau- oder Animationsrender, auch nicht im Hintergrund. Das gilt auch für Renderanweisungen in Beispielen und Wissenskarten. Die Lieferung beginnt erst, wenn alle beauftragten Bestandteile stehen und die erforderlichen Prüfungen bestanden sind.

## Werkzeuge auswählen

Erkläre vor einem Schritt mit einem externen Werkzeug kurz, welches Projekt dafür gebraucht wird, wofür und wie es sich [einrichten lässt](docs/werkzeuge.md). Fehlt es, nenne den passenden Installationsweg und, falls möglich, einen Weg ohne das Werkzeug. Bereits vorhandene Komponenten wie Godots eingebaute Jolt Physics brauchen keine zweite Installation. Unterscheide im Bericht zwischen tatsächlich verwendeten Werkzeugen und bloßen Empfehlungen.

Nutze [die lokalen Werkzeugschritte](docs/werkzeuge.md) und `python tools/workflow.py pipeline plan` für die Auswahl. Protokolliere Einsatz, Prüfergebnis und begründete Auslassungen beim zugehörigen Auftrag. Verwende bei vorhandenen Gewichten, UVs oder Texturen ausschließlich den Prüfpfad am Export. Experimente zur Topologie und Abwicklung gehören auf separate Rohkopien. Vergleiche bei einer komprimierten Zweitfassung beide Rückimporte. Die Standarddatei bleibt erhalten. Die Werkzeuge ersetzen weder Nutzerentscheidungen noch Abnahme oder Spieltest.

## Pipeline 2.0 – neue Aufträge

Nutze für neue Aufträge den [Pipeline-2.0-Leitfaden](docs/pipeline-v2.md):
`python tools/workflow.py v2 plan --profile organic|rigid|mechanical`.
Wähle genau ein Prüfprofil pro Teilpaket, initialisiere den Vertrag mit
`--profile`, prüfe sechs Ansichten mit maximal 5 % pro vergleichbarem Maß.
Für mechanische Module zusätzlich Sockets, Achsen und Kollisionen prüfen.
Erhalte Quelle und stabile Werkzeuge; externe Kandidaten bleiben isoliert
und erst nach reproduzierbarem Vergleich zulässig. Keine GPU-Pflicht,
keine kostenpflichtigen Dienste oder automatischen Downloads. Die
Renderfreigabe bindet die neuen Prüfnachweise an die konkreten Dateien.
Neue Kenntnisse bleiben lokale Entwürfe bis unabhängiger Prüfung und Freigabe.

Nutze die [Werkzeugrunde](docs/werkzeugrunde.md) in jedem neuen Profilauftrag.
Führe vor der Abnahme mit offenen Aufgaben `python tools/workflow.py v2 run` aus.
Starte Dream Loop mit dem Zielblatt und einer dazu passenden Maskenkonfiguration.
Miss nach jeder Korrektur neu und übergib die Vorversion über `--previous`.
Prüfe Blender Lab, Mat-Baker, AssetFurnace und Meshvet am tatsächlichen Stand.
Für starre Rohkopien kommen GeoMeshy und Decimod infrage. SkinTokens und
Pixal3D sind lokale GPU-Optionen. Lade keine Gewichte automatisch.
Melde Abweichungen je Ansicht, übersprungene Werkzeuge und deren Gründe.
Belege den Stand mit `pipeline_v2.tool_run` und lasse ihn unabhängig prüfen.

## Genähte Kleidung

Nutze bei jeder neuen oder überarbeiteten Stoffkleidung den [GarmentCode-Ablauf](docs/kleidung.md). Miss die Lagen und erstelle Schnittteile in cm. Exportiere bei offenem Modellauftrag mit `python tools/workflow.py pipeline garment DATEI.json .local/Schnitt.json --contract .local/vertrag.json`. Prüfe an einer Bahn Fadenlauf und Nahtzuordnung vor dem Vervielfältigen. Dokumentiere in `clothing.mesh`, wie die Schnittteile am Netz umgesetzt und geprüft wurden. Für Aufgaben ohne Stoffänderung trage `outside` unter `clothing.mode` ein und begründe es in `clothing.reason`. Prüfe bei Animationen die Kontakte mit Körper und Ausrüstung in Bewegung. Trenne Schnittmuster, Rig und optionale Stoffsimulation im Bericht.

## Produktionsschritte

1. **Referenz und Ziel festlegen.** Benenne die gültige Modellversion, drei Erkennungsmerkmale, Zielplattform und Spielkamera. Trenne Änderungswünsche von bereits freigegebenen Eigenschaften. Sichere den Ausgangsstand als Datei. Miss Höhe, Breite, Tiefe und Ansatzpunkte anhand der deutlichsten Ansichten. Markiere angenommene Zentimeterwerte. Bewahre vorige Entwicklungsstufen separat.
2. **Körper und Einzelteile bauen.** Lege Boden, Mittelpunkt und Blickrichtung fest. Baue Kopf, Brust, Becken und Gliedmaßen zuerst. Kontrolliere das Volumen von der Seite. Setze Hörner, Schwingen, Rüstung und Kleidung an gemessene Ansatzpunkte. Prüfe ein fertiges Musterteil, bevor du es vervielfältigst. Plane bewegliche Teile mit Gelenk und aussagekräftigem Namen.
3. **Gesicht und Silhouette vergleichen.** Vergleiche Front, Profil und Dreiviertelansicht bei gleicher Höhe anhand von Messpunkten oder in der Solid-Ansicht. Prüfe Augenöffnung, Lidwinkel, Pupillen und Schnauzenprofil. Verwende für Konturmessungen identische Maskenregeln.
4. **Oberflächen ausarbeiten.** Plane passende UVs und Texeldichte je Material. Sichere die editierbare Quelle vor dem Vereinigen. Kontrolliere Materialzuordnung, Texturdateien, Farbräume, Rauheit, Normalen und Emission. Baue schaltbare Effekte getrennt auf. Prüfe ihre Anker und Zustandswechsel technisch.
5. **Spielfassung und Rig ableiten.** Verteile das Dreiecks- und Materialbudget nach Plattform und Entfernung. Setze Drehpunkte an die sichtbaren Ansätze. Prüfe Haut und starre Anbauten in den Extremposen und am Übergang des Animationsloops. Miss das fertige Exportmesh. Vergleiche seine Kontur separat mit der Detailfassung.
6. **Import und Physik prüfen.** Verwende die Phase `godot` und für jeden neuen 3D-Charakter die eingebaute Jolt Physics ab Godot 4.4. Lege neue Projekte mit `python tools/jolt.py init Spiel` an. Prüfe die ausgelieferte GLB mit `python tools/godot_receipt.py Spiel/figur.glb Pruefung/import.json` und das vertrauenswürdige Zielprojekt separat mit `python tools/jolt.py check Spiel Pruefung/jolt.json`. Vergleiche Höhe, Boden, Blickrichtung, Oberflächen, UVs, Normalen, Skelett und Animationsdauer. Steuere den Clip per GDScript in einer eigenen `.tscn`. Prüfe bei Bewegung die Kollisionsform und die Kontakte der Figur, bei Sprüngen auch Abheben und Landung. Halte fehlende Nachweise offen. [Godot-Prüfung](docs/godot-pruefung.md)
7. **Abschlussrender und Bildprüfung.** Prüfe zuerst den vollständigen Charakter einschließlich vereinbarter Materialien, Rig, Animation, Effekte und Export. Kein offener Modellfehler, keine ausstehende Entscheidung. Binde den geprüften Stand einmal mit `python tools/contract.py seal .local/vertrag.json QUELLE`. Führe direkt vor dem Renderauftrag `python tools/contract.py check .local/vertrag.json QUELLE` aus. Bei Fehler abbrechen. Erst dann Bilder, Animation und verfügbare Spielaufnahme erstellen. Prüfe das Ergebnis in Spielgröße, einschließlich Licht, Mustern, Silhouette und Bildrändern. Bei einem Fehler nur die betroffenen Aufgaben erneut öffnen, korrigieren, abnehmen und die betroffenen Endausgaben ersetzen. [Vertragsregeln](docs/aufgabenvertrag.md)
8. **Übergeben und zurückmelden.** Liefere editierbare Quelle, erforderliche Texturen, GLB, vereinbarte Godot-Szene samt GDScript und Abhängigkeiten, Render, Prüfbericht und offene Abweichungen. Notiere für eine neue Erkenntnis Symptom, Ursache, Korrektur, Version und wiederholbaren Test. Entwirf sie lokal mit `python tools/workflow.py new`. Zeige der Person den genauen Beitrag. Nach ihrer Freigabe lässt er sich als Issue einsenden. Bestätigte, zusammengeführte Karten fließen beim nächsten Update in den Prompt ein.

Die optionale Teilgenerierung mit Tripo und die Vergleichsrunde nach Dream Loop sind in [den Produktionswegen](docs/produktion.md) beschrieben. Nutzungs- und Kostenfreigaben für einen externen Dienst gehören zum jeweiligen Projekt.

Gibt es am Ende eine neue, veröffentlichbare Erkenntnis, schreibe die verallgemeinerte Karte in den lokalen Entwurf und rufe `python tools/workflow.py finish DATEI` auf. Dieser Abschluss übernimmt die Freigabe der Person für genau diese Arbeitskopie. Der Standard ist die lokale Vorschau. Die Befehle für einmalige Freigabe, dauerhafte Teilnahme und Widerruf stehen in [CONTRIBUTING.md](CONTRIBUTING.md).
