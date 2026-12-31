#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The complete gateware at its pins: registers of hal.h, time stamps against the instants at the PHY, audio from the ADC to the network and
from the network to the DAC, release of the preamps; the same over port B while port A has no link; and all of the audio through three changes of the
sample rate and back, the digital outputs decoded from their wires. The program is sim/board.c.
usage: test_top.py prepare|check|prepare_two|check_two|restart|prepare_rates|rates <folder>"""
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'base/sd16/tests/sim'))
import aes3  # noqa: E402
from audio_model import RATE, Output, signed, tick_ns  # noqa: E402
from box import ANALOGUE, CHAIN, CONTROLLER, COUNT, DIGITAL, INPUTS, OUTPUTS  # noqa: E402
from frames import MAC_B, fcs_ok, play, udp  # noqa: E402

OFFSET = 0x300000                                            # as in board.c
ASKED = [60 + 7 * i + i // 3 for i in range(12)]             # samples in which the questions come, at other phases of the clocks each time


MAIN = 0x9E00 if INPUTS == 32 and '-DFEW_BLOCK_RAMS' not in os.environ.get('BOARD_FWDEFS', '') else 0x8E00       # start_top.S
FIRST_B = 25                                                 # at port B one question more, before the others: the program then sets that port up


def question(i, **ip):
    return udp(4440, bytes([i] * (30 + 13 * i)), **ip)


def audio(date, flow):
    slots, size = (2, 16) if flow == 3 else (1, 8)
    v = [(flow << 20 | date + k & 0xfffff) if s == slots - 1 else 0x7fffff for k in range(size) for s in range(slots)]
    return struct.pack('>BII', 2, *divmod(date, RATE)) + b''.join(w.to_bytes(3, 'big') for w in v)


def rows(two):
    out, us = [], {'to': MAC_B} if two else {}
    for i, j in enumerate([FIRST_B] * two + ASKED):
        out.append((tick_ns(j) + 1370 * i, question(i, **us)))
    for j in range(48, 150, 16):
        out.append((tick_ns(j + 16) + 9000, udp(14336 + 3, audio(j + OFFSET, 3), sport=5000, **us)))
    for j in range(48, 150, 8):
        out.append((tick_ns(j + 8) + 13000, udp(4321, audio(j + OFFSET, 4), dst=bytes([239, 254 if two else 255, 7, 9]))))
    return [(int(t / 10), f, 0) for t, f in sorted(out)]


def prepare_two(d):
    """Everything comes at port B. The program is that of the first run, with what prepare() has written into it."""
    play(d + '/frames.hex', [])
    play(d + '/frames_b.hex', rows(True))


def prepare(d):
    play(d + '/frames.hex', rows(False))
    play(d + '/frames_b.hex', [])
    # A known half byte of the page in the fifth memory and one in the sixth, whatever the page has there.
    for name, half in ('/fw4.hex', 'a'), ('/fw5.hex', '5'):
        lines = open(d + name).read().split()
        lines[7] = half + lines[7][1:]
        open(d + name, 'w').write('\n'.join(lines) + '\n')
    assert sum(line[1:] != '00000000' for line in lines) > 50, 'the program does not reach the sixth memory'


def ns(pos):
    return pos / 65536 * 62500 / 3


def check_two(d):
    check(d, two=True)


def check(d, two=False):
    asked, head = [FIRST_B] * two + ASKED, 0x80 if two else 0x40
    pins = {'rx': [], 'tx': [], 'rx_b': [], 'tx_b': []}
    for l in open(d + '/pins.txt'):
        kind, st, t = l.split()
        pins[kind].append(int(st) * 62500 / 3 + int(t))
    assert not pins['rx' if two else 'rx_b'] and not pins['tx' if two else 'tx_b']
    pins = {k: pins[k + '_b' * two] for k in ('rx', 'tx')}
    lines = {port: [(int(l.split()[1]), bytes.fromhex(l.split()[2])) for l in open(d + f'/sent{port}.txt')] for port in ('', '_b')}
    assert all(fcs_ok(f) for l in lines.values() for _, f in l)
    if two:                                                  # port A sends its audio still: the same packets at the same instant, but for the header
        both = [(a[1], b[1]) for a in lines[''] for b in lines['_b'] if a[0] == b[0]]
        listed = [*range(6), 8, *range(24, 34), 36, 37]
        assert len(both) == len(lines['_b']) - len(asked) and all(f[0] == 0x40 for _, f in lines['']), (len(both), len(lines['_b']))
        assert all([i for i in range(len(a) - 4) if a[i] != b[i]] == listed for a, b in both), 'other bytes differ than those of AUD_TX_HEAD_B'
        assert all(b[i] == (0x48 ^ 3 if i == 8 else 0x80 + i) for _, b in both for i in listed)
    else:
        assert not lines['_b']
    packets = [f for _, f in lines[''] if f[0] == 0x40]
    answers = [f for _, f in lines['_b' if two else ''] if f[0] != head]
    assert len(answers) == len(asked) == len(pins['tx']), len(answers)
    # Which received delimiters were questions: those next to the stamps. Every one has its own.
    rx, tx = [], []
    for i, a in enumerate(answers):
        w = struct.unpack('<17I', a[:68])
        assert w[:4] == tuple(0x01010101 * (0xE0 + k) for k in range(4)), 'the program has changed a frame that was leaving'
        at = ns(w[4] | w[5] << 32)
        rx.append(min((at - p for p in pins['rx']), key=abs))
        if i:
            tx.append(ns(w[6] | w[7] << 32) - pins['tx'][i - 1])
        q = question(i)
        assert w[8] == struct.unpack('<I', q[len(q) // 4 * 4 - 4:len(q) // 4 * 4])[0] and w[9] == 1 << 31 | len(q), 'frame of the queue'
        assert w[11] >> 16 in (5000, 0) and w[12] & 1 and w[13] == 0x5a, [hex(x) for x in w]
        assert MAIN < w[14] < MAIN + 0x200, 'the program does not begin in the fifth memory'
        assert w[15] == RATE + 3 * two, 'a register that is gone does not read 0'      # two: R_PORT says port B, with discovery
        if two:                                              # its own counters: frames for the processor, right ones, none damaged, audio kept and late
            good, crc, count, sender = struct.unpack('<4I', a[68:84])
            assert good == i + 1 and i + 1 <= crc < 1 << 16 and count >> 16 == 0 and (count > 10 or i < 9) and sender in (0, int.from_bytes(bytes([192, 168, 7, 9]), 'little')), \
                (i, good, crc, count, sender)
    last = struct.unpack('<17I', answers[-1][:68])
    if two:
        assert last[10] >> 16 == 0 and last[10] & 0xffff > 2 and last[11] == 0, 'something of port B counts at A'
        spare = [struct.unpack('<17I', a[:68])[16] for a in answers]
        assert all(v & 0xffffff == 255 << 16 for v in spare) and 20 < min(spare) >> 24 < 60 and max(spare) >> 24 == 255, spare
    else:
        assert last[10] >> 16 > 10 and last[10] & 0xffff > 2 and last[11] >> 16 == 5000 and last[11] & 0xffff >= 3
        spare = [struct.unpack('<17I', a[:68])[16] for a in answers]       # each read starts it again
        assert all(v & 0xffff == 0 for v in spare) and 20 < min(spare) >> 16 < 60 and 255 << 16 in spare, spare
    for name, e in ('received', rx), ('sent', tx):
        assert max(map(abs, e)) <= 75, (name, e)

    # ADC to network: input c of frame n of the converters is {c, n}.
    # Where the FPGA sets the clock chip up, the program is sending before the converters have a clock: zeros first,
    # and one frame that the clock came into the middle of (0x555555 from the model of the ADC). From the first whole frame on no gap. The real program is closed until the clock stands still.
    before, early = None, 8 if 'FPGA_SETS_PLL' in os.environ.get('BOARD_DEFINES', '') else 0
    for p in packets:
        assert p[:43] == bytes(range(0x40, 0x40 + 42)) + b'\x02' and len(p) == 51 + 4 * 48 + 4
        date = int.from_bytes(p[43:47], 'big') * RATE + int.from_bytes(p[47:51], 'big')
        v = [int.from_bytes(p[k:k + 3], 'big') for k in range(51, len(p) - 4, 3)]
        for k in range(16):
            a, b, none, c = v[4 * k:4 * k + 4]
            if before is None and early and v[4 * k:4 * k + 4] in ([0] * 4, [0x555555, 0x555555, 0, 0x555555]):
                early -= 1
                continue
            n = a & (1 << COUNT) - 1
            assert (a >> COUNT, b >> COUNT, none, c >> COUNT) == (0, 5, 0, INPUTS - 1) and b - n == 5 << COUNT and c - n == INPUTS - 1 << COUNT, [hex(x) for x in v[:4]]
            assert before is None or (date + k, n) == (before[0] + 1, before[1] + 1), 'an input sample is lost or twice'
            before = date + k, n
    assert len(packets) >= 5

    # Network to DAC: the fade-in of level.v, from the first sample on, without a gap.
    dac = [list(map(int, l.split())) for l in open(d + '/dac.txt')]
    delay = set()
    for out, flow in (0, 3), (7, 4):
        m = Output()
        m.play(None)                                         # silent until then
        want = [m.play(signed(flow << 20 | j + OFFSET & 0xfffff)) for j in range(48, 144)]
        k = next(i for i, l in enumerate(dac) if l[1 + out])
        k -= next(i for i, v in enumerate(want) if v)
        got = [l[1 + out] for l in dac[k:k + 90]]
        assert len(got) > 60 and got == want[:len(got)], (out, got[:5], want[:5])
        delay.add(dac[k][0] - 48)
    assert len(delay) == 1, delay
    assert all(l[1 + o] == 0 for l in dac for o in range(ANALOGUE) if o not in (0, 7))
    if CONTROLLER:
        return controller(d, two, dac, f'received frames stamped {min(rx):.0f} to {max(rx):.0f} ns, sent ones {min(tx):.0f} to {max(tx):.0f} ns off; {len(packets)} audio packets sent')
    preamps = open(d + '/preamp.txt').read().split('\n')
    # Not released yet: a word has come, and nothing is on. After the release the OUT switch is nothing to them.
    assert preamps[:7] == ['0 0', '0 1', '1 1', '2 1', '3 1', '0 1', '0'], preamps
    assert preamps[7] == 'jtag 53475630'
    if two:                                                  # the controller takes gain and 48 V as long as one port has a link
        assert preamps[8] == '0F 0 1', preamps[8]
        assert preamps[9] == 'restart 11 00 1001', preamps[9]
    print(f'OK gateware at its pins{", over port B while A has no link" * two}: received frames stamped {min(rx):.0f} to {max(rx):.0f} ns, sent ones {min(tx):.0f} to {max(tx):.0f} ns off '
          f'after the corrections of hal.h; {len(packets)} audio packets sent; a sample is in the DAC {delay.pop()} samples after its date, 48 of them latency')


def stereo(d, dac, spans=((0, 1 << 60),)):
    """The lines to stereo converters play what the lines of 8 channels play, a whole frame earlier or later. `spans`: (begin, end) of each time in which the outputs play; between
    them the frames are seated again, and one kind may have a frame more. Returns the samples compared."""
    other, whole = [list(map(int, l.split())) for l in open(d + '/stereo.txt')], 0
    for begin, end in spans:
        a, b = [[l[i:-1] for l in lines if begin < l[-1] < end] for i, lines in ((1, dac), (0, other))]
        a, b = [x[next(i for i, l in enumerate(x) if any(l)):] for x in (a, b)]
        length = min(len(a), len(b)) - 4
        assert length > 60 and a[:length] == b[:length], 'the two kinds of output board do not play the same'
        whole += length
    return whole


def controller(d, two, dac, said):
    """What the controller of a DL32 has seen (controller_dl32.v): its start, a message of zeros that it throws away, no 48 V, and bit 2 of its status only without any link."""
    lines = open(d + '/preamp.txt').read().split('\n')
    assert lines[:2] == ['boot', '0 1 00000000'], lines
    assert not two or lines[2:4] == ['0F 0 1', 'restart 11 00 1001'], lines
    assert all(l.split()[1] == '00000000' for l in open(d + '/preamps.txt'))
    print(f'OK gateware at the pads of its board{", over port B while A has no link" * two}: {said}; version, PLL and converter resets as the controller wants them; both kinds of output board play '
          f'the same {stereo(d, dac)} samples')


def restart(d):
    """The processor alone started again while 48 V was on: neither the relays as they were nor a word that the controller sends for an
    old message may come out. Only the word after the new message, here without 48 V."""
    if CONTROLLER:                                           # not released any more, the message of before is gone; that of the new start comes, once
        assert open(d + '/preamp.txt').read().split('\n')[:4] == ['boot', '1 1', '0 0', '1 0 0 1 0'], open(d + '/preamp.txt').read()
        print('OK restart of the processor: no message of before is left for the controller, and no 48 V')
        return
    first, enabled, before, after, early = open(d + '/preamp.txt').read().split('\n')[:5]
    assert (first, enabled, early) == ('0 0', '0 1', '0'), 'the outputs were not on before the restart, or were without a release'
    assert before == '1 1 0 0 0', before
    word = sum(5 << 9 * i for i in range(INPUTS))
    assert after == '1 0 1 1 %0*x' % (CHAIN // 4, word), after
    print('OK restart of the processor with 48 V on: outputs off until the word for the new message, then on with it')


# As in board.c: the changes of the rate, when they begin, when the audio opens after that, how long before a new second.
PLAN, STEP, OPENS, NEXT, SECOND = 250, 990, 540, 300, 65
STAGES = [(96000, 0xC1), (44100, 0xC0), (88200, 0xC1), (48000, 0xC0)]
FIRST = OPENS + 170                                          # the audio comes from then on, when the rings have been emptied at every rate
FOUR = 8 if OUTPUTS > 8 else 1                               # the digital outputs, or 2 to 5 of a box without any (board.c)
FLOWS = {3: (2, {0: 1}), 5: (4, {FOUR + i: i for i in range(4)})}                    # receive flow: slots, output: slot


def value(flow, slot, date):
    return flow << 21 | slot << 19 | date & 0x7ffff


def offset(i):
    return (SECOND + 1) * STAGES[i][0] - (PLAN + i * STEP + OPENS + NEXT)


def prepare_rates(d):
    """The unit sets its rate by its own counter, so the sender has to know when: 192 samples after the levels have begun to go down."""
    rows, now, last = [(tick_ns(20), udp(4440, bytes(100 - 42)))], 0.0, 0
    for i, (rate, _) in enumerate(STAGES):
        begins = PLAN + i * STEP
        now += (begins + 192 - last) * 1e9 / (STAGES[i - 1][0] if i else RATE)       # when this stage has the new rate
        last = begins + 192
        for j in range(begins + FIRST, begins + STEP + 100, 16):
            date = j + offset(i)
            at = now + (j + 16 - last) * 1e9 / rate
            if j + 16 > begins + STEP + 192:
                break
            for f, (slots, _) in FLOWS.items():
                samples = b''.join(value(f, s, date + k).to_bytes(3, 'big') for k in range(16) for s in range(slots))
                rows.append((at + 20000 + 1000 * f, udp(14336 + f, struct.pack('>BII', 2, *divmod(date, rate)) + samples, sport=5000)))
    play(d + '/frames.hex', [(int(t / 10), f, 0) for t, f in sorted(rows)])
    play(d + '/frames_b.hex', [])


def rates(d):
    events = [l.split() for l in open(d + '/events.txt')]
    events = [(int(t), int(st), int(rate), int(ctl), int(dac, 16), faults, misread) for t, st, rate, ctl, dac, faults, misread in events]
    changes = [e for a, e in zip(events, events[1:]) if a[2] != e[2]]
    opened = [next(e for e in events if e[0] > c[0] and e[3] == 3) for c in changes]
    down = [c[0] - 195 * 10 ** 9 // c0[2] for c0, c in zip(changes, changes[1:])] + [1 << 60]       # the levels begin to go down
    assert [c[2] for c in changes] == [r for r, _ in STAGES] and all(c[3] == 0 for c in changes), changes
    # The DAC is told its speed while the audio is closed, and only when that changes.
    speeds = [] if CONTROLLER else [(e[0], e[4]) for a, e in zip(events, events[1:]) if a[4] != e[4]]
    speeds = [s for s in speeds if s[0] > changes[0][0]]
    assert CONTROLLER or [s for _, s in speeds] == [s for _, s in STAGES], speeds
    assert all(c[0] < s[0] < o[0] for c, s, o in zip(changes, speeds, opened)), (changes, speeds, opened)
    for o in opened:                                         # the PLL glides to the new rate while everything is closed
        after = next((e for e in events if e[0] > o[0]), o)
        assert o[5:] == after[5:], ('a converter has seen a wrong signal, or was misread, while the audio was open', o, after)

    # ADC to network: one sample a date, in every stage; second and sample as the unit's own time says at that rate.
    sent = [bytes.fromhex(l.split()[2]) for l in open(d + '/sent.txt')]
    assert all(map(fcs_ok, sent))
    count = [0] * len(STAGES)
    across, before = 0, None
    for at, p in zip((int(l.split()[1]) for l in open(d + '/sent.txt')), sent):
        i = max((k for k, o in enumerate(opened) if o[0] < at), default=None)
        if p[0] != 0x40 or i is None:
            continue
        rate = STAGES[i][0]
        sec, smp = struct.unpack('>II', p[43:51])
        date = sec * rate + smp
        assert smp < rate and date % 16 == 0, (sec, smp)
        across += smp + 16 > rate
        v = [int.from_bytes(p[k:k + 3], 'big') for k in range(51, len(p) - 4, 3)]
        for k in range(16):
            a, b, none, c = v[4 * k:4 * k + 4]
            n = a & (1 << COUNT) - 1
            assert (a >> COUNT, b >> COUNT, none, c >> COUNT) == (0, 5, 0, INPUTS - 1) and b - n == 5 << COUNT and c - n == INPUTS - 1 << COUNT, (rate, [hex(x) for x in v[:4]])
            assert before is None or before[0] != i or (date + k, n) == (before[1] + 1, before[2] + 1), 'an input sample is lost or twice'
            before = i, date + k, n
        count[i] += 1
    assert min(count) > 20 and across >= 1, (count, across)

    # What each output should play: the level goes up from the first sample on, nothing is missing until it goes down again.
    def expected(i, out):
        flow, slot = next((f, m[out]) for f, (_, m) in FLOWS.items() if out in m)
        m = Output()
        m.play(None)
        return [m.play(signed(value(flow, slot, j + offset(i)))) for j in range(PLAN + i * STEP + FIRST, PLAN + (i + 1) * STEP)]

    def compare(name, i, out, played):
        """`played`: (time, value) from this opening of the audio to the next change of the rate."""
        first = next(k for k, (_, v) in enumerate(played) if v)
        want = expected(i, out)
        lead = next(k for k, v in enumerate(want) if v)
        whole = min([k for k, (t, _) in enumerate(played) if t < down[i]][-1] - first - 4, len(want) - lead)
        got = [v for _, v in played[first:first + whole]]
        assert whole > 200 and got == want[lead:lead + whole], (name, STAGES[i], out, whole, got[:4], want[lead:lead + 4])
        tail = [abs(v) for _, v in played[first + whole + 14:]]
        assert i == len(STAGES) - 1 or all(b <= a for a, b in zip(tail, tail[1:])), 'more than a fade once the levels go down'
        return whole

    dac = [list(map(int, l.split())) for l in open(d + '/dac.txt')]
    fed = {out for _, outputs in FLOWS.values() for out in outputs}
    assert all(not any(l[1 + out] for out in range(ANALOGUE) if out not in fed) for l in dac if l[-1] > changes[0][0]), 'an output that nobody feeds plays'
    # The digital outputs, from the changes of the wires. In cycles of the PLL no pulse may be wrong, in a change of rate neither.
    cycles, mirrored = aes3.wires(d + '/aes.txt', 5) if DIGITAL else ([], True)
    edges = aes3.wires(d + '/aes.txt')[0] if DIGITAL else []
    pairs, said = [], []
    for c, t in zip(cycles, edges):
        frames, when = aes3.frames(c), dict(zip(c, t))
        pairs.append([(when[f[0]] / 1000, f[2], f[3]) for f in frames])
        said.append([(pairs[-1][k][0], pairs[-1][k + 191][0], aes3.says(status)) for k, status in aes3.blocks(frames)])
        assert all(s.valid and not s.user for f in frames for s in f[2:])
    assert mirrored
    ends = [c[0] for c in changes[1:]] + [1 << 60]
    compared = 0
    for i, (rate, _) in enumerate(STAGES):
        # Silent from before the change until the audio opens
        assert not any(any(l[1:-1]) for l in dac if changes[i][0] - 50_000 < l[-1] < opened[i][0]), 'a DAC output is heard in the change to %d' % rate
        assert not any(a.pcm or b.pcm for p in pairs for t, a, b in p if changes[i][0] - 50_000 < t < opened[i][0]), 'a digital output is heard in the change to %d' % rate
        compare('DAC', i, 0, [(l[-1], l[1]) for l in dac if opened[i][0] < l[-1] < ends[i]])
        for out in range(FOUR, FOUR + 4):
            line = [(f[0], signed(f[1 + out % 2].pcm)) for f in pairs[(out - 8) // 2]] if DIGITAL else [(l[-1], l[1 + out]) for l in dac]
            compared += compare('AES3' if DIGITAL else 'DAC', i, out, [x for x in line if opened[i][0] < x[0] < ends[i]])
        for p in said:
            rates_said = {r for a, b, r in p if a > opened[i][0] and b < ends[i]}
            assert rates_said == {rate}, (rate, rates_said)
    print(f'OK rates: 96, 44.1, 88.2 and 48 kHz at the pins, {sum(count)} audio packets sent, {across} across a second; ' + ('' if CONTROLLER else 'the DAC gets its speed while everything is silent; ') +
          f'{compared} samples ' + ('of the digital outputs right on the wires, their channel status says the rate' if DIGITAL else f'of outputs {FOUR + 1} to {FOUR + 4} right' + (f', {stereo(d, dac, [(o[0], e) for o, e in zip(opened, ends)])} the same on the stereo lines' if CONTROLLER else '')))


if __name__ == '__main__':
    {'prepare': prepare, 'check': check, 'prepare_two': prepare_two, 'check_two': check_two, 'restart': restart, 'prepare_rates': prepare_rates, 'rates': rates}[sys.argv[1]](sys.argv[2])
