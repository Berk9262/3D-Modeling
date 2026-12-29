# Qualitätsstandard für Blender und Godot

Bei jeder Figur gilt dieselbe Frage. Was soll auf dem Zielgerät aus der vorgesehenen Kamera besser erkennbar sein? Wähle dafür die passenden Methoden aus dem [Methodenkatalog](methoden.md). Berücksichtige Stil, Auftrag, Renderer, Hardware und Zeitbudget. Übernimm die passenden Kriterien in den lokalen Aufgabenvertrag. Die Abschnitte unten fließen direkt in die erzeugten Prompts ein.

## Anwendung

1. Halte Zielansicht, Plattform, Auflösung und den wichtigsten sichtbaren Fehler fest. Definiere vor der Änderung ein überprüfbares Ziel.
2. Vergleiche bei gleicher Kamera, Pose und Beleuchtung. Ändere jeweils eine Ursache. Verwende graue Solid-Bilder neben dem Blatt, vorhandene Belege, Messungen und die Spielansicht. Die Renderfreigabe aus dem [Aufgabenvertrag](aufgabenvertrag.md) bleibt bestehen.
3. Dokumentiere je gewählter Methode **geplant**, **umgesetzt**, **geprüft** oder **offen**. Nenne bei „geprüft“ Datei, Version, Beobachtung und Grenze. Trenne Blender, Spiel und Videonachbearbeitung. Kennzeichne fehlende Gerätetests.

## referenz

**Silhouette und Maßstab.** Markiere Boden, Scheitel, Gelenke und sichtbare Seitenmerkmale in Front, Profil und Rücken. Vergleiche Breiten und Tiefen bei gleicher Höhe. Notiere verdeckte Punkte als unsicher. Prüfe, ob Waffe, Gesicht und Angriffsrichtung aus der Spielkamera getrennt erkennbar sind. Bewahre die neutrale Messpose. Miss bei Kleidung Bund, Überdeckung, Schlitze und Länge pro Körperseite.

## modell

**Form und Geometrie.** Lege nach Grundkörper, Kopf und Anbauteilen je ein graues Solid-Bild aus `tools/solid_views.py` neben das Blatt. Korrigiere die größte Abweichung, bevor du Details setzt. Prüfe zuerst die Außenkontur, dann Gelenkspalten und Ausrüstung in Extremposen. Nutze Bevel für sichtbare Kanten und gezielte Normalen für Lichtverläufe. Erhalte gewollte Low-Poly-Flächen. Vergleiche Dreiecke vor und nach Modifikatoren sowie im Export. Prüfe LOD-Wechsel aus Spielentfernung auf springende Konturen. Prüfe bei genähter Kleidung die GarmentCode-Schnittpunkte in cm und die Richtung jedes Nahtpaars. Übertrage sie maßstäblich auf eine Musterbahn.

## uv

**Texturen und Lesbarkeit.** Beginne erst nach Abnahme der Form. Prüfe Verzerrung mit einem Raster, Texeldichte, Randabstand bei kleineren Mip-Stufen und beabsichtigte Überlagerungen. Trenne asymmetrische Motive und Schrift. Prüfe im Rückimport beide Seiten, Normalenrichtung und Farbraum der Masken. Kontrolliere bei Stoff auch den Fadenlauf und einen gegebenenfalls getrennten zweiten UV-Kanal im Export.

## material

**Oberfläche und Licht.** Vergleiche Farbzonen zuerst in der flachen Farbansicht mit dem Blatt. Beginne mit PBR-Grundfarbe, Metallic und Roughness. Vergleiche Stoff, Stein und Metall unter neutralem und streifendem Licht. Füge Normal Maps, Kantenabrieb oder Schmutz nur passend zur Nutzung hinzu. Prüfe Schattendetails, Bodenhaftung und die Trennung vom Hintergrund mit Hauptlicht, Fülllicht und Rim Light. Schalte Bloom zum Gegencheck aus. Belege indirektes Licht, Eigenleuchten und sichtbaren Glanz getrennt. Prüfe Gewebe auf Flimmern in Spielgröße und Nähte in der Nahaufnahme.

## rig

**Animationsgate 2.1:** [Explizite Motion Briefs, IK-Bake und Godot-Kontaktmessung](animations-biomechanics.md) bei neuen Animationsaufträgen verpflichtend. Messung und Sichtprüfung bleiben getrennt.

**Bewegung und Gewicht.** Sieh Extremposen als graue Solid-Bilder an, bevor du Clips ausarbeitest. Prüfe bei einem Lauf den Übergang vom letzten zum ersten Bild und den Fußversatz in der Standphase mit vorgesehenem Vorschub. Vergleiche bei Angriffen Ausholen, Kontakt und Nachlauf. Miss Hand- und Waffenanker im Trefferbild. Kontrolliere die gleichen Zeitpunkte nach dem Import. Unterscheide gebackene IK von dynamischer Bodenanpassung. Prüfe Übergänge, falls ein Zustandsautomat beauftragt ist. Miss bei Kleidung Nahtabstand und Durchdringungen mit Beinen und Ausrüstung über die Clips. Dokumentiere auch den schlechtesten Frame.

## godot

**Spiel und Laufzeit.** Prüfe GLB-Bindungen und Clips mit godot_receipt.py, die aktive Jolt Physics im Projekt getrennt mit jolt.py check. Teste Bewegung, Boden und Hindernisse in der Szene. Prüfe Trefferboxen separat, falls vorhanden. Vergleiche Bildzeit, Draw Calls und Speicher bei gleicher Kamera, Auflösung und Figurenanzahl mit und ohne Effekte. Bei einem Ziel von 60 FPS stehen im Mittel 16,67 ms pro Bild zur Verfügung. Notiere Spitzen und das tatsächlich getestete Gerät. Prüfe bei Kleidung Nähte und Stoffbewegung in der Spielkamera sowie die benötigten Shader und Texturen.

## vfx

**Effekte, Kamera und Ton.** Ordne jedem Effekt Ursprung, Start, Treffer und Ende zu. Vergleiche Partikel, Lichtimpuls, Ton und optionales Hit Stop mit dem Kontaktbild. Prüfe die Silhouette im hellsten Moment und suche nach Restpartikeln bei Wiederholung oder Abbruch. Prüfe für Handyvideos den 9:16-Ausschnitt, sichere Textränder, Bildrate und vollständige Decodierung von Bild und Ton. Gib an, welche Effekte erst im Schnitt entstehen.

## Beispielprotokoll

| Prüfung | Beobachtung | Entscheidung |
| --- | --- | --- |
| Waffenanker, Beispiel mit Boden Z = 0 m | Vor Korrektur 0,122 m über Boden, danach 0,000 m im Trefferbild | Bodenlage geprüft. Treffer gegen Gegner offen. |
| Leuchtring | Im Spiel beidseitig sichtbar, Bloom erst in der MP4 | Geometrie im Spiel geprüft. Kein Nachweis für Echtzeit-Bloom. |
| Laufzeit | Nur Desktop getestet | Mobilgerät offen. |

Kopiere für dein Projekt diese Zeile und ersetze die Felder.

`Phase | Ziel | Methode | Status | Datei und Version | Testszene und Gerät | Ergebnis vorher/nachher | offene Grenze`
