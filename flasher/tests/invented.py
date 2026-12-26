# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""An invented stagebox of an invented maker, with a USB protocol of its own. It exists only in the tests.

This is all that a new box needs: a definition, manifests, what is known of the official update, and one backend. Nothing of
it is like the SD8 and SD16: no FPGA, no controller version, other steps, another image format, memory that can be read back.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from atsb.core.errors import ManagerError
from atsb.core.fsutil import sha256_bytes, write_json
from atsb.devices.base import RawDevice
from atsb.flashing import backends
from atsb.flashing.backends import sdx_hid
from atsb.flashing.base import WriteReport
from atsb.operations.choices import add_file, versions_for
from atsb.operations.services import Services
from atsb.packages.local import LocalPackages
from atsb.packages.registry import Registry
from atsb.platform.paths import DataPaths

IDS = (0x0F0F, 0x0042)
BLOCK = 512

BOX = {
    "id": "lantern-lb4", "manufacturer": "Lantern", "model": "LB4", "enabled": True, "backend": "lantern-bulk",
    "usb_vid": "0x0F0F", "product_pattern": "Lantern LB4", "controller_versions": None,
    "revisions": [{"id": "1", "name": "Mark 1", "supported": True, "usb_pid": "0x0042",
                   "original": {"update": "lantern-lb-7", "level": "proven", "validation": "Invented."}}],
    "update_mode": ["Hold MENU.", "Switch it on.", "Connect USB when the display says LOAD."],
    "after_write": ["Press MENU to leave the update mode."], "recovery": "MENU always brings the update mode back.",
    "limitations": ["Invented for a test."]}


def image(name: str) -> bytes:
    """An image file: a header with the name of the build, which is not sent, then the content."""
    content = b"LB4!" + name.encode() * 700
    return b"LANTERN " + name.encode().ljust(16) + content


ORIGINAL = b"LB4!" + b"the firmware of the maker " * 90      # the official update is the bare content

UPDATE = {"name": "Original Lantern", "purpose": "As it was sold", "manufacturer": "Lantern", "title": "LB firmware 7",
          "files": [".lbu"], "payloads": {"fpga": {"size": len(ORIGINAL)}},
          "releases": [{"version": "7.0", "sha256": {"fpga": sha256_bytes(ORIGINAL)}}]}


def manifest(name: str, version: str, level: str) -> dict:
    data = image(name)
    return {"kind": "firmware", "id": f"lantern-lb4-{name.lower()}-{version}", "name": name, "version": version,
            "purpose": f"For {name}", "level": level, "device": "lantern-lb4", "revisions": ["1"], "format": "lantern-image",
            "backend": "lantern-bulk", "path": f"{name}.lan", "size": len(data), "sha256": sha256_bytes(data),
            "payload_sha256": sha256_bytes(data[24:]), "minimum_manager_version": "0.10.0", "build": {"commit": "none"},
            "limitations": [f"Limit of {name}."], "redistribution": "Invented.", "validation": "Invented."}


def add_to(root: Path) -> None:
    """What a contributor adds to boxes/: the definition, two firmwares and the hash of the official update."""
    write_json(root / "boxes/lantern-lb4/box.json", BOX)
    write_json(root / "boxes/originals/lantern-lb-7.json", UPDATE)
    for name, level in (("Bridge", "proven"), ("Mixer", "simulated")):
        write_json(root / f"boxes/lantern-lb4/{name.lower()}/1.0.json", manifest(name, "1.0", level))


class Unit:
    """One simulated LB4."""

    def __init__(self, serial="LAN1", product="Lantern LB4"):
        self.raw = RawDevice(b"bus/" + serial.encode(), *IDS, product, serial, "Lantern")
        self.memory, self.blocks, self.unplug_after, self.wears_out = b"", 0, None, False


class LanternBackend:
    """The invented protocol: blocks of 512 bytes, then everything is read back."""
    id, image_format, image_suffix, needs_official = "lantern-bulk", "lantern-image", ".lan", False
    bus: list[Unit] = []                # what is connected

    def __init__(self, usb_ids):
        self.usb_ids = usb_ids

    def scan(self):
        return [u.raw for u in self.bus if (u.raw.vid, u.raw.pid) in self.usb_ids]

    def payload(self, data):
        if data[:8] != b"LANTERN ":
            raise ValueError("no Lantern image")
        return data[24:]

    def validate(self, device, image):
        image.require_target(device)
        if image.fpga[:4] != b"LB4!":
            raise ManagerError("WRONG_PACKAGE", "no LB4 content")

    def program(self, device, image, progress):
        self.validate(device, image)
        unit = next(u for u in self.bus if u.raw == device.raw)
        total = -(-len(image.fpga) // BLOCK)
        unit.memory = b""
        for i in range(total):
            progress(i, total, "Writing")
            if unit.unplug_after == i:
                self.bus.remove(unit)
                raise ManagerError("DEVICE_LOST", f"block {i}")
            unit.memory += image.fpga[i * BLOCK:(i + 1) * BLOCK]
            unit.blocks += 1
        progress(total, total, "Reading back")
        if unit.wears_out:
            unit.memory = b"\0" + unit.memory[1:]
        if unit.memory != image.fpga:
            raise ManagerError("VERIFY_FAILED", "read back")
        return WriteReport(total, 0, True, "read back")


def files(folder: Path) -> dict[str, Path]:
    """What the user has: the two images, an own one, and the official update."""
    out = {}
    for name in ("Bridge", "Mixer", "Own"):
        out[name] = folder / f"{name}.lan"
        out[name].write_bytes(image(name))
    out["Original"] = folder / "official.lbu"
    out["Original"].write_bytes(ORIGINAL)
    return out


@pytest.fixture
def bare_services(tmp_path, resource_copy, usb, monkeypatch):
    """The program as it starts, with what a contributor adds: files in boxes/, a backend, and its name in BACKENDS. Nothing is
    connected, and the user has added no file."""
    add_to(resource_copy)
    monkeypatch.setattr(backends, "BACKENDS", (*backends.BACKENDS, LanternBackend))
    monkeypatch.setattr(LanternBackend, "bus", [])
    monkeypatch.setattr(sdx_hid, "HidApi", lambda usb_ids: usb)
    usb.devices.clear()
    paths = DataPaths(tmp_path / "data").create()
    s = Services(paths, Registry(resource_copy, LocalPackages(paths.local_firmware)), lock_file=tmp_path / "lock")
    s.accept_terms(s.terms.version)
    return s


@pytest.fixture
def lantern_services(bare_services, tmp_path):
    """The same, with the two known firmwares and the official update of the invented box."""
    have = files(tmp_path)
    box = next(d for d in bare_services.registry.devices if d.model == "LB4")
    for versions in versions_for(bare_services, box):
        add_file(bare_services, versions[0], have[versions[0].name.split()[0]])
    return bare_services
