# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The image file of the S32: pure functions, no I/O. Format: boxes/behringer-s32/docs/usb-image.md.

A firmware of the S32 is a program for its controller and a bitstream for its FPGA, or a loader and two of each. They are separate
programs that belong together, and a manifest pins one file: this is that file. It only stores them side by side, in the order in
which they are sent. It is made by scripts/pack_s32.py and read here, before every use, by the same checks.

The controller programs are stored as they are, not in the form that the update mode takes: that one needs something of the manufacturer, and
nothing of it is in our files. `for_sending` makes it, from the official update of the user: s32_packing.py.
"""
from __future__ import annotations

import struct
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace

from . import s32_packing
from .sdx_protocol import CONTROLLER_PAGE_BASE, FPGA_PAGE_BASE, PAGE

MAGIC, VERSION = b"ATSB-S32", 2
TARGET = "behringer-s32/B"            # device id and revision id of its box.json
IDCODE = 0x41111043                         # LFE5U-25F, the only FPGA it is for

CONTROLLER_END = 0x80                       # first block behind the 256 KB of the controller
FPGA_END = 0x1200                           # first block behind the 1 MB of the external flash
SOUNDGRID_BLOCK, AOIP_BLOCK = 18, 58          # where the loader starts the two programs: mcu/s32-boot/src/layout.rs of s32flex-plus
FLASH = 0x08000000                          # where the memory of the controller begins, block 0
SECTOR = 4096                               # the loader moves bitstreams in steps of this size

_HEADER = struct.Struct("<8sHH32s")         # magic, version, number of parts, target filled with zeros
_PART = struct.Struct("<II")                # first block, length in bytes


@dataclass(frozen=True)
class Part:
    """Whole blocks that are written one after the other, from `first` on."""
    first: int
    data: bytes = field(repr=False)

    @property
    def end(self) -> int:
        """The first block behind it."""
        return self.first + len(self.data) // PAGE

    def blocks(self) -> Iterator[tuple[int, bytes]]:
        """(block number, 2048 bytes) in the order of sending."""
        return ((self.first + i // PAGE, self.data[i:i + PAGE]) for i in range(0, len(self.data), PAGE))


def bitstream_idcode(bit: bytes) -> int | None:
    """The FPGA a Lattice bitstream is made for, None if it is none."""
    start = bit.find(b"\xff\xff\xbd\xb3", 0, 0x400)
    at = bit.find(b"\xe2\0\0\0", start, start + 0x40) if start >= 0 else -1
    return struct.unpack_from(">I", bit, at + 4)[0] if 0 <= at <= len(bit) - 8 else None


def record(bit: bytes) -> bytes:
    """A bitstream as the FPGA finds it in the external flash: its length, itself, and 0xFF up to a whole block."""
    data = struct.pack(">I", len(bit)) + bit
    return data + b"\xff" * (-len(data) % PAGE)


def behind(part: Part) -> int:
    """Where the loader looks for the second bitstream: at the next sector behind the first one."""
    length = 4 + len(_bitstream(part))
    return FPGA_PAGE_BASE + -(-length // SECTOR) * (SECTOR // PAGE)


def single(bit: bytes, program: bytes) -> list[Part]:
    """One firmware. The bitstream goes first, as in the official update and in every write of a real S32."""
    return [Part(FPGA_PAGE_BASE, record(bit)), Part(CONTROLLER_PAGE_BASE, program)]


def combined(loader: bytes, programs: tuple[bytes, bytes], bits: tuple[bytes, bytes]) -> list[Part]:
    """Two firmwares and the loader that chooses, SoundGrid before AoIP, in the order in which a real S32 was written.

    The loader goes first: it starts a program only if that and its bitstream are whole. It does not look at the other firmware when the
    chosen bitstream is in its place already, so a write that broke off in the last part can leave a SoundGrid that starts."""
    first = Part(FPGA_PAGE_BASE, record(bits[0]))
    return [Part(CONTROLLER_PAGE_BASE, loader), Part(SOUNDGRID_BLOCK, programs[0]), Part(AOIP_BLOCK, programs[1]), first,
            Part(behind(first), record(bits[1]))]


def for_sending(parts: list[Part], official: bytes) -> list[Part]:
    """The same with the programs in the form that the update mode takes. `official`: the controller program of the official update."""
    found = s32_packing.pattern(official)
    return [x if x.first >= FPGA_PAGE_BASE else replace(x, data=s32_packing.mask(x.data, found)) for x in parts]


def check(parts: list[Part], sending: bool = False) -> None:
    """Raise ValueError unless this is one of the two layouts, whole and inside the memory. `sending`: the programs must have the form that
    the update mode takes, else that of the file. Everything that is sent to an S32 goes through here, also the original firmware."""
    places = [x.first for x in parts]
    if places not in ([FPGA_PAGE_BASE, CONTROLLER_PAGE_BASE],) and not (
            len(parts) == 5 and places[:4] == [CONTROLLER_PAGE_BASE, SOUNDGRID_BLOCK, AOIP_BLOCK, FPGA_PAGE_BASE]):
        raise ValueError(f"no layout of an S32: blocks {', '.join(map(hex, places))}")
    for x in parts:
        if not x.data or len(x.data) % PAGE:
            raise ValueError(f"part at block {x.first:#x} is not made of whole blocks")
        if x.end > (FPGA_END if x.first >= FPGA_PAGE_BASE else CONTROLLER_END):
            raise ValueError(f"part at block {x.first:#x} does not fit into the memory")
        if x.first >= FPGA_PAGE_BASE:
            if (found := bitstream_idcode(_bitstream(x))) != IDCODE:
                raise ValueError(f"part at block {x.first:#x} is no bitstream for this FPGA: IDCODE {found and hex(found)}")
        elif sending and s32_packing.starts(x.data):
            raise ValueError(f"the program at block {x.first:#x} is not packed for the update mode")
        elif not sending and not s32_packing.is_finished(x.data):
            raise ValueError(f"at block {x.first:#x} is no whole program for the S32")
        elif not sending and not 0 <= int.from_bytes(x.data[4:8], "little") - (FLASH + x.first * PAGE) < len(x.data):
            raise ValueError(f"the program at block {x.first:#x} was made for another place")
    if len(parts) == 5 and parts[4].first != behind(parts[3]):
        raise ValueError(f"the second bitstream must start at block {behind(parts[3]):#x}")
    ordered = sorted(parts, key=lambda x: x.first)
    if any(a.end > b.first for a, b in zip(ordered, ordered[1:])):
        raise ValueError("two parts overlap")


def build(parts: list[Part]) -> bytes:
    """The image file. The same parts always give the same bytes."""
    check(parts)
    return b"".join((_HEADER.pack(MAGIC, VERSION, len(parts), TARGET.encode()), *(_PART.pack(x.first, len(x.data)) for x in parts),
                     *(x.data for x in parts)))


def read(data: bytes) -> list[Part]:
    """The parts of an image file. Raise ValueError for anything that `build` would not have made."""
    if len(data) < _HEADER.size or data[:len(MAGIC)] != MAGIC:
        raise ValueError("no S32 image")
    _, version, count, target = _HEADER.unpack_from(data)
    if version != VERSION:
        raise ValueError(f"S32 image of version {version}, this program knows {VERSION}")
    if target != TARGET.encode().ljust(32, b"\0"):
        raise ValueError(f"image for {target.rstrip(bytes(1))[:32]!r}, not for {TARGET}")
    at = _HEADER.size + count * _PART.size
    if at > len(data):
        raise ValueError("truncated S32 image")
    parts = []
    for first, length in _PART.iter_unpack(data[_HEADER.size:at]):
        parts.append(Part(first, data[at:at + length]))
        at += length
    if at != len(data):
        raise ValueError("truncated S32 image, or more in it than its list says")
    check(parts)
    return parts


def contents(data: bytes) -> Iterable[bytes]:
    """The programs and bitstreams as they were before they were stored, nothing if this is no S32 image. For whoever has to know
    them by their hash."""
    try:
        return [_bitstream(x) if x.first >= FPGA_PAGE_BASE else x.data for x in read(data)]
    except ValueError:
        return []


def _bitstream(part: Part) -> bytes:
    """What `record` was given. Raise ValueError if the length or the filling is wrong."""
    bit = part.data[4:4 + int.from_bytes(part.data[:4], "big")]
    if record(bit) != part.data:
        raise ValueError(f"the length of the bitstream at block {part.first:#x} is wrong")
    return bit

