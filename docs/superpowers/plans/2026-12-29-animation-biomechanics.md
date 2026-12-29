# 3D-Modeling – Animation Quality Gate v2.1 (Entwurf)
Datum: 29.12.2026 · Zielrepo: Berk9262/3D-Modeling · Phase: rig

**Historischer Plan:** Ausgangsanalyse von main vor Umsetzung. Implementierung und gemessene synthetische Ergebnisse siehe [Animationsgate](../../animations-biomechanics.md) und [A/B-Test](../../animation-ab-test.md); Produktionscharakter und echte Spielszene bleiben offen.

## 1. Beobachtung
Quelle: [YEZESTU AI, TikTok](https://www.tiktok.com/@yezestu/video/7724492089437785377), 20 Sekunden. Das Video vergleicht links und rechts Lauf- und Sprungzyklen eines vermummten humanoiden Charakters. Die Beschreibung nennt sieben Ansatzpunkte: Bewegungsbiomechanik, definierter Gang, Gelenkgrenzen, Kontakt-IK/Beinrückführung, Becken/Rumpf/Kopf, versetzte Armbewegung, automatisierte Bewegungstests. Das Video ist KI-gekennzeichnet und zeigt keine reproduzierbaren Projektdateien/Messdaten. Es ist eine Anregung, kein Beweis für einen bestimmten Qualitätsgewinn.

## 2. Bestehende Implementierung und Lücken (main, lesend geprüft)

| Vorschlag | Ist-Stand | Erweiterung |
|---|---|---|
| Biomechanik vor Keyframes | SKILL.md verlangt Extremposen vor Clips, keine strukturierte Bewegungsrecherche | Profilabhängiges Motion-Briefing mit Quellen, Proportionen, Bewegungsziel |
| Kadenz, Schrittweite, Oberkörperwinkel | figur_pruefung.py akzeptiert --speed und rig_quality.py misst foot_slide/clip_pace | Physikalisch stimmige Parameter vor der Produktion und Kontaktplan je Clip |
| Anatomische Gelenkgrenzen | Rig-Gewichtungs-, Verformungs- und Stresstests vorhanden | Knochenmapping, neutrale lokale Achsen, Gelenkbereich und begründete Ausnahmen |
| Fuß-IK im Stand, Hüft-/FK-geführte Schwungphase | Dokumentation unterscheidet gebackene IK und Laufzeit-IK; Kontaktprüfung existiert | Explizite Kontaktintervalle, Pole Targets, gemischte IK/FK mit weichen Übergängen |
| Becken / Brustkorb / Kopf | Kein spezieller verpflichtender Prüfbericht dafür in gesichteten Dateien | Gegenrotation und Kopfstabilität nach Gangprofil; Pose/Last beibehalten |
| Schulter / Ellenbogen / Hand zeitlich versetzt | Deformations-/Gewichtungschecks und Angriffsanker, kein expliziter Zeitversatz-Test | Überlappende Bewegung, lokale Winkelverläufe, Hand- und Waffenanker |
| Automatische Checks | Fußrutschen, Bodendurchdringung, Loop, Verformung und Geschwindigkeit vorhanden | Dichte Rotation-/Beschleunigungsprüfung, dokumentierte Kontakte, A/B-Regressionsdaten, Engine-Nachprüfung |

Die vorhandene Prüfung misst Fußkontakte an maximal 121 Zeitpunkten je Clip und Verformung an maximal 25. Sie misst keine dynamische IK im Zielspiel. clip_loop und foot_slide existieren; sie dürfen nicht als parallele neue Prüfung dupliziert werden.

Dateien: [SKILL.md](https://github.com/Berk9262/3D-Modeling/blob/main/SKILL.md), [docs/qualitaet.md](https://github.com/Berk9262/3D-Modeling/blob/main/docs/qualitaet.md), [docs/figurpruefung.md](https://github.com/Berk9262/3D-Modeling/blob/main/docs/figurpruefung.md), [tools/rig_quality.py](https://github.com/Berk9262/3D-Modeling/blob/main/tools/rig_quality.py), [tools/figur_pruefung.py](https://github.com/Berk9262/3D-Modeling/blob/main/tools/figur_pruefung.py), [tools/contract.py](https://github.com/Berk9262/3D-Modeling/blob/main/tools/contract.py), [docs/godot-pruefung.md](https://github.com/Berk9262/3D-Modeling/blob/main/docs/godot-pruefung.md).

## 3. Neue verbindliche Vorstufe innerhalb von rig: Motion Brief

Nicht die bestehende Reihenfolge Form → UV → Material → Rig ändern. Nach Rig-Extremposen, vor dem ersten Clip-Keyframe, eine JSON-Datei je Figur/Clip verlangen (opt-in in bestehenden Verträgen, bei neuen organischen Fortbewegungsclips verpflichtend, erst nach akzeptierter Migration).

Felder: source_sha256, target_engine/version, anatomical_profile, neutral_pose, coordinate_system, units, bone_mapping, clip_name, locomotion_type, loop, movement_mode (in_place oder root_motion), fps, speed_m_s, cadence_steps_min, step_length_m, stride_length_m, cycle_seconds, contact_intervals, foot_clearance, torso_lean_deg, local_joint_limits, pelvis_thorax_phase, head_aim, shoulder_elbow_wrist_offsets, hand_or_weapon_anchors, intentionally_stylized_exceptions, references, device_budget.

Für einen normalen menschlichen Geh-Test etwa 110 Schritte/min, 0,60 m Schrittlänge und 1,10 m/s als **Testvorschlag**, nicht als universeller Normwert. Nominell 1,20 m Doppelschritt und 1,09 s Zyklus. Rundungsabweichung beim Backen an das tatsächlich verwendete Frameraster protokollieren. Schrittgeschwindigkeit = Schrittlänge × Kadenz / 60. Bei symmetrischem zweibeinigem Gehen: Doppelschritt = zweimal Schrittlänge. Für das Beispiel Standphase ungefähr 60 %, Schwungphase 40 %, als Startannahme. Beim Rennen, Springen, Kriechen, einem Vierbeiner oder einer Kreatur mit anderen Gelenken dürfen diese Werte nicht blind übernommen werden.

Profile: humanoid_biped, quadruped, flying, serpentine, fantasy_custom, mechanical. Das sind Unterprofile des vorhandenen Prüfprofils, keine Ersetzung von organic/rigid/mechanical. Für Mehrbeiner separate Kontaktphasen je Fuß und eigener Gangtyp. Für mechanische Beine konstruktive Achsen/Anschlagwinkel statt Human-Anatomie. Für Flugtiere Flügelkontakte und Flügelschlag statt Fußplanting. Für deformierbare Cartoonanimationen bewusst genehmigte Überschreitungen. Keine pauschalen Euler-Winkel für alle Rigs. Anatomische Bewegungsachsen in der Neutralpose explizit kalibrieren, lokale relative Rotation im korrekten Koordinatensystem messen.

## 4. Umsetzung als Python/Blender-Ablauf
1. Rig-Mapping prüfen: Root, Pelvis, Spine/Chest, Neck/Head, Oberschenkel/Knie/Fuß/Zehen, Schulter/Ellenbogen/Hand; optional Finger, twist bones und Anker. Fehlende Pflichtknochen → klarer Fehler, nicht stillschweigend anhand des Namens raten.
2. Kontakte planen: Heel strike, foot flat, toe-off, swing. Kontaktpunkt je Ferse/Vorfuß definieren, nicht die gesamte Sohle für den ganzen Schritt festfrieren. Berücksichtige Root- und Spielgeschwindigkeit. Leg recovery aus Hüfte/Bein-FK oder analytischer Zieltrajektorie, mit IK blend und Pole Target, keine abrupten Umschaltungen.
3. Becken in Lastaufnahme senken und über dem Stützbein verlagern; Brustkorb und Arme passend gegenbewegen. Kopf als stabilisierte Blickrichtung, nicht absolut einfrieren; Torso-Neigung nach Tempo, Charaktergewicht und Aktion. Schulter führt, Ellenbogen/Hand folgen mit kleinen funktionalen Phasenverschiebungen. Bei zweihändiger Ausrüstung, Schild und Klettergriffen priorisieren Kontakt/Griff über dekorative Offsets. Keine unnötige Bewegung aller Finger.
4. Blender-IK-Limits am Solver konfigurieren. Limit Rotation alleine ist kein Ersatz für Solver-Grenzen. In einer Kopie die finale evaluierte Pose pro Frame mit Visual Keying backen; exportierbare Deformationsknochen behalten, Kontrollrig und Blender-Quelle erhalten.
5. Aus GLB ausgewertete relative Rotationen und Weltkontaktpunkte prüfen; kein bloßer Keyframe-Vergleich. Quaternion q und -q repräsentieren dieselbe Rotation; Winkelabstand per abs(dot) statt Euler-Wrap. Bei schneller Bewegung dichte Frames/Interpolationen prüfen.
6. In Godot separat importieren und den tatsächlichen Animationszustand mit root_motion ODER Code-Bewegung testen. Wenn dynamische IK benötigt wird, nach Mixer-Evaluation als SkeletonModifier3D o. passendem Versionsmechanismus lösen und im Zielspiel prüfen; baked IK garantiert keine Geländeanpassung. Für Roblox bei konkretem Auftrag separat Studio-Import/Motor6D bzw. Bones, keine ungetestete Gleichsetzung.

## 5. Integrationspunkte (vorgeschlagen)
- docs/animations-biomechanics.md – neue Methodenreferenz, Quellennachweise, Beispiele und Grenzen.
- SKILL.md und docs/qualitaet.md Abschnitt rig – vorgeschalteter Motion Brief, vorhandene Checks wiederverwenden.
- tools/animation_profile.py – neuer Validator (Schema, Zahlen, units, Achsen, Kontaktzeiten, Geschwindigkeit, Loop-Semantik, explizite Ausnahmen).
- tools/figur_pruefung.py – optionales --motion-profile PFAD ergänzen; --feet, --speed und --loop beibehalten; widersprüchliche doppelte Eingaben ablehnen, nicht überschreiben.
- tools/rig_quality.py – bestehende check_clip/ground_contact erweitern, nicht kopieren: als neue prüfbare Befunde z.B. joint_range, rotation_discontinuity, planted_contact_error, phase_alignment; report inkl. versions, Profildigest, Clipdigest, worst_frame, measured_limit, state.
- tools/contract.py – die bestehende Aufgabe rig behalten. Optionalen versionierten motion-Nachweis unter rig/evidence registrieren und mit vorhandener Vertragsbindung sichern; bei neuen, beauftragten organischen Lokomotionsclips verpflichtend (erst nach Migration). Alte v1/v2-Verträge bleiben lesbar.
- tests/test_animation_profile.py, tests/test_rig_quality_motion.py – Positiv-/Negativtests, rückwärts kompatible CLI, alte Tests. Keine neue Wissenskarte als bestätigt, bevor realer Vergleich bestanden ist.
- docs/godot-pruefung.md und ggf. Godot-Probe: Laufzeit-Terrain, Root/Code-Geschwindigkeit, Übergänge Walk↔Run, Sprung/Landung, falscher Bodenkontakt, Spielkamera; Engine-Nachweis separat vom Blender-Ergebnis.
- knowledge/ erst nach unabhängiger Reproduktion und Review. .local/animation-biomechanics-proposed.json ist ein Entwurf nach vorhandenen zehn Feldern; in docs/ oder .local ablegen bis validiert.

## 6. Messbare Abnahme
Bereits dokumentierte Grenzwerte beibehalten, nicht heimlich verschärfen:
- foot_slide: Hinweis 0,02 und Problem 0,05 (normiert auf Figurhöhe im vorhandenen Prüfer); bei 1,80 m ca. 36 mm bzw. 90 mm. Als *zusätzliches Ziel* für hochwertigen normalen Gehclip erste A/B-Iteration ≤ 0,01 H (18 mm) über dokumentierte Standphasen testen; falls nötig projektbezogen anpassen.
- clip_loop: Hinweis 0,002 H und Problem 0,01 H; lokaler Posevergleich für in-place und korrekt um geplante Translation bereinigte Root-Motion-Loops, keine falschen Fehler durch den vorgesehenen Weg.
- foot_sink/foot_float: vorhandene Schwellen 0,01/0,03 H; zusätzliche fußphasenbezogene Kontaktpunkte und Bodenfreiheit. Beim Jump sind Flight-Frames absichtlich ohne Kontakt.
- clip_pace: vorhandene Grenzen 10/25 %; für das Beispiel zusätzlich Abweichung ≤ 5 % von der Brief-Geschwindigkeit als vorgeschlagener Qualitätswert.
- Gelenke: überprüfte Grenzwerte aus dem Profil (Grad um lokale Achsen); keine unzulässigen Überschreitungen; beauftragte Übertreibung explizit dokumentieren. Geodätischen Winkelabstand, Winkelgeschwindigkeit und Beschleunigung pro Zeitintervall auswerten, Grenzwerte clip- und rig-spezifisch kalibrieren. Frame-to-frame Sprung und Loop-Seam sind getrennte Befunde.
- Armphase/Kopf: zunächst Bericht und visuelle Beurteilung, nicht schlicht Einheits-Gradzahl oder universelles Phasenoffset erzwingen; numerische Grenzwerte erst nach geeigneten Referenzclips festlegen.
- Sichtkontrolle: Front, Side und 3/4, normale Geschwindigkeit + 0,5×, beide Füße und Hände in Extremposen. Prüfen: Knie knickt nicht um, Arm-/Becken-/Kopfbewegung passend, keine Finger-/Waffendrift, keine Kleidungskollisionen. Bestehende Regel über Solid-Ansichten vor finalem Rendering respektieren. Keine vorgetäuschten Qualitätsscores.

## 7. A/B-Regressionsszenario
Selbe bestätigte Figur, Rig, Kamera, Framerate, Clipdauer, Geschwindigkeit und Animationstyp. Baseline A = vorhandener ungeänderter Clip, B = mit Motion Brief + Kontaktkorrektur produziert. Vorher/nachher aufnehmen. Externen Vergleich nicht aus KI-Video rekonstruieren, sondern eigene Blender-Synthetic-Testfigur oder ein freigegebenes Modell.
Ein neuer synthetischer Positivclip muss echte animierte Deformationsknochen und Kontakte besitzen. Negativfälle: falsche Spielgeschwindigkeit, gezielt 100 mm Fußdrift bei 1,8 m Höhe, durch den Boden, falsch gesetzter Gelenkwinkel, künstlicher Rotationssprung, fehlerhafter Loop-Seam, Nullbewegung, antipodale Quaternionen ohne echte Drehung, doppelt angewandte Root Motion, gültiger Jump ohne Bodenkontakt in Flugphase, Vierbeiner mit versetzten Kontakten. Erwartung: jeder falsche Fall erzeugt vorgesehenen Befund, gültiger Fall wird nicht fälschlich blockiert.
Run: python tools/workflow.py check; python -m unittest discover -s tests -v; python tools/workflow.py prompt --stage rig. Zusätzlich echte Blender-/GLB- und Godot-Probe mit Quelle, Versionen, Log und Vorher/Nachher-Nachweisen. GPU-freier Ersttest auf einem Laptop angestrebt, keine API-Kosten, keine Pflichtdownloads. Offene Ergebnisse sichtbar belassen.

## 8. Primäre technische Quellen
- Blender 5.0 IK: https://docs.blender.org/manual/en/5.0/animation/armatures/posing/bone_constraints/inverse_kinematics/introduction.html
- Blender Limit Rotation und IK-Besonderheit: https://docs.blender.org/manual/en/4.3/animation/constraints/transform/limit_rotation.html
- Blender glTF Sampling: https://docs.blender.org/manual/en/5.0/addons/import_export/scene_gltf2.html
- Kovar, Schreiner & Gleicher, Footskate Cleanup for Motion Capture Editing (2002): https://graphics.cs.wisc.edu/Papers/2002/KSG02/
- Regulation of whole-body angular momentum during human walking: https://pmc.ncbi.nlm.nih.gov/articles/PMC10192365/
- Comparison of Trunk Activity during Gait Initiation and Walking in Humans: https://pmc.ncbi.nlm.nih.gov/articles/PMC2782139/
- Godot SkeletonModifier3D: https://docs.godotengine.org/en/4.6/classes/class_skeletonmodifier3d.html
- Ganganalyse (Übersicht, als Kontextquelle, nicht allgemeingültiger Sollwert): https://pmc.ncbi.nlm.nih.gov/articles/PMC9800936/

## 9. Codex-Auftrag (nach Freigabe)
Implement this proposal on a dedicated branch from the current main. Preserve existing rig_quality and contract behavior, add profile-driven pre-animation requirements and measurable tests, and record each actual source/version. Review all seven suggestions against the current repository. Commit nothing to main. Run the existing suite plus targeted positive and negative regression tests before making any quality claims. Deliver a comparison of the same rig and clip, using gray solid views before final render, and a real target-engine import/playback receipt. Record incomplete evidence as UNVERIFIED. Do not copy the creator's video, text, animation or music; implement the underlying technique independently with primary references. No paid calls, no implicit GPU dependence. Submit PR only after the user explicitly authorizes remote publication; never merge without approval.

## Implementation checklist
- [x] Add profile specification/strict validator and CLI reporting; positive and invalid input tests.
- [x] Extend existing GLB rig probe using explicit contact anchors, local swing/twist bounds, angular continuity, root mode and phase measurements; synthetic negative controls.
- [x] Bind accepted profiles and reports to the existing contract without breaking legacy contracts; tamper tests.
- [x] Add Blender authoring/bake guidance and executable evaluated-pose export test with Blender/Godot receipts; distinguish generated example from actual character certification.
- [ ] Run baseline and regression suite, locally preview contribution; publish separate branch only.
