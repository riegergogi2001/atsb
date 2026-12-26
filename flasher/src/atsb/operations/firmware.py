"""Stagebox operations: install a firmware, restore the original one."""
from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from ..core.errors import NOTHING_CHANGED, ManagerError
from ..core.fsutil import sha256_bytes
from ..flashing import factory
from ..flashing.base import Image
from ..packages.levels import PROVEN, SIMULATED, WORD
from ..packages.manifest import version_key
from ..packages.package import Package
from .base import Acknowledgement, Component, Job, Operation, Outcome, Plan, Result

log = logging.getLogger(__name__)

SAFE_AUDIO = Acknowledgement(
    "audio-safe",
    "Unplug all XLRs.")
POWER = Acknowledgement(
    "keep-power", "Keep power and USB connected.")

# Ids of the statements that only some writes ask for: a firmware without a proven run, and an older version than the last one.
UNPROVEN, DOWNGRADE = "unproven", "downgrade"


def unproven(device, original: bool = False) -> Acknowledgement:
    """The extra confirmation of a firmware that is not proven on this model, revision and controller. That the way back is not tried either
    is said for every box of which the opposite is not known. `original`: it is the firmware of the manufacturer, and only the way it gets into the
    box is not proven."""
    risk = "Flashing is always a risk: in the worst case the stagebox no longer works. No warranty, at your own risk."
    if original:
        return Acknowledgement(UNPROVEN, f"Writing the original firmware is not proven on a {device.name} of this type. It may not start. {risk}")
    known = device.revision.original
    back = "" if known and known.after_atsb else "Nobody has reported yet that the original firmware came back after an ATSB firmware on this model. "
    return Acknowledgement(UNPROVEN, f"This firmware is not proven on a {device.name} of this type: it is a test version. It may not start, and "
                                     f"outputs may jump to full level. {back}{risk}")


def retry_steps(error: ManagerError, definition) -> list[str]:
    """What to do after a failed write. The way back into the update mode is a matter of the model."""
    if error.modified == NOTHING_CHANGED:
        return [error.next_steps]
    if definition.interrupted:
        return [definition.interrupted, *definition.update_mode]
    return [f"{definition.recovery} {error.next_steps}".strip(), *definition.update_mode]


def device_summary(plan: Plan, device, state) -> None:
    plan.summary += [("Stagebox", device.name), ("Hardware", device.revision.name), ("Serial", device.shown_serial),
                     ("Controller firmware", f"{device.definition.manufacturer} {device.controller_version}"
                      if device.controller_version else "Not reported by the stagebox")]
    record = state.device(device.key, device.definition.id)
    plan.summary.append(("Last written from this computer", describe_record(record)))


def describe_record(record: dict | None) -> str:
    if not record:
        return "Nothing yet"
    status = {"writing": "programming was interrupted", "interrupted": "programming was interrupted",
              "written": "start-up not confirmed", "confirmed": "start-up confirmed",
              "startup_failed": "reported as not starting"}.get(record.get("status"), "")
    return f"{record.get('firmware', 'Unknown')} ({record.get('date', '')[:10]}, {status})"


def is_unfinished(record: dict | None) -> bool:
    """The last write to this stagebox broke off. It may always be completed, also by a program that has to be updated: the box holds no
    whole firmware until then."""
    return (record or {}).get("status") in ("writing", "interrupted")


def is_downgrade(record: dict | None, package: Package, names: tuple[str, ...] = ()) -> bool:
    """A newer version of the same firmware was written before. Versions of two different firmwares do not compare. `names`: under
    which the same firmware was written too, see Registry.names."""
    version = (record or {}).get("version")
    if not version:
        return False
    try:
        if version_key(version) <= version_key(package.version):
            return False
    except ValueError:          # kept by an earlier program that took other spellings: it cannot be compared, so it is asked
        pass
    written = record.get("firmware") or ""
    return written in [f"{name} {version}" for name in (package.name, *names)] or not written.endswith(f" {version}")


def program(op: Operation, job: Job, device, image: Image, label: str, version: str | None) -> Component:
    """Send an image to the device and keep the local record truthful at every moment."""
    s = op.s
    job.step("Checking the stagebox again")
    current = s.device()
    if not current.same_unit(device):
        raise ManagerError("NO_DEVICE", f"expected {device.raw}, found {current.raw}",
                           what="The connected stagebox is not the one that was checked.")
    image.require_target(device)         # last gate, whatever selected the image and whatever the backend accepts
    backend = s.backend(device)
    backend.validate(device, image)
    job.step("Starting", critical=True)
    before = s.state.device(device.key)
    s.state.set_device(device.key, model=device.definition.id, firmware=label, version=version, status="writing")
    try:
        report = backend.program(device, image, lambda done, total, what: job.step(what, done, total, critical=True))
    except ManagerError as e:
        if e.modified == NOTHING_CHANGED:      # refused before the first block: the earlier firmware is still there
            s.state.restore_device(device.key, before)
        else:
            s.state.set_device(device.key, status="interrupted")
        return Component("Stagebox firmware", Outcome.FAILED, e.what, e)
    s.state.set_device(device.key, status="written", detail=report.detail)
    if report.read_back:
        return Component("Stagebox firmware", Outcome.VERIFIED, f"{label} written and read back.")
    return Component("Stagebox firmware", Outcome.VERIFIED,
                     f"{label} written: the stagebox confirmed all {report.blocks} blocks.")


def add_level(plan: Plan, device, proven: bool, original: bool = False) -> None:
    """Level of support in the summary, and the extra statement for a firmware that is not proven. `original`: that of the manufacturer."""
    plan.summary.append(("Level", WORD[PROVEN if proven else SIMULATED]))
    if not proven:
        plan.acknowledgements.append(unproven(device, original))


class InstallFirmware(Operation):
    id = "install-firmware"
    title = "Install firmware"

    def __init__(self, services, package: Package | None = None):
        """`package`: the firmware the user chose. Without it, the main firmware of the connected model."""
        super().__init__(services)
        self.chosen = package

    def _prepare(self, plan: Plan) -> None:
        self.device = self.package = self.image = None
        if self.chosen:                      # its file is checked even when no stagebox is connected yet
            try:
                self.chosen.verify()
            except ManagerError as e:
                return plan.block("Firmware package", e)
        try:
            self.device = self.s.device()
            plan.ok("Stagebox detected", f"{self.device.name}, {self.device.shown_serial}")
        except ManagerError as e:
            return plan.block("Stagebox detected", e)
        if self.s.updates.required and not is_unfinished(self.s.state.device(self.device.key, self.device.definition and self.device.definition.id)):
            return plan.block("ATSB Flasher", ManagerError("PROGRAM_OUTDATED"))
        try:
            if self.chosen:
                self.s.registry.require_usable(self.chosen, self.device)
            self.package = self.chosen or self.s.registry.firmware_for(self.device)
            plan.ok("Model and hardware revision", f"{self.device.name}, {self.device.revision.name}")
        except ManagerError as e:
            return plan.block("Model and hardware revision", e)
        if self.device.controller_version:
            plan.ok("Controller firmware", f"Version {self.device.controller_version}")
        try:
            payload = self.s.payload(self.package)
            digest = sha256_bytes(payload)
            plan.ok("Firmware integrity", f"SHA-256 {self.package.sha256[:16]}…")
            if owner := self.s.registry.other_owner(self.package, digest):
                raise ManagerError("WRONG_PACKAGE", f"{self.package.id}: its image is known for {owner}",
                                   what=f"The image of this package is known for {owner}, whatever its manifest says.")
            backend, original = self.s.backend(self.device), self.device.revision.original
            official = self.s.original.controller(original.update) if backend.needs_official and original else None
            if backend.needs_official and not official:         # a definition without the way back
                raise ManagerError("ORIGINAL_NEEDED")
            self.image = Image(payload, self.package.targets, official=official)
            backend.validate(self.device, self.image)
            plan.ok("Firmware matches the stagebox", self.package.shown_label)
        except ManagerError as e:
            return plan.block("Firmware package", e)
        plan.warn("Backup", "Restoring the original firmware requires the official manufacturer update." if self.device.revision.original else
                  "There is no known way to restore the original firmware.")
        device_summary(plan, self.device, self.s.state)
        plan.summary += [("To write", self.package.shown_label),
                         ("Limits", "\n".join(self.package.limitations))]
        plan.acknowledgements += [SAFE_AUDIO, POWER]
        d = self.device
        add_level(plan, d, self.s.registry.proven(digest, d.definition.id, d.revision.id, d.controller_version))
        record = self.s.state.device(d.key, d.definition.id)
        if is_downgrade(record, self.package, self.s.registry.names(d.definition.id, self.package.name)):
            plan.warn("Version", f"Version {record['version']} was written before. This is a downgrade.")
            plan.acknowledgements.append(Acknowledgement(
                DOWNGRADE, f"Replace version {record['version']} with the older {self.package.version}."))

    def _run(self, job: Job) -> Result:
        c = self.execute(job)
        if c.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.FAILED, "The firmware was not installed", [c],
                          retry_steps(c.error, self.device.definition), retry=self.id)
        box = self.device.definition
        return Result(self.id, c.outcome, "Firmware written. Check that the stagebox starts", [c],
                      [*box.after_write, *box.startup_checks], device_key=self.device.key)

    def execute(self, job: Job) -> Component:
        return program(self, job, self.device, self.image, self.package.label, self.package.version)


class RestoreFactory(Operation):
    id = "restore-factory"
    title = "Restore the original firmware"

    def __init__(self, services, file: Path | None = None):
        super().__init__(services)
        self.file = file

    def _prepare(self, plan: Plan) -> None:
        self.device = self.firmware = self.image = None
        try:
            if not self.file:
                raise ManagerError("FACTORY_FILE_INVALID", "no file", what="No factory firmware file was selected.")
            self.firmware = factory.load(Path(self.file), self.s.registry.originals.values())
            plan.ok("Factory firmware file", f"Official {self.firmware.update.manufacturer} {self.firmware.version}")
        except ManagerError as e:
            plan.block("Factory firmware file", e)
        try:
            self.device = d = self.s.device()
            plan.ok("Stagebox detected", f"{d.name}, {d.shown_serial}")
        except ManagerError as e:
            return plan.block("Stagebox detected", e)
        try:
            tried = self.s.registry.original_for(d)
        except ManagerError as e:
            return plan.block("Model and hardware revision", e)
        plan.ok("Model and hardware revision", f"{d.name}, {d.revision.name}")
        if not self.firmware:
            return
        fw = self.firmware
        update_controller = fw.image.controller is not None and d.controller_version != fw.controller_version
        self.updates_controller = update_controller and bool(fw.controller_version)     # a version nobody knows is not announced
        self.image = fw.image if update_controller else replace(fw.image, controller=None)
        try:
            self.s.backend(d).validate(d, self.image)
            plan.ok("Firmware matches the stagebox", f"{fw.update.manufacturer} {fw.version}")
        except ManagerError as e:
            return plan.block("Firmware matches the stagebox", e)
        if tried.caution:
            plan.warn("Validation", tried.caution)
        device_summary(plan, d, self.s.state)
        plan.summary.append(("To write", fw.update.label(fw.version)))
        if fw.image.controller is not None:
            plan.summary.append(("Controller update", f"Not needed, already {d.controller_version}" if not update_controller else
                                 f"Yes, to {fw.controller_version}" if fw.controller_version else "Yes, always: its version is not known"))
        plan.acknowledgements += [SAFE_AUDIO, POWER]
        add_level(plan, d, self.s.registry.original_proven(d.definition, fw.update.id, d.revision), original=True)

    def _run(self, job: Job) -> Result:
        c = program(self, job, self.device, self.image, self.firmware.update.label(self.firmware.version), None)
        if c.outcome is Outcome.FAILED:
            return Result(self.id, Outcome.FAILED, "The factory firmware was not restored", [c],
                          retry_steps(c.error, self.device.definition), retry=self.id)
        return Result(self.id, c.outcome, "Factory firmware written. Check that the stagebox starts", [c],
                      [*self.device.definition.after_write, *self.device.revision.original.startup_checks],
                      device_key=self.device.key)


OPERATIONS = {c.id: c for c in (InstallFirmware, RestoreFactory)}
