# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The form in which the update mode of the S32 takes a controller program: pure functions, no I/O.

A program carries a head with its length and a check sum, and it is sent masked with a pattern that belongs to the manufacturer. **That
pattern is in no file of this project and in none of its releases.** It is read on the computer of the user, out of the official update that he
downloaded himself, at the moment of the write. It is not stored, not shown and not logged. Why: boxes/behringer-s32/docs/usb-image.md.
"""
from __future__ import annotations

import struct

from .sdx_protocol import PAGE

PERIOD = 160                                    # bytes after which the pattern repeats; it begins anew in every block
_TAG, _MARK = b"S32 ", b"byTZ"                  # both constant, in entries of the vector table that a Cortex-M does not use
_HEAD = struct.Struct("<4sII4s")                # tag, length, check sum, mark
_AT = 0x1C
_SHORTEST = 0x100                               # length that the update mode asks for at least


def _table() -> tuple[int, ...]:
    out = []
    for value in range(256):
        value <<= 24
        for _ in range(8):
            value = (value << 1 ^ (0x04C11DB7 if value >> 31 else 0)) & 0xFFFFFFFF
        out.append(value)
    return tuple(out)


_CRC = _table()


def check_sum(data: bytes) -> int:
    """CRC-32 as the CRC unit of the controller works it out: polynomial 04C11DB7, highest bit first, over whole words that are stored
    with the lowest byte first."""
    crc = 0xFFFFFFFF
    for (word,) in struct.iter_unpack("<I", data):
        for byte in word.to_bytes(4, "big"):
            crc = (crc << 8 & 0xFFFFFFFF) ^ _CRC[crc >> 24 ^ byte]
    return crc


def _sum_of(program: bytes, length: int) -> int:
    """Over the program without its length and its check sum; tag and mark count once more in their place."""
    return check_sum(program[:_AT + 4] + _TAG + _MARK + program[_AT + 12:length])


def finish(code: bytes) -> bytes:
    """A program as the linker made it, with its head, in whole blocks."""
    length = max(-(-len(code) // 4) * 4, _SHORTEST)
    program = bytearray(code.ljust(-(-length // PAGE) * PAGE, b"\0"))
    _HEAD.pack_into(program, _AT, _TAG, length, 0, _MARK)
    _HEAD.pack_into(program, _AT, _TAG, length, _sum_of(program, length), _MARK)
    return bytes(program)


def starts(program: bytes) -> bool:
    """It begins like a program that a Cortex-M starts: stack in the RAM, start in the flash. Masked data does so once in 16 million."""
    stack, start = struct.unpack_from("<II", program)
    return stack >> 20 == 0x200 and start >> 20 == 0x080


def is_finished(program: bytes) -> bool:
    """A program for the S32 that is whole and not masked."""
    if len(program) < _SHORTEST or not starts(program):
        return False
    tag, length, stored, mark = _HEAD.unpack_from(program, _AT)
    return (tag, mark) == (_TAG, _MARK) and _SHORTEST <= length <= len(program) and length % 4 == 0 and stored == _sum_of(program, length)


def pattern(official: bytes) -> bytes:
    """What the controller program of the official update is masked with. Its end is empty, so the pattern stands there by itself. Raise
    ValueError unless the program comes out whole with it: a wrong pattern would make the box take noise for a program."""
    block = official[-PAGE:]
    end = block[-2 * PERIOD:]
    if len(official) < PAGE or len(official) % PAGE or end[:PERIOD] != end[PERIOD:]:
        raise ValueError("the controller program of the official update does not end as expected")
    turn = (PAGE - PERIOD) % PERIOD                 # place in the pattern at which its last repetition here begins
    last = end[PERIOD:]
    found = last[-turn:] + last[:-turn] if turn else last
    if not is_finished(mask(official, found)):
        raise ValueError("the controller program of the official update has another form than expected")
    return found


def mask(program: bytes, found: bytes) -> bytes:
    """`program` with the result of `pattern` over it. Twice gives the program again."""
    whole = (found * (PAGE // PERIOD + 1))[:PAGE] * (len(program) // PAGE + 1)
    return (int.from_bytes(program, "big") ^ int.from_bytes(whole[:len(program)], "big")).to_bytes(len(program), "big")
