# Bausteine für Figuren

Fertige Python-Teile für Blender 5. Ein Agent baut damit eine Figur aus Messpunkten des Blatts, statt jedes Mal bei null anzufangen. Es läuft alles auf der CPU und ohne Fenster.

| Datei | Wofür |
|---|---|
| `form.py` | Körper, Kopf und Gliedmaßen als glatte Formen. Daraus entstehen geschlossene Netze aus Vierecken. |
| `auge.py` | Augenhöhle, Ober- und Unterlid, sauberer Lidrand als eigener Ring, Augäpfel. |
| `platten.py` | Schuppen, Panzerplatten, gebogene Schalen, Bauchbänder, Krallen, Zähne, Hörner und Kristalle auf einer Form. |
| `abwicklung.py` | Nähte nach Körperregion, wenig verzerrte UVs, gleiche Texeldichte, Inseln, die auf sich selbst liegen (`ueberlappung`), gemeinsames Packen. |
| `stein.py` | Gemalter Stein, Kristall, Horn, Maul und Auge aus gemessenen Farben. Backt Farbe, Relief, Rauheit und Leuchten. |
| `skelett.py` | Skelett aus Messpunkten, weiche Gewichte für Haut, starre Gewichte für Platten. |
| `bewegung.py` | Beine mit verankerten Füßen, Zehen und Kniescheiben am Bein, geschlossene Zyklen, Export als Action. |
| `durchdringung.py` | Prüft jeden Clip auf Teile, die ineinander stecken, mit Tiefe und Bildnummer. |

## Ansehen

```sh
blender -b --factory-startup --python examples/steinechse.py -- --out .local/steinechse
```

Das Beispiel baut eine kleine Echse und speichert `figur.glb`, `figur.blend`, die Texturen und `messwerte.json`.

## Reihenfolge

1. **Messen.** Lies Oberkante, Unterkante und Breite an 10 bis 20 Stellen aus dem Blatt ab. Eine Einheit entspricht einem Pixel der Seitenansicht. In Meter umgerechnet wird erst am Schluss mit `skala`.
2. **Grundform.** `form.rumpf` nimmt diese Reihen direkt an. `form.kette` baut Beine, Brauen und Schwänze. `verbinden`, `abziehen` und `schneiden` haben einen weichen Übergang.
3. **Graubild.** Lege die Umrisslinie über das Blatt, bevor Teile dazukommen. Weicht sie ab, ändere die Messreihe und nicht das fertige Netz.
4. **Teile.** Platten liegen auf der Form und folgen ihrer Krümmung. Von hinten nach vorn überlappen lassen.
5. **UV und Material.** Erst abwickeln, dann `verzerrung` ansehen. Der Median soll unter 1,2 liegen, `gespiegelt` und `ueberlappung` sollen 0 sein. Eine Insel, die auf sich selbst liegt, zeigt sich sonst erst im gebackenen Bild als dunkle Krümel. Sie braucht eine Naht mehr. Farben mit `tools/material_quality.py palette` vom Blatt messen.
6. **Rig und Bewegung.** Knochen an die gemessenen Gelenke setzen. `schreiben` meldet die Reichweite jedes Beins. Ab 1,0 ist das Bein überstreckt und der Fuß hebt ab. Danach `durchdringung.in_bewegung` über alle Clips laufen lassen und die Bilder mit den größten Tiefen ansehen. Direkt verbundene Teile fehlen darin. Knie, Ellbogen und Knöchel deshalb einmal mit `gelenke=True` messen.
7. **Prüfen.** Zum Schluss die GLB mit [figur_pruefung.py](../docs/figurpruefung.md) messen.

## Regeln aus der Praxis

- Vorn ist −Y, oben ist +Z. Die linke Seite der Figur liegt bei +X.
- Jede bewegliche Stelle braucht ein eigenes Teil: Kiefer, Augen, Zunge. Ein aufgemaltes Maul kann nicht aufgehen.
- Haut unter Bändern und Platten einige Einheiten nach innen setzen. Sonst drückt sie beim Laufen durch.
- Im Maul darf kein Hals stehen. Schneide ihn über der Kieferunterkante weg und setze eine Rachenwand ein.
- Farbgrenzen über ein weiches Punktmerkmal steuern (`stein.gemischt`), nicht über die Flächenauswahl. Sonst wird die Grenze zackig.
- Platten starr an einen Hautpunkt binden (`starr_je_teil`). Weich gebundener Stein sieht aus wie Gummi.
- Platten mit `glatt=True` setzen. Direkt aufgelegt knittern sie, wo Bein und Bauch zusammentreffen. `hoechstrest` lässt sie dort ganz weg, ebenso an Hörnern und an Spitzen, die zu schmal sind. Ohne `hoechstrest` steckt ein Horn oder Bein durch die Platte. `heben=1` legt sie über einen flachen Wulst. Beide schalten `glatt` ein.
- Brauen und andere gebogene Wülste mit `schale` belegen. Eine gerade Platte steckt dort fest oder steht ab. Die Laufrichtung der Linie ist egal, positive Winkel liegen außen. Auch senkrechte und zurückgebogene Finger gehen.
- `selbst_durchdrungen` nennt Teile, die sich selbst schneiden. Ziel ist eine leere Liste. Zwei verschiedene Teile, die sich schneiden, meldet es nicht.
- Zahnwurzeln in eine Zahnfleischleiste setzen und mit `freie_wurzeln` prüfen. Der Träger muss geschlossen sein, Kiefer und Leiste dürfen sich darin überlappen. Schwebende Zähne fallen erst bei offenem Maul auf.
- Das Kopfnetz schneidet den Augapfel gezackt an. `lidringe` legt einen sauberen Rand darüber, die Lider des Kopfs dafür etwas weiter öffnen.
- Eingemalte Fugen auf dunkler Haut mit kleiner `fugen_kraft` anlegen. Kräftige Linien sehen aus wie ein aufgemaltes Gitter.
- Nach `form.netz` steht die Zahl umgeklappter Flächen in `obj["falten"]`. Ziel ist 0.
- Zehen beim Abrollen gegen den Fuß zurückdrehen, dann bleiben sie flach. Eine Kniescheibe folgt mit `mit["knie"] = ("unterschenkel", .5)`.
- Schulterkappen und Schlüsselbeine nicht starr binden. Innen gehören sie zum Brustkorb, weiter außen zur Schulter, der Rand zum Teil zum Oberarm. Der Hals darf den Schulteransatz des Rumpfs nicht mitdrehen, sonst taucht die Klammer ein.
- Beim Abrollen die Sohle mitgeben: `abgerollt(…, sohle(netz, ruestung, knochen))`. Lange Krallen tauchen sonst in den Boden.
- Maulinneres und Zähne ohne Verdeckung backen. Bei geschlossenem Maul werden sie sonst schwarz.
- Bauchbänder brauchen schmale Fugen: `wurzel` kurz und schwach, `verdeckung_weite` klein. Mit den Werten der Rückenplatten wird ein Drittel jedes Bandes dunkel.
- Zerfällt die helle Plattenkante in Striche wie ein Morsecode, ist die Störung zu fein. `abrieb=(Länge, kleinste Deckkraft)` mit einer Länge ab etwa einer halben Platte und mindestens .4 Deckkraft setzen.
- Dunkle Flecken, die erst in der Bewegung auftauchen, sind eingesteckte Stellen. `verborgen` lässt sie in ihrer Farbe. Bleibt ein Fleck, kommt er von `wurzel`: dort am Plattenende `laenge` anheben.
- Farbgrenzen brauchen genug Punkte. Ist das Spielnetz dafür zu grob, nur zum Backen eine feiner geteilte Kopie mit derselben UV nehmen. Das Spielnetz bleibt unverändert.

Eigene Figuren, Blätter und Messwerte gehören nach `.local/`. Dieser Ordner wird nicht veröffentlicht.
