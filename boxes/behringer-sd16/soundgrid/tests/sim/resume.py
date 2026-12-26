# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenario `resume` of test_top.py: a received stream starts, loses a packet, stops shortly, stops for long, and comes back.

The outputs must wait until the stream has settled at its start and after the long stop (fw/settle.c), and after nothing else. The
waits are those of the Makefile: 24 ms for the 3 s of the unit, and a stop is 8 ms, 500 ms on the unit. Times are those of the
samples that the DAC gets, so all of the way counts: jitter buffer, level, converter."""
import os
import struct

SERV = bytes.fromhex('0a00000a0b0c')
C1 = bytes.fromhex('0a0000000001')
TOKEN = 0x11110001
OFF, ON, DROP = 0, 1, 2                  # orders to the server of the bench; it notes FIRST by itself
FIRST = 3
SETTLE_MS = 24
LEVELS = [8192, 4096, 8192, 8192, 8192, 8192, 8192, 4096] + [8192] * 4       # asked for while the outputs are still silent


def frames(mac, hdr, cfg_body, announce, levels, slave, pause, server):
    def req(svc, op, body, cookie):
        return mac + C1 + b'\x89\x08' + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body
    order = lambda n: ('server %d' % n, server, n)
    return [announce, levels,
            ('set_config', req(1, 0x1e, cfg_body(TOKEN, [(SERV, 0, 1, [0, 1])], [(SERV, 7, [(0xF00 + i, i) for i in range(8)])]), 2), True),
            ('activate_config', req(1, 0x1c, struct.pack('<IH', TOKEN, 0), 3), True), *slave, ('pause', pause, 600),
            order(DROP), ('pause', pause, 60),
            order(OFF), ('pause', pause, 40), order(ON), ('pause', pause, 80),
            order(OFF), ('pause', pause, 140), order(ON), ('pause', pause, 360)]


def check(got, mac):
    return []                            # the DAC tells: check_outputs()


def check_outputs(d):
    rows = [[int(x) for x in l.split()] for l in open(os.path.join(d, 'dac.txt'))]
    log = [[int(x) for x in l.split()] for l in open(os.path.join(d, 'server.txt'))]
    ms = lambda t: t / 1e6
    # Above -60 dBFS: the fade of a gap takes 5 ms to reach an exact zero.
    sound = [r[0] for r in rows if any(8192 < v < (1 << 24) - 8192 for v in r[3:])]
    first = [t for t, n in log if n == FIRST]
    drop, = (t for t, n in log if n == DROP)
    offs = [t for t, n in log if n == OFF]
    # ms from the first packet to the first sound: 1.3 ms, the buffer less the packet itself, and the converters. What came before a short stop has been played
    # when it is over.
    wait = [ms(next((s for s in sound if s > t + 100000), 1 << 60) - t) for t in first]
    # the longest silence, in ms, from an instant until 6 ms after it: a cut that is no stop
    def longest(t, until):
        s = [t] + [x for x in sound if t < x < t + until] + [t + until]
        return ms(max(b - a for a, b in zip(s, s[1:])))
    end = rows[-200:]
    exact = all(abs((v - (1 << 24) if v >> 23 else v) - ((c << 20 | (r[3] & 0xfffff)) * g / 8192)) <= 1 for r in end for c, (v, g) in enumerate(zip(r[3:], LEVELS)))
    # The program counts whole ms: a packet late in one of them makes the wait shorter by up to 1 ms (fw/settle.c).
    res = [('three starts of the stream', len(first) == 3 and len(offs) == 2, log),
           ('silent for %.1f ms after its first packet' % wait[0], SETTLE_MS - 1 < wait[0] <= SETTLE_MS + 5, ''),
           ('a packet lost: %.1f ms of silence' % longest(drop, 6000000), longest(drop, 6000000) < 1, ''),
           ('stopped for 4 ms: sound %.1f ms after it is back' % wait[1], 1.3 <= wait[1] <= 2.5, ''),
           ('stopped for 14 ms: silent for %.1f ms after it is back' % wait[2], SETTLE_MS - 1 < wait[2] <= SETTLE_MS + 5, ''),
           ('then every sample of the server, at the level asked for', exact, end[-1])]
    for name, ok, detail in res:
        print('  %-14s %-86s %s' % ('resume', name, 'right' if ok else 'WRONG %s' % (detail,)))
    return ['resume: ' + name for name, ok, _ in res if not ok]
