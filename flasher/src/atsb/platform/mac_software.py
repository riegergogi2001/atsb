# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""ATSB VSC, the sound card for the Mac: the package inside this program, and what is installed.

This program installs nothing itself. It hands the package to the Installer of macOS, which asks for the password."""
from __future__ import annotations

import json
import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_file

PACKAGE, FACTS = "mac/ATSB-VSC.pkg", "mac/ATSB-VSC.json"        # in the resources; the second names version, size and SHA-256
INSTALLED = Path("/Library/Audio/Plug-Ins/HAL/ATSB VSC.driver/Contents/Info.plist")


@dataclass(frozen=True)
class MacPackage:
    """An installer package, and what the file beside it says about it."""
    file: Path
    version: str
    size: int
    sha256: str

    @classmethod
    def read(cls, file: Path) -> "MacPackage":
        d = json.loads(file.with_suffix(".json").read_text("utf-8"))
        return cls(file, str(d["version"]), int(d["size"]), str(d["sha256"]))

    def intact(self) -> bool:
        return self.file.is_file() and self.file.stat().st_size == self.size and sha256_file(self.file) == self.sha256


def packed(resources: Path) -> MacPackage | None:
    """The package inside this program, None in a build without it."""
    try:
        return MacPackage.read(resources / PACKAGE)
    except (OSError, ValueError, KeyError):
        return None


def plist_version(file: Path) -> str | None:
    """The version in an Info.plist, None if it is not there or cannot be read."""
    try:
        return plistlib.loads(file.read_bytes())["CFBundleShortVersionString"]
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
        return None


def open_installer(package: MacPackage) -> None:
    """Show the package in Apple's Installer, named, because another program may be set to open such files."""
    if not package.intact():
        raise ManagerError("RESOURCE_CORRUPTED", str(package.file))
    subprocess.Popen(["/usr/bin/open", "-b", "com.apple.installer", str(package.file)])
