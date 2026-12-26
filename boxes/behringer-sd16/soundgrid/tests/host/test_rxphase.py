#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Fallback of the Ethernet sampling phase (fw/rxphase.c), step by step.

    test_rxphase.py <fwtest>

Each case is a list of (milliseconds, link, frames started, frames right, phase expected at the end[, port in use]), played in
steps of 50 ms with the frames in the first one.
"""
import subprocess, sys

CASES = [
    ('order of the phases', 1, 0, [(2000, 1, 8, 0, 3), (2000, 1, 8, 0, 0), (2000, 1, 8, 0, 2), (2000, 1, 8, 0, 1), (2000, 1, 8, 0, 3)]),
    ('not before 2 s', 1, 0, [(1950, 1, 200, 0, 1), (50, 1, 0, 0, 3)]),
    ('7 frames are not enough, the 8th is', 1, 0, [(5000, 1, 7, 0, 1), (50, 1, 1, 0, 3)]),
    ('one right frame: kept for good', 1, 0, [(1000, 1, 50, 0, 1), (50, 1, 1, 1, 1), (60000, 1, 200, 0, 1)]),
    ('right frame after a change: kept', 1, 0, [(2000, 1, 9, 0, 3), (50, 1, 2, 1, 3), (9000, 1, 90, 0, 3)]),
    ('no link', 1, 0, [(9000, 0, 90, 0, 1)]),
    ('the wait starts again with the link', 1, 0, [(1900, 1, 90, 0, 1), (100, 0, 0, 0, 1), (1950, 1, 90, 0, 1), (100, 1, 0, 0, 3)]),
    ('silence', 1, 0, [(60000, 1, 0, 0, 1)]),
    ('across the end of the milliseconds', 1, 0xffffffff - 1000, [(1950, 1, 90, 0, 1), (100, 1, 0, 0, 3), (1900, 1, 9, 0, 3), (100, 1, 0, 0, 0)]),
    # The gateware keeps a phase per port; here the bench goes on with the last one, only the search counts.
    ('port B after A was heard: searched afresh', 1, 0, [(1000, 1, 50, 9, 1), (50, 1, 50, 0, 1, 1), (1950, 1, 0, 0, 1, 1), (50, 1, 50, 0, 3, 1), (2000, 1, 50, 0, 0, 1)]),
    ('port B heard, back to A: A searched afresh', 1, 0, [(50, 1, 9, 0, 1, 1), (50, 1, 9, 5, 1, 1), (9000, 1, 90, 0, 1, 1), (50, 1, 90, 0, 1), (2050, 1, 90, 0, 3)]),
    ('other phase at the start', 3, 5000, [(2050, 1, 90, 0, 0)]),
]


def main():
    errors = 0
    for name, phase, ms, steps in CASES:
        # Counters that are not at 0 at the first call, as after a new start of the processor, and about to wrap.
        starts, right, lines, at, want = 250, 0xfffe, ['P %d %d 1 fa00fffe %d' % (ms, steps[0][5] if len(steps[0]) > 5 else 0, phase)], [], []
        for length, link, n, good, expected, *port in steps:
            for i in range(length // 50):
                ms = (ms + 50) & 0xffffffff
                if not i:
                    starts, right = (starts + n) & 255, (right + good) & 0xffff
                lines.append('P %d %d %d %02x00%04x -1' % (ms, port[0] if port else 0, link, starts, right))
            at.append(len(lines) - 1); want.append(expected)
        out = subprocess.run([sys.argv[1]], input='\n'.join(lines) + '\n', capture_output=True, text=True, check=True).stdout.split('\n')
        got = [int(out[i].split()[1]) for i in at]
        print('receive phase, %s: %s' % (name, 'ok' if got == want else 'WRONG: %s, want %s' % (got, want)))
        errors += got != want
    print('FAILED' if errors else 'OK')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
