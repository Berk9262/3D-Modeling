# Produktionswege

Wenn du mit einer Idee beginnst, führen dich die [Sheet-Vorlagen](sheet-start.md) durch drei zusammengehörige Referenzbilder. Für ein bestehendes Sheet entscheide anhand der [Charakterbeispiele](charakterreihen.md), welche Teile eine zusätzliche Profil-, Montage- oder Materialansicht brauchen.

## Ein Auftrag, mit dem sich anfangen lässt

> Baue aus meinen Ansichten eine editierbare Blender-Figur für Unreal. Zeige mir zuerst, woran du diesen Charakter erkennst. Bewahre den freigegebenen Kopf. Die Figur wird im Spiel meist aus fünf Metern Entfernung gesehen. Liefere den modularen Master, die Spielfassung, einen Idle und eine Aufnahme aus der Unreal-Karte.

Wenn Maßstab, Spielsituation oder Plattform fehlen, notiere reversible Annahmen. Bei einem Update vereinbare, welcher vorhandene Stand als Quelle dient.

| Arbeitsschritt | Am Arbeitsergebnis prüfen |
|---|---|
| Vermessung | Bodenlinie, Augenhöhe, seitliche Rumpftiefe und Ansatzpunkte auf den tatsächlichen Ansichten markieren. Bei widersprüchlichen Ansichten die Entscheidung sichtbar machen. |
| Modellierung | Blockout ohne Ausrüstung im Profil. Für ein angebautes Teil Sitz, sichtbare Bedeckung und Bewegungsraum getrennt prüfen. |
| Material | Je Material ein bekanntes Testmuster prüfen. Farbkarten in sRGB, technische Daten wie Rauheit und Normalen mit passender linearer Interpretation. Für Normal Maps die Konvention des Zielimporters kontrollieren. |
| Animation | Am ausgelieferten Mesh einen vollständigen Loop und Gelenk-Extremposen abspielen. Hart gebundene Teile auf mitwandernde Drehpunkte prüfen. |
| Unreal | In einer kleinen Karte die tatsächliche Spielkamera verwenden. Beide Seiten der Figur, Materialmuster, Schattenkontakt und Bildränder im Standbild und in Bewegung kontrollieren. Engine-Version und Exportdatei festhalten. |

### Optional mit Tripo

Teilreferenzen für Körper, Kopf und Zubehör gewinnen. Ein schwer lesbares Teil separat verfeinern und mit dem ursprünglichen Sheet vergleichen. Generierte Meshes mit den ursprünglichen UVs als Quelle sichern. Beim Zusammensetzen in Blender Teilmaßstab und Ansatzpunkte neu ausrichten. Nach lokalem Textur-Painting die Rückseite und Inselränder kontrollieren. Das Dreiecksbudget richtet sich nach dem Spiel. [Tripo-Fallstudie](https://www.tripo3d.ai/tutorials/game-industry-character-workflow)

### Visuelle Iteration mit Dream Loop

Die freigegebene Ansicht dient als Ziel. Rendere die tatsächliche Szene, markiere die größte sichtbare Abweichung und ändere gezielt deren Ursache. Rendere erneut mit derselben Kamera und Beleuchtung. Bei einer Spielfigur gehört ein entsprechender Vergleich aus Unreal dazu. [Dream Loop](https://github.com/achimala/dream-loop)

### Import in Unreal

Notiere Asset-Import oder Level-Import, Pipeline, Engine-Version und erwartete Anzahl von Skeletal Meshes. Ein Creator kann Einzelteile im Blender-Master behalten und eine vereinigte Exportkopie erzeugen, wenn das Zielprojekt einen einzelnen Skeletal-Mesh-Actor braucht. Der Unreal-Interchange-Import lässt sich pro Projekt konfigurieren. [Epic Games über Interchange](https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-assets-using-interchange-in-unreal-engine)
