# Dein erstes Character-Sheet

Ein Satz genügt. Öffne [Sheet 01 · Gesamtansichten](../prompts/sheets/01-ansichten.md), kopiere den Textblock in einen Bildassistenten und lass das erste Bild zeichnen. Ohne eigene Idee erhältst du Luma, eine kleine graue Motte mit vier Flügeln. Für einen eigenen Entwurf schreibst du deine Idee über den Textblock. Die Vorlagen funktionieren ohne Installation.

## Drei Blätter für dieselbe Figur

| Schritt | Kreatur, Roboter oder Monster | Mensch mit wechselbarer Kleidung | Bilder, die du mitgibst |
|---|---|---|---|
| 01 | [Gesamtansichten](../prompts/sheets/01-ansichten.md) für Silhouette, Farben und Körperseiten | [Grundkörper](../prompts/sheets/01-koerper.md) in A-Pose für Maße und Gesicht | Deine Idee oder eine eigene Skizze |
| 02 | [Modellierdetails](../prompts/sheets/02-modellierdetails.md) für Kopf, Profil, verdeckte Ansätze und Einzelteile | [Kleidung](../prompts/sheets/02-kleidung.md) für Schnitt, Schichten und Sitz | Das von dir gewählte Bild 01 |
| 03 | [Material und Effekte](../prompts/sheets/03-material-und-effekte.md) für Farbe, Rauheit, Muster und Glut | [Ausrüstung](../prompts/sheets/03-ausruestung.md) für Aufbau, Montage und Material | Die fertigen Bilder 01 und 02 |

Erzeuge pro Aufruf ein Bild. Betrachte es neben dem vorigen, bevor du das nächste anforderst. Bewahre die gewählte Fassung jedes Bildes auf. Wer bereits einen Turnaround besitzt, steigt bei 02 ein. Bei einem kombinierten Blatt können die vorhandenen Felder mehrere Schritte abdecken.

Wenn du bereits mit der Kommandozeile arbeitest, zeigt `python tools/workflow.py sheet 01` die erste Kreaturenvorlage an. Mit `python tools/workflow.py sheet 03 --reihe kleidung` erhältst du das Ausrüstungsblatt.

## Eine eigene Idee einsetzen

| Figur | Diesen Satz kannst du direkt vor Sheet 01 kopieren |
|---|---|
| Motte | Kleine Kohlemotte mit rundem Bauch, sechs kurzen Beinen, zwei keulenförmigen Fühlern und vier Flügeln. Jeder Oberflügel trägt einen goldenen Ring. |
| Vierbeiner | Kleiner rostroter Salamander mit vier kurzen Beinen, cremefarbenem Bauch, drei Rückenplatten und einem hellen Fangzahn links am Oberkiefer der Figur. |
| Geflügelter Zweibeiner | Kompakter Drache mit zwei Beinen, zwei Armen, einem Paar dunkelroter Flügel und einer einzelnen hellen Brustschuppe. |
| Gorilla | Gedrungener roséfarbener Gorilla mit großen Händen, geschlossenem Mund, zwei kleinen Hauern und drei grünen Blättern am Gürtel. |
| Roboter | Kleiner Werkstattroboter mit rundem Visier, gelber Kappe und einem abnehmbaren quadratischen Rucksack. |
| Bekleideter Mensch | Werkstattkurier mit kurzer Jacke, kupferfarbenem Streifen am anatomisch linken Ärmel und einer Tasche am rechten Oberschenkel. |

## Woran erkennst du, dass ein Blatt fertig ist?

1. **Gesamtansichten.** Zähle Beine, Flügel und Einzelstücke. Verfolge ein asymmetrisches Merkmal von der Front über das richtige Profil zum Rücken. In der Front liegt die linke Körperseite der Figur rechts im Bild.
2. **Modellierdetails.** Könntest du aus dem Profil sagen, wie weit Brust und Hinterleib nach vorn und hinten reichen? Zeigt ein abgenommenes Teil seine Wurzel und die passende Stelle am Körper? Bei Kleidung muss erkennbar sein, welche Schicht darüberliegt.
3. **Materialien oder Ausrüstung.** Könntest du einem zweiten Artist zeigen, welche Fläche glänzt und wo die Glut endet? Prüfe bei Zubehör Körperseite, Gurtverlauf und Sitz in der montierten Ansicht.

Bei einer gespiegelten Tasche oder einem doppelten Fangzahn hilft dieser kurze Korrekturauftrag. Ersetze die Angabe in Klammern durch dein Merkmal.

```text
Überarbeite das angehängte Blatt. Das Merkmal [ein Fangzahn am anatomisch linken Oberkiefer] kommt genau einmal vor. Zeichne es in Front, Rücken und beiden Profilen entsprechend der Sichtbarkeit. Behalte Maßstab, Pose, Proportionen und Farbpalette bei. Gib das korrigierte Blatt vollständig aus.
```

Wirkt der Körper im Profil flach, hänge Front und Seitenansicht an.

```text
Zeige den Grundkörper ohne Flügel oder Zubehör von vorne und von beiden Seiten. Bewahre die freigegebene Frontbreite und Höhe. Arbeite Brustwölbung und Bauchverlauf im Profil aus. Lege die Ansätze der Beine auf die neue Oberfläche. Zeige die drei korrigierten Ansichten auf gleicher Bodenlinie.
```

## Die fertigen Sheets in den 3D-Workflow geben

Hänge alle drei freigegebenen Bilder an. Für den ersten Modellauftrag kannst du das hier kopieren.

```text
Baue diese Figur aus den drei Blättern als editierbares Blender-Modell für Godot 4. Halte Körperseiten, Anzahl der Teile und sichtbare Merkmale fest. Lege nach Grundkörper, Kopf und Anbauteilen je ein graues Solid-Bild neben das Blatt, nenne die größte Abweichung und korrigiere sie. Beginne erst nach der Abnahme der Form mit den UVs, danach folgen Materialien, Rig und Animation. Prüfe Muster und schaltbare Effekte am exportierten Modell. Liefere die Blender-Datei, die benötigten Texturen, eine GLB mit passendem Rig und einem kurzen Idle sowie eine Godot-Szene mit GDScript. Prüfe den GLB-Import technisch. Erst nach der Abnahme der vollständigen Figur folgen das Studio-Rendering und die Aufnahme des Idle aus der Spielkamera. Nenne fehlende Prüfungen und Annahmen ausdrücklich.
```

Die [Beispiele aus der Produktion](charakterreihen.md) zeigen, wie aus denselben drei Blättern ganz unterschiedliche Modelle entstehen. Den [Ablauf der Godot-Prüfung](godot-pruefung.md) kannst du direkt daneben öffnen.
