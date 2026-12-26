#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Copyright (c) 2026 S32 AoIP port contributors
"""A crash on an emulated Cortex-M3 (qemu-system-arm): crash.c with the real vectors, s32_fault.c and s32_board.c. From the writes to the pins: soft mute, relay open, then both preamp
chains with 48 V off and the lowest step on all 32 inputs, then the note for the loader and a reset, and the count is there after it; three kinds of crash, each once.
usage: test_fault.py <elf>"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

A, B, C = 0x40010800, 0x40010c00, 0x40011000
NOTE = (0x40006c04, 0xa01f)              # for the loader: start AoIP again
SET, CLEAR = 0x10, 0x14


def writes(elf):
    """[(address, value)] of all writes to hardware that the emulator does not have, over some seconds."""
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / 'log'
        p = subprocess.Popen(['qemu-system-arm', '-M', 'stm32vldiscovery', '-kernel', elf, '-display', 'none', '-monitor', 'none', '-serial', 'none', '-d', 'unimp,guest_errors,int',
                              '-D', str(log)], stderr=subprocess.PIPE)
        try:
            p.wait(5)
            raise SystemExit('the emulator has stopped: ' + p.stderr.read().decode())
        except subprocess.TimeoutExpired:
            p.kill(), p.wait()
        return log.read_text()


def chains(part):
    """What goes into the two preamp chains, one after the other, as lists of bits: PB13 rises for each bit of PB15, with PB0 or PC5 low."""
    done, bit, now = [], 0, None
    for where, v in part:
        if (where, v) in ((B + CLEAR, 1 << 0), (C + CLEAR, 1 << 5)):
            now = []
        elif where in (B + SET, B + CLEAR) and v == 1 << 15:
            bit = int(where == B + SET)
        elif (where, v) == (B + SET, 1 << 13) and now is not None:
            now.append(bit)
        elif (where, v) in ((B + SET, 1 << 0), (C + SET, 1 << 5)) and now is not None:
            done.append(now)
            now = None
    return done


def main():
    text = writes(sys.argv[1])
    bases = {'GPIOA': A, 'GPIOB': B, 'GPIOC': C, 'BKP': NOTE[0] - 4}
    seen = []
    for line in text.splitlines():
        m = re.match(r'(\w+): unimplemented device write \(size \d, offset (0x\w+), value (0x\w+)\)', line)
        if m and m[1] in bases:
            seen.append((bases[m[1]] + int(m[2], 16), int(m[3], 16)))
    crashes = [i for i, w in enumerate(seen) if w == (A + SET, 1 << 8)]
    assert len(crashes) == 3, (len(crashes), text[-1500:])
    first = chains(seen[:crashes[0]])
    safe, on = first[0], first[2]
    assert first == [safe, safe, on, on] and len(safe) == 18 * 8 and sum(a != b for a, b in zip(safe, on)) == 16, '48 V is a bit for each input'
    for i, at in enumerate(crashes):
        part = seen[at:crashes[i + 1] if i + 1 < len(crashes) else None]
        assert part[1] == (B + CLEAR, 1 << 10), 'the relay opens right behind the soft mute'
        assert chains(part)[:2] == [safe, safe], (i, chains(part)[:2])
        assert part.count(NOTE) == 1 and len(chains(part[:part.index(NOTE)])) == 2, 'the note comes when all is safe'
        assert len(chains(part)) == 6, 'started again behind it'
    print('fault: three crashes, each time soft mute, relay, 48 V off on both chains, the note for the loader, reset, and the count kept')


if __name__ == '__main__':
    main()
