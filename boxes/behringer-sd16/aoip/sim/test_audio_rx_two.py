#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The same audio from two networks: every sample written into the output rings, every output sample against the model, and the counters of each port.
usage: test_audio_rx_two.py prepare|check <scene> <folder>
The scenes, and what each of them is for: audio_rx_two_scenes.py."""
import re
import sys

from audio_rx_two_scenes import build, word
from box import BOX, OUTPUTS

OWN = BOX == 's32'                                         # a packet memory for each port (packet_memory.v): A takes nothing from B


def written(s, d):
    """{(output, date): instants}. No sample may ever be written that is not the right one of its output and date, wherever it came from."""
    got = {}
    for line in open(d + '/rings.txt'):
        at, out, date, value = map(int, line.split())
        now = int((at - s.tick(0)) * s.rate / 1e9) + s.off   # the date in full: the one near to what is played, which lies less than 256 behind it
        play = now - s.lat - 2
        date = play + (date - play) % 1024
        flow, slot = next((f, m[out]) for f, m in s.maps.items() if out in m)
        right = word(s.audio.get(flow, flow), slot, date)
        assert value == right, f'output {out}, date {date - s.off}: {value:06x} written at {at} ns, {right:06x} is right'
        got.setdefault((out, date), []).append(at)
    return got


def due(s, port, flows=None):
    """What the packets of a port bring in time, and that is 1 to 255 ahead of what is played: {(output, date)}. A sample at the edge is left out."""
    want = set()
    for end, flow, date, words in s.said[port]:
        now = (end - s.tick(0)) * s.rate / 1e9 + s.off
        slots = s.flows[flow]
        if end < s.tick(s.first) or flows is not None and flow not in flows:
            continue
        for o, slot in s.maps[flow].items():
            want |= {(o, date + k) for k in range(min(64, -(-(len(words) - slot) // slots))) if 3 < date + k - now + s.lat < 250}
    return want


def main():
    what, name, d = sys.argv[1:]
    s, scene = build(name), name.rstrip('0123456789')
    if what == 'prepare':
        s.save(d)
        return
    log = open(d + '/vvp.log').read()
    hits = int(re.search(r'output rings: (\d+)', log)[1])
    assert not hits, f'{hits} times a place of the output rings was used from both sides at once'
    p, lines = s.expected()
    ring = written(s, d)
    missing = due(s, 0) - set(ring)
    assert not missing, f'{len(missing)} samples that came in time at port A were not taken, the first {min((t - s.off, o) for o, t in missing)}'

    values = [int(l) for l in open(d + '/read.txt')]
    early = 8 * len(p.taken) - 8                             # taken in between, before anything else is read; then at the end
    flows = [(v >> 16, v & 0xffff) for v in values[:early] + values[-8:]]
    values = values[early:-8]
    if scene not in ('past', 'both'):                        # there port B loses packets that the model takes, and one of `past` may be a sample off
        assert flows == [(v >> 16, v & 0xffff) for taken in p.taken for v in taken], (flows, p.taken)
    ctl, bad, gaps, late, b = values[:5]
    gaps, early = gaps & 0xffff, gaps >> 16
    looks = [values[5 + 3 * i:8 + 3 * i] for i in range(16)]                       # the flows of A, then those of B
    a_kept, b_kept, a_late, b_late = ctl >> 16, b & 0xffff, late & 0xffff, b >> 16
    assert (bad & 0xffff, bad >> 16) == (s.bad, s.bad_b), (bad & 0xffff, bad >> 16, s.bad, s.bad_b)
    if scene == 'past':                                      # its packets end wherever they like in a sample: the least time may be one off
        p.least = late >> 16 & 255
    assert (a_kept, a_late, late >> 16 & 255) == (p.kept, p.late, p.least), (a_kept, p.kept, a_late, p.late, late >> 16 & 255, p.least)
    for f in range(8):
        n, port = p.count[f], 6000 + f
        assert looks[f][:2] == [(port << 16 if n else 0) + n, p.size[f]], (f, looks[f], n)
        if looks[8 + f][0]:                                  # the sender on B, as its address lies in the frame
            assert looks[8 + f][0] >> 16 == 6100 + f and looks[8 + f][2] == int.from_bytes(bytes([172, 31, 5, 6]), 'little'), (f, looks[8 + f])
        assert looks[f][2] == looks[8 + f][2]                # whichever port the other two speak of
    if scene in ('big', 'both', 'past'):                     # B gives way there: what it loses is counted. With a memory of its own it loses at most what its own next packet writes over
        assert b_kept + b_late >= len(s.said[1]) - 8 and (OWN or b_late > 0), (b_kept, b_late, len(s.said[1]))
        assert not (OWN and scene == 'big' and b_late), b_late
    else:
        assert (b_kept, b_late, late >> 24) == (p.b.kept, p.b.late, p.b.least), (b_kept, p.b.kept, b_late, p.b.late, late >> 24, p.b.least)
        assert [l[0] & 0xffff for l in looks[8:]] == p.b.count and [l[1] for l in looks[8:]] == p.b.size

    if scene == 'past':
        print(f'OK {name}: {a_kept} packets of A, all at their place; of {len(s.said[1])} of B {b_kept} kept, {b_late} times one had to give way; no wrong sample')
        return
    if scene == 'both':
        alone = due(s, 1, (6, 7))                            # what only B brings: most of it, and never a wrong one
        there = len(alone & set(ring))
        assert there > 0.6 * len(alone), (there, len(alone))
        print(f'OK {name}: {a_kept} packets of A and {b_kept} of B without a pause on either line: all of A at its place, {there} of {len(alone)} samples that only B brings, no wrong one')
        return
    got = [list(map(int, l.split())) for l in open(d + '/dac.txt')]
    wrong = [(j - 2, v, lines[j - 2]) for j, *v in got if j >= 2 and v != lines[j - 2]]
    assert not wrong, f'{len(wrong)} of {len(got)} samples are wrong: {wrong[:3]}'
    assert gaps == sum(o.gaps for o in p.out), (gaps, [o.gaps for o in p.out])
    if scene == 'delays':                                    # without the model
        parts = [flows[i:i + 3] for i in range(0, len(flows), 8)]
        both = len({date for _, flow, date, _ in s.said[0] if flow == 0 and s.first + 804 <= date - s.off < s.first + 1204}) * 3 // 4
        # The flow on B alone may be counted 512 samples after its beginning only (flow_delay.v), so in the first part the model alone says what is right.
        assert [p[1] for p in parts] == [(36, 0)] * 4 and [p[2] for p in parts[1:]] == [(44, 0)] * 3 and [p[0] for p in parts] == [(30, 0), (50, 0), (125, both), (70, 0)], (parts, both)
        assert a_late > both and b_late > both and gaps, (a_late, b_late, gaps)
        print(f'OK {name}: delay and late packets of the flow on both networks in each part {[p[0] for p in parts]}, while A counted {a_late} late and B {b_late}')
        return
    if scene == 'lost':
        assert gaps >= OUTPUTS, 'packets that are missing on both sides must be heard'
        print(f'OK {name}: with packets missing on both sides {gaps} gaps are heard, as they must')
        return
    assert not gaps, gaps
    # Not one date missing on any output between the first and the last: without the model, from what was written alone.
    assert {out for out, t in ring} == set(range(OUTPUTS)), 'an output that the box does not have'
    for o in range(OUTPUTS):
        dates = sorted(t for out, t in ring if out == o)
        assert dates == list(range(dates[0], dates[-1] + 1)) and len(dates) > 900 * (scene != 'strange'), (o, len(dates), dates[0], dates[-1])
    twice = sum(len(v) > 1 for v in ring.values())
    if scene in ('pull', 'slow', 'same'):
        assert twice > 200, twice                            # both copies have really been there
    ends, writes = map(int, re.search(r'both ports: (\d+) ends, (\d+) writes', log).groups())
    if scene == 'same':
        assert bool(ends) == bool(writes) == ('odd' not in d), (ends, writes)       # with +odd they are 1, 3 or 5 cycles apart
    if scene == 'big':
        alone = {(o, t) for o, t in due(s, 1) if s.gone + 20 < t - s.off < s.back - 100}
        assert alone and not alone - set(ring), 'while A is silent port B has all of the memory'
    print(f'OK {name}: no gap; kept {a_kept} of A and {b_kept} of B, damaged {s.bad} and {s.bad_b}, late {a_late} and {b_late}, to spare {late >> 16 & 255} and {late >> 24} samples; '
          f'{len(ring)} samples, {twice} of them from both; {ends} packets ended on both ports in one cycle')


if __name__ == '__main__':
    main()
