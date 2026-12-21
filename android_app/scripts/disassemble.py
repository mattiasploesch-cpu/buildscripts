#!/usr/bin/env python3
"""Dekodiert ein APK/APKM/XAPK zu einem Projektordner und packt daraus ein ZIP.

Aufbau des Ergebnisses:

- Ressourcen, Manifest und apktool.yml aus apktool (`-s`: keine Smali-Dateien)
- Lesbarer Java-Quellcode aus jadx unter `sources/` (kein Smali)
- metadata.json, README.md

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
    ".java",
    ".kt",
    ".kts",
    ".xml",
    ".yml",
    ".yaml",
    ".json",
    ".txt",
    ".properties",
    ".prop",
    ".pro",
)


def run(cmd: list[str], cwd: str | None = None, check: bool = True) -> str:
    try:
        return subprocess.check_output(
            cmd, cwd=cwd, stderr=subprocess.STDOUT, text=True
        )
    except subprocess.CalledProcessError as exc:
        if not check:
            return exc.output or ""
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


def jadx_cmd() -> list[str]:
    tool = shutil.which("jadx")
    if tool:
        return [tool]
    jar = os.environ.get("JADX_JAR", "")
    if jar and os.path.isfile(jar):
        return ["java", "-jar", jar]
    home = os.environ.get("JADX_HOME", "")
    if home:
        candidate = os.path.join(home, "lib", "jadx.jar")
        if os.path.isfile(candidate):
            return ["java", "-jar", candidate]
    for candidate in (
        "/usr/share/jadx/lib/jadx.jar",
        "/opt/jadx/lib/jadx.jar",
        "/usr/local/lib/jadx/lib/jadx.jar",
    ):
        if os.path.isfile(candidate):
            return ["java", "-jar", candidate]
    raise SystemExit("jadx nicht gefunden (Binary, JADX_JAR oder JADX_HOME setzen).")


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
        # sources/<old_path> -> sources/<new_path>
        for dirname in list(dirs):
            if dirname == "sources" or dirname == "smali" or dirname.startswith("smali_"):
                base = os.path.join(root, dirname)
                candidate = os.path.join(base, old_path)
                if os.path.isdir(candidate):
                    target = os.path.join(base, new_path)
                    # Bei verschachtelten Paketen kann target unter candidate liegen.
                    os.makedirs(target, exist_ok=True)
                    for entry in os.listdir(candidate):
                        src = os.path.join(candidate, entry)
                        dst = os.path.join(target, entry)
                        if os.path.exists(dst):
                            shutil.rmtree(dst) if os.path.isdir(dst) else os.remove(dst)
                        shutil.move(src, dst)
                    shutil.rmtree(candidate, ignore_errors=True)
                    # Leere Elternordner des alten Pfads entfernen.
                    parent = os.path.dirname(candidate)
                    while parent != base and os.path.isdir(parent) and not os.listdir(parent):
                        os.rmdir(parent)
                        parent = os.path.dirname(parent)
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
            old_slash = old.replace(".", "/")
            new_slash = new.replace(".", "/")
            updated = data.replace(old, new).replace(old_slash, new_slash)
            if updated != data:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(updated)


def count_sources(project: str) -> int:
    total = 0
    sources = os.path.join(project, "sources")
    for _root, _dirs, files in os.walk(sources):
        total += sum(1 for name in files if name.lower().endswith((".java", ".kt")))
    return total


def write_support_files(project: str, package: str, app_name: str, original_package: str, original_file: str, splits: list[str]) -> None:
    metadata = {
        "package": package,
        "appName": app_name,
        "originalPackage": original_package,
        "splits": splits,
        "source": os.path.basename(original_file),
        "format": "java-sources",
        "decompiler": "jadx",
        "note": "Nur für eigene Apps oder legale Open-Source-Apps. Keine Cracks/Mods.",
    }
    with open(os.path.join(project, "metadata.json"), "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    readme = os.path.join(project, "README.md")
    with open(readme, "w", encoding="utf-8") as handle:
        handle.write(
            f"""# {app_name} – Dekodiertes Projekt

- Paket: `{package}`
- Originaldatei: `{os.path.basename(original_file)}`
- Weitere Splits: {', '.join(splits) if splits else 'keine'}

## Inhalt

- `sources/` – lesbarer Java-Quellcode aus jadx (kein Smali)
- `AndroidManifest.xml`, `res/`, `assets/`, `lib/` – Ressourcen aus apktool
- `apktool.yml` – Metadaten für apktool

## Bauen

Das ZIP enthält keinen Smali-Code. Zum Bauen:

1. Eigenes Android-Projekt anlegen (Kotlin/Java, z. B. wie
   `mattiasploesch-cpu/netflixed`) und den Code aus `sources/` übernehmen, oder
2. apktool mit Smali nutzen (`apktool d -f base.apk`), dann `apktool b`.

Ressourcen und Manifest können mit apktool gepflegt werden.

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

        # apktool ohne Quellcode (-s): nur Manifest, Ressourcen, Assets, libs.
        cmd = apktool_cmd() + ["d", "-f", "-s", "-o", project_tmp, apk]
        print("+", " ".join(cmd))
        run(cmd)

        # jadx erzeugt lesbaren Java-Quellcode statt Smali.
        # -d project_tmp legt project_tmp/sources/<paketpfad> an.
        jcmd = jadx_cmd() + ["--no-res", "-d", project_tmp, apk]
        print("+", " ".join(jcmd))
        # jadx liefert bei einzelnen nicht dekompilierbaren Methoden einen
        # Fehlercode, schreibt aber trotzdem die Quellen. Nur ohne Ergebnis
        # abbrechen.
        out = run(jcmd, check=False)
        if not os.path.isdir(os.path.join(project_tmp, "sources")) or count_sources(project_tmp) == 0:
            raise SystemExit(f"jadx hat keinen Quellcode erzeugt.\n{out}")

        # Sicherstellen, dass keine Smali-Ordner und keine DEX-Dateien im ZIP landen.
        for root, dirs, files in os.walk(project_tmp):
            for dirname in list(dirs):
                if dirname == "smali" or dirname.startswith("smali_"):
                    shutil.rmtree(os.path.join(root, dirname))
                    dirs.remove(dirname)
            for filename in files:
                if re.fullmatch(r"classes\d*\.dex", filename):
                    os.remove(os.path.join(root, filename))

        # Paket aus AndroidManifest.xml oder apktool.yml, falls aapt fehlt.
        if not original_package:
            manifest = os.path.join(project_tmp, "AndroidManifest.xml")
            if os.path.isfile(manifest):
                text = open(manifest, encoding="utf-8", errors="ignore").read()
                match = re.search(r'package="([^"]+)"', text)
                if match:
                    original_package = match.group(1)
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
        print(f"Quellen:  {count_sources(project_tmp)} Java-Dateien")

        rename_package(project_tmp, original_package, target_package)
        write_support_files(project_tmp, target_package, app_name, original_package, path, splits)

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
