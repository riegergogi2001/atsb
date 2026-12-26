#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Losses of the received streams in the reply to stream.get_rx_status (fw/sg_tables.c), byte by byte.

    test_tables.py <sgtest>

A record is 7 u32: number, packets lost, 0, gaps, 0, 0, arrival offset (8). The audio block counts per stream it takes, the reply lists all the streams but those of a
host driver (flags 0x0380): both numberings must meet. LV1 adds up the counts, so each loss may be given only once.
"""
import os
import struct
import subprocess
import sys

MAC, C1, SERV = bytes.fromhex('02533aaabbcc'), bytes.fromhex('0a0000000001'), bytes.fromhex('0a00000a0b0c')
MASTER, TOKEN = bytes.fromhex('001cd1aa0001'), 0x11110001
SERVER, HOST = 0x0020, 0x0380


def req(svc, op, body=b''):
    return MAC + C1 + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, svc, 0x64 + svc, op, 2, 0, 0) + body


def config(streams):
    """streams: (stream number, samples per packet, flags), one channel each; or a number of streams without channels"""
    if isinstance(streams, int):
        return struct.pack('<II', 1, TOKEN) + bytes(32) + struct.pack('<HH', 0, streams) + b''.join(
            SERV + struct.pack('<HHHHH', n, 0, 16, SERVER, 0) for n in range(streams))
    return struct.pack('<II', 1, TOKEN) + bytes(32) + struct.pack('<HH', 0, len(streams)) + b''.join(
        SERV + struct.pack('<HHHHHHH', n, 0, fpp, flags, 1, 0xF00, 0) for n, fpp, flags in streams)


def replies(prog, streams, losses, wanted, us_master=True):
    master = MAC if us_master else MASTER          # not us: never locked, no beacon comes
    frames = [(0, req(2, 0x11, struct.pack('<6sBBII', master, 1, 2, 48000, 1))), (100, req(1, 0x1e, config(streams))),
              (200, req(1, 0x1c, struct.pack('<IH', TOKEN, 0)))] + [
              (20000 + i, req(1, 0x17, struct.pack('<HHI', 0, w, 1))) for i, w in enumerate(wanted)]
    out = subprocess.run([prog, 'IONIC', MAC.hex()], input=''.join('H %d %d %s\n' % (st, st // 48, f.hex()) for st, f in frames),
                         capture_output=True, text=True, check=True, env={**os.environ, 'SGTEST_LOSSES': ' '.join('%x' % x for x in losses)}).stdout
    got = [bytes.fromhex(x[2:]) for x in out.splitlines() if x.startswith('F ')]
    return [g[36:] for g in got if g[12:14] == b'\x89\x08' and g[24] == 0x17]


def body(total, records):
    return struct.pack('<IIHH', 0, TOKEN, len(records), total) + b''.join(
        struct.pack('<7I', i, lost, 0, gaps, 0, 0, 8) for i, (lost, gaps) in enumerate(records))


def main():
    prog, w = sys.argv[1], lambda lost, gaps: gaps << 16 | lost
    normal = [(1, 16, SERVER), (2, 16, HOST), (3, 24, SERVER), (4, 32, SERVER), (5, 16, SERVER)]
    # stream 3 has a size that the audio block does not take: it is listed, and shifts the ones after it
    losses = [w(3, 1), w(500, 0), w(65535, 65535), w(0, 0)]
    four = [(3, 1), (0, 0), (65535, 65535), (0, 0)]
    tests = [
        ('counts of each stream, once', replies(prog, normal, losses, [16, 16]), [body(4, four), body(4, [(0, 0)] * 4)]),
        ('a stream not asked for keeps its counts', replies(prog, normal, losses, [1, 16]),
         [body(4, four[:1]), body(4, [(0, 0)] + four[1:])]),
        # nothing plays then: what the audio block counts is no loss
        ('clock not locked: nothing counted', replies(prog, normal, losses, [16], us_master=False), [body(4, [(0, 0)] * 4)]),
        # the longest reply that there is: 48 of the 58 streams that the longest set_config can name
        ('more streams than a reply takes', replies(prog, 58, losses, [60]), [body(58, [(3, 1), (500, 0), (65535, 65535)] + [(0, 0)] * 45)]),
        ('nothing lost: as before', replies(prog, normal, [0] * 4, [16]), [body(4, [(0, 0)] * 4)]),
    ]
    ok = True
    for name, got, want in tests:
        good = got == want
        ok &= good
        print('  %-44s %s' % (name, 'ok' if good else 'WRONG\n    got  %s\n    want %s' % ([g.hex() for g in got], [x.hex() for x in want])))
    print('OK' if ok else 'FAILED')
    sys.exit(0 if ok else 1)


main()
