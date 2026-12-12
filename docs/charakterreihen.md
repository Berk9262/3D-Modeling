# Vom Sheet zum Modell an unseren Figuren

Die Beispiele beschreiben die Designentscheidungen aus den Projekten. Mit den [kopierbaren Vorlagen](sheet-start.md) kannst du dieselben Fragen an einen eigenen Charakter stellen.

## Die Mottenreihe

| Stufe | 01 · Woran erkennt man sie? | 02 · Was wird einzeln gebaut? | 03 · Was trägt das Material? |
|---|---|---|---|
| Rußfalter | Runder Körper, zwei Keulenfühler, große freundliche Augen, vier weiche Flügel | Sechs kurze Beine in der Unteransicht zählen. Obere und untere Flügelwurzeln sowie die einzelnen runden Lappen der Halskrause zeigen. | Je ein Glutring auf beiden Oberflügeln, warmer Rand der Unterflügel, dunkle Mitte und einzelne Funken. |
| Glimmflügel | Zwei Fühlerfächer mit je drei Federblättern, spitze Halskrause, geneigter gebänderter Hinterleib | Brust und Hinterleib im Profil ohne Schwingen aufbauen. Sechs Beinansätze über die Körpertiefe verteilen. | Das gebogene Band unter dem Oberflügelring bleibt matt. Für den Ring und die Kante des Unterflügels eigene Emissionsbereiche vorsehen. |
| Phönixmotte | Schmale goldene Augen, Feuermähne und je drei Spitzen an der Kontur der beiden Oberflügel | Vier eigenständige Flügel, sechs Beine, Federfühler, Brustfedern und ein spitz auslaufender Hinterleib. Im Profil die Tiefe der zweiten Stufe als Ausgangspunkt verwenden. | Vier Glutbänder am Hinterleib, UV-Ringe und Flügelkanten. Grundfarbe und Glut aus gleicher Kamera zeigen. Mähne und Funken getrennt steuerbar halten. |

**Vom Entwurf zum Spielbild.** Für jede Stufe einen eigenen Modellstand anlegen. Front und Profil auf dieselbe Höhe bringen. Zuerst den Körper ohne Schwingen vergleichen, dann die Teile montieren. Beim Glimmflügel blieb die Frontbreite an zwei Messhöhen erhalten, während der Rumpf tiefer wurde. Die Überdeckung der linken Profilkontur mit der Referenz stieg von 79,0 auf 86,6 Prozent, rechts von 79,1 auf 86,7 Prozent. In drei Atemstellungen wurde kontrolliert, ob die Beine weiter am Bauch anliegen. Für eine eigene Motte sind diese Maße Vergleichswerte aus einem Einzelfall.

**Die Übergabe der Phönixmotte.** Der Blender-Master enthielt 52 editierbare Meshes. Die Spielfassung hatte 36.774 Dreiecke, neun Knochen und einen zweisekündigen Idle. Zwischen Grundfarbe und Glut wurden die Koordinaten und Dreiecke aller vier Flügel verglichen. Unreal Engine 5.8.4 importierte ein Skeletal Mesh mit zwölf Materialslots. Zwei Niagara-Emitter erzeugten die Funken an den oberen Schwingen. Eine Aufnahme der laufenden Karte belegte das Ergebnis. Diese Werte dokumentieren diese Figur. Das Budget einer neuen Figur hängt von Zielgerät und typischer Spielentfernung ab.

## Weitere Bauweisen

| Figur | Information aus den Sheets | Am Modell und bei der Übergabe prüfen |
|---|---|---|
| Glutzahn und seine nächste Evolution | Beim Vierbeiner zeigen beide Profile die Tiefe von Stirn, Schnauze und Kinn. Ein heller Fangzahn sitzt in der Front rechts im Bild. Die folgende Stufe erhält ein eigenes Blatt mit Hörnern und überlappenden Rückenplatten. | Vier Pfoten mit je drei Krallen und die Seite des Fangzahns kontrollieren. Für den wachen Ausdruck Augenöffnung und Lidstellung im kleinen Spielbild ansehen. Im Profil Stirn und Kinn getrennt mit der Vorlage vergleichen. |
| Infernodrak | Beim aufgerichteten Drachen zwei Beine, zwei Arme und zwei Flügel unterscheiden. Schulter-, Unterarm- und Knieschalen bilden drei Paare. Das Materialblatt legt drei leuchtende Brust- und Bauchlinien fest. | Flügelwurzeln in Rücken- und Dreiviertelansicht prüfen. Die dokumentierte Detailfassung S04 ist eine Blender-Studiofassung. Für eine Spielfigur folgen Rig, Animation, Export und der eigene Unreal-Test. |
| Kade | Blatt 01 legt Gesicht und A-Pose fest. Blatt 02 platziert den orangefarbenen Ärmel links und die Cargotasche rechts an der Figur. Blatt 03 zerlegt Rucksack und Gurte, Gürteltasche und Unterarmscanner. | Ausrüstung erst am Körper montieren, dann in Spielgröße drehen. Kades montierte Gürteltasche verschwand fast hinter der Silhouette. Eine breitere Tasche mit leicht nach vorn gedrehter Vorderseite war besser lesbar. Die dokumentierte Laufzeitprüfung erfolgte in Godot. Für Unreal den eigenen Import prüfen. |
| Rosengorilla | Die brüllende Fellvariante und die kompakte Figur mit geschlossenem Mund haben unterschiedliche Köpfe und Oberflächen. Auf jedem Blatt die gewählte Variante benennen. Einzelne Schulterblätter, Wurzelhalter, Doppelranken und dreiteiliger Rückenfächer lassen sich in der Explosionsansicht zuordnen. | Zuerst das Profil des Grundkörpers und den Übergang von der Schulter zum langen Arm prüfen. Danach Blattüberdeckung, Sitz der Ranken und die Silhouette der Hände mit montierten Teilen ansehen. |
| Werkstattroboter | Die Standansichten geben die Maße. Das winkende Aktionsbild veranschaulicht die Pose. In der Teileansicht Kappe mit Zahnrad, Visier, Ohrringe am Gehäuse, Halstuch, Latzhose, Schuhe und Rucksack zuordnen. | Schirmtiefe im Profil und Sichtbarkeit des Zahnrademblems von vorn in Spielgröße prüfen. Danach Rucksack abnehmen, Befestigung ansehen und wieder montieren. |

Für den eigenen Charakter endet die Prüfung mit einem Vergleich der Modellansicht und einem Bild der tatsächlichen Spielkamera. Halte Blender-Render, Reimport und bestätigten Unreal-Spieltest als eigene Ergebnisse fest. [Prüfung im Unreal Editor](unreal-pruefung.md)
