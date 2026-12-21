#!/usr/bin/env python3
"""Rechte- und Sperrlisten-Check für APK-Importe.

Der Check ist ein Schutznetz, keine Rechtsberatung. Er verlangt:
1. Die bestätigte Rechte-Erklärung im PR-Text (RIGHTS-CONFIRMED).
2. Dass Paketname, Dateiname und APK-Inhalte nicht auf der Sperrliste stehen.

Nur für eigene Apps oder Open-Source-Apps ohne fremdes Urheberrecht nutzen.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DENY_FILE = os.path.join(ROOT, "android_app", "deny-packages.txt")

# Bekannte Marker in Dateinamen/Archiven von Mod- und Crack-Quellen.
CONTENT_MARKERS = (
    "apkmody",
    "modyolo",
    "liteapks",
    "rexdl",
    "apkcombo",
    "premium unlocked",
    "mod apk",
    "cracked apk",
)

RIGHTS_LINE = re.compile(r"^\s*-\s*\[[xX]\]\s*RIGHTS-CONFIRMED\b.*$", re.MULTILINE)


def load_patterns() -> list[str]:
    patterns = []
    with open(DENY_FILE, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            patterns.append(line.lower())
    return patterns


def matches_deny(value: str, patterns: list[str]) -> list[str]:
    hits = []
    lowered = value.lower()
    for pattern in patterns:
        if fnmatch.fnmatch(lowered, pattern) or pattern in lowered:
            hits.append(pattern)
    return hits


def base_apk_and_members(path: str, tmpdir: str) -> tuple[str, list[str]]:
    lower = path.lower()
    if lower.endswith((".apkm", ".xapk", ".zip")):
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            apks = [n for n in names if n.lower().endswith(".apk")]
            if not apks:
                raise SystemExit(f"Kein APK in {os.path.basename(path)} gefunden.")
            base = next((n for n in apks if os.path.basename(n).lower() == "base.apk"), None)
            if base is None:
                base = max(apks, key=lambda n: archive.getinfo(n).file_size)
            out = os.path.join(tmpdir, "base.apk")
            with archive.open(base) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            return out, names
    return path, []


def package_from_aapt(apk: str) -> tuple[str, str]:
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
    pkg_match = re.search(r"package: name='([^']+)'", out)
    if pkg_match:
        package = pkg_match.group(1)
    label_match = re.search(r"application-label:'([^']*)'", out)
    if label_match:
        label = label_match.group(1)
    return package, label


def package_from_manifest(apk: str) -> str:
    try:
        with zipfile.ZipFile(apk) as archive:
            raw = archive.read("AndroidManifest.xml")
    except (KeyError, zipfile.BadZipFile):
        return ""
    # AAPT2 kompiliert Paketnamen als UTF-16- oder UTF-8-Strings. Grobe Suche
    # nach "package"-Attribut ist hier nur ein Fallback.
    for encoding in ("utf-8", "utf-16-le"):
        try:
            text = raw.decode(encoding, errors="ignore")
        except Exception:
            continue
        match = re.search(r"([a-z][a-z0-9_]+(?:\.[a-z0-9_]+){2,})", text)
        if match:
            return match.group(1)
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr-body-file", required=True)
    parser.add_argument("--files-list", required=True)
    args = parser.parse_args()

    patterns = load_patterns()
    problems: list[str] = []

    body = open(args.pr_body_file, encoding="utf-8", errors="replace").read()
    if not RIGHTS_LINE.search(body):
        problems.append(
            "Die Rechte-Erklärung im PR-Text fehlt. Bitte die Checkbox "
            "'RIGHTS-CONFIRMED' im PR-Template anhaken."
        )

    files = [
        line.strip()
        for line in open(args.files_list, encoding="utf-8").read().splitlines()
        if line.strip()
    ]
    if not files:
        problems.append("Keine neuen .apk/.apkm/.xapk-Dateien in import/ gefunden.")

    checked = []
    with tempfile.TemporaryDirectory() as tmpdir:
        for rel in files:
            path = os.path.join(ROOT, rel)
            if not os.path.isfile(path):
                problems.append(f"Datei fehlt: {rel}")
                continue
            if not rel.lower().endswith((".apk", ".apkm", ".xapk")):
                problems.append(f"Nicht unterstütztes Format: {rel}")
                continue
            name = os.path.basename(rel)
            for hit in matches_deny(name, patterns):
                problems.append(f"{name}: Dateiname trifft Sperrmuster '{hit}'.")
            try:
                apk, members = base_apk_and_members(path, tmpdir)
            except SystemExit as exc:
                problems.append(str(exc))
                continue
            package, label = package_from_aapt(apk)
            if not package:
                package = package_from_manifest(apk)
            if not package:
                problems.append(f"{name}: Paketname konnte nicht gelesen werden.")
                continue
            for hit in matches_deny(package, patterns):
                problems.append(f"{name}: Paket '{package}' trifft Sperrmuster '{hit}'.")
            marker_hits = set()
            for text in [name, rel, package, label, *members]:
                for marker in CONTENT_MARKERS:
                    if marker in text.lower():
                        marker_hits.add(marker)
            for marker in sorted(marker_hits):
                problems.append(f"{name}: Inhalt/Metadaten enthalten Marker '{marker}'.")
            checked.append(f"{name}: Paket={package}, Label={label or '-'}")

    print("Geprüfte Dateien:")
    for item in checked:
        print(f"  - {item}")

    if problems:
        print("\nRechte-Check FEHLGESCHLAGEN:")
        for problem in problems:
            print(f"  - {problem}")
        print(
            "\nEs dürfen nur Apps importiert werden, an denen der Autor die "
            "Rechte besitzt oder die Open Source ohne fremdes Urheberrecht sind. "
            "Keine Cracks, Mods, DRM- oder Bezahl-Apps."
        )
        return 1

    print("\nRechte-Check bestanden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
