#!/usr/bin/env python3
"""Dekodiert ein APK/APKM/XAPK mit apktool zu einem Projektordner und packt
daraus ein ZIP-Asset.

Nur für eigene Apps oder legale Open-Source-Apps ohne fremdes Urheberrecht.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

TEXT_SUFFIXES = (
    ".xml",
    ".smali",
    ".yml",
    ".yaml",
    ".json",
    ".txt",
    ".properties",
    ".prop",
)


def run(cmd: list[str], cwd: str | None = None) -> str:
    try:
        return subprocess.check_output(
            cmd, cwd=cwd, stderr=subprocess.STDOUT, text=True
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Befehl fehlgeschlagen: {' '.join(cmd)}\n{exc.output}") from exc


def apktool_cmd() -> list[str]:
    tool = shutil.which("apktool")
    if tool:
        return [tool]
    jar = os.environ.get("APKTOOL_JAR", "")
    if jar and os.path.isfile(jar):
        return ["java", "-jar", jar]
    for candidate in ("/usr/share/apktool/apktool.jar", "/opt/apktool.jar"):
        if os.path.isfile(candidate):
            return ["java", "-jar", candidate]
    raise SystemExit("apktool nicht gefunden (Binary oder APKTOOL_JAR setzen).")


def aapt_badging(apk: str) -> tuple[str, str]:
    aapt = shutil.which("aapt") or shutil.which("aapt2")
    if not aapt:
        return "", ""
    try:
        out = subprocess.check_output(
            [aapt, "dump", "badging", apk], stderr=subprocess.DEVNULL, text=True
        )
    except (subprocess.CalledProcessError, OSError):
        return "", ""
    package = ""
    label = ""
    match = re.search(r"package: name='([^']+)'", out)
    if match:
        package = match.group(1)
    match = re.search(r"application-label:'([^']*)'", out)
    if match:
        label = match.group(1)
    return package, label


def base_apk(path: str, tmpdir: str) -> tuple[str, list[str]]:
    if path.lower().endswith((".apkm", ".xapk", ".zip")):
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            apks = [n for n in names if n.lower().endswith(".apk")]
            if not apks:
                raise SystemExit(f"Kein APK in {os.path.basename(path)}.")
            base = next((n for n in apks if os.path.basename(n).lower() == "base.apk"), None)
            if base is None:
                base = max(apks, key=lambda n: archive.getinfo(n).file_size)
            out = os.path.join(tmpdir, "base.apk")
            with archive.open(base) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            splits = [n for n in apks if n != base]
            return out, splits
    return path, []


def slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "", value or "")
    return value.lower()


def rename_package(project: str, old: str, new: str) -> None:
    if not old or not new or old == new:
        return
    old_path = old.replace(".", os.sep)
    new_path = new.replace(".", os.sep)
    for root, dirs, _files in os.walk(project):
        # smali*/<old_path> -> smali*/<new_path>
        for dirname in list(dirs):
            if dirname == "smali" or dirname.startswith("smali_"):
                candidate = os.path.join(root, dirname, old_path)
                if os.path.isdir(candidate):
                    target = os.path.join(root, dirname, new_path)
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    if os.path.exists(target):
                        shutil.rmtree(target)
                    shutil.move(candidate, target)
    for root, _dirs, files in os.walk(project):
        for filename in files:
            if not filename.lower().endswith(TEXT_SUFFIXES):
                continue
            path = os.path.join(root, filename)
            try:
                with open(path, encoding="utf-8") as handle:
                    data = handle.read()
            except (UnicodeDecodeError, OSError):
                continue
            if old in data:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(data.replace(old, new))


def write_support_files(project: str, package: str, app_name: str, original: str, splits: list[str]) -> None:
    metadata = {
        "package": package,
        "appName": app_name,
        "originalPackage": original,
        "splits": splits,
        "source": os.path.basename(original),
        "note": "Nur für eigene Apps oder legale Open-Source-Apps. Keine Cracks/Mods.",
    }
    with open(os.path.join(project, "metadata.json"), "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    build_sh = os.path.join(project, "build.sh")
    with open(build_sh, "w", encoding="utf-8") as handle:
        handle.write(
            """#!/usr/bin/env bash
# Baut das dekodierte Projekt zurück zu einer signierten APK.
set -euo pipefail
cd "$(dirname "$0")"
APKTOOL="${APKTOOL:-apktool}"
OUT="dist"
mkdir -p "$OUT"
"$APKTOOL" b . -o "$OUT/app-unsigned.apk"
BT="$(dirname "$(command -v aapt 2>/dev/null || echo /usr/bin/aapt)")"
ZIPALIGN="${ZIPALIGN:-$(ls /opt/android-sdk/build-tools/*/zipalign /usr/local/lib/android/sdk/build-tools/*/zipalign 2>/dev/null | tail -1 || command -v zipalign)}"
APKSIGNER="${APKSIGNER:-$(ls /opt/android-sdk/build-tools/*/apksigner /usr/local/lib/android/sdk/build-tools/*/apksigner 2>/dev/null | tail -1 || command -v apksigner)}"
if [ -n "${ZIPALIGN:-}" ]; then
  "$ZIPALIGN" -f 4 "$OUT/app-unsigned.apk" "$OUT/app-aligned.apk"
else
  cp "$OUT/app-unsigned.apk" "$OUT/app-aligned.apk"
fi
KEYSTORE="${KEYSTORE:-$HOME/.android/debug.keystore}"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -storepass android -keypass android \\
    -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \\
    -dname "CN=Android Debug,O=Android,C=US"
fi
if [ -n "${APKSIGNER:-}" ]; then
  "$APKSIGNER" sign --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \\
    --out "$OUT/app-signed.apk" "$OUT/app-aligned.apk"
  echo "Fertig: $OUT/app-signed.apk"
else
  echo "apksigner fehlt; unsignierte APK: $OUT/app-aligned.apk"
fi
"""
        )
    os.chmod(build_sh, 0o755)

    readme = os.path.join(project, "README.md")
    with open(readme, "w", encoding="utf-8") as handle:
        handle.write(
            f"""# {app_name} – Dekodiertes Projekt

- Paket: `{package}`
- Originaldatei: `{os.path.basename(original)}`
- Weitere Splits: {', '.join(splits) if splits else 'keine'}

## Bauen

```bash
./build.sh
```

Oder manuell:

```bash
apktool b . -o app-unsigned.apk
zipalign -f 4 app-unsigned.apk app-aligned.apk
apksigner sign --ks ~/.android/debug.keystore --ks-pass pass:android \\
  --key-pass pass:android --out app-signed.apk app-aligned.apk
```

## Rechtlicher Hinweis

Dieses Projekt wurde aus einer App erstellt, für die der Einreichende die
Rechte besitzt oder die legal/Open Source ohne fremdes Urheberrecht ist.
Cracks, Mods, DRM- oder Bezahl-Apps sind nicht erlaubt.
"""
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--outdir", required=True)
    parser.add_argument("--target-package", default="")
    parser.add_argument("--app-name", default="")
    args = parser.parse_args()

    path = os.path.abspath(args.input)
    if not os.path.isfile(path):
        raise SystemExit(f"Datei fehlt: {path}")
    os.makedirs(args.outdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]

    with tempfile.TemporaryDirectory() as tmpdir:
        apk, splits = base_apk(path, tmpdir)
        original_package, original_label = aapt_badging(apk)

        work_root = os.path.join(tmpdir, "work")
        os.makedirs(work_root)
        project_tmp = os.path.join(work_root, "project")
        cmd = apktool_cmd() + ["d", "-f", "-o", project_tmp, apk]
        print("+", " ".join(cmd))
        run(cmd)

        # Paket/Label aus apktool.yml, falls aapt fehlt.
        if not original_package:
            yml = os.path.join(project_tmp, "apktool.yml")
            if os.path.isfile(yml):
                text = open(yml, encoding="utf-8", errors="ignore").read()
                match = re.search(r"^\s*packageName:\s*['\"]?([^\s'\"]+)", text, re.M)
                if match:
                    original_package = match.group(1)
        if not original_package:
            raise SystemExit("Paketname konnte nicht ermittelt werden.")
        if not original_label:
            original_label = os.path.basename(path).rsplit(".", 1)[0]

        target_package = args.target_package.strip()
        if not target_package:
            last = original_package.rsplit(".", 1)[-1]
            target_package = f"at.libmatti.{slug(last) or 'app'}"
        app_name = args.app_name.strip() or original_label

        print(f"Original: {original_package} ({original_label})")
        print(f"Ziel:     {target_package} ({app_name})")

        rename_package(project_tmp, original_package, target_package)
        write_support_files(project_tmp, target_package, app_name, path, splits)

        folder_name = target_package
        project_final = os.path.join(work_root, folder_name)
        os.rename(project_tmp, project_final)

        zip_name = f"{target_package}-{stem}-disassembly.zip"
        zip_path = os.path.join(args.outdir, zip_name)
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for root, _dirs, files in os.walk(project_final):
                for filename in files:
                    full = os.path.join(root, filename)
                    rel = os.path.relpath(full, work_root)
                    archive.write(full, rel)
        size = os.path.getsize(zip_path)
        print(f"ZIP: {zip_path} ({size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
