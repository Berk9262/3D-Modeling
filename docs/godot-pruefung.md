# Eine GLB in Godot 4 prüfen

Bewahre die editierbare Blender-Datei auf. Exportiere die Spielfassung mit eingebetteten Texturen, Skelett und dem vereinbarten Clip als GLB. Verwende für den Importtest und die Spielszene dieselbe Datei. Das Werkzeug erwartet eine eigenständige GLB 2.0 mit Rig, Gewichtung für alle Meshpunkte, Normalen, UVs und Materialien. Die ungeriggten GLBs der UV-Demo dienen nur dem UV-Test.

## 1. Den Export technisch prüfen

Arbeite im Stammordner des Repositorys mit Python ab 3.9 und einem Godot-4-Editor. Wenn der Editor automatisch gefunden wird, genügen die GLB und der Pfad für den lokalen JSON-Bericht.

```sh
python tools/godot_receipt.py .local/figur.glb .local/import.json
```

Alle Optionen sind freiwillig. Der Aufruf sucht den Editor zuerst über `--godot`, dann über die Umgebungsvariable `GODOT` und schließlich als `godot4` oder `godot` im Suchpfad. Ersetze den Programmpfad und die Beispielwerte durch die Angaben aus deinem Projekt.

```sh
python tools/godot_receipt.py .local/figur.glb .local/import.json --godot "/pfad/zu/godot" --bones 35 --height 1.898 --clip Idle --seconds 3
```

| Option | Bedeutung |
|---|---|
| `--godot` | Pfad zur ausführbaren Editor-Datei |
| `--bones` | Erwartete Gesamtzahl der Knochen aller Skelette |
| `--height` | Erwartete Höhe in Metern mit Dezimalpunkt, Toleranz ±0,02 m |
| `--clip` | Exakter Name des importierten Clips |
| `--seconds` | Erwartete Dauer in Sekunden, Toleranz ±0,05 s |

Mit `--seconds` allein genügt ein passender Skelettclip. Gib zusätzlich `--clip` an, wenn du eine bestimmte Animation prüfen willst. Ohne Animation in der GLB und ohne Vorgabe für Clip oder Dauer entfällt die Animationsprüfung.

Python startet die Prüfung in einem temporären Godot-Projekt. [Das GDScript](../tools/godot_probe.gd) lädt die importierte Szene ohne Bildausgabe und untersucht die Instanz. Vergleiche die folgenden Werte mit dem Blender-Export.

- **Maße.** `height_m` und `floor_m` beruhen auf den transformierten Meshpunkten. Prüfe den Bodenkontakt während der Bewegung gesondert.
- **Oberflächen.** Vergleiche Dreieckszahl, UVs und Normalen mit der Quelle. Kontrolliere die Texturkanäle je Material. Ein vorhandener UV-Kanal kann trotzdem kollabierte Dreiecke enthalten. Dafür gibt es den [GLB-Prüfer](werkzeuge.md).
- **Rig.** Vergleiche die Knochenlisten. Untersuche ungültige Bindungen und Gewichte sowie unerwartet ungebundene Teile.
- **Animation.** Achte auf Clipname, Dauer, Schleifenmodus und die Anzahl der Spuren mit gültigem Knochenziel. Für einen Skelettclip ohne passende Spuren müssen Rig und Export erneut geprüft werden.

Exitcode 0 meldet bestandene Prüfungen. Bei 1 findest du fehlgeschlagene Prüfungen unter `checks`. Bei 2 kontrolliere Eingabedatei, Editorpfad und Fehlermeldung im Terminal. Vergleiche `sha256` im Bericht mit der ausgelieferten Datei. Die Wiedergabe in deinem Spiel und die sichtbare Qualität bleiben eigene Prüfungen.

## 2. Die Spielfigur als Szene speichern

1. Kopiere die geprüfte Datei ins Godot-Projekt, etwa nach `res://figuren/figur.glb`. Warte den Import ab. Kontrolliere die [Importeinstellungen](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/import_configuration.html), insbesondere Animationen und Schleifenmodus.
2. Erstelle eine Szene mit einem `Node3D` als Wurzel. Ziehe die GLB als Kind hinein und speichere die Szene als `res://figuren/figur.tscn`. So bleiben eigene Einstellungen beim Austausch der GLB in einer separaten Datei.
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

## 3. Abnahme und Sichtprüfung

Hinterlege die getestete Godot-Version, die geprüfte GLB, den JSON-Bericht und offene Abweichungen unter `godot` im [Aufgabenvertrag](aufgabenvertrag.md). Für einen gefilterten Prompt nutze `python tools/workflow.py prompt --stage godot`. Nach einer Korrektur wiederhole die Prüfung an der neuen GLB.

Erst nach erfolgreichem Vertragscheck folgt die Sichtprüfung. Instanziiere die Figur in der Spielszene. Beobachte den ganzen Clip aus der vorgesehenen Kamera und bei einem Loop auch seinen Übergang. Prüfe Blickrichtung, Füße, bewegliche Anbauten, markante Materialmuster und die äußeren Konturen. Lege die Aufnahme getrennt vom technischen Bericht ab.
