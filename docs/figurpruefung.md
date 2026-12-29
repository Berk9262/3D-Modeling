# UV, Material, Rig und Animation am Export messen

`figur_pruefung.py` liest die fertige GLB direkt und misst, ob UVs gleichmäßig liegen, Farben zum Blatt passen und das Rig sauber verformt. Blender und Godot werden dafür nicht gestartet. Benötigt werden Python ab 3.9, NumPy und Pillow (`python -m pip install numpy pillow`). Es entsteht kein Render.

Die Prüfung ergänzt [godot_receipt.py](godot-pruefung.md). Dort geht es um den Import, hier um die Güte. Sie bewertet nicht, ob die Form dem Blatt ähnelt.

## Ablauf

1. Farben vom Blatt messen, statt sie zu schätzen. Je Material einen kleinen Kasten auf eine gleichmäßig beleuchtete Fläche setzen. Die Ecken stehen in Pixeln, rechts und unten zählt nicht mehr mit. Der Name entspricht dem Materialnamen in Blender oder dessen Anfang.

   ```sh
   python tools/material_quality.py palette .local/blatt.png --box Fell 120 300 180 360 --box Horn 40 60 70 90 --out .local/palette.json
   ```

2. GLB exportieren und prüfen.

   ```sh
   python tools/figur_pruefung.py .local/figur.glb --report .local/figur.json --palette .local/palette.json --uv-image .local/uv.png
   ```

3. Zuerst jedes `PROBLEM` beheben. Unter jedem Befund steht der Ort und nach `Tun:` die Maßnahme. Danach neu exportieren und mit denselben Optionen wiederholen.
4. Hinweise bewerten. Bewusste Entscheidungen, etwa gespiegelte Inseln, mit der passenden Option angeben und im Auftrag notieren.

Exitcode 0 heißt kein Problem, 1 mindestens ein Problem, 2 ungültige Eingabe. Hinweise ändern den Exitcode nicht. Gleiche Clipbefunde fasst die Tabelle zusammen. Der JSON-Bericht enthält jeden Einzelbefund, alle Messwerte, die benutzten Grenzwerte und die SHA-256-Summe der GLB.

## Optionen

| Option | Wirkung |
|---|---|
| `--only uv material rig` | Nur die genannten Bereiche prüfen. `rig` umfasst die Clips. |
| `--stacked-ok` | Deckungsgleich gestapelte oder gespiegelte Inseln sind gewollt und erscheinen als Info. Das gilt auch für Hälften aus dem Mirror-Modifier, die an der Mittellinie zusammenhängen. |
| `--tiled MATERIAL ...` | Muster wiederholt sich gewollt. Überlappung, Abdeckung und Lage außerhalb von 0 bis 1 werden zur Info. |
| `--untextured-ok` | UV-Befunde an Netzen ohne Textur werden zur Info, zum Beispiel bei reinen Farbflächen. |
| `--texture-size 2048` | Texturgröße für Netze, die noch keine Textur haben. |
| `--grid 1024` | Messraster der UV-Fläche. Mehr Pixel messen kleine Abstände genauer und dauern länger. |
| `--feet FUSS_L FUSS_R ...` | Fußgelenke. Ohne Angabe zählen Namen mit Fuß, Pfote, Zeh, foot, paw, toe, Huf und ähnlichen. Ein genanntes Gelenk ohne Punkte ist ein Problem. |
| `--speed Gehen=0.8 Rennen=2.4` | Vorschub im Spiel in m/s, je Clip. Eine Zahl ohne Namen gilt für alle erkannten Laufclips, nicht für Angriffe oder Ruheclips. Ohne Angabe wird der Vorschub aus den Standphasen geschätzt. |
| `--ground 0` | Bodenhöhe in Metern. Ohne Angabe gilt der tiefste Punkt der Ruhelage. |
| `--loop CLIP ...` | Clips mit Schleife. Ohne Angabe zählen Namen wie Laufen, Idle, Walk, Run, Fly. |
| `--limits DATEI.json` | Eigene Grenzwerte, zum Beispiel `{"uv_coverage": [0.4, 0.2]}` für Hinweis und Problem. Die Reihenfolge der beiden Werte bleibt wie in den Tabellen unten. |

In glTF zeigt Y nach oben. Eine Blender-Figur mit Blick nach -Y schaut im Export nach +Z. Sie läuft also nach +Z, und ein stehender Fuß wandert im Clip am Ort nach -Z.

## Palette

```json
{"materials": {"Fell": {"rgb": [96, 74, 58], "max_delta_e": 12, "min_share": 0.2}, "Auge": {"rgb": [30, 120, 130]}}}
```

- **rgb.** Zielfarbe in sRGB von 0 bis 255.
- **max_delta_e.** Erlaubter Farbabstand nach CIEDE2000. Ab etwa 2 sieht man im direkten Vergleich einen Unterschied, 12 lässt Raum für Zeichnung und gemaltes Licht im Blatt.
- **min_share.** Freiwillig. Mindestanteil an der Oberfläche der ganzen Figur. Nur ein eingetragener Wert führt zum Problem. Ohne ihn meldet das Werkzeug Anteile unter 2 % als Info, weil Augen, Krallen und Zähne so klein sein dürfen.
- **channel.** Freiwillig. `emissive` vergleicht die Leuchtfarbe statt der Grundfarbe.

Zu einem Eintrag gehören das Material mit genau diesem Namen und Blenders Duplikate davon, etwa `Fell.001`. Gibt es keines, zählen Materialien, deren Name so beginnt. Jedes Material wird einzeln verglichen, mit dem flächengewichteten Mittelwert aus Textur, Farbfaktor und Vertexfarbe. Die Tabelle nennt das schlechteste. Ohne passenden Namen sucht das Werkzeug die Farbe auf der gesamten Oberfläche. So lassen sich auch Figuren mit einer gemeinsamen Textur prüfen. Findet es dort nur 0,2 bis 2 %, entsteht ein Hinweis, darunter ein Problem.

Materialien ab 2 % der Oberfläche, deren Farbe kein Eintrag abdeckt, erscheinen als Hinweis. Miss auch für sie einen Kasten.

Ein neuer Aufruf von `palette` ersetzt die Farben. `max_delta_e`, `min_share` und `channel` gleichnamiger Einträge bleiben erhalten. Einträge ohne Kasten entfallen, das Werkzeug nennt sie. Gib deshalb immer alle Kästen an.

`palette` meldet, wenn ein Kasten auf dem Hintergrund liegt oder mehrere Farben mischt. Ein Blatt enthält Licht und Schatten. Die gemessene Farbe ist deshalb ein Zielwert für die Prüfung und keine exakte Albedo.

## Grenzwerte

Alle Werte sind Startwerte und keine festen Wahrheiten. Sie wurden an synthetischen Figuren, automatischen Abwicklungen eines Testkopfs und einigen frei verfügbaren Rigs eingestellt. Passe sie mit `--limits` je Projekt an und begründe die Änderung im Auftrag. Angegeben ist erst die Grenze für den Hinweis, dann für das Problem. Ein Strich bedeutet, dass nur ein Hinweis entsteht.

### UV

Netzteile mit derselben Textur bilden einen Satz. Ohne Textur zählt das ganze Netz.

| Name | Hinweis, Problem | Bedeutung und Grund |
|---|---|---|
| `uv_overlap` | 0,002, 0,01 | Anteil doppelt belegter UV-Fläche. Schon kleine Flächen zeigen Farbe vom falschen Körperteil. |
| `uv_stacked` | 0,002, 0,01 | Deckungsgleiche oder gespiegelte Inseln, auch Hälften mit gemeinsamer Mittellinie. Spart Textur, verhindert aber eigene Bemalung je Seite. |
| `uv_collapsed` | 0, 0,002 | Oberfläche ohne UV-Fläche. Sie zeigt einen einzigen Texel. |
| `uv_folded` | 0,002, 0,02 | Dreiecke, die in ihrer Insel umgeklappt liegen. Deckungsgleich gespiegelte Hälften zählen nicht dazu. |
| `uv_stretch_p95` | 1,6, 2,5 | Verzerrung gegen die mittlere Größe der eigenen Insel. 1 ist verzerrungsfrei. 5 % der Oberfläche liegen darüber. Eine brauchbare automatische Abwicklung lag bei 1,4. |
| `uv_density_spread` | 2, 3,5 | Texeldichte der Inseln, 95. durch 5. Perzentil. Ein Kopf mit doppelter Dichte bleibt möglich. |
| `uv_set_spread` | 4, – | Unterschied der mittleren Texeldichte zwischen Textursätzen. |
| `uv_coverage` | 0,5, 0,25 | Belegter Anteil der Kachel. Kleine Werte sind bei diesen beiden Zeilen schlecht. |
| `uv_gap` | 1/256, 1/512 | Kleinster Abstand fremder Inseln in UV. 1/256 sind 8 px bei 2048 px. Der Abstand halbiert sich mit jeder Mip-Stufe, danach laufen Farben ineinander. |
| `uv_outside` | 0,0001, 0,01 | Oberfläche außerhalb von 0 bis 1. |
| `uv_shredded` | 8, 3 | Dreiecke je Insel, ab 60 Inseln. Kleine Werte bedeuten überall Nähte. |
| `uv_tiny` | 0,2, – | Anteil der Inseln unter 8 x 8 Pixeln, ab 20 Inseln. |

Der Bericht nennt zusätzlich die Verzerrung gegen den ganzen Satz (`stretch_set_p95`), die Dichte in Pixel je Meter und den gespiegelten Anteil. UV-Orte stehen wie im UV-Editor von Blender mit v nach oben.

Im UV-Bild bedeutet Grau passend, Blau zu viel Textur, Orange und Rot gedehnt. Magenta ist teilweise doppelt belegt. Grüne Streifen zeigen deckungsgleiche Stapel, darunter bleibt die Verzerrung sichtbar.

### Material

| Name | Hinweis, Problem | Bedeutung und Grund |
|---|---|---|
| `mat_metallic` | 0,5, – | Metallic ohne Textur und ohne Metallnamen. Haut, Stein und Stoff brauchen 0. Fehlt der Wert, nimmt glTF 1 an. |
| `mat_uniform` | 1, – | Farbtextur, deren Oberfläche kaum Farbabstand zeigt. Schwarz oder Weiß gilt als leer gebacken und damit als Problem. |
| `mat_normal` | 0,95, 0,8 | Anteil gültiger Tangentennormalen auf der Oberfläche. Eine Farb- oder Höhenkarte fällt hier durch. |
| `mat_texture_size` | 4096, – | Größte Kantenlänge. Gemeldet wird auch jede Größe, die keine Zweierpotenz ist. |

Ohne Grenzwert meldet das Werkzeug fehlende Materialien, das unveränderte Blender-Grau, dasselbe Bild in mehreren Kanälen, wirkungslose Emission und unnötige Transparenz. Eine verfehlte Palettenfarbe ist immer ein Problem.

### Rig

Längen gelten als Anteil der Figurhöhe.

| Name | Hinweis, Problem | Bedeutung und Grund |
|---|---|---|
| `rig_unweighted` | 0, 0 | Punkte ohne Gewicht bleiben in der Bewegung stehen. |
| `rig_weight_sum` | 0,01, 0,05 | Abweichung der Gewichtssumme von 1. Gerundete 8-Bit-Gewichte bleiben darunter. |
| `rig_tiny` | 0,1, – | Anteil der Punkte mit Gewichten unter 0,01. Sie kosten Einflüsse und bewirken nichts Sichtbares. |
| `rig_outside` | 0,03, 0,15 | Abstand eines belasteten Gelenks zur Haut, wenn es außerhalb der Figur liegt. Dann dreht der Körperteil um den falschen Punkt. |
| `stress_stretch_p95` | 2, 3 | Jedes belastete Gelenk dreht einzeln um ±30 Grad je Achse. Gemessen wird die Dehnung der Kanten im Übergang, 95. Perzentil. Bei harten Gewichten trägt eine einzige Kantenreihe die ganze Drehung. |
| `rig_follow` | 0,01, 0,02 | Weg, den ein Clip ein Gelenk ohne Punkte bewegt, während die Haut daneben stehen bleibt. Ein Bein oder Fuß ohne Punkte macht den Clip unbrauchbar. Bei anderen Namen entsteht erst ab dem zweiten Wert ein Hinweis. |

Steuerknochen (IK, CTRL, Pole, Target, Socket und ähnliche) dürfen ohne Punkte sein. Endknochen auch, solange sie sich nicht selbst bewegen. Beide stehen in der Info über Gelenke ohne Punkte. Fußgelenke ohne Punkte nennt das Werkzeug zusätzlich einzeln, außer Steuerknochen und Gelenke, neben denen ein anderer Fußknochen die Haut bewegt.

Der Drehtest meldet auch Punkte, die er allein aus der Haut zieht (siehe `deform_spike`). So fallen sie schon ohne Animation auf.

Kurze Glieder in dicken Körperteilen, zum Beispiel eine Wirbelkette, teilen sich eine Biegung. Der Drehtest verkleinert ihren Winkel im Verhältnis von Gliedlänge zu Hautabstand. Den benutzten Winkel nennt der Bericht unter `stress`. Mehr als vier Einflüsse je Punkt ergeben einen Hinweis.

### Animation

| Name | Hinweis, Problem | Bedeutung und Grund |
|---|---|---|
| `clip_loop` | 0,002, 0,01 | Größter Abstand zwischen erster und letzter Pose. Bei 1,8 m sind 1 % bereits 18 mm Sprung. Entspricht der Abstand genau einem fehlenden Bild, bleibt es beim Hinweis. |
| `clip_seam` | 1,5, 3 | Tempowechsel am Übergang im Verhältnis zum größten Wechsel im Clip. |
| `clip_dead` | 0,002, – | Größter Weg eines Punkts. Darunter steht die Figur. |
| `deform_stretch_p99` | 1,6, 2,5 | Kantenlänge im Clip gegen die Bindepose, 99. Perzentil. Brauchbare Rigs lagen in starken Posen bei 1,5 bis 2,2. |
| `deform_stretch_p999` | 3, 5 | Wie oben, 99,9. Perzentil. Findet kleine Stellen wie Achseln, ohne an einer einzelnen Kante zu hängen. |
| `deform_spike` | 0,01, 0,08 | Zacken. Es zählen Kanten, die über 5-fach gedehnt sind und dabei um mehr als den ersten Wert länger werden. Die Länge schützt vor Fehlalarm bei winzigen Kanten. Verdeckte Achselkanten einer brauchbaren Figur wurden bis 5,7 % länger, daher die zweite Grenze. Steht mindestens die Hälfte der Kanten eines Punkts heraus, ist er falsch gewichtet. Dann ist schon ein einzelner Punkt ein Problem. |
| `deform_volume` | 0,08, 0,2 | Volumenänderung geschlossener Hüllen. Große Werte zeigen einknickende oder verdrehte Gelenke. Eine gewollte Stauchung zählt mit. |
| `deform_flipped` | 0,005, 0,02 | Oberfläche, deren Dreiecke in der Pose umklappen. |
| `deform_crack` | 0,001, 0,005 | Öffnung zwischen Punkten, die in der Ruhelage aufeinanderliegen. |
| `foot_slide` | 0,02, 0,05 | Weg des Fußes in einer Standphase gegen gleichmäßigen Vorschub. |
| `foot_sink` | 0,01, 0,03 | Tiefste Stelle eines Fußes unter dem Boden. |
| `foot_float` | 0,01, 0,03 | Höhe, die ein Fuß im ganzen Clip nicht unterschreitet. |
| `foot_move` | 0,05, 0,01 | Weg eines Fußes gegen die Figur in einem Laufclip. Kleine Werte heißen, dass sich das Bein nicht bewegt. |
| `foot_backwards` | 0,02, 0,05 | Tempo nach -Z in Figurhöhen je Sekunde. Dann schaut die Figur falsch herum oder der Clip läuft rückwärts. |
| `clip_pace` | 0,1, 0,25 | Abweichung der Eigenbewegung vom Tempo aus `--speed`. |

Ein Fuß steht, solange sein tiefster Punkt höchstens 0,5 % der Figurhöhe über seinem niedrigsten Stand liegt. Das erste und letzte Bild einer Standphase zählen nicht, wenn sich der Fuß schon senkrecht bewegt. Ohne `--speed` gilt der Median aller Standphasen als Vorschub. Die Tabelle nennt ihn für Laufclips. Setze im Spiel dasselbe Tempo, sonst rutscht auch ein sauberer Clip. Bei Ruheclips gilt der Vorschub 0. Andere Clips, etwa Angriffe, erhalten keine Bewertung des Rutschens, außer `--speed` nennt sie mit Namen. Ihre Messwerte stehen im Bericht.

Bewegt der Wurzelknochen die ganze Figur vorwärts, muss der stehende Fuß in der Welt still bleiben. Ein Wert aus `--speed` wird dann mit dem Tempo dieser Eigenbewegung verglichen.

Clips mit Namen wie `Laufen_rueckwaerts` oder `walk_back` dürfen nach -Z laufen.

Beginnt ein Clip später als bei 0 s, steht die Figur bis dahin still. Bei Schleifen ist das ein Problem, sonst ein Hinweis.

## Grenzen der Prüfung

- Komprimierte Zweitfassungen und Sparse-Accessors werden abgelehnt. Prüfe die Standarddatei. KTX2-Bilder kann Pillow nicht lesen, sie erscheinen als Hinweis.
- Das Raster misst Abstände auf etwa ein Rasterpixel genau. Sehr dünne Inseln können zwischen zwei Pixelmitten fallen.
- Morphziele, Stoffsimulation, inverse Kinematik im Spiel und Selbstdurchdringung werden nicht gemessen.
- Verformung wird an höchstens 25 Zeitpunkten je Clip berechnet, Fußkontakt an höchstens 121.
- Clips zählen über ihren Namen als Lauf, Ruhe oder Schleife. Gib unklare Namen mit `--loop`, `--feet` und `--speed` an.
- Kein Befund ist keine Abnahme. Prüfe Aussehen, Nähte und Bewegung weiterhin am Zielsystem.

Eine Figur mit etwa 42.000 Dreiecken, 60 Gelenken und drei Clips brauchte im Test fünf bis sieben Sekunden.

## Animationsgate 2.1

Siehe [Motion Brief und gemessene Bewegung](animations-biomechanics.md) für geplante Kontakte, Gelenkgrenzen, isolierte Godot-Playback-Messung und Vertragsbindung.
