# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What the tests of the whole system ask of a run when it is over: the samples of our inputs in the packets that left, those of STAGE-A at
the outputs, and what the bench wrote down of the audio registers, of the preamps and their messages, and of the stack."""
import struct

import outputs_played as heard
from box import INPUTS
from controller import MS, PATCH
from peers import RATE, STAGE_IP, STAGE_MAC, sample


def writes(folder, register):
    """(time, value) of what the firmware wrote to a register of the audio block."""
    return [(int(t), int(v, 16)) for t, n, v in (line.split() for line in open(folder / 'aud.txt')) if int(n) == register]


def mail(folder):
    """The messages for the preamps: (time, gain step of each input, inputs with 48 V), their check proven."""
    found = []
    for line in open(folder / 'mail.txt'):
        t, *w = line.split()
        w = [int(x, 16) for x in w]
        c = (w[1] ^ w[1] >> 16) & 0xffff
        for x in w[2:]:
            c = c - (x ^ x >> 16) & 0xffff
        assert w[0] == 1 | 15 << 8 | (~c & 0xffff) << 16 and w[1] == 0x57534720, line
        v = b''.join(struct.pack('<I', x) for x in w[2:])
        assert not any(v[INPUTS:]), 'gain or 48 V for an input that the box does not have'
        v = v[:INPUTS]
        found.append((int(t), [b & 127 for b in v], [i + 1 for i, b in enumerate(v) if b & 128]))
    return found


def check_change(folder, asked, rate):
    """A change of the rate from `rate`, asked for at `asked`, step by step (docs/interfaces.md): level of every output down for 192 samples, audio
    closed, then the rate. Returns when the level went down, when the audio closed, and when the rate changed."""
    changed = next(t for t, v in writes(folder, 28) if t > asked)
    closed = next(t for t, v in writes(folder, 0) if not v and t > asked)
    down = [(t, v) for t, v in writes(folder, 27) if asked <= t < changed and v >> 16 >= 16]
    assert closed < changed, 'the rate changes while the audio is open'
    assert {v >> 16 for t, v in down} == set(range(16, 28)) and not any(v & 0xffff for t, v in down), 'the level of all 12 outputs is not down'
    assert closed - max(t for t, v in down) >= 192 * 10 ** 9 // rate - 21000, 'the audio closes before the outputs have faded'
    assert next(t for t, v in writes(folder, 0) if v and t > closed) > changed, 'the audio opens before the rate has changed'
    return min(t for t, v in down), closed, changed


def check_sent(net, packets, rate, silent_after=None):
    """The flow of inputs 1, 2 and the last one to STAGE-A: every sample of the converters in it once, dated by the clock that we lead, each packet in
    time. Input 1 may be silent after `silent_after`, when its 48 V was switched. Returns the least and the greatest time in ns from the
    beginning of the last sample of a packet until it left, and the number of packets with input 1 silent."""
    before, margins, silent = None, [], 0
    for at, p, target in packets:
        second, first = int.from_bytes(p[1:5], 'big'), int.from_bytes(p[5:9], 'big')
        date = second * rate + first
        v = [int.from_bytes(p[k:k + 3], 'big') for k in range(9, len(p), 3)]
        assert first < rate and p[0] == 2 and len(v) == 48 and target == STAGE_MAC + STAGE_IP and (before is None or date == before[0] + 16), (date, before)
        for k in range(16):
            one, two, last = v[3 * k:3 * k + 3]
            n = two & 0xfffff
            assert (two >> 20, last >> 20) == (1, INPUTS - 1) and last & 0xfffff == n and (before is None or n == before[1] + 1 + k), 'a sample of the converters is lost'
            assert one == n or silent_after and at > silent_after, 'input 1 is not what the converter gave'
        silent += bool(silent_after and at > silent_after and not any(v[0::3]))
        before = date, n
        margins.append(net.time_then(at) - (date + 15) * 10 ** 9 // rate)              # since its last sample began
    assert len(packets) > 60 and 0 < min(margins) and max(margins) < 17 * 10 ** 9 // rate, (rate, len(packets), min(margins), max(margins))
    return min(margins), max(margins), silent


def check_group(packets, rate, inputs, clock=None):
    """One multicast flow of `inputs`: every sample of the converters in it once, the dates without a hole; with a Sync `clock` (when it left, the
    time in it) each packet is in the time of that clock."""
    before, wide = None, len(inputs)
    for at, p, head in packets:
        date = int.from_bytes(p[1:5], 'big') * rate + int.from_bytes(p[5:9], 'big')
        v = [int.from_bytes(p[k:k + 3], 'big') for k in range(9, len(p), 3)]
        assert p[0] == 2 and len(v) == 16 * wide and (before is None or date == before[0] + 16), (date, before)
        for k in range(16):
            n = v[wide * k] & 0xfffff
            assert v[wide * k:wide * (k + 1)] == [ch - 1 << 20 | n for ch in inputs] and (before is None or n == before[1] + 1 + k), 'a sample of the converters is lost'
        before = date, n
        if clock:
            assert 0 < clock[1] + at - clock[0] - (date + 15) * 10 ** 9 // rate < 17 * 10 ** 9 // rate, 'not in the time of the Syncs'


STACK = 1280                             # bytes, STACK_BYTES in fw/Makefile


def check_end(folder):
    """At the end of a run the preamps are driven, and before the release they never were, although the controller had sent them a word. No turn
    wrote into a frame that was leaving. Returns the bytes of stack used at the deepest."""
    stack, driven, early, dropped, stale = map(int, open(folder / 'end.txt').read().split())
    assert stack <= STACK and (driven, early, dropped) == (1, 0, 0), (stack, driven, early, dropped)
    assert stale, 'the time is not read again between the network and the look at the packets'
    assert stale < MS // 10, 'settle.c judges the packets with a time %d us old' % (stale // 1000)
    return stack


def check_played(net, played, phase, end, latency, name):
    """STAGE-A at the outputs of PATCH from phase['begin'] to `end`: silent until the flow has settled, then every sample, `latency` samples
    after its date. Returns how long the last output was silent, in ms, and by how many samples it was late."""
    rate, flow = phase['rate'], phase['flow']
    assert flow and sorted(flow['channels']) == [0, 0, 1, 2] and flow['samples'] >= (16 if rate == RATE else 32) and 14336 <= flow['port'] < 14344 \
        and flow['name'] == name, flow
    first_date, first_packet = phase['fed'][0]
    for out, channel in PATCH.items():
        opened, at, date = heard.check(played[out - 1], phase['begin'], end, lambda d, c=channel: sample(d, c))
        delay = net.time_then(at) * rate / 10 ** 9 - (date | first_date & ~0xfffff)
        waited = (opened - first_packet) / MS
        most = 4 if out <= 8 else 6                          # a digital frame is on the wire from one sample to the next
        assert latency - 1 <= delay <= latency + most, (rate, out, delay)
        assert waited >= 5.5, 'output %d opens %s ms after the first packet, before the flow has settled' % (out, waited)
    return waited, delay
