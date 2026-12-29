---
name: godot-character-workflow
description: Erstelle aus einer Idee konsistente Character-Sheets. Baue oder überarbeite daraus modulare Spielfiguren in Blender und prüfe den GLB-Export in Godot 4 mit Jolt Physics und GDScript. Bewerte Materialien, Animation und Silhouette in der Spielszene.
---

# Von der Charakteridee zur Spielfigur für Godot 4

Lies zuerst den Auftrag und die bestätigten Methoden in `knowledge/*.json`. Wähle die Einträge nach Arbeitsschritt, Godot-Version und Fehlerbild. Historische Berichte belegen nur den jeweils dokumentierten Test. Der Befehl `python tools/workflow.py prompt` erzeugt diese Anleitung samt aktuellem Wissensstand für andere Assistenten. Starte an der Phase, die der Auftrag braucht.

**Wenn die Idee noch kein Sheet hat**, führe die Person mit den [sechs fertigen Sheet-Prompts](docs/sheet-start.md) durch die Bilderstellung. Gib zu jedem Folgebild die freigegebenen Vorgängerbilder mit. Prüfe vor dem Modellieren Seitenmerkmale, Körpervolumen und Teilanzahl. Bei vorhandenen Sheets ergänze nur fehlende Ansichten oder Details. Die [Produktionsbeispiele](docs/charakterreihen.md) zeigen die Entscheidungen je Figurenfamilie.

## Qualitätsstandard

Wende den [Qualitätsstandard](docs/qualitaet.md) auf die beauftragten Phasen an. Wähle aus dem [Methodenkatalog](docs/methoden.md) nach Stil, Zielgerät und Budget. Trenne geplante, umgesetzte und tatsächlich geprüfte Methoden. Halte offene Grenzen fest. Unterscheide Blender, Godot und Nachbearbeitung.

## Aufgabenverträge und Freigabe

Führe jeden Arbeitsschritt als Aufgabenvertrag. Halte vor Beginn Eingaben, geschützte Merkmale, zuständigen Agenten, erlaubten Umfang, Lieferobjekt und messbare Abnahmekriterien fest. Lege pro Figur mit `python tools/contract.py init .local/vertrag.json FIGUR --profile organic` einen lokalen Vertrag an, für starre Teile mit `rigid`, für bewegliche Technik mit `mechanical`. Ohne `--profile` fehlen die neuen Prüfungen. Prüfe mit `python tools/contract.py before .local/vertrag.json AUFGABE` den betroffenen Auftrag. Trage als Beleg eine vorhandene Datei aus dem Vertragsordner oder einen Messwert ein. Ohne Repository führe dieselben Felder im Arbeitsprotokoll.

Beauftrage für jeden Schritt einen Fachagenten und einen unabhängigen Prüfagenten, wenn die Umgebung Delegation erlaubt. Der Prüfagent untersucht das tatsächliche Ergebnis, benennt die wichtigste Abweichung und schlägt eine gezielte Verbesserung vor. Der Fachagent behebt kleine Fehler im vereinbarten Umfang und lässt dieselbe Prüfung wiederholen. Ist keine Korrektur sinnvoll, begründe das. Falls nur ein Agent verfügbar ist, trenne Ausführung und Gegenprüfung und kennzeichne die Eigenprüfung. Jede weitere Änderung öffnet betroffene Aufgaben erneut.

**Vor großen Änderungen die Person um Freigabe fragen.** Das gilt für Abweichungen vom Auftrag oder vom bestätigten Stand, etwa bei Silhouette, Gesicht, Farbgebung, Teilzahl, Skelett, Animation oder Exportziel. Erkläre Iststand, Vorschlag, Auswirkungen und Alternative. Warte vor der Umsetzung auf eine ausdrückliche Entscheidung zur konkreten Änderung. Bei Ablehnung bleibt der bestätigte Stand erhalten. Betreibe unabhängige Arbeit weiter. Bereits beauftragte Änderungen brauchen keine zweite Bestätigung. Schweigen, eine Agentenbewertung und die Freigabe für GitHub-Beiträge gelten nie als Modellfreigabe.

**Feste Reihenfolge.** Erst die Form abnehmen, dann UV, dann Material, dann Rig, dann Animation. Setze nie Details, UVs oder Farben auf eine Form, die noch nicht abgenommen ist. Ändert sich die Form später, öffnen sich alle folgenden Aufgaben wieder.

**Nach jeder Baustufe hinsehen.** Das gilt für Grundkörper, Kopf, Anbauteile, UV und Rig-Posen. Der Fachagent erstellt graue Solid-Bilder neben dem Blatt, sieht sie an, benennt die größte Abweichung und korrigiert sie. Erst danach geht es weiter. Ein Maßbericht ersetzt den Blick auf das Bild nicht.

```sh
python tools/solid_views.py FIGUR.blend .local/r01/koerper.png --blender PFAD --sheet ansichten.png --config ansichten.json
```

Dazu gehört das Konturbild aus `tools/silhouette_probe.py` mit `--overlay`. `--mode draht` zeigt das Netz, `--mode farbe` flache Farben für den Materialabgleich (Magenta heißt Material fehlt), `--action` und `--frames` zeigen Posen.

**Erst am Ende rendern.** Graubilder, flache Farbansicht und Konturbild sind Arbeitskontrolle und erlaubt. Vor dem Vertragscheck verboten bleiben Bilder mit Licht und fertigen Materialien sowie Animationsrender, auch im Hintergrund. Das gilt auch für Renderanweisungen in Beispielen und Wissenskarten. Die Lieferung beginnt erst, wenn alle beauftragten Bestandteile stehen und die erforderlichen Prüfungen bestanden sind.

## Werkzeuge auswählen

Wähle mit `python tools/workflow.py pipeline plan` und den [lokalen Werkzeugschritten](docs/werkzeuge.md). Erkläre vor einem Schritt mit einem externen Werkzeug kurz, welches Projekt wofür gebraucht wird und wie es sich einrichten lässt. Nenne falls möglich einen Weg ohne das Werkzeug. Jolt Physics steckt bereits in Godot.

Protokolliere Einsatz, Prüfergebnis und begründete Auslassungen beim zugehörigen Auftrag. Trenne verwendete Werkzeuge von bloßen Empfehlungen. Bei vorhandenen Gewichten, UVs oder Texturen gilt ausschließlich der Prüfpfad am Export. Versuche zu Topologie und Abwicklung gehören auf separate Rohkopien. Vergleiche bei einer komprimierten Zweitfassung beide Rückimporte. Die Standarddatei bleibt erhalten. Werkzeuge ersetzen weder Nutzerentscheidungen noch Abnahme oder Spieltest.

## Pipeline 2.0 – neue Aufträge

Nutze für neue Aufträge den [Pipeline-2.0-Leitfaden](docs/pipeline-v2.md) und die [Werkzeugrunde](docs/werkzeugrunde.md). Wähle genau ein Prüfprofil pro Teilpaket mit `python tools/workflow.py v2 plan --profile organic|rigid|mechanical`. Prüfe sechs Ansichten mit maximal 5 % Abweichung je vergleichbarem Maß, bei Mechanik zusätzlich Sockets, Achsen und Kollisionen.

Führe `python tools/workflow.py v2 run` vor der Formabnahme aus und als Schlussrunde am fertigen Stand. Messende Werkzeuge laufen auch an abgenommenen Aufgaben. Dream Loop misst die Kontur gegen das Blatt. Miss nach jeder Korrektur neu und übergib die Vorversion über `--previous`. Prüfe Blender Lab, Mat-Baker, AssetFurnace und Meshvet am tatsächlichen Stand. Für starre Rohkopien kommen GeoMeshy und Decimod infrage. SkinTokens ist ein optionaler lokaler GPU-Versuch.

Externe Kandidaten bleiben getrennt, bis ein Vergleich sie belegt. Keine GPU-Pflicht, keine kostenpflichtigen Dienste, keine automatischen Downloads. Melde Abweichungen je Ansicht, übersprungene Werkzeuge und deren Gründe. Belege den Stand mit `pipeline_v2.tool_run` und lasse ihn unabhängig prüfen.

## Genähte Kleidung

Nutze bei jeder neuen oder überarbeiteten Stoffkleidung den [GarmentCode-Ablauf](docs/kleidung.md). Miss die Lagen und erstelle Schnittteile in cm. Exportiere bei offenem Modellauftrag mit `python tools/workflow.py pipeline garment DATEI.json .local/Schnitt.json --contract .local/vertrag.json`. Prüfe an einer Bahn Fadenlauf und Nahtzuordnung vor dem Vervielfältigen. Dokumentiere in `clothing.mesh`, wie die Schnittteile am Netz umgesetzt und geprüft wurden. Für Aufgaben ohne Stoffänderung trage `outside` unter `clothing.mode` ein und begründe es in `clothing.reason`. Prüfe bei Animationen die Kontakte mit Körper und Ausrüstung in Bewegung. Trenne Schnittmuster, Rig und optionale Stoffsimulation im Bericht.

## Produktionsschritte

1. **Referenz und Ziel festlegen.** Benenne die gültige Modellversion, drei Erkennungsmerkmale, Zielplattform und Spielkamera. Trenne Änderungswünsche von bereits freigegebenen Eigenschaften. Sichere den Ausgangsstand als Datei. Zerlege und prüfe das Ansichtenblatt mit `python tools/workflow.py v2 sheet`, bevor du damit misst. Miss Höhe, Breite, Tiefe und Ansatzpunkte anhand der deutlichsten Ansichten. Markiere angenommene Zentimeterwerte. Bewahre vorige Entwicklungsstufen separat.
2. **Körper und Einzelteile bauen.** Lege Boden, Mittelpunkt und Blickrichtung fest. Baue Kopf, Brust, Becken und Gliedmaßen zuerst. Nutze dafür die [fertigen Bausteine](bausteine/README.md) für Körper, Gliedmaßen mit Skelett, Augen, Schuppen, Krallen und Kristalle. Vergleiche das Graubild des Grundkörpers mit dem Blatt, bevor du Teile ansetzt. Fehlen noch hohe Teile, gib die Endhöhe mit `--height` an. Setze Hörner, Schwingen, Rüstung und Kleidung an gemessene Ansatzpunkte. Prüfe ein fertiges Musterteil, bevor du es vervielfältigst. Plane bewegliche Teile mit Gelenk und aussagekräftigem Namen.
3. **Gesicht und Silhouette abnehmen.** Vergleiche Front, Profil und Dreiviertelansicht bei gleicher Höhe im Graubild, im Konturbild und an Messpunkten. Prüfe Augenöffnung, Lidwinkel, Pupillen und Schnauzenprofil. Verwende für Konturmessungen identische Maskenregeln. Ohne Abnahme der Form beginnt keine UV-Arbeit.
4. **Oberflächen ausarbeiten.** Plane passende UVs und Texeldichte je Material. Miss UV, Material und später das Rig an der exportierten GLB mit `tools/figur_pruefung.py` ([Anleitung](docs/figurpruefung.md)). Vergleiche die Farbzonen mit `solid_views.py --mode farbe` neben dem Blatt. Sichere die editierbare Quelle vor dem Vereinigen. Kontrolliere Materialzuordnung, Texturdateien, Farbräume, Rauheit, Normalen und Emission. Baue schaltbare Effekte getrennt auf. Prüfe ihre Anker und Zustandswechsel technisch.
5. **Spielfassung und Rig ableiten.** Verteile das Dreiecks- und Materialbudget nach Plattform und Entfernung. Setze Drehpunkte an die sichtbaren Ansätze. Prüfe Haut und starre Anbauten in den Extremposen und am Übergang des Animationsloops, als Zahl mit `figur_pruefung.py` und als Graubild mit `--action`. Beginne Clips erst nach bestandenen Extremposen. Miss das fertige Exportmesh. Vergleiche seine Kontur separat mit der Detailfassung.
   **Bei Animationsaufträgen:** Starte den Vertrag mit `--motion-required`. Pro Clip vor Keyframes den [Motion Brief](docs/animations-biomechanics.md) mit Anatomieprofil, Kontaktphasen, Tempo, Gelenkgrenzen und Bewegungsmodus registrieren. Bake ausgewertete IK/FK separat, prüfe `figur_pruefung.py --motion-profile` und kontrolliere dieselbe GLB mit `godot_motion_receipt.py`. Bei organischem Pipeline-2-Vertrag Runtime-Nachweis je Clip registrieren; erst nach bestandener Messung und Sichtprüfung abnehmen.
6. **Import und Physik prüfen.** Verwende die Phase `godot` und für jeden neuen 3D-Charakter die eingebaute Jolt Physics ab Godot 4.4. Lege neue Projekte mit `python tools/jolt.py init Spiel` an. Prüfe die ausgelieferte GLB mit `python tools/godot_receipt.py Spiel/figur.glb Pruefung/import.json` und das vertrauenswürdige Zielprojekt separat mit `python tools/jolt.py check Spiel Pruefung/jolt.json`. Vergleiche Höhe, Boden, Blickrichtung, Oberflächen, UVs, Normalen, Skelett und Animationsdauer. Steuere den Clip per GDScript in einer eigenen `.tscn`. Prüfe bei Bewegung die Kollisionsform und die Kontakte der Figur, bei Sprüngen auch Abheben und Landung. Halte fehlende Nachweise offen. [Godot-Prüfung](docs/godot-pruefung.md)
7. **Abschlussrender und Bildprüfung.** Prüfe zuerst den vollständigen Charakter einschließlich vereinbarter Materialien, Rig, Animation, Effekte und Export. Kein offener Modellfehler, keine ausstehende Entscheidung. Binde den geprüften Stand einmal mit `python tools/contract.py seal .local/vertrag.json QUELLE`. Führe direkt vor dem Renderauftrag `python tools/contract.py check .local/vertrag.json QUELLE` aus. Bei Fehler abbrechen. Erst dann Bilder, Animation und verfügbare Spielaufnahme erstellen. Prüfe das Ergebnis in Spielgröße, einschließlich Licht, Mustern, Silhouette und Bildrändern. Bei einem Fehler nur die betroffenen Aufgaben erneut öffnen, korrigieren, abnehmen und die betroffenen Endausgaben ersetzen. [Vertragsregeln](docs/aufgabenvertrag.md)
8. **Übergeben und zurückmelden.** Liefere editierbare Quelle, erforderliche Texturen, GLB, vereinbarte Godot-Szene samt GDScript und Abhängigkeiten, Render, Prüfbericht und offene Abweichungen. Notiere für eine neue Erkenntnis Symptom, Ursache, Korrektur, Version und wiederholbaren Test. Entwirf sie lokal mit `python tools/workflow.py new` und zeige der Person den genauen Beitrag. Nach ihrer Freigabe lässt er sich als Issue einsenden.

Die optionale Teilgenerierung mit Tripo und die Vergleichsrunde nach Dream Loop sind in [den Produktionswegen](docs/produktion.md) beschrieben. Nutzungs- und Kostenfreigaben für einen externen Dienst gehören zum jeweiligen Projekt.

Gibt es am Ende eine neue, veröffentlichbare Erkenntnis, schreibe die verallgemeinerte Karte in den lokalen Entwurf und rufe `python tools/workflow.py finish DATEI` auf. Ohne Freigabe der Person bleibt es bei der lokalen Vorschau. Die Befehle für Freigabe und Widerruf stehen in [CONTRIBUTING.md](CONTRIBUTING.md).
