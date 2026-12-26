"""Device abstraction layer.

A device definition (boxes/<id>/box.json, checked by schema.py) is pure data: identifiers, limits, and the words of the
pages that depend on the model.
Detection goes through a programming backend, which turns whatever it sees on its interface into
`DetectedDevice` objects. Adding a model means adding a definition, plus a backend only if the
model uses another programming interface.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.state import NO_SERIAL


@dataclass(frozen=True)
class OriginalFirmware:
    """What is known about writing the firmware of the manufacturer to one revision."""
    update: str                          # id of the official update, boxes/originals/<id>.json
    level: str                           # packages/levels.py
    validation: str                      # what was really tried
    caution: str = ""
    note: str = ""                       # the caution in a few words, for the card
    startup_checks: tuple[str, ...] = ()
    after_atsb: bool = False             # somebody has put it back on a real unit after a firmware of ours


@dataclass(frozen=True)
class HardwareRevision:
    id: str
    name: str
    supported: bool
    usb_pid: int
    fpga: str = ""
    fpga_idcode: int | None = None
    max_pages: int | None = None         # largest image proven on this revision, in the unit of its backend
    original: OriginalFirmware | None = None
    note: str = ""


@dataclass(frozen=True)
class DeviceDefinition:
    id: str
    manufacturer: str
    model: str
    enabled: bool
    backend: str | None
    usb_vid: int | None
    # Regex on the USB product string: groups major, minor if it names a version. None in an enabled box: its string is not known, and
    # the USB identifiers alone tell the model.
    product_pattern: str | None
    revisions: tuple[HardwareRevision, ...]
    # Versions of the original controller firmware the box can be written with. None: it has none, or does not tell it.
    controller_versions: tuple[str, ...] | None
    limitations: tuple[str, ...] = ()
    startup_checks: tuple[str, ...] = ()  # what the user checks after an installation
    # Firmwares offered on the home page even without a package, [{name, purpose}], the main one first.
    firmware_choices: tuple[dict, ...] = ()
    update_mode: tuple[str, ...] = ()    # how the user brings it into its USB update mode, one step each
    after_write: tuple[str, ...] = ()    # what to do, or to know, when everything is written
    connect_line: str = ""               # the same as the update mode in a few words, beside the button
    done_line: str = ""                  # the same for what comes after a write
    recovery: str = ""                   # why an interrupted write is no disaster
    interrupted: str = ""                # what to do after one, if "it will not start" is not certain for this box
    live_status: bool = False            # the live status page understands its firmware

    @property
    def marketing_name(self) -> str:
        return f"{self.manufacturer} {self.model}"

    @property
    def supported_revisions(self) -> tuple[HardwareRevision, ...]:
        """The revisions that may be written."""
        return tuple(r for r in self.revisions if self.enabled and r.supported)

    def revision_for_pid(self, pid: int) -> HardwareRevision | None:
        return next((r for r in self.revisions if r.usb_pid == pid), None)

    @classmethod
    def from_dict(cls, d: dict) -> "DeviceDefinition":
        """`d` has passed schema.validate_box."""
        def number(v):
            return int(v, 16) if v else None

        def original(o):
            return OriginalFirmware(**o | {"startup_checks": tuple(o.get("startup_checks", ()))}) if o else None
        lists = ("limitations", "startup_checks", "firmware_choices", "update_mode", "after_write")
        versions = d["controller_versions"]
        return cls(**{k: tuple(v) if k in lists else v for k, v in d.items()} | {
            "usb_vid": number(d["usb_vid"]), "controller_versions": None if versions is None else tuple(versions),
            "revisions": tuple(HardwareRevision(**r | {
                "usb_pid": number(r["usb_pid"]), "fpga_idcode": number(r.get("fpga_idcode")),
                "original": original(r.get("original"))}) for r in d["revisions"])})


@dataclass(frozen=True)
class RawDevice:
    """What a transport reports, before any interpretation."""
    path: bytes
    vid: int
    pid: int
    product: str
    serial: str
    manufacturer: str = ""


@dataclass(frozen=True)
class DetectedDevice:
    raw: RawDevice
    definition: DeviceDefinition | None
    revision: HardwareRevision | None
    controller_version: str | None   # e.g. "03.00"; "00.00" = no controller application; None: not told
    problem: str | None = None       # error code from core.errors, None when fully supported
    connection: int = 0              # of a unit without a serial number: the how manieth of its kind that was plugged in

    @property
    def key(self) -> str:
        """Identity of this physical unit: its USB serial, derived from the controller's unique ID. Without one, two units cannot be told
        apart, so the key holds only until it is unplugged."""
        return self.raw.serial or f"{NO_SERIAL}{self.raw.vid:04x}:{self.raw.pid:04x}:{self.connection}"

    @property
    def shown_serial(self) -> str:
        """The serial number for the user."""
        return self.raw.serial or "Not reported by the stagebox"

    @property
    def name(self) -> str:
        return self.definition.marketing_name if self.definition else f"Unknown device ({self.raw.product or 'no name'})"

    @property
    def supported(self) -> bool:
        return self.problem is None

    def same_unit(self, other: "DetectedDevice") -> bool:
        return self.key == other.key and (self.raw.vid, self.raw.pid, self.raw.serial, self.raw.product) == (
            other.raw.vid, other.raw.pid, other.raw.serial, other.raw.product)


def _claims(d: DeviceDefinition, raw: RawDevice) -> re.Match | bool | None:
    """The match of the product string. A definition without a pattern claims only the product ids it lists, whatever the text."""
    if d.product_pattern:
        return re.fullmatch(d.product_pattern, raw.product.strip("\0"))
    return d.revision_for_pid(raw.pid) is not None


def identify(raw: RawDevice, definitions: list[DeviceDefinition]) -> DetectedDevice:
    """Match a raw device against the definitions. Never guesses: anything that does not match
    exactly is returned with a `problem`, also a unit that two definitions claim."""
    matches = [(d, m) for d in definitions if d.usb_vid == raw.vid and (m := _claims(d, raw))]
    if len(matches) != 1:
        return DetectedDevice(raw, None, None, None, "AMBIGUOUS_DEVICE" if matches else "UNKNOWN_REVISION")
    d, m = matches[0]
    version = f"{m['major']}.{m['minor']}" if m is not True and m.groupdict() else None
    rev = d.revision_for_pid(raw.pid)
    if not rev:
        return DetectedDevice(raw, d, None, version, "UNKNOWN_REVISION")
    if not d.enabled or not rev.supported:
        return DetectedDevice(raw, d, rev, version, "UNSUPPORTED_DEVICE")
    if d.controller_versions is not None and version not in d.controller_versions:
        return DetectedDevice(raw, d, rev, version, "CONTROLLER_OUTDATED")
    return DetectedDevice(raw, d, rev, version)
