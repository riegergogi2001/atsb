"""Everything the operations need, gathered in one place so that tests can replace each part."""
from __future__ import annotations

import logging
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

from ..core.errors import ManagerError
from ..core.state import State
from ..core.terms import load_terms
from ..devices.base import DetectedDevice, identify
from ..flashing import backends as usb_protocols
from ..flashing.factory_store import OriginalFiles
from ..packages.local import LocalPackages
from ..packages.package import Package
from ..packages.registry import Registry
from ..platform import system
from ..platform.paths import DataPaths, disclaimer, resource_root
from ..updates.updater import Updates

log = logging.getLogger(__name__)
TERMS = "accepted_terms"      # setting: version of the liability text that was accepted


class Services:
    def __init__(self, paths: DataPaths, registry: Registry | None = None, backends=None,
                 lock_file: Path | None = None):
        self.paths = paths
        self.registry = registry or Registry(resource_root(), LocalPackages(paths.local_firmware))
        self.original = OriginalFiles(paths.original_firmware, self.registry.originals)
        if backends is None:
            used = {d.backend for d in self.registry.devices}         # a protocol of no box is not even opened
            backends = [b(self.usb_ids(b.id)) for b in usb_protocols.BACKENDS if b.id in used]
        self.backends = {b.id: b for b in backends}
        if missing := [d.id for d in self.registry.devices if d.backend and d.backend not in self.backends]:
            raise ManagerError("RESOURCE_CORRUPTED", f"no backend for {', '.join(missing)}")
        self.state = State(paths.state)
        # The name that OpenStagebox Manager uses, on purpose: of the two programs, only one writes at a time.
        self._lock_file = lock_file or Path(tempfile.gettempdir()) / "openstagebox-manager.lock"
        self.terms = load_terms(disclaimer())
        self._accepted_now = False
        self.updates = Updates(self)
        self._plugged: dict[tuple[int, int], set[bytes]] = {}       # paths of the units without a serial number, at the last scan
        self._connection: dict[tuple[int, int], int] = {}
        self._plugged_guard = threading.Lock()
        self.selected_key: str | None = None      # unit chosen by the user when several are connected

    def usb_ids(self, backend_id: str) -> frozenset[tuple[int, int]]:
        """The (vendor, product) pairs of the boxes that are programmed with this backend."""
        return frozenset((d.usb_vid, r.usb_pid) for d in self.registry.devices if d.backend == backend_id for r in d.revisions)

    @property
    def terms_accepted(self) -> bool:
        return self._accepted_now or self.state.setting(TERMS) == self.terms.version

    def accept_terms(self, version: str, remember=True) -> None:
        """`version` names the text that was read: another one is refused. `remember`: also for the next start; a script accepts
        for its own run only."""
        if version != self.terms.version:
            raise ManagerError("TERMS_NOT_ACCEPTED", f"{version!r}, current: {self.terms.version}",
                               what="Another version of the disclaimer was accepted.")
        self._accepted_now = True
        log.info("disclaimer accepted, version %s", version)
        if remember:
            self.state.set_setting(TERMS, version)

    def lock(self):
        return system.exclusive_lock(self._lock_file)

    def written_elsewhere(self) -> bool:
        """Another window, or OpenStagebox Manager, is writing now."""
        try:
            with self.lock():
                return False
        except ManagerError:
            return True
        except OSError:             # no lock file possible: a write will say so, the scan goes on
            return False

    keep_awake = staticmethod(system.keep_awake)

    def scan(self) -> list[DetectedDevice]:
        """Read-only. Every unit in update mode, supported or not."""
        raws = [raw for backend in self.backends.values() for raw in backend.scan()]
        connection = self._connections(raws)
        out = [replace(identify(raw, self.registry.devices), connection=connection.get((raw.vid, raw.pid), 0)) for raw in raws]
        return sorted(out, key=lambda d: (d.name, d.key))

    def _connections(self, raws) -> dict[tuple[int, int], int]:
        """How many times a unit without a serial number was plugged in, by its USB ids. The system gives a unit that comes back another
        path, or it was missing in between; either way it may be another unit."""
        with self._plugged_guard:               # the window and an operation look at the same time
            now: dict[tuple[int, int], set[bytes]] = {}
            for raw in raws:
                if not raw.serial:
                    now.setdefault((raw.vid, raw.pid), set()).add(raw.path)
            for ids, paths in now.items():
                if not paths <= self._plugged.get(ids, set()):
                    self._connection[ids] = self._connection.get(ids, 0) + 1
            self._plugged = now
            return dict(self._connection)

    def device(self) -> DetectedDevice:
        """The unit to work on: the only one connected, or the one the user selected."""
        found = self.scan()
        if not found:
            raise ManagerError("NO_DEVICE")
        chosen = [d for d in found if d.key == self.selected_key] if self.selected_key else found
        if not chosen:
            raise ManagerError("NO_DEVICE", "the selected unit is no longer connected",
                               what="The selected stagebox is no longer connected.")
        if len(chosen) > 1:
            raise ManagerError("MULTIPLE_DEVICES", ", ".join(f"{d.name} {d.key}" for d in found))
        return chosen[0]

    def backend(self, device: DetectedDevice):
        return self.backends[device.definition.backend]

    def payload(self, package: Package) -> bytes:
        """What is sent of a package, from its verified file. Raise ManagerError if it is damaged or no image."""
        backend = self.backends.get(package.backend)
        if not backend or package.format != backend.image_format:
            raise ManagerError("WRONG_PACKAGE", f"{package.id}: {package.backend}, {package.format}")
        try:
            return backend.payload(package.read())
        except ValueError as e:
            raise ManagerError("PACKAGE_INVALID", str(e)) from e
