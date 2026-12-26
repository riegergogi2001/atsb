#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Checks one run of the bench of the AES3 transmitter (sim/tb_aes3.v): well-formed stream on both pairs, blocks, channel
status, and every sample given to it, bit by bit, once and in order.
Usage: test_aes3.py <folder of the bench> <rate> [rate after the change]"""
import sys

import aes3


def main():
    d, rate = sys.argv[1], int(sys.argv[2])
    new = int(sys.argv[3]) if len(sys.argv) > 3 else rate
    given = [tuple(int(x, 16) for x in l.split()[1:]) for l in open(d + '/pcm.txt')]
    edges, mirrored = aes3.wires(d + '/aes.txt')
    res = [('the two wires of a pair are opposite', mirrored)]
    try:
        pairs = [aes3.frames(e) for e in (edges[0], edges[1])]
        said = [[aes3.says(s) for _, s in aes3.blocks(f)] for f in pairs]
    except aes3.Malformed as e:
        print('  WRONG: %s' % e)
        sys.exit(1)
    a, b = pairs
    res.append(('biphase mark, preambles, parity: %d frames on each pair, blocks of 192' % len(a), abs(len(a) - len(b)) <= 1 and len(a) > 1900))   # the end cuts one of them
    res.append(('channel status and its CRC: %s' % said[0], said[0] == said[1] and len(said[0]) >= 7 and None not in said[0]
                and said[0] == sorted(said[0], key=[rate, new].index) and set(said[0]) == {rate, new}))
    period = [(y[0] - x[0]) / 1e12 for x, y in zip(a, a[1:])]
    res.append(('one frame for one sample: %.1f Hz' % (1 / period[50]), all(abs(p * rate - 1) < 1e-4 or abs(p * new - 1) < 1e-4 for p in period[:790] + period[1200:])))
    res.append(('validity and user bits', all(s.valid and not s.user for f in pairs for x in f for s in x[2:])))
    got = [(x[2].pcm, x[3].pcm, y[2].pcm, y[3].pcm) for x, y in zip(a, b)]
    k = next(i for i, g in enumerate(got) if g in given[:20])    # before: zeros. At first, the choice of the phase may repeat a set
    settle = next(i for i in range(k, k + 4) if got[i + 1:i + 3] == given[given.index(got[i + 1]):][:2])
    rest = got[settle + 1:]
    at = given.index(rest[0])
    res.append(('24 bits of the 4 channels, exact and in order: %d samples' % len(rest), len(rest) > 1900 and rest == given[at:at + len(rest)]))
    for name, ok in res:
        print('  %-90s %s' % (name, 'right' if ok else 'WRONG'))
    sys.exit(0 if all(ok for _, ok in res) else 1)


main()
