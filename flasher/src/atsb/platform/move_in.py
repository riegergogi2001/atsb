# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Moves this program into Applications, on a Mac, when the user says so.

Started from the downloads, macOS runs it from a hidden copy that nobody can change: there it cannot replace itself by a newer version. The copy in
Applications can. A copy that is there already is replaced, if it is not newer. The file in the downloads stays: it belongs to the user."""
from __future__ import annotations

import os
import plistlib
import shutil
import tempfile
from pathlib import Path

from ..core.errors import ManagerError
from ..packages.manifest import version_key
from . import self_replace
from .paths import PORTABLE_DIR
from .self_replace import IDENTIFIER, PREFIX, Prepared

NAMES = ("ATSB Flasher.app", "ATSB-Flasher.app")       # the first is the one that is made


def applications() -> Path:
    """The folder of all users, or the one of this user if that must not be changed."""
    everybody = Path("/Applications")
    return everybody if os.access(everybody, os.W_OK) else Path.home() / "Applications"


def _facts(app: Path) -> tuple[str, str]:
    """Identifier and version, empty for what is no program."""
    try:
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        return info["CFBundleIdentifier"], info["CFBundleShortVersionString"]
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
        return "", ""


def wanted(app: Path | None) -> bool:
    """To be offered: it runs from outside of Applications, and not with its data beside it, which somebody chose."""
    if not app or (app.parent / PORTABLE_DIR).is_dir():
        return False
    return not any(folder in app.parents for folder in (Path("/Applications"), Path.home() / "Applications"))


def prepare(app: Path, folder: Path) -> Prepared:
    """A copy of `app` that is ready to take its place in `folder`. Raise ManagerError if it cannot be made, or if a newer one is there."""
    there = next((folder / n for n in NAMES if (folder / n).exists()), None)
    version = _facts(app)[1]
    if there:
        identifier, installed = _facts(there)
        if identifier != IDENTIFIER:
            raise _refused(f"{there.name} is another program")
        try:
            newer = version_key(installed) > version_key(version)
        except ValueError as e:
            raise _refused(str(e)) from e
        if newer:
            raise ManagerError("NOT_MOVED", installed, what=f"Applications already holds the newer version {installed}.",
                               next_steps="Open that one instead, and remove this file.")
    self_replace.sweep(folder)
    room = None
    try:
        folder.mkdir(exist_ok=True)
        room = Path(tempfile.mkdtemp(dir=folder, prefix=PREFIX))
        new = room / NAMES[0]
        self_replace.run("/usr/bin/ditto", str(app), str(new))
        # The user has allowed this program to run and has said that it may move. With the mark of a download on it, macOS would go on hiding it.
        self_replace.run("/usr/bin/xattr", "-dr", "com.apple.quarantine", str(new))
        self_replace.run("/usr/bin/codesign", "--verify", "--deep", "--strict", str(new))
    except (OSError, ManagerError) as e:
        if room:
            shutil.rmtree(room, ignore_errors=True)
        raise _refused(str(e)) from e
    return Prepared(there or folder / NAMES[0], new, room)


def _refused(detail: str) -> ManagerError:
    return ManagerError("NOT_MOVED", detail)
