# Einen Unreal-Import prüfen

Importiere deinen Charakter und einen zugehörigen Animationsclip ins Zielprojekt. Aktiviere das **Python Editor Script Plugin**. Kopiere die Assetpfade des Skeletal Meshes und der Animationssequenz aus dem Inhaltsbrowser. Das folgende Beispiel läuft in PowerShell im geklonten Workflow.

```powershell
$env:UCW_MESH = '/Game/Characters/Demo/SK_Demo'
$env:UCW_ANIMATION = '/Game/Characters/Demo/A_Idle'
$editor = 'D:/Epic/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
$project = 'D:/Projekte/MeinSpiel/MeinSpiel.uproject'
$probe = (Resolve-Path tools/unreal_receipt.py).Path
& $editor $project -run=pythonscript "-script=$probe" -nullrhi -unattended -nosound -nosplash
```

Setze die Pfade auf deine Installation und deine Assets. Bei Erfolg schreibt Unreal `Saved/CharacterWorkflow/Unreal-Import.json` in das Zielprojekt. Vergleiche Meshhöhe in Zentimetern, Materialslots und Cliplänge mit dem beabsichtigten Export. Das Skript kontrolliert außerdem, dass Clip und Mesh dasselbe Skelett referenzieren. Für retargetete Clips wähle die auf das Ziel übertragene Animationssequenz.

Erst nach dem [Vertragscheck](aufgabenvertrag.md) für den vollständigen Charakter folgt die Bildprüfung. Öffne dann die Vorschaukarte im Spielmodus. Beobachte mindestens einen vollständigen Animationszyklus. Prüfe Gesicht, markante Materialmuster, Füße und alle äußeren Flügel- oder Hornspitzen im vorgesehenen Seitenverhältnis. Speichere ein Bild aus dem laufenden Spiel. Das JSON dokumentiert die Assetprüfung, die Aufnahme den sichtbaren Zustand.
