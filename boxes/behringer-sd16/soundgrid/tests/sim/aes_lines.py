# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenario `aes` of test_top.py: the two AES3 outputs in the complete system. In every other scenario with audio, that they give a valid silence.

The server of the bench feeds 12 outputs, as 10 + 2 channels, and dates its samples; the pairs are decoded by aes3.py from
the changes of the wires, once with the cycles of the PLL as time, which shows whether the stream is ever malformed, also in
a change of rate, and once with the real time, as a receiver sees it."""
import os

import aes3
import rates
from rates import A, B, PC, SERV

RX = [(SERV, 7, [(0xF00 + i, i) for i in range(10)]), (SERV, 8, [(0xF0A, 10), (0xF0B, 11)])]
_48 = [(SERV, 0, 1, A), (SERV, 1, 2, B), (PC, 2, 3, [])]
# As rates.STEPS. The last one is 48 kHz: test_top.py looks at the PLL at the end.
STEPS = [(44100, 0x11110001, 16, 80, _48, [0, 0, 0]), (96000, 0x22220002, 32, 160, _48, [0, 0, 0]),
         (88200, 0x33330003, 32, 160, _48, [0, 0, 0]), (48000, 0x44440004, 16, 80, _48, [0, 0, 0])]


def signed(v):
    return v - (1 << 24) if v >> 23 else v


def check(d, fed, steps=rates.STEPS):
    """`fed`: the server plays on lines 9 to 12, in STEPS; else `steps` are those of the scenario."""
    path, res = os.path.join(d, 'aes.txt'), []
    try:
        cycles, mirrored = aes3.wires(path, 5)
        whole = [aes3.frames(e) for e in cycles]
        said = [aes3.blocks(f) for f in whole]
        times = [t for t in aes3.wires(path)[0]]
    except aes3.Malformed as e:
        return report([('stream', False, e)])
    # Frame k of `whole` starts at edge number: found again by its cycle, to know its time
    when = [dict(zip(c, t)) for c, t in zip(cycles, times)]
    starts = [[when[p][f[0]] for f in whole[p]] for p in (0, 1)]
    offs = sum(1 for l in open(path) if l.split()[1:5] == ['0'] * 4)
    res.append(('never malformed, from start to end: %d and %d frames, %d and %d blocks' % (len(whole[0]), len(whole[1]), len(said[0]), len(said[1])),
                mirrored and min(len(said[0]), len(said[1])) > 8 and offs <= 1, offs))
    res.append(('valid, user bits 0', all(s.valid and not s.user for f in whole for x in f for s in x[2:]), ''))
    # Rate said by each block against the length of its frames, away from the changes
    wrong = []
    order = []
    for p in (0, 1):
        for k, status in said[p]:
            r = aes3.says(status)
            real = 191e12 / (starts[p][k + 191] - starts[p][k])
            steady = max(abs((starts[p][i + 32] - starts[p][i]) / 32e12 * real - 1) for i in range(k, k + 159, 8)) < 0.001
            if steady and k and (r is None or abs(real / r - 1) > 0.002):
                wrong.append((p, k, r, real))
            if p == 0 and (not order or order[-1] != r):
                order.append(r)
    want = [48000] + [s[0] for s in (STEPS if fed else steps)]
    want = [r for i, r in enumerate(want) if not i or r != want[i - 1]]
    res.append(('rate in the channel status: %s, that of the frames' % order, not wrong and (order == want or not fed and order == [48000]), wrong[:3]))
    lines = [[f[2 + s].pcm for f in whole[p]] for p in (0, 1) for s in (0, 1)]
    if not fed:
        return report(res + [('nothing patched on lines 9 to 12: silence', not any(any(l) for l in lines), '')])

    # Each step: silence, fade-in, then every sample of the server once and in order until the next change, on 4 lines
    for i, line in enumerate(lines):
        c, st, runs, k = 8 + i, starts[i // 2], [], 0
        while k < len(line):
            if line[k] >> 20 == c and k + 1 < len(line) and line[k + 1] == line[k] + 1:
                e = k + 1
                while e + 1 < len(line) and line[e + 1] == line[e] + 1:
                    e += 1
                if e - k > 300:
                    runs.append((k, e))
                k = e
            k += 1
        ms = ['%.0f' % ((st[b] - st[a]) / 1e9) for a, b in runs]
        ends = [round(1e12 / ((st[b] - st[a]) / (b - a))) for a, b in runs]
        res.append(('line %d: each sample once and in order, %s ms at %s Hz' % (c + 1, ' '.join(ms), ' '.join(map(str, ends))),
                    len(runs) == 4 and all(abs(x / s[0] - 1) < 0.001 for x, s in zip(ends, STEPS)) and all((st[b] - st[a]) > 15e9 for a, b in runs), runs))
        gaps = [line[(runs[j - 1][1] + 1 if j else 0):runs[j][0]] for j in range(len(runs))]
        zero = [sum(1 for v in g if v == 0) for g in gaps]
        res.append(('line %d: silence before each of them, %s samples' % (c + 1, ' '.join(map(str, zero))),
                    # the wait for the stream to settle, 24 ms here (fw/settle.c), from its first packet or from the change of rate
                    all(z > 0.018 * s[0] for z, s in zip(zero, STEPS)) and all(len(g) - z < 500 for g, z in zip(gaps, zero)), [len(g) for g in gaps]))
        step = max(abs(signed(b) - signed(a)) for a, b in zip(line, line[1:]))
        # The fade moves by 1/16 of the level per sample. While the PLL settles on another rate the frames are not the samples,
        # and one of the fade may be missing: twice that.
        res.append(('line %d: no step, changes of rate included: %.3f of full scale at most' % (c + 1, step / 2 ** 23), step <= 2 ** 23 / 8, step))
    # The same date on the four lines, and how far behind the converter
    a, b = lines[0], lines[2]
    good = [k for k in range(min(len(a), len(b))) if a[k] >> 20 == 8 and b[k] >> 20 == 10 and a[k] & 0xfffff]
    res.append(('lines 9 and 11 of the same date in every frame', len(good) > 1000 and
                sum(1 for k in good if (a[k] - b[k]) & 0xfffff == 0) > 0.95 * len(good), ''))
    return report(res)


def report(res):
    for name, ok, detail in res:
        print('  %-14s %-100s %s' % ('AES3', name, 'right' if ok else 'WRONG %s' % (detail,)))
    return ['AES3: ' + name for name, ok, _ in res if not ok]
