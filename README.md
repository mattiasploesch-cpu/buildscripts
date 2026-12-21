# buildscripts

Wiederverwendbare Build- und Import-Workflows für die Android-Projekte von
`mattiasploesch-cpu`.

## Inhalt

- `.github/workflows/apk-import.yml` – PR-Import: dekodiert `.apk`, `.apkm`,
  `.xapk` aus `import/` und veröffentlicht ZIP-Assets.
- `android_app/` – Skripte und Sperrliste für den Import.
- `import/` – Ablage für APK-Dateien in PRs.

## Wiederverwendbare Workflows

Alle wiederverwendbaren Workflows (`workflow_call`) liegen hier im Repo
`mattiasploesch-cpu/buildscripts`. Die App-Repos (z. B. `netflixed`,
`mattis-patches`) enthalten nur dünne Aufrufer mit Trigger, `permissions`,
`with:`, `secrets: inherit` und
`uses: mattiasploesch-cpu/buildscripts/.github/workflows/<name>.yml@main`.

| Datei | Aufgabe |
| --- | --- |
| `android_app.yml` | Android Build, Lint, APK/AAB/Artifacts |
| `pr_checks.yml` | PR-Titel prüfen + Build & Lint |
| `release.yml` | Netflixed-Release (Tag `vX.Y.Z` normal, `vX.Y.Z-dev*` Prerelease) |
| `nightly.yml` | Nightly-Pre-Release |
| `codeql.yml` | CodeQL (java-kotlin) |
| `wrapper_validation.yml` | Gradle-Wrapper prüfen |
| `pr_labeler.yml`, `pr_size.yml`, `auto_assign.yml`, `welcome.yml` | PR/Issue-Helfer |
| `version_preview.yml` | Nächste Version als PR-Kommentar |
| `stale.yml`, `lock_threads.yml` | Inaktive Issues/PRs pflegen |
| `scorecard.yml` | OpenSSF Scorecard |
| `dependency_review.yml`, `dependency_submission.yml` | Abhängigkeiten prüfen/übermitteln |
| `label_sync.yml` | Labels aus `.github/labels.yml` synchronisieren |
| `access_audit.yml` | Rechte-Audit gegen `.github/access-policy.json` |
| `patches_release.yml` | Morphe-Patches-Release (semantic-release) + Backmerge |
| `issue_triage.yml` | KI-Issue-Triage (OpenRouter) |
| `open_pull_request.yml` | PR `dev` → `main` öffnen |

Die Skripte und Konfigurationsdateien (`.github/labels.yml`,
`.github/auto-assign.yml`, `.github/access-policy.json`, `scripts/`) bleiben
im aufrufenden Repo.

Im Ziel-Repo (Beispiel `netflixed`):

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

## Release-Tags (netflixed)

| Tag | Ergebnis |
| --- | --- |
| `vX.Y.Z` (auch `vX.Y.Z.W`) | normales Release, `make_latest = true` |
| `vX.Y.Z-dev*` (z. B. `v1.2.3-dev.1`) | Vorabrelease (`prerelease = true`) |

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
