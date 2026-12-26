#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Audio packets that come in: every output sample against the model in audio_model.py, and the counters.
usage: test_audio_rx.py prepare|check <scene> <folder> <dante_audio_multicast.pcap>
The scenes, and what each of them is for: audio_rx_scenes.py."""
import re
import sys

from audio_rx_scenes import LEAVES, SECOND_FLOW, SIZES, WAITS, build
from box import GATE_OUTPUTS, OUTPUTS


def collisions(d):
    return int(re.search(r'output rings: (\d+)', open(d + '/vvp.log').read())[1])


def main():
    what, name, d, path = sys.argv[1:]
    s, scene = build(name, path), name.rstrip('0123456789')
    if what == 'prepare':
        s.save(d)
        return
    assert not collisions(d), f'{collisions(d)} times a place of the output rings was used from both sides at once'
    if scene == 'edge':                                      # whether such a sample is still played is a matter of nanoseconds
        kept = int(open(d + '/read.txt').readline()) >> 16
        assert kept == 2 * len(range(int(s.first), 1400, 8)), kept
        print(f'OK {name}: {kept} packets, no collision in the output rings')
        return
    p, lines = s.expected()
    read = [int(l) for l in open(d + '/read.txt')]
    early = 8 * len(p.taken) - 8                             # taken in the middle, before anything else is read; then at the end
    flows = [(v >> 16, v & 0xffff) for v in read[:early] + read[-8:]]
    read = read[early:-8]
    assert flows == [(v >> 16, v & 0xffff) for taken in p.taken for v in taken], (flows, p.taken)
    got = [list(map(int, l.split())) for l in open(d + '/dac.txt')]
    heard = wrong = 0
    for j, *values in got:                                   # the line of a tick: what was worked out during the sample before the last
        if j >= 2:
            if values != lines[j - 2]:
                wrong += 1
                if wrong < 6:
                    print(f'sample {j - 2}: {values}, expected {lines[j - 2]}')
            heard += sum(v != 0 for v in values)
    assert not wrong, f'{wrong} of {len(got)} samples are wrong'
    assert len(got) > s.end - 5 and heard > 500
    *peaks, ctl, bad, gaps, late = read[:-16]
    looks = read[-16:]
    assert ctl >> 16 == p.kept and bad == s.bad and late & 0xffff == p.late, (ctl >> 16, p.kept, bad, s.bad, late & 0xffff, p.late)
    assert late >> 16 == p.least, (late >> 16, p.least)
    gaps, early = gaps & 0xffff, gaps >> 16
    assert gaps == sum(o.gaps for o in p.out), (gaps, [o.gaps for o in p.out])
    assert early == p.early, (early, p.early)
    for f in range(8):
        assert looks[2 * f:2 * f + 2] == [(s.port[f] << 16 if p.count[f] else 0) + p.count[f], p.size[f]], (f, looks[2 * f:2 * f + 2], p.size[f])
    if name == 'switch':
        assert all(not any(v) for j, *v in got if j < 162 or j > 1290 + 2 + 255), 'heard while the switch is closed'
        for j, *v in got:                                    # after the switch closed only a fade
            if 602 < j < 712 or j > 1292:
                before = got[j - 1 - got[0][0]][1:]
                assert all(abs(a) <= abs(b) for a, b in zip(v, before)), j
    if scene in ('rate', 'chase', 'burst'):
        assert all(any(row[1 + o] for row in got) == (o < OUTPUTS) for o in range(GATE_OUTPUTS)), 'an output has played nothing, or one that the box does not have has played'
    if scene in ('rate', 'chase'):
        assert all(row[SECOND_FLOW - 1] == row[SECOND_FLOW] for row in got), 'two outputs play the same slot, but not at the same time'
    if scene == 'rate':
        assert [v >> 17 for v in peaks] == ([1 << 3 | 7, 6 << 3 | 1, 6 << 3 | 2, 6 << 3 | 3] if OUTPUTS > 8 else [0] * 4) + [1 << 3 | slot for slot in range(4)], 'peaks'
        assert all(not any(v) for j, *v in got if j < 14 or j > 1220 + 2 + 255), 'heard while the switch is closed'
    if name == 'flows':
        assert s.bad and gaps and p.late, 'a fault that the scene should have'
    if scene == 'early':
        # A gap counts when the output plays again, so not the last one.
        far = len(range(s.turns[2] // 32 * 32 + 32, 2300, 32))
        holes = [j for j, *v in got if s.turns[0] + s.lat + 40 < j < s.turns[2] + s.lat and not all(v[:OUTPUTS])]
        assert p.late == 0 and not holes and gaps == OUTPUTS * (early - 1) and far - 1 <= early <= far + 1, (p.late, holes[:3], gaps, early, far)
        print(f'OK {name}: latency {s.lat}; packets up to {212e3 / s.rate:.2f} ms late, then 38 samples = {38e3 / s.rate:.2f} ms early, without a gap; further ahead {early} counted, {gaps} gaps')
        return
    if scene == 'delays':                                    # without the model
        assert flows[:4] == [(28, 0), (54, 0), (130, 1), (0, 0)] and flows[8:12] == [(28, 0), (54, 0), (0, 0), (0, 0)] and p.late == 1, (flows, p.late)
        print(f'OK {name}: largest delay and late packets of the flows {flows[:4]}, then {flows[8:12]}; {p.least} samples to spare at the port')
        return
    if scene in SIZES:
        assert (p.kept, p.late, gaps) == (s.sent, 0, 0) and s.longest > LEAVES + WAITS and p.least > 0, (p.kept, s.sent, p.late, gaps, p.least)
        print(f'OK {name}: packets of {SIZES[scene]}, latency {s.lat} samples = {s.lat * 1e6 / s.rate:.0f} us; of {(s.lat - SIZES[scene]) * 1e6 / s.rate:.0f} us from the last sample to the '
              f'end of the packet {s.longest / 1000:.0f} were used, {p.least} samples to spare; {p.kept} packets, no gap')
        return
    print(f'OK {name}: {len(got)} samples of {OUTPUTS} outputs right, {p.kept} packets kept, {p.late} late, {bad} damaged, {gaps} gaps, {p.least} samples to spare')


if __name__ == '__main__':
    main()
