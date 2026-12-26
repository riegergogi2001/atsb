#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Changes of the sample rate that take time: the outputs fade first (fw/outputs.c), and the sample counter goes on at the former
rate meanwhile. usage: test_rate_change.py <sgtest>

 - Clock slave, the master changes the rate in its beacons, and LV1 asks for it too, after the beacon or 1 to 10 ms before it, so
   that the beacon may arrive during the fade: whenever the SD16 says that it is locked, the counter that it
   reports must be that of the master, and it must be locked again within 1.6 s (10 exchanges, 100 ms apart).
 - Clock master, a configuration waits for its date: the date stands for an instant, which the change must not move.

The model has both counters as functions of time; the commands and the answers of the master follow from it."""
import struct
import sys
from test_sg import C1, MASTERS, BCAST, dna_mac, header, run_bench, s32

BENCH, M, MAC = sys.argv[1], MASTERS[0], dna_mac(0x3a)
RATES = [(96000, 48000), (88200, 44100), (48000, 96000), (48000, 44100), (44100, 48000), (44100, 88200)]
FADES = (0, 1000, 3000, 4000, 4400)                      # us


def frame(src, dst, h, body):
    return (dst + src + b'\x89\x08' + h + body).hex()


def counter(start, old, new, change):
    """Sample counter at a time in us: `start` at 0, rate `old` up to `change`."""
    return lambda t: int(start + (min(t, change) * old + max(0, t - change) * new) / 1000000)


def announce(who, rate):
    return frame(C1, MAC, header(3, 2, 0x66, 0x11, 2), struct.pack('<6sBBII', who, 1, 2, rate, 1))


def slave(old, new, fade, before, first=0):
    """The master changes `before` ms ahead of the beacon that says so, LV1 asks for it `first` ms ahead of it, or not at all if 0.
    (ms after that beacon, state, error in samples)"""
    told = 3000                                          # ms: this beacon has the new rate
    asked = told * 1000 + 600 - first * 1000             # us: the fade begins, nothing else is done until it ends
    loc = counter(1000, old, new, asked + fade)
    mas = counter(5000000, old, new, (told - before) * 1000)
    st = lambda t: loc(t) & 0xffffffff
    events = []                                          # (time at which it is dealt with, time stamp, command, true time asked for)

    def heard(t, f, true=None):
        events.append((asked + fade if asked < t < asked + fade else t, t, 'H %d %%d %s' % (st(t), f), true))
    heard(10000, announce(M, old))
    if first:
        heard(asked, announce(M, new))
    for ms in range(20, 7000, 10):
        t = ms * 1000
        turn = asked + fade if asked < t < asked + fade else t
        events.append((turn, turn, 'T %d %%d' % st(turn), None))
        # the answer to the request of this tick, if there was one: 100 us on the way, 100 us in the master, 100 us back
        heard(turn + 300, frame(M, MAC, header(3, 9, 9, 3, 9, minor=4), struct.pack('<7I', 0, st(turn), 0, mas(turn + 100), 0, mas(turn + 200), 0)))
        if ms % 100 == 0:
            heard(t + 600, frame(M, BCAST, header(0, 9, 9, 1, 9, minor=4), struct.pack(
                '<12I', mas(t + 500), 0, 0, 0, new if ms >= told else old, 0, 0, 0, 0, 1, 0, 1)))
        heard(t + 9000, frame(C1, MAC, header(3, 2, 0x66, 0x12, 2), b''), mas(t + 9000))
    events.sort(key=lambda e: e[:2])
    cmds = [cmd % (at // 1000) for at, _, cmd, _ in events]
    polls = [(stamp // 10000 * 10, i, true) for i, (_, stamp, _, true) in enumerate(events) if true is not None]
    got, out = run_bench(BENCH, cmds, ('IONIC', MAC.hex()), {'SGTEST_FADE': str(fade)}), []
    for ms, i, true in polls:
        f = bytes.fromhex(got[i][0][2:])
        if ms >= told or ms < told - max(before, first) - 10:        # in between, not everybody knows
            out.append((ms - told, struct.unpack_from('<I', f, 44)[0], s32(struct.unpack_from('<I', f, 72)[0] - true)))
    return out


def check_slave():
    ok = True
    for first, (old, new) in ((first, rates) for first in (0, 1, 3, 10) for rates in RATES):
        worst, longest = 0, 0
        for fade in FADES:
            for before in (1, 5, 40, 95):
                rows = slave(old, new, fade, before, first)
                assert all(state == 1 and abs(e) <= 3 for ms, state, e in rows if -500 < ms < 0), 'not locked before the change'
                worst = max([worst, *(abs(e) for ms, state, e in rows if ms >= 0 and state == 1)])
                longest = max(longest, max([0, *(ms for ms, state, _ in rows if ms >= 0 and state != 1)]))
        right = worst <= 3 and longest <= 1600
        print('  slave, %d to %d Hz%s: time base within %d samples whenever locked, locked again after %d ms: %s' % (
            old, new, ', LV1 %d ms before the beacon' % first if first else '', worst, longest, 'ok' if right else 'WRONG'))
        ok = ok and right
    return ok


def check_silent_master():
    """LV1 changes the rate, and the master is not heard until our counter has gone more than half way round: the slave locks to it
    in one second all the same."""
    ok = True
    for later in (70000, 2**31 - 70000, 2**31 + 1000, 2**32 - 70000):
        st, ms, mas = lambda i: (5000 + later + 4800 * i) & 0xffffffff, lambda i: 100 + later // 48 + 100 * i, lambda i: 777 + 4800 * i
        cmds = ['H 1000 10 ' + announce(M, 96000), 'H 5000 100 ' + announce(M, 48000)]
        for i in range(10):
            cmds += ['H %d %d %s' % (st(i), ms(i), frame(M, BCAST, header(0, 9, 9, 1, 9, minor=4), struct.pack('<12I', mas(i), 0, 0, 0, 48000, 0, 0, 0, 0, 1, 0, 1))),
                     'T %d %d' % (st(i), ms(i)),
                     'H %d %d %s' % (st(i), ms(i), frame(M, MAC, header(3, 9, 9, 3, 9, minor=4), struct.pack('<7I', 0, st(i), 0, mas(i), 0, mas(i), 0)))]
        cmds.append('H %d %d %s' % (st(10), ms(10), frame(C1, MAC, header(3, 2, 0x66, 0x12, 2), b'')))
        f = bytes.fromhex(run_bench(BENCH, cmds, ('IONIC', MAC.hex()))[-1][0][2:])
        ok = ok and struct.unpack_from('<I', f, 44)[0] == 1 and abs(struct.unpack_from('<I', f, 72)[0] - mas(10)) <= 1
    print('  slave, master silent for up to 2^32 samples after the change, then locked in a second: ' + ('ok' if ok else 'WRONG'))
    return ok


def check_pending():
    """The token that runs, asked with stream.get_rx_status, just before and at the date."""
    ok, cfg = True, struct.pack('<II', 1, 0x11110001) + bytes(36)
    req = lambda svc, op, body: frame(C1, MAC, header(3, svc, 0x64 + svc, op, 2), body)
    for old, new in RATES:
        for fade in FADES:
            loc = counter(1000, old, new, 100000 + fade)
            cmds = ['H %d 0 %s' % (loc(0), announce(MAC, old)), 'H %d 10 %s' % (loc(10000), req(1, 0x1e, cfg)), 'H %d 20 %s' % (loc(20000), req(1, 0x1c, struct.pack('<IH', 0x11110001, 0))),
                    'H %d 100 %s' % (loc(100000), announce(MAC, new))]
            env = {'SGTEST_FADE': str(fade)}
            at, = struct.unpack_from('<I', bytes.fromhex(run_bench(BENCH, cmds[:3], ('IONIC', MAC.hex()))[2][0][2:]), 40)
            due = 20000 + (at - loc(20000)) * 1000000 / old      # us; our counter is that of the network
            start = None
            for t in range(int(due) - 3000, int(due) + 3000, 50):
                f = run_bench(BENCH, cmds + ['H %d 300 %s' % (loc(t), req(1, 0x17, struct.pack('<HHI', 0, 16, 1)))], ('IONIC', MAC.hex()), env)[-1][0]
                if struct.unpack_from('<I', bytes.fromhex(f[2:]), 40)[0] == 0x11110001:
                    start = t - due
                    break
            right = start is not None and abs(start) <= 150
            ok = ok and right
            if not right or fade == FADES[-1]:
                print('  master, %d to %d Hz, %d us: the configuration starts %s us from its date: %s' % (old, new, fade, 'more than 3000' if start is None else '%d' % start, 'ok' if right else 'WRONG'))
    return ok


results = [check_slave(), check_silent_master(), check_pending()]
sys.exit(0 if all(results) else 1)
