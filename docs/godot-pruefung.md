# Figuren in Godot mit Jolt Physics prüfen

Bewahre die editierbare Blender-Datei auf. Exportiere die Spielfassung mit eingebetteten Texturen, Skelett und dem vereinbarten Clip als GLB. Verwende für den Importtest und die Spielszene dieselbe Datei. Das Werkzeug erwartet eine eigenständige GLB 2.0 mit Rig, Gewichtung für alle Meshpunkte, Normalen, UVs und Materialien. Die ungeriggten GLBs der UV-Demo dienen nur dem UV-Test.

## 1. Jolt im Projekt einrichten

Für alle neuen 3D-Figuren verwenden wir [Jolt Physics von Jorrit Rouwe](https://github.com/jrouwe/JoltPhysics) über [Godots integriertes Modul](https://docs.godotengine.org/en/4.5/tutorials/physics/using_jolt_physics.html). Godot enthält es ab 4.4. Wir haben die Erkennung mit dem offiziellen Editor 4.5.1 geprüft. Godot 4.5 führt das Modul als experimentell. Prüfe deshalb nach Versionswechseln Kontakte und Bewegung erneut. Das Projekt benötigt dafür weder eine zweite Erweiterung noch einen eigenen C++-Build.

Arbeite im Stammordner des Repositorys mit Python ab 3.9. Ersetze die Beispielpfade durch deine lokalen Ordner. Für ein neues Projekt erzeugt dieser Befehl eine minimale `project.godot` mit Jolt. Weitere Szenen, Grafikeinstellungen und Eingaben richtest du im Projekt ein.

```sh
python tools/jolt.py init .local/Spiel --name MeineFigur
```

In einem vorhandenen Projekt entfällt `init`. Es überschreibt keine bestehende Konfiguration. Die Einstellung gilt für das gesamte 3D-Projekt. Wähle im Editor unter **Physics → 3D → Physics Engine** den Eintrag **Jolt Physics**, speichere und starte den Editor neu. Der Eintrag in `project.godot` lautet

```ini
[physics]
3d/physics_engine="Jolt Physics"
```

## 2. Den Export technisch prüfen

Exportiere die Figur ins Projekt. Für die Beispiele liegt sie unter `res://figur.glb`. Wenn der Editor automatisch gefunden wird, genügen die GLB und der Pfad für den lokalen JSON-Bericht.

```sh
python tools/godot_receipt.py .local/Spiel/figur.glb .local/import.json
```

Alle Optionen sind freiwillig. Der Aufruf sucht den Editor zuerst über `--godot`, dann über die Umgebungsvariable `GODOT` und schließlich als `godot4` oder `godot` im Suchpfad. Ersetze den Programmpfad und die Beispielwerte durch die Angaben aus deinem Projekt.

```sh
python tools/godot_receipt.py .local/Spiel/figur.glb .local/import.json --godot "/pfad/zu/godot" --bones 35 --height 1.898 --clip Idle --seconds 3
```

| Option | Bedeutung |
|---|---|
| `--godot` | Pfad zur ausführbaren Editor-Datei |
| `--bones` | Erwartete Gesamtzahl der Knochen aller Skelette |
| `--height` | Erwartete Höhe in Metern mit Dezimalpunkt, Toleranz ±0,02 m |
| `--clip` | Exakter Name des importierten Clips |
| `--seconds` | Erwartete Dauer in Sekunden, Toleranz ±0,05 s |

Mit `--seconds` allein genügt ein passender Skelettclip. Gib zusätzlich `--clip` an, wenn du eine bestimmte Animation prüfen willst. Ohne Animation in der GLB und ohne Vorgabe für Clip oder Dauer entfällt die Animationsprüfung.

Python startet die Prüfung in einem temporären Godot-Projekt mit Jolt. [Das GDScript](../tools/godot_probe.gd) lädt die importierte Szene ohne Bildausgabe und untersucht die Instanz. Der Bericht mit `scope = isolated_import` belegt die Physik ausschließlich in diesem temporären Projekt. Vergleiche die folgenden Werte mit dem Blender-Export.

- **Maße.** `height_m` und `floor_m` beruhen auf den transformierten Meshpunkten. Prüfe den Bodenkontakt während der Bewegung gesondert.
- **Oberflächen.** Vergleiche Dreieckszahl, UVs und Normalen mit der Quelle. Kontrolliere die Texturkanäle je Material. Ein vorhandener UV-Kanal kann trotzdem kollabierte Dreiecke enthalten. Dafür gibt es den [GLB-Prüfer](werkzeuge.md).
- **Rig.** Vergleiche die Knochenlisten. Untersuche ungültige Bindungen und Gewichte sowie unerwartet ungebundene Teile.
- **Animation.** Achte auf Clipname, Dauer, Schleifenmodus und die Anzahl der Spuren mit gültigem Knochenziel. Für einen Skelettclip ohne passende Spuren müssen Rig und Export erneut geprüft werden.

Exitcode 0 meldet bestandene Prüfungen. Bei 1 findest du fehlgeschlagene Prüfungen unter `checks`. Bei 2 kontrolliere Eingabedatei, Editorpfad und Fehlermeldung im Terminal. Vergleiche `sha256` im Bericht mit der ausgelieferten Datei. Die Wiedergabe in deinem Spiel und die sichtbare Qualität bleiben eigene Prüfungen.

## 3. Die Spielfigur als Szene speichern

1. Öffne das Projekt und warte den Import ab. Kontrolliere die [Importeinstellungen](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/import_configuration.html), insbesondere Animationen und Schleifenmodus.
2. Erstelle eine Szene mit einem `Node3D` als Wurzel. Ziehe die GLB als Kind hinein und speichere die Szene als `res://figur.tscn`. So bleiben eigene Einstellungen beim Austausch der GLB in einer separaten Datei.
3. Hänge für die Wiedergabe eines Clips dieses GDScript als `figur.gd` an die Wurzel. Trage im Inspektor unter `clip` den tatsächlichen Namen aus der importierten Animationsliste ein.

```gdscript
extends Node3D

@export var clip: StringName = &"Idle"

func _ready() -> void:
    var players := find_children("*", "AnimationPlayer", true, false)
    if players.size() != 1:
        push_error("Genau ein AnimationPlayer erwartet.")
        return
    var player := players[0] as AnimationPlayer
    if player == null or not player.has_animation(clip):
        push_error("AnimationPlayer oder Clip für %s fehlt" % clip)
        return
    player.play(clip)
```

Das Beispiel setzt einen [AnimationPlayer](https://docs.godotengine.org/en/stable/classes/class_animationplayer.html) in der importierten Szene voraus. Bei mehreren Playern verknüpfe den vorgesehenen Knoten gezielt. Bewahre die Szene gemeinsam mit GLB, GDScript und allen weiteren Projektabhängigkeiten auf.

## 4. Die aktive Physik im Zielprojekt nachweisen

Führe diesen Test nur in einem vertrauenswürdigen Projekt aus. Der Editor lädt das Projekt samt möglichen Autoloads. Der Test startet ein eigenes Prüfskript anstelle der Hauptszene. Verwende denselben Editor wie für den Import, bei Bedarf mit `--godot`.

```sh
python tools/jolt.py check .local/Spiel .local/jolt.json
```

Der Bericht mit `scope = project_physics` nennt die Godot-Version und die SHA-256-Prüfsumme der `project.godot`. Kontrolliere beide Prüfungen.

- **Aktive Engine** — `checks.jolt` erfordert die explizite und die wirksame Einstellung `Jolt Physics` sowie die zur Laufzeit gemessene Klasse `JoltPhysicsDirectSpaceState3D`. Bei einem unbekannten Klassennamen bleibt die Prüfung offen. Vergleiche dann die verwendete Godot-Version und eventuelle plattformspezifische Einstellungen.
- **Bodenkontakt** — Der [Test](../tools/jolt_probe.gd) bewegt einen ein Meter hohen `CharacterBody3D` in einer eigenen Physikwelt abwärts auf einen statischen Boden. `checks.floor_contact` verlangt fünf aufeinanderfolgende Bodenkontakte mit dem Mittelpunkt auf 0,50 m Höhe bei einer Toleranz von 0,02 m. Auch andere Engines können diesen Kontakt bestehen.

Die Exitcodes entsprechen dem Importtest. Bei gesetzter Umgebungsvariable `GODOT` führt `python -m unittest discover -s tests -v` zusätzlich einen Live-Vergleich zwischen Jolt und GodotPhysics3D durch.

## 5. Bewegung der Figur und Abnahme

Teste die Figur selbst in der Spielszene. Das Beispiel aus Schritt 3 spielt nur den Clip ab. Für einen gesteuerten Läufer verwende etwa einen `CharacterBody3D` mit passender `CollisionShape3D` und der animierten Figur als Kind. Bewege den Körper in `_physics_process` mit `move_and_slide()`. Lege fest, ob Code oder Root Motion den Weg vorgibt, damit er nur einmal zählt. Prüfe auf einer Testfläche mit `StaticBody3D` und Kollisionsform den Stand, die zurückgelegte Strecke und den Kontakt an einer Kante. Bei einem Sprung kontrolliere zusätzlich den Wechsel von `is_on_floor()` beim Abheben und Landen sowie den Anschlussclip. Bei fliegenden Figuren eignen sich stattdessen Hinderniskontakte. Fuß-IK, Federung und bewegliche Anbauten brauchen eine eigene Steuerung und Prüfung.

Hinterlege die getestete Godot-Version, die geprüfte GLB, beide JSON-Berichte, Szene, Bewegungstest und offene Abweichungen unter `godot` im [Aufgabenvertrag](aufgabenvertrag.md). Für einen gefilterten Prompt nutze `python tools/workflow.py prompt --stage godot`. Nach einer Korrektur wiederhole die betroffenen Prüfungen.

Erst nach erfolgreichem Vertragscheck folgt die Sichtprüfung. Instanziiere die Figur in der Spielszene. Beobachte den ganzen Clip aus der vorgesehenen Kamera und bei einem Loop auch seinen Übergang. Prüfe Blickrichtung, Füße, bewegliche Anbauten, markante Materialmuster und die äußeren Konturen. Lege die Aufnahme getrennt vom technischen Bericht ab.

## Animationsgate 2.1

Siehe [Motion Brief und gemessene Bewegung](animations-biomechanics.md) für geplante Kontakte, Gelenkgrenzen, isolierte Godot-Playback-Messung und Vertragsbindung.
