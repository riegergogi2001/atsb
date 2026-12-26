#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Opens a finished package without installing it, and compares it with what the Installer is to do.

    check.py PACKAGE VERSION [--write FILE.json]      the file says version, size and SHA-256, for ATSB Flasher
"""
import hashlib
import json
import plistlib
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

WANTED = {
    "Applications/ATSB VSC.app/Contents/MacOS/ATSB VSC": 0o755,
    "Applications/ATSB VSC.app/Contents/Resources/icon.icns": 0o644,
    "Library/Audio/Plug-Ins/HAL/ATSB VSC.driver/Contents/MacOS/ATSB VSC": 0o755,
    "Library/PrivilegedHelperTools/atsb-aoip": 0o755,
    "Library/LaunchDaemons/com.riegergeri.atsb.aoip.plist": 0o644,
    "Library/Application Support/ATSB AoIP/Remove ATSB VSC.command": 0o755,
    "Library/Application Support/ATSB AoIP/Licences/ATSB VSC.txt": 0o644,
    "Library/Application Support/ATSB AoIP/Licences/Inferno-FPGA-NOTICE.txt": 0o644,
}


def run(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def main():
    package, version = Path(sys.argv[1]), sys.argv[2]
    with tempfile.TemporaryDirectory() as folder:
        opened = Path(folder) / "opened"
        run("pkgutil", "--expand-full", str(package), str(opened))
        parts = opened / "parts.pkg"
        files = parts / "Payload"
        for name, mode in WANTED.items():
            assert (files / name).is_file(), f"{name} is missing"
            assert stat.S_IMODE((files / name).stat().st_mode) == mode, f"{name}: rights"
        for bundle in ("Applications/ATSB VSC.app", "Library/Audio/Plug-Ins/HAL/ATSB VSC.driver"):
            assert plistlib.loads((files / bundle / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"] == version, bundle
        for signed in ("Applications/ATSB VSC.app", "Library/Audio/Plug-Ins/HAL/ATSB VSC.driver", "Library/PrivilegedHelperTools/atsb-aoip"):
            run("codesign", "--verify", "--strict", str(files / signed))
        for program in [n for n in WANTED if "MacOS" in n or n.endswith("atsb-aoip")]:
            assert set(run("lipo", "-archs", str(files / program)).split()) == {"arm64", "x86_64"}, program
            assert b"/Users/" not in (files / program).read_bytes(), f"{program} names a folder of whoever built it"
        info = (parts / "PackageInfo").read_text()
        assert 'auth="root"' in info and "<relocate/>" in info.replace("<relocate></relocate>", "<relocate/>"), "root, and never put elsewhere"
        for script in ("preinstall", "postinstall"):
            assert (parts / "Scripts" / script).stat().st_mode & 0o111
            run("sh", "-n", str(parts / "Scripts" / script))
        run("sh", "-n", str(files / "Library/Application Support/ATSB AoIP/Remove ATSB VSC.command"))
        owners = {line.split("\t")[1] for line in run("lsbom", "-p", "fu", str(parts / "Bom")).splitlines()}
        assert owners == {"0"}, f"everything belongs to root, not {owners}"
    data = package.read_bytes()
    said = {"version": version, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    if "--write" in sys.argv:
        Path(sys.argv[sys.argv.index("--write") + 1]).write_text(json.dumps(said, indent=2) + "\n")
    print("ok  package:", said)


main()
