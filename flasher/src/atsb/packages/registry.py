"""Registry of the boxes and their firmware: the definitions and manifests of `boxes/`, the known official updates, and the
firmware added locally. It also says what is proven.

Packages are selected here from the detected hardware; the user interface never handles a path.
"""
from __future__ import annotations

import json
import logging
import unicodedata
from pathlib import Path

from .. import __version__
from ..core.errors import ManagerError
from ..core.fsutil import tree_hashes
from ..devices.base import DetectedDevice, DeviceDefinition, HardwareRevision, OriginalFirmware
from ..devices.front import load_front
from ..devices.schema import validate_box
from ..flashing.factory import OfficialUpdate, holds_manufacturer_content
from ..platform.paths import SOURCE
from .levels import KNOWN, PLANNED, PROVEN, SIMULATED
from .local import LocalPackages, Owners
from .manifest import ManifestError, same_content, validate_manifest, version_key
from .package import Package
from .withdrawn import why_withdrawn

INDEX = "resource-index.json"
log = logging.getLogger(__name__)


def _plain(name: str) -> str:
    """Names that look the same are the same: width, capitals and spaces do not count."""
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


class Registry:
    def __init__(self, root: Path, local: LocalPackages | None = None):
        self.root, self.local = root, local
        try:
            self.devices = [self._box(p) for p in sorted(root.glob("boxes/*/box.json"))]
            self.fronts = {d.id: load_front(root / "boxes" / d.id / "front.json") for d in self.devices}
            self.originals = {p.stem: self._update(p) for p in sorted(root.glob("boxes/originals/*.json"))}
            self.firmware = [self._manifest(p) for p in sorted(root.glob("boxes/*/*/*.json"))]
            self._owners = Owners()
            boxes = {d.id: d for d in self.devices}
            for p in self.firmware:
                box = boxes.get(p.device)
                # A revision that the box does not have is refused later, by name.
                if not box or {r.backend for r in box.revisions if r.id in p.revisions} not in (set(), {p.backend}):
                    raise ManifestError(f"{p.id}: unknown box, or another backend than that of {p.device}")
                if owner := self._owners.other(p):
                    raise ManifestError(f"{p.id}: this image is already pinned for {owner}")
            for d in self.devices:
                for r in d.revisions:
                    if r.original and r.original.update not in self.originals:
                        raise ValueError(f"{d.id}: unknown official update {r.original.update!r}")
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ManagerError("RESOURCE_CORRUPTED", repr(e)) from e

    @staticmethod
    def _box(path: Path) -> DeviceDefinition:
        d = json.loads(path.read_text("utf-8"))
        validate_box(d, path.parent.name)
        return DeviceDefinition.from_dict(d)

    def _update(self, path: Path) -> OfficialUpdate:
        targets = frozenset((d.id, r.id) for d in self.devices for r in d.revisions
                            if r.original and r.original.update == path.stem)
        return OfficialUpdate.from_dict(path.stem, json.loads(path.read_text("utf-8")), targets)

    @staticmethod
    def _manifest(path: Path) -> Package:
        d = json.loads(path.read_text("utf-8"))
        validate_manifest(d, path.name)
        return Package(d, path.parent)

    def refuses(self, package: Package) -> str:
        """Why a package of a signed feed is not taken, empty if it may be. An update brings firmware for the boxes that the program
        knows, by the rules of its own manifests, which always win: over the same id or image, whose level only they say, over the same version with other content,
        and over an older version, which the release of this program has replaced."""
        box = next((d for d in self.devices if d.id == package.device), None)
        if not box or package.backend != box.backend_of(package.revisions) or not {r.id for r in box.supported_revisions}.issuperset(package.revisions) or \
                not package.revisions:
            return "a box, revision or protocol that this program does not know"
        if any(p.id == package.id or same_content(p.data, package.data) for p in self.firmware):
            return "known already"
        if self.reserved_name(package.name) or self.reserved_name(package.data.get("short", package.name)) or self._takes_a_name(box, package):
            return "its name belongs to another firmware"
        same = [p for p in self.firmware if p.device == package.device and set(p.revisions) & set(package.revisions)
                and self.family(p.device, p.name) == self.family(p.device, package.name)]
        if any(p.version == package.version for p in same):
            return "its version is known already"
        # Only those inside: a list may bring several versions of its own, in any order.
        if any(version_key(p.version) > version_key(package.version) for p in same if not p.downloaded):
            return "older than the one inside this program"
        return "its image is known for another box" if self._owners.copy().other(package) else ""

    def reserved_name(self, name: str) -> bool:
        """No package may have this name: that of an official update, or one with characters that cannot be seen."""
        return not name.isprintable() or _plain(name) in {_plain(u.name) for u in self.originals.values()}

    def _takes_a_name(self, box: DeviceDefinition, package: Package) -> bool:
        """`package` would appear in the row of another firmware of `box`. A new version of a known firmware has exactly its name, and a
        short name that this firmware has."""
        known = [p for p in self.firmware if p.device == box.id]
        own = [p for p in known if p.name == package.name]
        if own and package.data.get("short") not in {p.data.get("short") for p in own}:
            return True
        others = {_plain(n) for p in known if p.name != package.name for n in (p.name, p.data.get("short", p.name))}
        others |= {_plain(c["name"]) for c in box.firmware_choices if c["name"] != package.name}
        return bool(others & {_plain(package.name), _plain(package.data.get("short", package.name))})

    def adopt(self, packages: list[Package]) -> list[Package]:
        """Let packages of a signed feed count like those of the program. Returns the ones that were taken. The lists are replaced,
        not changed: another thread may be reading them."""
        taken = []
        for p in packages:
            if reason := self.refuses(p):
                log.info("update %s not taken: %s", p.id, reason)
                continue
            owners = self._owners.copy()
            owners.other(p)
            self._owners, self.firmware = owners, [*self.firmware, p]
            taken.append(p)
        return taken

    def verify_index(self) -> dict[str, str]:
        """Compare every embedded file with the index made at build time. {path: problem}."""
        if self.root == SOURCE:                 # the repository has no index: Git knows what was changed
            return {}
        try:
            expected = json.loads((self.root / INDEX).read_text("utf-8"))["files"]
        except (OSError, ValueError, KeyError) as e:
            return {INDEX: repr(e)}
        actual = {k: v for k, v in tree_hashes(self.root).items() if k != INDEX and not k.endswith(".DS_Store")}
        bad = {k: "missing" if k not in actual else "modified"
               for k, v in expected.items() if actual.get(k) != v}
        return bad | {k: "unexpected" for k in actual.keys() - expected.keys()}

    def local_firmware(self) -> tuple[list[Package], dict[str, str]]:
        """Packages added on this computer, and the manifests that were refused with the reason."""
        return self.local.read(self._owners) if self.local else ([], {})

    def unwanted(self, payload: bytes) -> str:
        """Why an image may be in no package at all, in words for the user, empty if it may. Asked from the content before every write of
        a package and wherever one is taken in, because a manifest in the data folder can claim anything. Boxes share their FPGA: an
        original firmware as a package could go to a box that it is not for."""
        if holds_manufacturer_content(payload, self.originals.values()):
            return "This is an original firmware of the manufacturer. Choose the original firmware on the page of its stagebox, and select the official update there."
        return why_withdrawn(payload)

    def other_owner(self, package: Package, payload_sha256: str) -> str | None:
        """The other box that the image of `package` is known for, None if there is none. `payload_sha256`: worked out from the
        file itself, because a manifest can leave it out or name another one."""
        owners = self._owners.copy()
        for p in self.local_firmware()[0]:
            owners.other(p)
        return owners.other(Package(package.data | {"payload_sha256": payload_sha256}, package.root))

    def made_for(self, device_id: str) -> list[Package]:
        """Every firmware for a model, those of the program first."""
        return [p for p in self.firmware + self.local_firmware()[0] if p.device == device_id]

    def family(self, device_id: str, name: str) -> str:
        """The name under which the program knows a firmware. A package that somebody made earlier may carry only its short name:
        “AoIP” and “ATSB for AoIP” are one firmware of one box, with one row and one line of versions."""
        return next((p.name for p in self.firmware if p.device == device_id and p.data.get("short") == name), name)

    def names(self, device_id: str, name: str) -> tuple[str, ...]:
        """Every name of the same firmware."""
        known = self.family(device_id, name)
        return known, *{p.data["short"] for p in self.firmware if p.device == device_id and p.name == known and "short" in p.data}

    def firmware_for(self, device: DetectedDevice) -> Package:
        """Newest proven package of the main firmware of this model and revision, the newest of all if none is proven; one whose image is there before the others. Anything
        else is only written when it is chosen by its id: neither another firmware nor a file from elsewhere that has the name
        of the main one may replace it because its number is higher. So a local package counts only if the program knows no
        version of the main firmware, or if it holds the image of one."""
        self._require_known(device)
        made = [p for p in self.made_for(device.definition.id) if device.revision.id in p.revisions]
        main = next((c["name"] for c in device.definition.firmware_choices), None)
        made = [p for p in made if p.name == main] or [p for p in made if not p.local]
        own = [p for p in made if not p.local]
        made = [p for p in made if not p.local or any(same_content(p.data, o.data) for o in own)] if own else made
        if not made:                        # said before the controller version: updating it would lead nowhere
            raise ManagerError("NO_FIRMWARE", f"{device.definition.id} rev {device.revision.id}")
        if len(names := sorted({p.name for p in made})) > 1:
            raise ManagerError("NO_FIRMWARE", what=f"Several firmwares are known for this stagebox: {', '.join(names)}.",
                               next_steps="Say which one: the command “status” lists their ids.")
        if device.problem:
            raise ManagerError(device.problem, f"{device.raw.product!r} pid {device.raw.pid:04x}")
        usable = [p for p in made if self._fits(p, device)]
        if not usable:
            raise ManagerError("WRONG_PACKAGE", f"no package for {device.definition.id} rev {device.revision.id}")
        return max(usable, key=lambda p: (p.file.is_file(), self.proven(p.payload_sha256, device.definition.id, device.revision.id, device.controller_version),
                                         version_key(p.version)))

    def require_usable(self, package: Package, device: DetectedDevice) -> None:
        """Raise ManagerError unless this package may be written to this stagebox."""
        self._require_known(device)
        if (device.definition.id, device.revision.id) not in package.targets:
            raise ManagerError("WRONG_PACKAGE", f"{package.id}, connected: {device.definition.id} rev {device.revision.id}")
        if device.problem:
            raise ManagerError(device.problem, f"{device.raw.product!r} pid {device.raw.pid:04x}")
        if not self._fits(package, device):
            raise ManagerError("WRONG_PACKAGE", f"{package.id}: backend, program or controller version")

    @staticmethod
    def _fits(package: Package, device: DetectedDevice) -> bool:
        controllers = package.data.get("controller_versions")
        return (package.backend == device.revision.backend
                and version_key(package.minimum_manager_version) <= version_key(__version__)
                and (controllers is None or device.controller_version in controllers))

    @staticmethod
    def _require_known(device: DetectedDevice) -> None:
        """An outdated controller is not an obstacle here: restoring the original firmware updates it."""
        if device.problem not in (None, "CONTROLLER_OUTDATED"):
            raise ManagerError(device.problem, f"{device.raw.product!r} pid {device.raw.pid:04x}")

    def original_for(self, device: DetectedDevice) -> OriginalFirmware:
        """What is known about the original firmware on this model and revision."""
        self._require_known(device)
        if not device.revision.original:
            raise ManagerError("FACTORY_UNAVAILABLE", f"{device.definition.id} rev {device.revision.id}")
        return device.revision.original

    # -- levels of support -------------------------------------------------------------------------

    def proven(self, payload_sha256: str, device_id: str, revision: str | None = None,
               controller: str | None = None) -> bool:
        """This very payload ran on a real unit like this one. Only a manifest of the program or of a
        signed feed can say so, never a local one.
        Without `revision` and `controller`: on any unit of the model, for the time before one is connected."""
        return any(p.device == device_id and p.data.get("level") == PROVEN and p.data.get("payload_sha256") == payload_sha256
                   and (revision is None or revision in p.revisions)
                   and (controller is None or controller in p.data.get("controller_versions", ()))
                   for p in self.firmware)

    @staticmethod
    def original_proven(definition: DeviceDefinition, update_id: str, revision: HardwareRevision | None = None) -> bool:
        """The same for an official update."""
        return any(r.original and r.original.update == update_id and r.original.level == PROVEN
                   for r in ([revision] if revision else definition.supported_revisions))

    def level(self, definition: DeviceDefinition) -> str:
        """The best level of the firmwares that the program knows for a box. A box that is not enabled is one that we want to support later."""
        if not definition.enabled:
            return PLANNED
        found = {p.data.get("level", SIMULATED) for p in self.firmware if p.device == definition.id
                 and {r.id for r in definition.supported_revisions} & set(p.revisions)}
        return next((x for x in (PROVEN, SIMULATED) if x in found), KNOWN)
