# Dream Loop für den Modellvergleich

Lokale Adaption nach Anshu Chimala, MIT. Quelle ist [Berk9262/dream-loop](https://github.com/Berk9262/dream-loop/tree/9bddb901f7d071cfefdd21e264267c757177a9df), identischer Stand von [achimala/dream-loop](https://github.com/achimala/dream-loop/tree/9bddb901f7d071cfefdd21e264267c757177a9df). Grundlage sind SKILL.md und references/pro-mode/workflow.md. Der Upstream ist eine Arbeitsanleitung für Agenten. Die lokale Implementierung in tools/dream_loop.py verwendet bestehende Referenzbilder.

1. Zielbild und Messkonfiguration festhalten. Pro Durchgang eine eigene Kopie des Modells und einen neuen Ausgabeordner verwenden.
2. Vor der Abnahme nur Konturen am Rückimport messen. tools/silhouette_probe.py liefert numerische Messungen ohne Vorschaubild. Jede Runde mit unverändertem Ziel und derselben Konfiguration vergleichen. Bei Rückschritten beide Varianten behalten.
3. Ein unabhängiger Prüfer bekommt Ziel, Prüfbericht und Vorbefund. Er benennt die größte Abweichung und einen überprüfbaren Korrekturauftrag. Nach zwei erfolglosen Versuchen die Ursache neu bewerten, bei großen Änderungen vorher die Nutzerentscheidung einholen.
4. Erst mit bestandener technischer Vertragsprüfung darf die Leitung finale Ansichten erzeugen. Danach unabhängige Bildkritik mit der Vorversion. Komposition, Licht und Material je bis 3 Punkte, Details bis 1. Bildvergleich und Bildrate sind getrennte Nachweise. Bei weniger als 8 von 10 oder verfehltem Leistungsziel erneut prüfen. Keine Bildnote aus IoU ableiten.
5. Bei Änderungen wieder den technischen Vertrag öffnen. Weder der Messlauf noch eine visuelle Bewertung erteilt automatisch eine Freigabe. Keine externe Bild-API und kein automatisches Hochladen.
