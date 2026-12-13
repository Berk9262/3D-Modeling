# Produktionswege

Wenn du mit einer Idee beginnst, führen dich die [Sheet-Vorlagen](sheet-start.md) durch drei zusammengehörige Referenzbilder. Für ein bestehendes Sheet entscheide anhand der [Charakterbeispiele](charakterreihen.md), welche Teile eine zusätzliche Profil-, Montage- oder Materialansicht brauchen.

Jeder Schritt folgt dem [Aufgabenvertrag](aufgabenvertrag.md). Bis zur Abnahme der kompletten Figur prüfen Fach- und Prüfagenten Maße, Solid-Ansicht und Daten ohne Zwischenrender. Größere Abweichungen brauchen vor der Umsetzung eine ausdrückliche Entscheidung.

## Ein Auftrag, mit dem sich anfangen lässt

> Baue aus meinen Ansichten eine editierbare Blender-Figur für Godot 4. Zeige mir zuerst, woran du diesen Charakter erkennst. Bewahre den freigegebenen Kopf. Die Figur wird im Spiel meist aus fünf Metern Entfernung gesehen. Liefere den modularen Master, die GLB mit einem Idle, eine Godot-Szene mit GDScript und nach der Abnahme eine Aufnahme aus der Spielkamera.

Wenn Maßstab, Spielsituation oder Plattform fehlen, notiere reversible Annahmen. Bei einem Update vereinbare, welcher vorhandene Stand als Quelle dient.

| Arbeitsschritt | Am Arbeitsergebnis prüfen |
|---|---|
| Vermessung | Bodenlinie, Augenhöhe, seitliche Rumpftiefe und Ansatzpunkte auf den tatsächlichen Ansichten markieren. Bei widersprüchlichen Ansichten die Entscheidung sichtbar machen. |
| Modellierung | Blockout ohne Ausrüstung im Profil. Für ein angebautes Teil Sitz, sichtbare Bedeckung und Bewegungsraum getrennt prüfen. |
| Material | Je Material ein bekanntes Testmuster prüfen. Farbkarten in sRGB, technische Daten wie Rauheit und Normalen mit passender linearer Interpretation. Für Normal Maps die Konvention des Zielimporters kontrollieren. |
| Animation | Am ausgelieferten Mesh einen vollständigen Loop und Gelenk-Extremposen abspielen. Hart gebundene Teile auf mitwandernde Drehpunkte prüfen. |
| Godot 4.4+ und Jolt Physics | GLB-Import und aktive Projektphysik getrennt prüfen. Den vereinbarten Clip und die Kollisionen der Figur in der Szene testen. Die Spielaufnahme mit beiden Seiten, Materialmustern, Schattenkontakt und Bildrändern gehört in die Abschlussphase. Engine-Version und Exportdatei festhalten. |

### Optional mit Tripo

Teilreferenzen für Körper, Kopf und Zubehör gewinnen. Ein schwer lesbares Teil separat verfeinern und mit dem ursprünglichen Sheet vergleichen. Generierte Meshes mit den ursprünglichen UVs als Quelle sichern. Beim Zusammensetzen in Blender Teilmaßstab und Ansatzpunkte neu ausrichten. Nach lokalem Textur-Painting die Rückseite und Inselränder kontrollieren. Das Dreiecksbudget richtet sich nach dem Spiel. [Tripo-Fallstudie](https://www.tripo3d.ai/tutorials/game-industry-character-workflow)

### Bildprüfung nach dem Abschlussrender

Vergleiche erst das freigegebene Endergebnis mit der Vorlage. Markiere die größte sichtbare Abweichung und öffne bei Bedarf die betroffene Aufgabe. Frage bei großen Änderungen vorab nach. Prüfe Korrekturen zunächst ohne Render. Ersetze nach erneuter Abnahme gezielt die betroffenen Endausgaben mit derselben Kamera und Beleuchtung. Bei einer Spielfigur gehört ein entsprechender Vergleich aus der laufenden Godot-Szene dazu. [Dream Loop](https://github.com/achimala/dream-loop)

### Import in Godot 4

Halte vor dem Export fest, welche Teile beweglich bleiben und welche sich ein Material teilen. Vereinige bei Bedarf die Spielfassung in einer Kopie. Prüfe die GLB mit dem [Godot-Importtest](godot-pruefung.md). Speichere die Instanz mit dem zugehörigen GDScript in einer eigenen `.tscn` und prüfe sie nach jedem geänderten Export erneut.
