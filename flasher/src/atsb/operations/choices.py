# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The firmwares a stagebox can be changed to, for the cards of the home page.

The list is data: the names a device definition announces (`firmware_choices`), every other firmware package made for
the device, known to the program or local, and the official updates of its revisions. A new firmware needs a package, no code.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..core.errors import ManagerError
from ..core.fsutil import sha256_bytes
from ..devices.base import DetectedDevice, DeviceDefinition, HardwareRevision
from ..flashing.factory import OfficialUpdate
from ..packages.levels import PROVEN, SIMULATED
from ..packages.manifest import version_key
from ..packages.package import Package
from ..packages.registry import Registry
from .base import Operation
from .firmware import InstallFirmware, RestoreFactory, is_downgrade
from .package_maker import recognise


@dataclass(frozen=True)
class Choice:
    """One firmware as offered to the user. `package` is None for the original firmware and for a name without file."""
    name: str
    purpose: str
    device: str                         # device id
    version: str = ""                   # empty: no file known yet
    note: str = ""                      # the one limit to read before the click
    limits: tuple[str, ...] = ()        # all of them, on hover
    ready: bool = False                 # its file is there and intact
    controller: str = ""                # original firmware: controller version it comes with
    problem: str = ""                   # why a file that was there cannot be used
    package: Package | None = None
    payload: str = ""                   # SHA-256 of what would be sent, as far as it is known
    update: OfficialUpdate | None = None    # the original firmware
    needs: OfficialUpdate | None = None     # the official update that has to be on this computer first: its box takes our firmware only with it
    original: Path | None = None        # where the copy of the official update is or will be
    short: str = ""                     # its name in the table, if the program knows a shorter one
    facts: tuple[tuple[str, str], ...] = ()     # what the user asks first
    made_for: str = ""                  # the revisions of the model that it fits, with their FPGA
    fault: str = ""                     # a known fault that a newer version does not have

    @property
    def is_original(self) -> bool:
        return self.update is not None

    @property
    def wanted(self) -> OfficialUpdate | None:
        """The official update that the user has to select for this firmware, if it is one that he selects."""
        return self.update or self.needs

    @property
    def short_hash(self) -> str:
        """Start of the SHA-256 of its file, to tell two builds with the same version apart. Empty for the original one."""
        return self.package.sha256[:8] if self.package else ""

    @property
    def local(self) -> bool:
        return bool(self.package and self.package.local)

    @property
    def shown_version(self) -> str:
        """Version for the user: a firmware added on this computer is always marked."""
        return f"{self.version} (local)" if self.local else self.version

    @property
    def label(self) -> str:
        return f"{self.name} {self.version}".strip()

    def operation(self, services) -> Operation:
        """The same operations as everywhere else, with all their checks."""
        if self.is_original:
            return RestoreFactory(services, self.original)
        if not self.package:
            raise ManagerError("PACKAGE_INVALID", f"no file for {self.name}")
        return InstallFirmware(services, self.package)

    def recorded_version(self, record: dict | None) -> str:
        """Version of this firmware according to the local record, empty if the record names another one. An interrupted
        write leaves no firmware in the box, so it never counts."""
        if not record or record.get("status") in ("writing", "interrupted"):
            return ""
        written, version = record.get("firmware"), record.get("version")
        if self.is_original:
            return self.version if written == self.update.label(self.version) else ""
        return version if version and written in (f"{self.name} {version}", f"{self.short} {version}") else ""

    def is_older(self, record: dict | None) -> bool:
        """A newer version of this firmware was written before: said on the page, because the click accepts it."""
        return bool(self.package and is_downgrade(record, self.package, (self.name, self.short)))

    def updates_controller(self, device: DetectedDevice | None) -> bool:
        """Said on the page, because the click accepts it: the original firmware replaces another controller version."""
        return bool(device and self.controller and device.controller_version != self.controller)

    def level(self, registry: Registry, definition: DeviceDefinition, device: DetectedDevice | None) -> str:
        """Proven or simulated: on the connected `device`, or on any unit of the model while none is connected. The operation
        looks again at the unit that is there."""
        revision = device.revision if device else None
        if self.is_original:
            found = registry.original_proven(definition, self.update.id, revision)
        else:
            found = registry.proven(self.payload, self.device, revision and revision.id, device and device.controller_version)
        return PROVEN if found else SIMULATED

    def refusal(self, registry: Registry, device: DetectedDevice) -> str:
        """Why this firmware cannot be written to the connected stagebox, empty if it can."""
        try:
            if self.is_original:
                if registry.original_for(device).update != self.update.id:
                    raise ManagerError("WRONG_PACKAGE")
            elif self.package:
                registry.require_usable(self.package, device)
            elif not device.supported:
                raise ManagerError(device.problem)
        except ManagerError as e:
            return e.title
        return ""


def versions_for(services, definition: DeviceDefinition) -> list[tuple[Choice, ...]]:
    """Every firmware with all its versions, newest first. In a fixed order: announced names, other packages by name, the
    original firmware last. Packages are read again and the files checked each time, so that the page shows what is there
    now; the operation checks them once more."""
    registry = services.registry
    packages = registry.made_for(definition.id)
    announced = {c["name"]: c["purpose"] for c in definition.firmware_choices}
    family = {id(p): registry.family(definition.id, p.name) for p in packages}
    names = [*announced, *sorted(set(family.values()) - announced.keys())]
    known = {r.original.update: r.original for r in reversed(definition.revisions) if r.original}
    originals = [_original_choice(services, definition, registry.originals[u], known[u]) for u in sorted(known)]
    absent = {c.update.id: c.update for c in originals if not c.ready}
    out = [_package_choices(services, name, announced.get(name, ""), definition, [p for p in packages if family[id(p)] == name], absent)
           for name in names]
    return _without_doubles(out) + [(c,) for c in originals]


def for_revision(firmwares: list[tuple[Choice, ...]], revision: HardwareRevision | None) -> list[tuple[Choice, ...]]:
    """Of the list of `versions_for`, what is made for one revision of the model. None: all of it."""
    if not revision:
        return firmwares

    def made_for_it(c: Choice) -> bool:
        if c.is_original:
            return bool(revision.original) and revision.original.update == c.update.id
        return revision.id in c.package.revisions if c.package else revision.supported
    return [kept for versions in firmwares if (kept := tuple(c for c in versions if made_for_it(c)))]


def first_version(versions: tuple[Choice, ...], registry: Registry, definition: DeviceDefinition, device: DetectedDevice | None) -> Choice:
    """The one to show before the user chose any: the newest proven one, so that nobody gets a Test version without asking for it. The
    newest of all if none is proven, or if it is a file of the user. `versions`: newest first, those that fit."""
    if versions[0].local:
        return versions[0]
    return next((c for c in versions if c.ready and not c.local and c.level(registry, definition, device) == PROVEN), versions[0])


def _without_doubles(firmwares: list[tuple[Choice, ...]]) -> list[tuple[Choice, ...]]:
    """A file added on this computer is left out when the program holds the same firmware, whatever the local one is called."""
    inside = {c.payload for versions in firmwares for c in versions if (c.ready or c.needs) and not c.local}
    kept = [tuple(c for c in versions if not (c.local and c.payload and c.payload in inside)) for versions in firmwares]
    return [versions for versions in kept if versions]


def _made_for(definition: DeviceDefinition, fits) -> str:
    return ", ".join(f"revision {r.id}{f' ({r.fpga})' if r.fpga else ''}" for r in definition.revisions if fits(r))


def _package_choices(services, name: str, purpose: str, definition: DeviceDefinition, packages: list[Package],
                     absent: dict[str, OfficialUpdate]) -> tuple[Choice, ...]:
    """`absent`: the official updates that are not on this computer, by id."""
    if not packages:
        return (Choice(name, purpose, definition.id),)
    found, short = [], next((p.data["short"] for p in packages if not p.local and "short" in p.data), "")
    for p in packages:
        payload, problem = _look_at(services, p)
        needs = next((absent[r.original.update] for r in definition.revisions if r.id in p.revisions and r.original and r.original.update in absent), None) \
            if problem is None and services.backends[p.backend].needs_official else None
        found.append(Choice(name, p.data.get("purpose") or purpose, definition.id, p.version, p.data.get("note") or
                            next(iter(p.limitations), ""), tuple(p.limitations), problem is None and not needs, problem=problem or "", needs=needs,
                            package=p, payload=payload, short=short,
                            facts=tuple(p.data.get("facts", {}).items()), made_for=_made_for(definition, lambda r: r.id in p.revisions),
                            fault="{text}, fixed in {fixed_in}".format(**p.data["fault"]) if "fault" in p.data else ""))
    # The same version known and local: the intact one, then the known one.
    found.sort(key=lambda c: (version_key(c.version), c.ready, not c.local), reverse=True)
    return tuple({c.version: c for c in reversed(found)}[v] for v in dict.fromkeys(c.version for c in found))


def _look_at(services, package: Package) -> tuple[str, str | None]:
    """(SHA-256 of what would be sent, why the file cannot be used). Without its file, the manifest of the program says it."""
    try:
        return sha256_bytes(services.payload(package)), None
    except ManagerError as e:
        there = package.file.exists()                           # never copied here: nothing to warn about
        return "" if there or package.local else package.data.get("payload_sha256", ""), e.title if there else ""


def _original_choice(services, definition: DeviceDefinition, update: OfficialUpdate, known) -> Choice:
    """`known`: what the definition says about this update."""
    file = services.original.path(update.id)
    ready, problem, version, controller = False, "", update.version, ""
    if file.exists():
        try:
            original = services.original.load(update.id)
            version, controller, ready = original.version, original.controller_version, True
        except ManagerError:
            problem = "The saved file was changed"
    return Choice(update.name, update.purpose, definition.id, version, known.note, (known.caution,) if known.caution else (), ready,
                  controller, problem, update=update, original=file,
                  made_for=_made_for(definition, lambda r: r.original and r.original.update == update.id))


def add_file(services, choice: Choice, file: Path) -> None:
    """Take the file the user selected for a firmware. It is checked and copied; nothing is written to a stagebox."""
    if choice.wanted:
        services.original.add(file, choice.wanted.id)
    elif not recognise(services, file, choice):
        raise ManagerError("PACKAGE_INVALID", f"no manifest for {file.suffix}")
