# Animations-Qualitätsgate 2.1: Biomechanik und Kontakte

Diese Erweiterung verwendet die vorhandenen Rig- und Aufgabenverträge. Sie ist eine **Prüf- und Authoring-Pipeline**, kein universeller Bewegungs- oder Mocap-Generator. Ziel ist eine nachvollziehbare Bewegung statt rein visueller Schätzung. Godot 4 ist die Zielengine; andere Engines sind hier nicht getestet.

## 1. Vor dem Keyframing: Motion Brief

Eine JSON pro beauftragtem Clip anlegen, begründete Messgrenzen vorab festlegen, die Referenzbewegung und das Anatomieprofil dokumentieren. Keine pauschalen menschlichen Gelenkwinkel auf Monster oder Maschinen anwenden. Der Prüfer unterstützt `humanoid_biped`, `quadruped`, `flying`, `serpentine`, `fantasy_custom`, `mechanical`. Für organische Figuren müssen gemappte Rollen echte Skin-Gelenke sein. Der isolierte Godot-Motion-Prüfer erwartet genau ein Skeleton3D und einen AnimationPlayer.

- Clipname exakt wie im Export, FPS, Dauer, Loop, Bewegungstyp, Geschwindigkeit in m/s.
- `in_place`: Spielcode bewegt die Figur einmal; `root_motion`: Root-Kanal bewegt die Figur, kein zusätzlicher Vorschub. Y oben, +Z vorwärts im glTF-System.
- `bone_mapping`: semantische Rolle zu exaktem Knochen; `root` ist Pflicht.
- `contacts`: Rolle, normalisierte Start-/Endzeit 0–1, lokaler Kontaktpunkt in Metern. Markiere tatsächlich gepflanzte Standphasen, nicht die Schwungphase. Y-Bodenhöhe separat festlegen. Bei Humanoiden beide Füße, Vierbeinern vier Kontakte.
- `joint_limits`: lokale normierte Twist-Achse, min/max Twist, Swing, maximale Winkelgeschwindigkeit und -beschleunigung. Achsen aus dem tatsächlichen Export-Rig ableiten.
- Bei humanoidem Gehen/Laufen: Kadenz (Schritte/min), einfache Schrittlänge, Doppelschrittlänge, gewünschte Oberkörperneigung. Tempo = Kadenz × Schrittlänge / 60. Das Datenfeld Neigung beschreibt den Authoring-Auftrag; der Prüfer zertifiziert nicht automatisch eine anatomisch korrekte Haltung.
- `phase_pairs`: optionale zyklische Zeitbeziehungen um die angegebenen Twist-Achsen, mit Mindestamplitude und Toleranz. `head_stabilization`: optionale lokale Blickachse und Welt-Zielrichtung. `hand_anchors`: optionale Hand/Gegenanker-Kontakte je zeitlichem Intervall. Bei geeigneten Clips explizit einsetzen, nicht bei statischen oder unpassenden Bewegungen erzwingen.
- `limits`: Kontakt-Drift und Höhenfehler als Anteil der Figurhöhe, relative Tempotoleranz, optional Loop-Winkel. Beispielwerte (nicht normative Anatomiewerte): max. 1 % Höhe für Drift, 1,5 % für Höhenfehler, 5 % Tempo, 2° Loop-Winkel. Projektgrenzen unabhängig reviewen.
- `authoring`: Biomechanik, Stand/Schwung, Oberkörper/Kopf, Follow-through; `references`: konkrete Quellen; optional `exceptions`, `source_sha256`, `target_engine`, `device_budget`.

Beispiel: [synthetischer Walk-Brief](../examples/motion-brief-walk.json). Seine Gelenkgrenzen sind absichtlich großzügig und gelten **nur** für die Testfigur. Validieren: `python tools/animation_profile.py examples/motion-brief-walk.json`.

## 2. Rig und Bewegung aufbauen

1. Anatomie, Gelenkachsen, Extremposen und Silhouette abnehmen.
2. Standfüße mit IK und sinnvollen Pole-Targets fixieren; Hüfte treibt die Beinrückführung in der Schwungphase. Knie darf nicht umklappen. Fußabsatz, Ferse und Zehen je nach Charakter gezielt timen.
3. Becken und Brustkorb zeitlich abgestimmt gegenrotieren; Kopf je nach Blickziel stabilisieren. Schulter, Ellenbogen und Hand nicht alle gleichzeitig mit identischer Kurve bewegen. Angriffsclips bekommen eigene Aushol-, Kontakt- und Nachlaufphasen sowie Hand-/Waffenanker.
4. Überprüfe authored Kurven, dann bake die ausgewertete IK/FK-Bewegung in eine neue BLEND/GLB. Keine vermeintlich universellen Winkelwerte in Blender einsetzen; Exportachsen und Blender-Rig-Achsen können verschieden sein.

Codebeispiel (alle Nachweise im Vertragsordner, Rig muss vor Keyframes offen sein):
```sh
python tools/contract.py init .local/vertrag.json Figur --profile organic --motion-required
# Vertrag ausfüllen und frühere Aufgaben abnehmen; Brief als .local/walk.json ablegen.
python tools/contract.py motion-plan .local/vertrag.json .local/walk.json
python tools/contract.py before .local/vertrag.json rig
blender -b --disable-autoexec .local/source.blend --python tools/blender_motion_bake.py -- --profile .local/walk.json --armature MotionRig --output .local/walk.glb --copy .local/walk_baked.blend
python tools/figur_pruefung.py .local/walk.glb --only rig --motion-profile .local/walk.json --report .local/motion-report.json
python tools/contract.py motion-proof .local/vertrag.json .local/walk.glb .local/motion-report.json
python tools/godot_receipt.py .local/walk.glb .local/import.json
python tools/godot_motion_receipt.py .local/walk.glb .local/walk.json .local/runtime-walk.json
python tools/contract.py motion-runtime .local/vertrag.json .local/runtime-walk.json
# Alle übrigen Pipeline-Nachweise und Abnahmen ergänzen. Erst danach seal/check.
```

Der Blender-Baker exportiert **einen** Clip; für mehrere Clips das finale Asset mit allen Clips separat exportieren und genau dieses prüfen. Jede JSON über wiederholtes `--motion-profile` angeben, je Clip einen Runtime-Bericht registrieren. Die Profil- und GLB-Hashes sowie der konkrete Clip werden gebunden; veränderte Profile/Nachweise öffnen die Prüfung erneut. `--motion-required` muss bei neuen Animationsaufträgen gesetzt werden. Organische Pipeline-2-Verträge mit diesem Flag verlangen vor dem Abschluss alle Runtime-Belege. Ältere Verträge behalten Kompatibilität.

## 3. Abnahme und Grenzen

Explizite Kontaktintervalle prüfen Drift und Höhe gegen den vorher vereinbarten Boden, nicht gegen einen automatisch erratenen Fuß. Zusätzlich: Tempo und doppelte Root-Bewegung, Twist/Swing, Winkeltempo und -beschleunigung, Rotationsseam, optional Phasenbeziehungen, Kopf und Handanker. Bestehende Rig-Prüfungen bleiben aktiv. Exitcodes der CLI: 0 bestanden, 1 Messproblem, 2 Eingabe-/Ausführungsfehler.

Godot importiert die identische GLB in ein isoliertes Projekt, setzt die deklarierte Loop-Einstellung zur Laufzeit und misst die tatsächlich ausgewerteten Knochenposen bei Vorschub. Der Test belegt **keine** Terrain-IK, Kollisionen, Treppen, Zustandsübergänge, Netzcode oder Spielgefühl. Eine eigene Spielszene und Sichtprüfung sind weiterhin Pflicht. Antipodale Quaternions `q` und `-q` gelten als dieselbe Orientierung. Abweichende Anatomie und Bewegungsstil anhand echter Referenz begründen, nicht mit großzügigeren Grenzen nachträglich schönrechnen.

[Reproduzierbarer Blender/Godot-A/B-Test](animation-ab-test.md) · [Figurprüfung](figurpruefung.md) · [Godot-Prüfung](godot-pruefung.md)

## Quellen
- Blender: [Inverse Kinematics](https://docs.blender.org/manual/en/5.0/animation/armatures/posing/bone_constraints/inverse_kinematics/introduction.html), [glTF Export](https://docs.blender.org/manual/en/5.0/addons/import_export/scene_gltf2.html).
- Kovar et al. (2002): [Footskate Cleanup for Motion Capture Editing](https://graphics.cs.wisc.edu/Papers/2002/KSG02/).
- Forschung als Ausgangspunkt für phasenabhängige Rumpfbewegung: [PMC2782139](https://pmc.ncbi.nlm.nih.gov/articles/PMC2782139/), [PMC10192365](https://pmc.ncbi.nlm.nih.gov/articles/PMC10192365/).
- Godot: [SkeletonModifier3D](https://docs.godotengine.org/en/4.6/classes/class_skeletonmodifier3d.html) für spätere dynamische Anpassung; in diesem isolierten Test nicht verwendet.
