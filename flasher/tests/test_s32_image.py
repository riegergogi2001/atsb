# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The image file of the S32: what is stored comes back, and nothing else is ever read. Placeholders only."""
import re
import struct
from dataclasses import replace

import pytest

from atsb.flashing.backends import s32_image as s32
from atsb.platform.paths import SOURCE
from s32_box import ORIGINAL_PROGRAM, bit, combined_parts, program, sent, single_parts


@pytest.mark.parametrize("make", [single_parts, combined_parts])
def test_what_is_stored_comes_back(make):
    data = s32.build(make())
    assert s32.read(data) == make() and s32.build(make()) == data, "the same input, the same file"


def test_the_places_of_the_two_layouts():
    assert [(x.first, x.end) for x in single_parts()] == [(0x1000, 0x1003), (4, 7)]
    # 9004 bytes take three sectors of 4096, so the second bitstream is six blocks behind the first one.
    assert [(x.first, x.end) for x in combined_parts()] == [(4, 6), (18, 58), (58, 78), (0x1000, 0x1005), (0x1006, 0x1009)]


@pytest.mark.parametrize("size, blocks", [(2044, 1), (2045, 2), (4092, 2), (4093, 3)])
def test_a_bitstream_has_its_length_before_it_and_is_filled_with_ff(size, blocks):
    data = s32.record(bit(size))
    assert data == struct.pack(">I", size) + bit(size) + b"\xff" * (blocks * 2048 - 4 - size)


@pytest.mark.parametrize("size, second", [(4092, 0x1002), (4093, 0x1004), (8188, 0x1004), (8189, 0x1006)])
def test_the_second_bitstream_begins_at_the_next_sector(size, second):
    assert s32.behind(s32.Part(0x1000, s32.record(bit(size)))) == second


def test_the_memory_may_be_filled_to_its_end():
    s32.check(s32.single(bit(0x200 * 2048 - 4), program(0x7C)))


def moved(i, first):
    return lambda p: p.__setitem__(i, replace(p[i], first=first))


def other(i, data):
    return lambda p: p.__setitem__(i, replace(p[i], data=data))


SINGLE = [
    ("the bootloader", moved(1, 0), "no layout"), ("the last block of it", moved(1, 3), "no layout"), ("not from its start", moved(1, 5), "no layout"),
    ("between the memories", moved(1, 0x80), "no layout"), ("behind the external flash", moved(0, 0x1200), "no layout"),
    ("no program", lambda p: p.pop(1), "no layout"), ("no bitstream", lambda p: p.pop(0), "no layout"),
    ("program first", lambda p: p.reverse(), "no layout"), ("twice", lambda p: p.append(p[1]), "no layout"), ("nothing", lambda p: p.clear(), "no layout"),
    ("program too long", other(1, program(0x7D)), "does not fit"), ("bitstream too long", other(0, s32.record(bit(0x200 * 2048))), "does not fit"),
    ("half a block", other(1, program()[:-1]), "whole blocks"), ("empty", other(1, b""), "whole blocks"),
    ("bitstream not whole", other(0, s32.record(bit())[:-1]), "whole blocks"),
    ("other FPGA", other(0, s32.record(bit(idcode=0x21111043))), "0x21111043"), ("no bitstream at all", other(0, s32.record(b"\0" * 5000)), "None"),
    ("ends within the IDCODE", other(0, s32.record(bit()[:34])), "None"),
    ("length too short", other(0, struct.pack(">I", 4999) + s32.record(bit())[4:]), "length"),
    ("length too long", other(0, struct.pack(">I", 0xFFFFFFFF) + s32.record(bit())[4:]), "length"),
    ("filled with zeros", other(0, s32.record(bit())[:-1] + b"\0"), "length"), ("a block too much", other(0, s32.record(bit()) + b"\xff" * 2048), "length"),
    ("program in the form of the update mode", other(1, sent(program())), "no whole program"),
    ("program changed", other(1, program()[:-1] + b"\1"), "no whole program"), ("no head", other(1, program()[:0x1C] + bytes(16) + program()[0x2C:]), "no whole program"),
    ("made for another place", other(1, program(block=18)), "another place"),
    ("wrong start", other(1, bytes(8) + program()[8:]), "no whole program")]
COMBINED = [
    ("loader into the first program", other(0, program(15)), "overlap"), ("first program into the second", other(1, program(41, block=18)), "overlap"),
    ("a program for the place of the other", other(2, program(20)), "another place"), ("second program elsewhere", moved(2, 60), "no layout"), ("second program too long", other(2, program(71)), "does not fit"),
    ("second bitstream too early", moved(4, 0x1005), "must start at block 0x1006"), ("too late", moved(4, 0x1008), "must start at block 0x1006"),
    ("second bitstream too long", other(4, s32.record(bit(0x1FA * 2048))), "does not fit"), ("one bitstream", lambda p: p.pop(), "no layout"),
    ("second bitstream for another FPGA", other(4, s32.record(bit(idcode=0x02230093))), "0x2230093")]


@pytest.mark.parametrize("make, damage, words", [(m, d, w) for m, cases in ((single_parts, SINGLE), (combined_parts, COMBINED)) for _, d, w in cases],
                         ids=[c[0] for c in (*SINGLE, *COMBINED)])
def test_wrong_parts_are_refused_when_stored_and_when_read(make, damage, words, monkeypatch):
    parts = make()
    damage(parts)
    with pytest.raises(ValueError, match=words):
        s32.build(parts)
    with monkeypatch.context() as m:                # a file that somebody else made
        m.setattr(s32, "check", lambda parts, sending=False: None)
        data = s32.build(parts)
    with pytest.raises(ValueError, match=words):
        s32.read(data)


@pytest.mark.parametrize("damage, words", [
    (lambda d: b"", "no S32 image"), (lambda d: d[:20], "no S32 image"), (lambda d: b"X" + d[1:], "no S32 image"), (lambda d: bit(), "no S32 image"),
    (lambda d: d[:8] + b"\x01\0" + d[10:], "version 1"), (lambda d: d[:8] + b"\0\0" + d[10:], "version 0"),
    (lambda d: d.replace(b"behringer-s32/B", b"midas-dl32/B\0\0\0"), "midas-dl32"), (lambda d: d.replace(b"/B", b"/A"), "s32/A"),
    (lambda d: d[:43] + b"x" + d[44:], "not for"), (lambda d: d[:-1], "truncated"), (lambda d: d + b"\xff", "more in it"),
    (lambda d: d[:10] + b"\xff\xff" + d[12:], "truncated"), (lambda d: d[:50], "truncated")])
def test_a_wrong_file_is_refused(damage, words):
    with pytest.raises(ValueError, match=words):
        s32.read(damage(s32.build(single_parts())))


def test_the_places_are_those_of_the_loader_and_of_the_build():
    """Both number the flash in bytes and own these places; here they are only repeated."""
    folder = SOURCE / "boxes/behringer-s32/s32flex-plus"
    layout, make = (folder / "mcu/s32-boot/src/layout.rs").read_text("utf-8"), (folder / "Makefile").read_text("utf-8")
    for block, rust, name in ((s32.SOUNDGRID_BLOCK, "SG_MCU_BASE", "SG_BASE"), (s32.AOIP_BLOCK, "AOIP_MCU_BASE", "AOIP_BASE")):
        address = 0x08000000 + block * s32.PAGE
        assert int(re.search(rf"pub const {rust}: u32 = (0x\w+);", layout)[1].replace("_", ""), 16) == address
        assert int(re.search(rf"^{name} := \$\(if \$\(BOTH\),(0x\w+),", make, re.M)[1], 16) == address
    assert int(re.search(r"pub const LOADER_BASE: u32 = (0x\w+);", layout)[1].replace("_", ""), 16) == 0x08002000 == 0x08000000 + 4 * s32.PAGE


def test_what_is_inside_can_be_known_by_its_hash():
    assert s32.contents(s32.build(single_parts())) == [bit(), program()] and s32.contents(b"PK no image") == []


def test_a_program_goes_out_in_the_other_form_only():
    ready = s32.for_sending(combined_parts(), ORIGINAL_PROGRAM)
    s32.check(ready, sending=True)
    assert [x.data for x in ready] == [x.data if x.first >= 0x1000 else sent(x.data) for x in combined_parts()]
    with pytest.raises(ValueError, match="not packed"):
        s32.check(combined_parts(), sending=True)
    with pytest.raises(ValueError, match="no whole program"):
        s32.build(ready)
