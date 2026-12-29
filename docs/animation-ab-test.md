# Reproduzierbarer A/B-Test (synthetische Testfigur)

Blender 4.3.2, Godot 4.8 stable mit aktivem Jolt. Zwei Varianten derselben künstlichen Blockfigur (16 Bones, 180 Dreiecke), 30 FPS, 1 s Walk, 0,4 m/s, gleiche Geometrie, gleiche Kontaktdefinition. A enthält bewusst eingebaute Fußdrift; B bewertet die korrigierten IK-Targets. Keine behauptete Verbesserung über beliebige Charaktersheets oder Referenzvideos.

| Messung | A – absichtlich fehlerhaft | B – Kontakt korrigiert |
|---|---:|---:|
| GLB, maximaler expliziter Fußdrift | 89,210 mm | 0,609 mm |
| Problem-Befunde | 4 | 0 |
| Hinweise | 3 | 3 |
| Godot-Runtime Kontakt | FAIL | PASS |
| Godot-Runtime Weg | 0,4 m | 0,4 m |

B: 11/11 Importprüfungen, 7/7 isolierte Runtime-Prüfungen bestanden. A scheitert im echten Godot-Motion-Probe am Kontakt. Die restlichen Hinweise von B betreffen die stark vereinfachte Blockgeometrie (Gelenkpunkte/Fußhöhe/Boden); sie sind nicht wegdefiniert worden. Die Umrechnung und Ergebnisse sind im [Messbeleg](../examples/motion-ab-receipt.json) gespeichert. Hashes gelten für die tatsächlich vermessenen Dateien, Neu-Exporte können andere Bytes und leicht andere Rundung ergeben.

## Wiederholen (neues Ausgabeverzeichnis)

```sh
blender -b --factory-startup --disable-autoexec --python examples/motion_ab_fixture.py -- .local/motion_ab_test
blender -b --disable-autoexec .local/motion_ab_test/A_baseline.blend --python tools/blender_motion_bake.py -- --profile .local/motion_ab_test/walk-motion.json --armature MotionRig --output .local/motion_ab_test/A.glb --copy .local/motion_ab_test/A_baked.blend
blender -b --disable-autoexec .local/motion_ab_test/B_contact.blend --python tools/blender_motion_bake.py -- --profile .local/motion_ab_test/walk-motion.json --armature MotionRig --output .local/motion_ab_test/B.glb --copy .local/motion_ab_test/B_baked.blend
python tools/figur_pruefung.py .local/motion_ab_test/A.glb --only rig --motion-profile .local/motion_ab_test/walk-motion.json --report .local/motion_ab_test/A.json
# Erwartet: Exit 1.
python tools/figur_pruefung.py .local/motion_ab_test/B.glb --only rig --motion-profile .local/motion_ab_test/walk-motion.json --report .local/motion_ab_test/B.json
python tools/godot_receipt.py .local/motion_ab_test/B.glb .local/motion_ab_test/import.json
python tools/godot_motion_receipt.py .local/motion_ab_test/A.glb .local/motion_ab_test/walk-motion.json .local/motion_ab_test/runtime-A.json
# Erwartet: Exit 1.
python tools/godot_motion_receipt.py .local/motion_ab_test/B.glb .local/motion_ab_test/walk-motion.json .local/motion_ab_test/runtime-B.json
```

Nicht geprüft: realistischer menschlicher Gang, komplexe Kleidung, Vierbeiner-/Flug-/Schlangenbewegung in Godot, Root-Motion-Zielspiel, Kollision/Terrain, mobile FPS, Sichtprüfung eines Produktionscharakters. Die Fixture zeigt ausschließlich, dass die beiden Prüfstrecken die kontrollierte Änderung unterscheiden.
