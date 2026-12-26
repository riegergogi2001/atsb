"""Persistent data folder, and the folder with the box definitions.

Data folder, first match wins:
  1. ATSB_DATA environment variable (or --data-dir);
  2. a folder named "ATSB-Data" next to the executable (portable mode);
  3. the per-user folder (%LOCALAPPDATA%\\ATSB on Windows).

Never the folder of OpenStagebox Manager, from which this program comes: both may be in use on one computer.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

PORTABLE_DIR = "ATSB-Data"
SUBFOLDERS = ("logs", "state", "config", "firmware", "original", "updates")


def executable_dir() -> Path:
    """Folder that holds the distributed executable (the .app itself on macOS counts as the file)."""
    exe = Path(sys.executable if getattr(sys, "frozen", False) else sys.argv[0] or ".").resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent.parent
    return exe.parent


def user_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "ATSB"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/ATSB"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "ATSB"


FLASHER = Path(__file__).resolve().parents[3]         # source tree only
SOURCE = FLASHER.parent


def resource_root() -> Path:
    """Folder that holds `boxes`: inside the packaged program, staged by scripts/prepare_resources.py for a build, or the
    repository itself."""
    if base := getattr(sys, "_MEIPASS", None):
        return Path(base) / "resources"
    return Path(os.environ.get("ATSB_RESOURCES") or SOURCE)


def asset(name: str) -> Path:
    """An icon of the program."""
    return (FLASHER if resource_root() == SOURCE else resource_root()) / "assets" / name


def licence() -> Path:
    """The licence with its Required Notice lines: packed beside the resources, or that of the repository."""
    return Path(getattr(sys, "_MEIPASS", None) or SOURCE) / "LICENSE"


def disclaimer() -> Path:
    """The page whose marked part is the liability text: core/terms.py."""
    return Path(getattr(sys, "_MEIPASS", None) or SOURCE) / "DISCLAIMER.md"


def page_file(name: str) -> Path:
    """A page that the program shows itself, also without a network."""
    return Path(getattr(sys, "_MEIPASS", None) or FLASHER) / "docs" / name


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @classmethod
    def locate(cls, explicit: str | None = None) -> "DataPaths":
        chosen = explicit or os.environ.get("ATSB_DATA")
        portable = executable_dir() / PORTABLE_DIR
        root = Path(chosen) if chosen else portable if portable.is_dir() else user_data_dir()
        return cls(root.resolve()).create()

    def create(self) -> "DataPaths":
        for sub in SUBFOLDERS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        return self

    @property
    def portable(self) -> bool:
        return self.root.name == PORTABLE_DIR

    local_firmware = property(lambda s: s.root / "firmware")       # packages added on this computer
    original_firmware = property(lambda s: s.root / "original")    # copy of the official updater
    updates = property(lambda s: s.root / "updates")               # last feed, and what was downloaded
    logs = property(lambda s: s.root / "logs")
    state = property(lambda s: s.root / "state")
    config = property(lambda s: s.root / "config")
