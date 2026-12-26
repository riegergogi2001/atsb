# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""A SIMULATED S32 and placeholder images for the tests. No real image, no manufacturer content, nothing about a real box.

The memory follows the facts in boxes/behringer-s32/docs/usb-image.md: the update mode takes blocks 4 to 0x7F and 0x1000 to 0x11FF and
answers no other one."""
from __future__ import annotations

import json
import shutil

import pytest

from conftest import ROOT, write_index
from atsb.core.fsutil import sha256_bytes, write_json
from atsb.flashing.backends import s32_image as s32
from atsb.flashing.backends import s32_packing
from atsb.flashing.backends.s32_hid import S32HidBackend
from atsb.flashing.backends.sdx_hid import SdxHidBackend
from atsb.operations.package_maker import make_package
from atsb.operations.services import Services
from atsb.packages.local import LocalPackages
from atsb.packages.registry import Registry
from atsb.platform.paths import DataPaths
from simulated import SimulatedStagebox, SimulatedUsb, factory_updater

UPDATE = "behringer-s32-3.1"
SPEC = json.loads((ROOT.parent / f"boxes/originals/{UPDATE}.json").read_text("utf-8"))
BIT_SIZE = SPEC["payloads"]["fpga"]["size"]
PATTERN = bytes((i * 73 + 11) % 256 for i in range(s32_packing.PERIOD))         # invented


def start(block=4) -> bytes:
    """The first two words of a program that lies at this block."""
    return (0x20010000).to_bytes(4, "little") + (0x08000151 + block * 2048).to_bytes(4, "little")


START = start()


class SimulatedS32(SimulatedStagebox):
    """One S32 in update mode. What it calls itself is not known, so it has an invented text."""

    def __init__(self, product="whatever it says", pid=0x00F7, serial="S32SIM1", vid=0x1397):
        super().__init__(product, pid, serial, vid)
        self.blocks = {}

    def _program(self, number, data):
        if 4 <= number < 0x80 or 0x1000 <= number < 0x1200:
            self.blocks[number] = data
        else:
            self.drop_acks.add(number)

    @property
    def order(self):
        """The numbers of the blocks as they arrived."""
        return [r[3] | r[4] << 8 for r in self.reports if r[5] == 0]

    def bitstream(self, block=0x1000):
        """What the FPGA would load from there."""
        data = b"".join(self.blocks[n] for n in sorted(self.blocks) if n >= block)
        return data[4:4 + int.from_bytes(data[:4], "big")]


class OwnBoxes:
    """The USB library as one backend sees it: only the ids it asked for."""

    def __init__(self, usb: SimulatedUsb, ids):
        self.usb, self.ids = usb, ids

    def enumerate(self):
        return [i for i in self.usb.enumerate() if (i["vendor_id"], i["product_id"]) in self.ids]

    def open(self, path):
        return self.usb.open(path)


def bit(size=5000, pattern=b"\x5a\xa5\x01", idcode=0x41111043) -> bytes:
    """A placeholder with the head of a Lattice bitstream."""
    head = b"\xff\0Part: placeholder\0" + b"\xff\xff\xff\xbd\xb3" + b"\xff" * 4 + b"\x3b\0\0\0\xe2\0\0\0" + idcode.to_bytes(4, "big")
    return (head + pattern * size)[:size]


def program(blocks=3, pattern=b"\x77\x13\x9c", block=4) -> bytes:
    """A placeholder of a controller program for a place: it begins like one, and has the head."""
    return s32_packing.finish((start(block) + pattern * 2048 * blocks)[:2048 * blocks])


def sent(data: bytes) -> bytes:
    """The same as the update mode gets it."""
    return s32_packing.mask(data, PATTERN)


def single_parts():
    return s32.single(bit(), program())


def combined_parts():
    return s32.combined(program(2, b"\x31\x99"), (program(40, b"\x42\x98", 18), program(20, b"\x53\x97", 58)), (bit(9000), bit(5000, b"\x11\x22")))


def original_program(pattern=b"\x66\x5b\x3a") -> bytes:
    """A placeholder of the controller program in an official update: six blocks, the end empty, masked with the invented pattern."""
    return sent(s32_packing.finish(START + pattern * 3700).ljust(6 * 2048, b"\0"))


ORIGINAL_BIT, ORIGINAL_PROGRAM = bit(BIT_SIZE, b"\x10\x20\x30\x40\x50"), original_program()


@pytest.fixture
def s32_unit():
    return SimulatedS32()


@pytest.fixture
def s32_usb(s32_unit):
    return SimulatedUsb(s32_unit)


@pytest.fixture
def s32_root(resource_copy):
    """The resources with the box definition and the official update of the repository, whose hashes are those of placeholders."""
    box = json.loads((ROOT.parent / "boxes/behringer-s32/box.json").read_text("utf-8"))
    del box["firmware_choices"]                 # the firmwares of the real box: these tests bring their own
    write_json(resource_copy / "boxes/behringer-s32/box.json", box)
    release = SPEC["releases"][0] | {"sha256": {"fpga": sha256_bytes(ORIGINAL_BIT), "controller": sha256_bytes(ORIGINAL_PROGRAM)}}
    write_json(resource_copy / f"boxes/originals/{UPDATE}.json", SPEC | {"releases": [release]})
    write_index(resource_copy)
    return resource_copy


@pytest.fixture
def s32_services(tmp_path, s32_root, s32_usb):
    """The program with both protocols on one USB port. One S32 is connected; no manifest of the program is for it."""
    paths = DataPaths(tmp_path / "data").create()
    registry = Registry(s32_root, LocalPackages(paths.local_firmware))
    ids = {b: frozenset((d.usb_vid, r.usb_pid) for d in registry.devices if d.backend == b.id for r in d.revisions)
           for b in (SdxHidBackend, S32HidBackend)}
    s = Services(paths, registry, [b(i, OwnBoxes(s32_usb, i), sleep=lambda s: None) for b, i in ids.items()], tmp_path / "lock")
    s.accept_terms(s.terms.version)
    return s


@pytest.fixture
def official(tmp_path):
    """A made-up official updater of the S32."""
    path = tmp_path / "s32-update.exe"
    path.write_bytes(factory_updater(ORIGINAL_BIT, ORIGINAL_PROGRAM, b"_l_fpgabin"))
    return path


def package(services, folder, parts=None, name="ATSB for SoundGrid"):
    """A local package made of placeholder parts, and the made-up official update that the box takes it with."""
    update = folder / "official.exe"
    update.write_bytes(factory_updater(ORIGINAL_BIT, ORIGINAL_PROGRAM, b"_l_fpgabin"))
    services.original.add(update)
    file = folder / f"{name}.s32image"
    file.write_bytes(s32.build(parts or single_parts()))
    return make_package(services, file, name=name, version="0.1", device="behringer-s32", revision="B", purpose="Test")
