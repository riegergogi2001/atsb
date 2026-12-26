# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""What is new, and how it gets on this computer. The window and the command line use it; nothing here touches a stagebox.

The last accepted feed is kept with its signature, which is checked again at each start: only then do the packages that were downloaded
count like those of the program. A package joins the list in `adopt` and nowhere else, so the caller decides when that may happen."""
from __future__ import annotations

import logging
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from ..core.errors import ManagerError
from ..core.fsutil import sha256_file, write_bytes
from ..flashing.factory import holds_manufacturer_content
from ..operations.package_maker import check_image
from ..packages.manifest import version_key
from ..packages.package import Package
from . import config, ed25519
from .feed import FEED, MAX_FEED, SIGNATURE, Feed, Program, RemoteFile, open_feed, refused
from .fetch import Address, Cancel, sweep

log = logging.getLogger(__name__)
STORED = "feed.signed"              # the signature, then the feed: one file, so that both always belong together
SERIAL = "update_serial"            # setting: of the last accepted feed, also if its copy is lost
Notify = Callable[[int, int], None]     # bytes that are there, bytes of all files


def platform_name() -> str:
    """Name of this kind of computer in the feed."""
    system = {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
    machine = platform.machine().lower()
    return f"{system}-{ {'amd64': 'x64', 'x86_64': 'x64', 'aarch64': 'arm64'}.get(machine, machine) }"


@dataclass(frozen=True)
class Found:
    """What this computer does not have. `program`: a newer ATSB Flasher; its file is None if there is none for this computer.
    `firmware`: packages that can be downloaded. `later`: packages that need a newer ATSB Flasher first."""
    program: Program | None = None
    program_file: RemoteFile | None = None
    firmware: tuple[Package, ...] = ()
    later: tuple[Package, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.program or self.firmware or self.later)

    @property
    def size(self) -> int:
        """Bytes of the firmware."""
        return sum(p.size for p in self.firmware)


def check_package(services, package: Package, data: bytes) -> None:
    """The checks of a write, for every revision that the manifest names, and that no manufacturer owns the image. A signature does not
    replace them: they hold for a download, for a file that is there at the start, and in `scripts/make_feed.py`."""
    if holds_manufacturer_content(data, services.registry.originals.values()):
        raise ManagerError("UPDATE_DAMAGED", f"{package.id}: content of a manufacturer")
    if check_image(services, package.data, data) != package.payload_sha256:
        raise ManagerError("UPDATE_DAMAGED", f"{package.id}: payload_sha256")


class Updates:
    """The last accepted feed, and the files that came with it."""

    def __init__(self, services):
        self.s = services
        self._folder = services.paths.updates
        self._feed: Feed | None = None
        self._program_seen: tuple = ()          # the program file as it was when it was hashed last, and whether it was right
        for folder in (self.firmware_folder, self._folder / "program"):
            sweep(folder)
        self._load_stored()
        self.adopt()

    @property
    def enabled(self) -> bool:
        """There is an address to ask."""
        return bool(config.address())

    @property
    def firmware_folder(self) -> Path:
        """Where the images lie."""
        return self._folder / "firmware"

    # -- the feed ----------------------------------------------------------------------------------

    def _load_stored(self) -> None:
        """The copy of the last feed. A damaged, foreign or older one counts for nothing: an old copy could bring back a
        firmware that was withdrawn."""
        try:
            data = (self._folder / STORED).read_bytes()
        except OSError:
            return
        try:
            feed = open_feed(data[ed25519.SIGNATURE_SIZE:], data[:ed25519.SIGNATURE_SIZE], config.public_key())
            if feed.serial < (last := self._last_serial()):
                raise refused(f"serial {feed.serial}, last {last}")
            self._feed = feed
        except ManagerError as e:
            log.warning("stored update list ignored: %s", e)

    def _last_serial(self) -> int:
        """No list with a lower number is accepted any more."""
        kept = self.s.state.setting(SERIAL, 0)
        return max(config.MIN_SERIAL, kept if type(kept) is int else 0, self._feed.serial if self._feed else 0)

    def check(self, cancel: Cancel) -> Found:
        """Ask the server. Raise ManagerError if it cannot be reached or its feed is not accepted; the last one then stays."""
        address = Address(config.address())
        signature = address.read(SIGNATURE, ed25519.SIGNATURE_SIZE, cancel)
        raw = address.read(FEED, MAX_FEED, cancel)
        feed = open_feed(raw, signature, config.public_key())
        last = self._last_serial()
        if feed.serial < last or feed.serial == last and self._feed and feed != self._feed:
            raise refused(f"serial {feed.serial}, last {last}", "The server offers an older or a changed update list. It was not used.")
        cancel.check()
        try:
            write_bytes(self._folder / STORED, signature + raw)
            self.s.state.set_setting(SERIAL, feed.serial)
        except OSError as e:
            raise ManagerError("UPDATE_NOT_SAVED", repr(e), what=f"The update list could not be saved: {e.strerror or e}.") from e
        self._feed = feed
        log.info("update list %d accepted", feed.serial)
        return self.found()

    @property
    def required(self) -> Program | None:
        """A newer ATSB Flasher for this computer. In this early stage every version mends something, so an older program writes no
        firmware of ours any more. None as long as no accepted feed names one: without a network the program works as before."""
        program = self._newer_program()
        return program if program and platform_name() in program.files else None

    def _newer_program(self) -> Program | None:
        program = self._feed.program if self._feed else None
        return program if program and version_key(program.version) > version_key(__version__) else None

    def found(self) -> Found:
        """By the last accepted feed, without asking anybody."""
        if not self._feed:
            return Found()
        program = self._newer_program()
        # One that was taken and has lost its file is offered again, but not with other content while the program runs.
        taken = {(p.id, p.sha256) for p in self.s.registry.firmware if p.downloaded}
        missing = [p for p in self._packages() if ((p.id, p.sha256) in taken or not self.s.registry.refuses(p)) and not self._there(p)]
        fits = [version_key(p.minimum_manager_version) <= version_key(__version__) for p in missing]
        return Found(program, program.files.get(platform_name()) if program else None,
                     tuple(p for p, ok in zip(missing, fits, strict=True) if ok), tuple(p for p, ok in zip(missing, fits, strict=True) if not ok))

    def _packages(self) -> list[Package]:
        return [Package(manifest, self.firmware_folder, downloaded=True) for _, manifest in self._feed.firmware] if self._feed else []

    def _there(self, package: Package) -> bool:
        """Its image is here, and as good as one that was just downloaded, however it came into the folder."""
        try:
            check_package(self.s, package, package.read())
            return True
        except ManagerError:
            return False

    # -- files -------------------------------------------------------------------------------------

    def download_firmware(self, cancel: Cancel, notify: Notify = lambda done, total: None) -> int:
        """Every package that `found` lists. Returns how many are there now. What came before an error stays, and is not asked for
        again. Nothing joins the list of firmwares yet: `adopt`."""
        found = self.found()
        address, before = Address(config.address()), 0
        for p in found.firmware:
            notify(before, found.size)
            address.save(RemoteFile(p.path, p.size, p.sha256), self.firmware_folder, cancel,
                         lambda done, before=before: notify(before + done, found.size), lambda path, p=p: check_package(self.s, p, path.read_bytes()))
            before += p.size
        notify(before, found.size)
        return len(found.firmware)

    def ready(self) -> list[Package]:
        """What `adopt` would take now."""
        return [p for p in self._packages() if self._there(p) and not self.s.registry.refuses(p)]

    def adopt(self) -> list[Package]:
        """Add the packages whose image is here to the firmwares of the program. Returns the new ones. It only adds: what a newer feed
        leaves out or describes in another way changes at the next start, never under the hand of the user."""
        return self.s.registry.adopt(self.ready())

    def program_path(self, file: RemoteFile) -> Path:
        """Where a downloaded ATSB Flasher lies."""
        return self._folder / "program" / file.name

    def have_program(self, file: RemoteFile) -> bool:
        """It is there and right. The page asks at every change, so a large file is hashed again only if it is another one."""
        path = self.program_path(file)
        try:
            found = path.stat()
            seen = (file, found.st_size, found.st_mtime_ns)
            if self._program_seen[:3] != seen:
                self._program_seen = (*seen, found.st_size == file.size and sha256_file(path) == file.sha256)
            return self._program_seen[3]
        except OSError:
            return False

    def download_program(self, cancel: Cancel, notify: Notify = lambda done, total: None) -> Path:
        """The newest ATSB Flasher for this computer, checked. It is only kept: the user replaces the program."""
        file = self.found().program_file
        if not file:
            raise ManagerError("UPDATE_UNREACHABLE", platform_name(), what="There is no newer ATSB Flasher for this computer.")
        if self.have_program(file):
            return self.program_path(file)
        folder = self.program_path(file).parent
        path = Address(config.address()).save(file, folder, cancel, lambda done: notify(done, file.size))
        for old in folder.iterdir():            # large, and of no use any more
            if old != path and not old.name.startswith("."):
                try:
                    old.unlink()
                except OSError as e:            # it may be open: the new one is there all the same
                    log.info("%s stays: %s", old.name, e)
        return path
