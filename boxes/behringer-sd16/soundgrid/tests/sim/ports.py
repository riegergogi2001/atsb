# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenarios ports* of test_top.py: port B as the backup of port A (sim/two_ports.v, rtl/eth/port_select.v).

  ports          clock master, normal mode, audio both ways: the cable of the port in use is pulled at several points of a frame,
                 to B and back. Only beacons of our own come back on B before the first time: they are enough
  ports-settle   the outputs meanwhile: a change of ports leaves them open, 13 ms without any cable closes them until the stream has
                 settled again, and then they open by themselves
  ports-slave    normal mode, clock slave: only a beacon of the master was heard on B. Every request of the scenario `ionic` is
                 then answered on B, as the firmware built for the host answers it. A is back: it stays on B
  ports-safe     the same on 17-24: the preamps stay locked
  ports-foreign  B in another network, both plugged in from the start: nothing is ever sent there. Both cables out, A back;
                 then A out again and SoundGrid appears on B
  ports-b        only B is plugged in from the start

What is always true: no two ports at once, every frame whole, the sample counter never stops, the audio packets are made without
a gap (those sent while the port is dead are lost), the controller is told "linked" as long as the port in use has a link and
reads its mailbox then, and the preamps change by its messages only.
"""
import os
import struct
import subprocess
import zlib

import sd16_status

BCAST = b'\xff' * 6
A, B, SAME, NOISE = 1, 2, 4, 8           # cables() of sim/two_ports.v
CABLES = object()                        # in the list of frames: something happens to the cables
GAP = 255                                # the point between two frames
# Points of a frame, in steps of 20 dibits: preamble, header, samples (3 times), check sequence, between two frames. The frame with 16
# channels has 4336 dibits.
POINTS = (1, 3, 20, 97, 215, 216, GAP, 160)

DEFINES = {
    'ports': "-DSEL_POS=0 -DTAIL_NS=3000000 -DSERVER -DPORTS -DPORTW=21",
    'ports-settle': "-DSEL_POS=0 -DTAIL_NS=1000000 -DSERVER -DPORTS -DPORTW=21",
    'ports-slave': "-DSEL_POS=0 -DTAIL_NS=6000000 -DPORTS -DPORTW=20",
    'ports-safe': "-DSEL_POS=2 -DTAIL_NS=6000000 -DPORTS -DPORTW=20",
    'ports-foreign': "-DSEL_POS=0 -DTAIL_NS=3000000 -DPORTS -DPORTW=17",
    'ports-b': "-DSEL_POS=0 -DTAIL_NS=6000000 -DBOOT_NS=10500000 -DPORTS -DPORTW=17 -DCABLES=2",
}


def frames(sc, pause, start, ionic):
    """The list for test_top.py. `start`: the first frames of `config-switch`, which start the audio; `ionic`: those of that scenario."""
    named = {n: (n, f, r) for n, f, r in ionic}

    def cables(what, point=0):
        return ('cables', CABLES, point << 8 | what)

    def wait(tenths):
        return ('pause', pause, tenths)
    if sc == 'ports':
        # The outputs open once the stream has settled (fw/settle.h, SETTLE_MS of the Makefile): before the first pull, and for good
        out = start + [wait(500), cables(B | SAME), wait(15), named['gain channel 11'], cables(A | B | SAME | NOISE), wait(40)]
        used = B
        for point in POINTS:
            used ^= 3
            out += [cables(used | SAME | NOISE, point), wait(12), cables(A | B | SAME | NOISE), wait(12)]
        return out + [cables(SAME | NOISE), wait(20), cables(used | SAME | NOISE), wait(20), named['48 V channel 16'], wait(30)]
    if sc == 'ports-settle':             # over to B at once; then no cable for longer than STOP_MS, 8 ms here, and SETTLE_MS, 24 ms, after it
        return start + [wait(500), cables(B | SAME | NOISE), wait(150), cables(SAME | NOISE), wait(130), cables(B | SAME | NOISE), wait(330)]
    if sc in ('ports-slave', 'ports-safe'):
        master, beacon = named['clock master announced'], named['beacon of the master (802.1Q)']
        rest = [x for x in ionic if x not in (master, beacon)]
        return [master, beacon, wait(5), cables(B | SAME), wait(10)] + rest[:6] + [cables(A | B | SAME | NOISE)] + rest[6:] + [wait(40)]
    first, second, third = named['presence (broadcast)'], named['list of services'], named['gain channel 11']
    if sc == 'ports-foreign':            # B in its own network from the first moment: the command comes before anything is sent
        return [cables(A | B | NOISE), wait(5), first, cables(B | NOISE), wait(100), cables(A | B | NOISE), wait(10), second,
                cables(0), wait(20), cables(A | B | NOISE), wait(10), third, wait(20), cables(B | NOISE), wait(40),
                # The switch sends to B what is for the SD16 once it was heard there. Without an address yet that is its next DHCP question.
                cables(B | SAME | NOISE), wait(50), named['capabilities'], wait(10)]
    return [first, second, third, cables(A | B | SAME), wait(20), named['capabilities'], cables(A | SAME), wait(40),
            cables(A | SAME | NOISE), wait(20), named['discovery ping'], wait(20)]


def cookie(f):
    """(operation, cookie) of a SoundGrid frame without a tag, else None."""
    return (f[24], struct.unpack_from('<Q', f, 28)[0]) if f[12:14] == b'\x89\x08' and len(f) >= 36 else None


class Log:
    """ports.txt with the frames of tx.txt."""

    def __init__(self, d):
        rows = [l.split() for l in open(os.path.join(d, 'ports.txt'))]
        self.of = lambda kind: [r[1:] for r in rows if r[0] == kind]
        self.sent = [bytes.fromhex(l) for l in open(os.path.join(d, 'tx.txt')).read().split()]
        self.tx = [tuple(map(int, r)) for r in self.of('tx')]                                    # start, port, dibits
        self.cable = [tuple(map(int, r)) for r in self.of('cable')]
        self.use = [(0, 0)] + [tuple(map(int, r)) for r in self.of('use') if int(r[0])]
        self.reg = [(0, 0)] + [tuple(map(int, r)) for r in self.of('reg') if int(r[0])]

    def at(self, rows, t):
        return [r for r in rows if r[0] <= t][-1][1]

    def frames(self, port=None, after=0, before=1 << 60):
        """(start, port, frame without its check sequence) of what was sent."""
        return [(t, p, f[:-4]) for (t, p, _), f in zip(self.tx, self.sent) if port in (None, p) and after <= t < before]


def always(log, sc):
    """What holds in every scenario: (name, right) for each."""
    whole = [(t, p, n) for (t, p, n), f in zip(log.tx, log.sent) if n != 32 + 4 * len(f) or zlib.crc32(f[:-4]) != struct.unpack('<I', f[-4:])[0]]
    changes = log.use[1:]
    res = [('never both ports, sample counter unbroken%s' % log.of('wrong')[:2], not log.of('wrong')),
           ('%d frames sent, %d on B, every one whole %s' % (len(log.tx), len(log.frames(1)), whole[:2]), not whole and len(log.sent) - len(log.tx) in (0, 1)),
           ('each frame on the port in use', all(p == log.at(log.use, t - 100) for t, p, _ in log.tx))]
    # Register 0x0F: bit 2, "port A without a link", which also stops the controller from reading gain and 48 V. Not while the LEDs flash
    # the mode at the start (8 ms), nor close to a change of the link; the port follows up to a
    # frame, 0.12 ms, later than the choice.
    told = [(int(t), int(v, 16) >> 2 & 1) for t, v in log.of('r0f')]
    edges = [t for t, _ in log.reg + log.use]
    told = [(t, v) for t, v in told if t > 14e6 and all(abs(t - e) > 130e3 for e in edges)]
    wrong = [(t, v) for t, v in told if v != 1 - (log.at(log.reg, t) >> log.at(log.use, t) & 1)]
    lost = sum(v for _, v in told)
    res.append(('controller told of the link of the port in use, %d times that there is none %s' % (lost, wrong[:2]), len(told) > 5 and not wrong))
    # Preamps: the word latched and the outputs, at each change.
    pre = [(int(t), int(w, 16) & 511, off) for t, w, off in log.of('pre')]
    boxes = [(int(t), int(p), w) for t, p, w in log.of('box')]
    if sc == 'ports-safe':
        res.append(('preamps locked, never a word nor an output', all(w == 0 and off == '1' for _, w, off in pre)))
    else:
        # The first word may be replaced by that of the first message before the mode is known, which releases the preamps.
        want = [0x101] + [0x180 + i + 1 for i in range(len(boxes))]
        words = [w for i, (_, w, _) in enumerate(pre) if w and (i == 0 or w != pre[i - 1][1])]
        offs = ''.join(o for i, (_, _, o) in enumerate(pre) if i == 0 or o != pre[i - 1][2])
        res.append(('preamp word changed by the %d messages only, outputs on once' % len(boxes), words in (want, want[1:]) and offs in ('10', 'x10', '0')))
    return res, boxes, changes


def gaps(log, changes):
    """Text about the time of each change: from the cable to the link register, to the pads, to the first frame."""
    out = []
    for t, port in changes:
        cable = [r for r in log.cable if r[0] <= t and not r[1] >> (1 - port) & 1]
        if not cable or not log.frames(port, t):
            continue
        reg = max(cable[-1][0], [r[0] for r in log.reg if r[0] <= t][-1])
        first, heard = log.frames(port, t)[0][0], [int(x[0]) for x in log.of('rx') if int(x[0]) > t]
        out.append((t, port, reg - cable[-1][0], t - reg, first - cable[-1][0], heard[0] - cable[-1][0] if heard else 0, cable[-1][2]))
    for t, port, a, b, c, h, n in out:
        print('  %6.2f ms to %s: cable to link register %5.1f us, to the port %5.1f us, first frame sent after %6.1f us, received after %6.1f us (dibit %d)' % (
            t / 1e6, 'AB'[port], a / 1e3, b / 1e3, c / 1e3, h / 1e3, n))
    return out


def check_streams(d, log, changes, lines):
    """Scenario ports: the audio packets each way."""
    res = []
    dates, ports = {}, {}
    for t, p, f in log.frames():
        if f[12:14] == b'\x89\x08' and f[20:25] == b'\x01\x00\x01\x00\x00':
            dates.setdefault(f[:6], []).append(struct.unpack_from('<I', f, 40)[0])
            ports.setdefault(f[:6], []).append((t, p))
    for dst, v in dates.items():
        res.append(('%d audio packets to %s, dates without a gap over %d changes' % (len(v), dst.hex(), len(changes)),
                    len(v) > 100 and all(y - x == 16 for x, y in zip(v, v[1:]))))
        # Lost: sent into the dead port, from the pull to the change; one more may be cut by the pull itself.
        for t, a, b, first, n in lines:
            lost = sum(t - a - b - 90000 <= x < t for x, _ in ports[dst])
            res.append(('  change at %.2f ms: %d packets of this stream lost' % (t / 1e6, lost), lost <= 2))
    # The outputs: the server gives channel c the samples {c, date}. Right before the first change, on B once the fades are
    # over (5 ms: the pause, then 128 samples), and after the last cable is back, they have the same delay: what comes in on B is played as before.
    # Channel 1 is so high up that its last bits still follow the fade: only its number is looked at.
    delays = [set(), set(), set()]
    edges = [c for c, _ in changes]
    parts = ((edges[0] - 1e6, edges[0]), (edges[0] + 5e6, edges[1]), (log.cable[-1][0] + 6e6, log.cable[-1][0] + 11e6))
    n = 0
    for row in open(os.path.join(d, 'dac.txt')):
        t, mt, on, v0, v1 = [int(x) for x in row.split()[:5]]
        for i, (lo, hi) in enumerate(parts):
            if on and lo < t < hi:
                delays[i].add((mt - v0, v1 >> 20))
                n += 1
    res.append(('outputs before, on B and at the end: %d samples, delay and channel %s' % (n, [sorted(x)[:3] for x in delays]),
                n > 200 and len(delays[0]) == 1 and delays[0] == delays[1] == delays[2]))
    return res


def check_settle(d, log):
    """Scenario ports-settle: a change of ports is no stop of the stream (fw/settle.h), a long time without any cable is one."""
    pull, out, back = [r[0] for r in log.cable]
    rows = [[int(x) for x in r.split()[:5]] for r in open(os.path.join(d, 'dac.txt'))]

    def heard(lo, hi):
        """Samples played between two times, and those of them that are sound."""
        r = [(t, v0 or v1) for t, _, on, v0, v1 in rows if lo < t < hi and on]
        return len(r), [t for t, sound in r if sound]
    ms = 1000000
    # The fade that ends every gap (rtl/audio/level.v) takes up to 5.2 ms to reach zero, so silence is asked for from 6 ms on.
    before, after, silent, end = heard(pull - 3 * ms, pull), heard(pull + 5 * ms, out), heard(out + 6 * ms, back + 23 * ms), heard(back, back + 40 * ms)
    opens = (end[1][0] - back) / 1e6 if end[1] else 0
    return [('sound before the pull: %d of %d samples' % (len(before[1]), before[0]), before[0] > 100 and len(before[1]) == before[0]),
            ('sound on B, 5 ms after the change and until the cables go: %d of %d samples' % (len(after[1]), after[0]), after[0] > 400 and len(after[1]) == after[0]),
            ('no cable for 13 ms: silent until the stream has settled again: %d of %d samples' % (len(silent[1]), silent[0]), silent[0] > 1000 and not silent[1]),
            ('then sound again by itself, %.1f ms after the cable is back' % opens, 24 <= opens <= 28 and len([t for t in end[1] if t > end[1][0]]) > 100)]


def check(d, sc, fl, mac, mode, dna, bench):
    """The whole check of one scenario. Returns the errors."""
    log = Log(d)
    con = open(os.path.join(d, 'console.txt'), encoding='latin-1').read()
    res, boxes, changes = always(log, sc)
    timed = gaps(log, changes)
    first = changes[0][0] if changes else 0
    res.append(('no address conflict seen', 'COLLISION' not in con or sc in ('ports-slave', 'ports-safe')))

    # Requests answered: by the port in use, and as the host's build of the firmware does. The clock state and the status record hold
    # moments of the simulation.
    asked = [(n, f) for n, f, r in fl if isinstance(f, bytes) and r and cookie(f) and 'synchro' not in n]
    out = subprocess.run([bench, 'IONIC', mac.hex()], input=''.join('H 0 0 %s\n' % f.hex() for n, f, _ in fl if isinstance(f, bytes)),
                         capture_output=True, text=True, check=True, env={**os.environ, 'SGTEST_DNA': '%x' % dna, 'SGTEST_MODE': str(mode)}).stdout
    host = {cookie(f): f for f in (bytes.fromhex(l[2:]) for l in out.splitlines() if l.startswith('F ')) if cookie(f)}
    got = {cookie(f): (t, p, f) for t, p, f in log.frames() if cookie(f)}
    for n, f in asked:
        k = cookie(f)
        want, (t, p, g) = host.get(k), got.get(k, (0, None, b''))
        same = want is not None and g == want + bytes(max(0, 60 - len(want))) or n in ('clock state', 'status record', 'activate_config A')
        res.append(('%s: answered on port %s' % (n, 'AB'[p] if p is not None else '-'), bool(g) and same))

    # 4 to 5 reads of 46 us until the link register shows it, then one frame of ours at most (1514 bytes and preamble: 122 us) where
    # SoundGrid was heard before. Where the unit sat on a port without a link and the other one gets its cable back, the link bit of the
    # PHY, which keeps a loss until it is read, shows it once more, and the link at the read after it: 184 us later. That is the last change of `ports`, when it went to A
    # with both cables out.
    came_back = [timed[-1]] if sc == 'ports' and len(timed) == 11 else []
    slow = [round(x[2] / 1e3) for x in timed if x[2] > (419e3 if x in came_back else 235e3)] + [round(x[3] / 1e3) for x in timed[:-1] if x[3] > 125e3]
    res.append(('time to the link register and to the port %s' % slow, not slow))
    used = [p for _, p in log.use]
    on_b = log.frames(1)
    ip = [f for _, _, f in on_b if f[12] == 8]
    if sc == 'ports':
        # With both cables pulled at once the loss on B may be read first: it still goes to A, whose loss is read 0.1 ms later.
        res += [('port in use: %s' % ''.join('AB'[p] for p in used), used in ([0] + [1, 0] * 4 + [1], [0] + [1, 0] * 5 + [1])),
                ('points of a frame at the pull: %s' % [x[-1] for x in timed], len({x[-1] // 500 for x in timed if x[-1] > 0}) >= 4),
                ('nothing on B before the first pull, its beacons came back there', log.cable[0][0] < on_b[0][0]),
                ('both cables out: "no link" told', sum(int(v, 16) >> 2 & 1 for t, v in log.of('r0f') if int(t) > log.cable[-2][0]) >= 1),
                ('gain on B, then 48 V: %s' % [b[1:] for b in boxes], [b[1] for b in boxes] == [0, 1, used[-1]] and boxes[1][2][16:24] == '01120101' and boxes[2][2][16:] == '0112010181010101')]
        res += check_streams(d, log, changes, [(t, a, b, c, n) for t, _, a, b, c, _, n in timed])
        told = [l[-1] for l in con.splitlines() if l.startswith('links')]
        res.append(('each change on the console', [x for i, x in enumerate(told) if not i or x != told[i - 1]] == ['AB'[p] for p in used]))
    if sc == 'ports-settle':
        res += [('one change, to B', used == [0, 1])] + check_settle(d, log)
    if sc in ('ports-slave', 'ports-safe'):
        record = sd16_status.records(got.get((0x16, 30), (0, 0, b''))[2])
        res += [('one change, to B, no return when A is back', used == [0, 1]),
                ('status record: both links, port B in use', bool(record) and record[0]['state'] & 7 == 7 and 'port B in use' in sd16_status.show(record[0])),
                ('address and web page on B: %d frames' % len(ip), len(ip) > 0),
                ('mailbox read on B: %s' % [b[1:] for b in boxes], len(boxes) >= 2 and boxes[-1][1] == 1 and boxes[-1][2] == '01010101010101010112010181010101')]
    if sc == 'ports-foreign':
        sg = log.cable[-1][0]            # SoundGrid appears on B
        res += [('nothing on B while it is in another network', not [t for t, _, _ in on_b if t < sg]),
                ('change once SoundGrid is there, not before: %s' % log.use[1:], used == [0, 1] and first > sg),
                ('gain read once A is back: %s' % [b[1] for b in boxes], len(boxes) == 2)]
    if sc == 'ports-b':
        res += [('B used after 8.2 ms of its link, not before', used == [0, 1, 0] and 8.1e6 < first < 8.8e6),
                ('nothing sent before, nothing on A until B is pulled', not log.frames(0, before=log.cable[1][0])),
                ('address and web page on B: %d frames' % len(ip), len(ip) > 0),
                ('back to A when SoundGrid is heard there', log.use[-1][0] > log.cable[-1][0]),
                ('gain read on B: %s' % [b[1:] for b in boxes], [b[1] for b in boxes] == [1, 1] and boxes[1][2][16:24] == '01120101')]
    errors = []
    for n, ok in res:
        print('  %-13s %-100s %s' % (sc, n, 'ok' if ok else 'WRONG'))
        if not ok:
            errors.append(n)
    return errors
