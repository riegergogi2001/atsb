# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The form in which an S32 takes a controller program. Invented programs and an invented pattern only."""
import struct

import pytest

from atsb.flashing.backends import s32_packing as packing
from s32_box import ORIGINAL_PROGRAM, PATTERN, START, program, sent


@pytest.mark.parametrize("size, blocks, length", [(44, 1, 0x100), (0x101, 1, 0x104), (2048, 1, 2048), (2049, 2, 2052)])
def test_the_head_of_a_program(size, blocks, length):
    code = (START + b"\x11\x22\x33" * size)[:size]
    made = packing.finish(code)
    assert len(made) == blocks * 2048 and packing.is_finished(made)
    assert made[:0x1C] == code[:0x1C] and made[0x2C:size] == code[0x2C:] and not any(made[size:])
    assert (made[0x1C:0x20], struct.unpack_from("<I", made, 0x20)[0], made[0x28:0x2C]) == (b"S32 ", length, b"byTZ")


def test_every_change_of_a_program_is_seen():
    good = program(1)
    for at in (0, 7, 0x1B, 0x1C, 0x20, 0x24, 0x28, 0x2C, 2047):
        assert not packing.is_finished(good[:at] + bytes([good[at] ^ 0x40]) + good[at + 1:]), hex(at)


def test_the_pattern_comes_out_of_the_official_program():
    assert packing.pattern(ORIGINAL_PROGRAM) == PATTERN and sent(sent(program(3))) == program(3)
    assert sent(bytes(4096)) == ((PATTERN * 13)[:2048]) * 2, "it begins anew in every block"


@pytest.mark.parametrize("wrong", [b"", ORIGINAL_PROGRAM[:-1], ORIGINAL_PROGRAM[:-2048], bytes(12288), program(6), sent(program(6)),
                                   ORIGINAL_PROGRAM[:100] + b"\0" + ORIGINAL_PROGRAM[101:]])
def test_no_pattern_out_of_anything_else(wrong):
    with pytest.raises(ValueError, match="official update"):
        packing.pattern(wrong)
