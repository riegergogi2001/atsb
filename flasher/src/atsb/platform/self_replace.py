# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Puts a downloaded ATSB Flasher in the place of the running one, on a Mac.

The new program is unpacked beside the old one and has to pass its own self-test there, on this very computer. Only then, and only after the
old one has ended, a small script changes the two names. If anything of that fails, the old program is where it was and opens again. What the
archive holds was checked against the signed update list before it comes here."""
from __future__ import annotations

import logging
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from ..core.errors import ManagerError

log = logging.getLogger(__name__)
IDENTIFIER = "io.github.riegergogi2001.atsb-flasher"
PREFIX = ".ATSB-Flasher-update-"        # folder beside the program: the same disk, so that a change of names is enough
LEFT_BEHIND = 3600.0                    # seconds
PATIENCE = 180.0                        # for unpacking and for the self-test
OPEN = "/usr/bin/open -n"

# $1: process to wait for, $2: the program or where there is none yet, $3: the new one, $4: the folder of the update, $5: what opens a program
SWAP = """
i=0
while kill -0 "$1" 2>/dev/null; do i=$((i+1)); [ $i -gt 300 ] && exit 3; sleep 0.1; done
if [ -e "$2" ]; then mv "$2" "$4/before.app" || { $5 "$2"; exit 4; }; fi
mv "$3" "$2" || { [ -e "$4/before.app" ] && mv "$4/before.app" "$2" && $5 "$2"; exit 5; }
$5 "$2" || { mv "$2" "$4/refused.app"; [ -e "$4/before.app" ] && mv "$4/before.app" "$2" && $5 "$2"; exit 6; }
rm -rf "$4"
"""


@dataclass(frozen=True)
class Prepared:
    """A new program that works on this computer, ready to take the place of `app`."""
    app: Path
    new: Path
    folder: Path


def running_app() -> Path | None:
    """The .app of this program, None if it runs from the sources or on another system."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return None
    return next((p for p in Path(sys.executable).resolve().parents if p.suffix == ".app"), None)


def possible(app: Path | None) -> bool:
    """It may be replaced: not on a disk image, not in the hidden copy from which macOS runs a program that was never moved out of the
    downloads, and not in a folder of another user."""
    return bool(app) and "AppTranslocation" not in app.parts and os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)


def _failed(detail: str) -> ManagerError:
    return ManagerError("UPDATE_NOT_INSTALLED", detail)


def run(*command: str) -> None:
    """A command of the system. Raise ManagerError unless it says that it worked."""
    try:
        r = subprocess.run(command, capture_output=True, timeout=PATIENCE, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise _failed(f"{command[0]}: {e!r}") from e
    if r.returncode:
        raise _failed(f"{command[0]}: code {r.returncode}, {(r.stderr or r.stdout).decode(errors='replace')[-400:]}")


def prepare(archive: Path, version: str, app: Path) -> Prepared:
    """Unpack the archive beside `app` and try the program in it. Raise ManagerError if it is not `version` of this program or does not work
    here; nothing is left then."""
    sweep(app.parent)
    try:
        folder = Path(tempfile.mkdtemp(dir=app.parent, prefix=PREFIX))
    except OSError as e:
        raise _failed(repr(e)) from e
    try:
        run("/usr/bin/ditto", "-x", "-k", str(archive), str(folder / "new"))
        found = list((folder / "new").glob("*.app"))
        if len(found) != 1:
            raise _failed(f"{len(found)} programs in the archive")
        new = found[0]
        try:
            info = plistlib.loads((new / "Contents/Info.plist").read_bytes())
            said = info["CFBundleIdentifier"], info["CFBundleShortVersionString"]
            program = new / "Contents/MacOS" / info["CFBundleExecutable"]
        except (OSError, ValueError, KeyError, plistlib.InvalidFileException) as e:
            raise _failed(f"Info.plist: {e!r}") from e
        if said != (IDENTIFIER, version):
            raise _failed(f"the archive holds {said}, not version {version}")
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", str(new))
        run(str(program), "--data-dir", str(folder / "trial"), "self-test", "--output", str(folder / "result.json"))
        return Prepared(app, new, folder)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def swap_after(process: int, p: Prepared, opener: str = OPEN) -> subprocess.Popen:
    """Change the two names as soon as `process` has ended, then open the program. Runs on its own: this program may end."""
    log.info("replaces itself: %s", p.app)
    return subprocess.Popen(["/bin/sh", "-c", SWAP, "atsb-update", str(process), str(p.app), str(p.new), str(p.folder), opener],
                            start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd="/")


def sweep(folder: Path) -> None:
    """Remove what an update left behind when the computer was switched off. Only old folders: another window may be updating now."""
    for old in folder.glob(f"{PREFIX}*"):
        try:
            if old.is_dir() and not old.is_symlink() and time.time() - old.stat().st_mtime > LEFT_BEHIND:
                shutil.rmtree(old)
        except OSError as e:
            log.info("%s stays: %s", old.name, e)
