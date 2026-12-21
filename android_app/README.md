# android_app

Werkzeuge für den APK-Import:

- `deny-packages.txt` – Sperrmuster für Paketnamen, Dateinamen und Mod-Quellen.
- `scripts/check_legal.py` – prüft die Rechte-Erklärung im PR-Text und die
  Sperrmuster.
- `scripts/disassemble.py` – dekodiert `.apk/.apkm/.xapk` mit apktool
  (Ressourcen, Manifest, `-s` ohne Smali) und jadx (Java-Quellcode unter
  `sources/`), benennt das Paket um und erzeugt `README.md`, `metadata.json`
  und ein ZIP. Das ZIP enthält kein Smali.

## Aufruf

```bash
python3 android_app/scripts/check_legal.py \
  --pr-body-file /tmp/pr-body.md --files-list /tmp/apk-files.txt

python3 android_app/scripts/disassemble.py \
  --input import/example.apk --outdir dist \
  --target-package at.libmatti.netflixed --app-name Netflixed
```

## Rechtlich

Nur eigene Apps oder legale Open-Source-Apps ohne fremdes Urheberrecht.
Keine Cracks, Mods, DRM- oder Bezahl-Apps.
