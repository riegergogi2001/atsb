# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The command `updates`: lists what is new, and downloads firmware. It never touches a stagebox."""
from __future__ import annotations

from . import APP_NAME, __version__
from .core.errors import ManagerError
from .packages.levels import SIMULATED, WORD
from .updates.fetch import Cancel


def add_parser(sub) -> None:
    """Add the command to the parser of cli.py."""
    p = sub.add_parser("updates", help="new versions of the firmwares and of this program")
    p.add_argument("--download", action="store_true", help="also download the new firmware versions")
    p.set_defaults(files=_updates)


def _updates(services, a) -> int:
    updates = services.updates
    if not updates.enabled:
        print("This copy of ATSB Flasher has no update address. Nobody was contacted.")
        return 0
    if services.written_elsewhere():
        raise ManagerError("OPERATION_IN_PROGRESS")
    found = updates.check(Cancel())
    if not found:
        print(f"No updates available. {APP_NAME} {__version__} and all firmware versions are current.")
    if found.program:
        print(f"Program: {APP_NAME} {found.program.version}" + ("" if found.program_file else ", not available for this computer"))
        for note in found.program.notes:
            print(f"  {note}")
    for p in found.firmware:
        print(f"Firmware: {p.label} [{p.id}], {WORD[p.data.get('level', SIMULATED)]}, {p.size} bytes")
    for p in found.later:
        print(f"Firmware: {p.label} [{p.id}], requires {APP_NAME} {p.minimum_manager_version}")
    if a.download and found.firmware:
        count = updates.download_firmware(Cancel())
        updates.adopt()
        print(f"Downloaded: {count}. The command “status” lists them.")
    return 0
