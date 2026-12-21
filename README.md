# buildscripts

Wiederverwendbare Build- und Import-Workflows für die Android-Projekte von
`mattiasploesch-cpu`.

## Inhalt

- `.github/workflows/android_app.yml` – wiederverwendbarer Build-Workflow
  (`workflow_call`). Wird von anderen Repos per `uses:` eingebunden.
- `.github/workflows/apk-import.yml` – PR-Import: dekodiert `.apk`, `.apkm`,
  `.xapk` aus `import/` und veröffentlicht ZIP-Assets.
- `android_app/` – Skripte und Sperrliste für den Import.
- `import/` – Ablage für APK-Dateien in PRs.

## Wiederverwendbarer Workflow

Im Ziel-Repo:

```yaml
jobs:
  build:
    name: Build & lint
    uses: mattiasploesch-cpu/buildscripts/.github/workflows/android_app.yml@main
    with:
      app_name: netflixed
      gradle_property_prefix: netflixed
      play: true
      upload_artifacts: true
```

Unterstützte Eingaben: `app_name`, `module`, `gradle_property_prefix`,
`version_name`, `version_code`, `suffix`, `play`, `upload_artifacts`,
`runs_on`.

## APK-Import per PR

1. Datei nach `import/` legen und PR öffnen.
2. Label **`android app`** setzen.
3. Checkbox `RIGHTS-CONFIRMED` im PR-Text anhaken.
4. Der Workflow prüft Rechte-Erklärung und Sperrliste
   (`android_app/deny-packages.txt`), dekodiert mit apktool, benennt das Paket
   um und veröffentlicht ein ZIP-Asset im Release-Tag `imports`.

Zielpaket und App-Name:

- Standard: `at.libmatti.<letzter Paketteil>`
- Über `import/<dateiname>.json`:

```json
{"package": "at.libmatti.netflixed", "appName": "Netflixed"}
```

## Rechtlicher Hinweis

Der Import ist nur für eigene Apps oder legale Open-Source-Apps ohne fremdes
Urheberrecht erlaubt. Keine Cracks, Mods, DRM- oder Bezahl-Apps. Der
automatische Check ist ein Schutznetz, keine Rechtsberatung. Die Erklärung im
PR bleibt verbindlich.

Siehe auch das Repo `mattiasploesch-cpu/docs`, insbesondere
`DISASSEMBLY.md` und `LEGAL.md`.
