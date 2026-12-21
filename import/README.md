# import/

Lege hier `.apk`, `.apkm` oder `.xapk` für einen Import-PR ab.

- PR-Label: `android app`
- Checkbox `RIGHTS-CONFIRMED` im PR-Text anhaken
- Optional: `import/<dateiname>.json` mit `package` und `appName`

Der Workflow prüft die Dateien gegen `android_app/deny-packages.txt` und
veröffentlicht nach erfolgreicher Dekodierung ein ZIP-Asset unter dem
Release-Tag `imports`.

Nur eigene Apps oder legale Open-Source-Apps ohne fremdes Urheberrecht.
Keine Cracks, Mods, DRM- oder Bezahl-Apps.
