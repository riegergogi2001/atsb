#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Checks the programming of the audio block (sg_audio_program) on a synthetic set_config in the format recorded with
LV1 (docs/protocols/soundgrid/index.md): transmitted header, channels, received streams, map, token, offset, packet
sizes per stream, refusal of the streams beyond the limits; above 50 kHz: cut in mode 3, and in
mode 2 the LV1 server first, and to another receiver what still fits.
Usage: test_audioprog.py <audioprog executable>"""
import struct
import subprocess
import sys

TOKEN = 0xEE245D03
MASTER = bytes.fromhex('001cd1aa0001')
SERV = bytes.fromhex('0a00000a0b0c')


def tx(dst, idx, stream, chans, fpp=16, flags=0x40):
    e = dst + struct.pack('<HHHHHHH', idx, stream, 0, fpp, flags, 0, len(chans)) + struct.pack('<%dH' % len(chans), *chans)
    return e + bytes(-len(e) % 4)


def rx(src, stream, pairs, fpp=16, flags=0):
    return src + struct.pack('<HHHHH', stream, 0, fpp, flags, len(pairs)) + b''.join(struct.pack('<HH', a, b) for a, b in pairs)


def body(txs, rxs):
    head = struct.pack('<II', 1, TOKEN) + bytes(32) + struct.pack('<HH', len(txs), len(rxs))
    return head + b''.join(txs) + b''.join(rxs)


def run(exe, b, rate=48000, slave=0, mode=2):
    out = subprocess.run([exe, str(rate), str(slave), str(mode)], input=b, capture_output=True, check=True).stdout.decode().split('\n')
    regs = [(int(a), int(v, 16)) for a, v in (l.split() for l in out if l and not l.startswith('R'))]
    r = [l for l in out if l.startswith('R')][0].split()
    return regs, int(r[1]), int(r[2])


exe = sys.argv[1]
b = body([tx(MASTER, 0, 5, [0, 17, 3]),            # 3 channels: input 1, AES input (absent from the SD16), input 4
          tx(SERV, 1, 2, list(range(17))),          # 17 channels: refused (16 at most)
          tx(SERV, 2, 7, [7, 6], fpp=24),           # 24 samples per packet: unknown to the block, refused
          tx(SERV, 3, 9, [7]),                      # taken as second stream
          tx(SERV, 4, 10, [0, 1]),                  # third
          tx(MASTER, 5, 11, list(range(12))),       # fourth, 12 channels
          tx(SERV, 6, 12, [2])],                    # fifth valid stream: refused (4 at most)
         [rx(MASTER, 0, [(0, 0)]), rx(SERV, 1, [(0xF00, 4), (0xF01, 5), (0xF02, 9), (0xF03, 6)])])
regs, ntx, nrx = run(exe, b)
last = {}
hdr = {k: bytearray(48) for k in range(4)}
maps = set()
for a, v in regs:
    if a == 13:
        hdr[v >> 14 & 3][v >> 8 & 63] = v & 0xFF
    elif a == 12:
        if v & 8:
            maps.add(v & 0x7FF)
    else:
        last[a] = v
h0 = bytes(hdr[0])
checks = [
    ('4 streams sent, 2 received', (ntx, nrx) == (4, 2)),
    ('header: destination, source, EtherType, service, token, 16 samples, stream 5',
     h0[:6] == MASTER and h0[6:12] == bytes.fromhex('025344380001') and h0[12:14] == b'\x89\x08'
     and h0[14:28] == bytes.fromhex('0105030001100100010000000000') and struct.unpack_from('<I', h0, 28)[0] == TOKEN
     and struct.unpack_from('<HH', h0, 44) == (16, 5)),
    ('second stream sent: stream 9 to the server', bytes(hdr[1][:6]) == SERV and struct.unpack_from('<H', hdr[1], 46)[0] == 9),
    ('channels of stream 0: input 0, silence, input 3', last[14] == 0x300 and last[19] == 0 and last[23] == 0xFFFA),
    ('streams sent 3 and 4: streams 10 and 11, destinations', bytes(hdr[2][:6]) == SERV and bytes(hdr[3][:6]) == MASTER
     and struct.unpack_from('<H', hdr[2], 46)[0] == 10 and struct.unpack_from('<H', hdr[3], 46)[0] == 11),
    ('channels of streams 3 and 4 (registers 16 and 17)', last[16] == 0x10 and last[25] == 0xFFFC
     and last[17] == 0x76543210 and last[22] == 0xBA98 and last[26] == 0xF000),
    ('streams sent are on, with their number of channels',
     (last[8], last[9], last[10], last[11]) == (0x23, 0x21, 0x22, 0x2C)),
    ('streams received: source (last 3 bytes) and number', last[4] == 0x800100AA and last[5] == 0x810C0B0A),
    ('map: stream 0 rank 0 -> output 1, stream 1 ranks 0, 1, 3 -> 5, 6, 7, and rank 2 -> 10, a digital one', maps == {0x008, 0x10C, 0x11D, 0x13E, 0x529}),
    ('token, offset 0 as master, delay 80, reception on',
     last[3] == TOKEN and last[1] == 0 and last[2] == 80 and last[0] == 1),
    ('register 18: 16 samples for the 4 streams sent and the 2 received', last[18] == 0x555),
]
regs, ntx, nrx = run(exe, b, slave=1)
checks.append(('slave: the offset is that of the master', [v for a, v in regs if a == 1][-1] == 0x12345))
# Slave not locked yet: its dates are not the master's, nothing is sent; the reception is programmed (issue 5: 0.9 s
# of badly dated packets to the server when the device became a slave).
regs, ntx, nrx = run(exe, b, slave=3)
checks.append(('slave not locked: nothing sent, reception programmed',
               (ntx, nrx) == (0, 2) and all(v == 0 for a, v in regs if a in (8, 9, 10, 11))))
# Master after having been a slave: the time base followed is kept for the beacons, the audio must be dated in it too
# (bug seen on the board with a real clock master, 2026-12-14).
regs, ntx, nrx = run(exe, b, slave=2)
checks.append(('master after slave: offset kept, as in the beacons', [v for a, v in regs if a == 1][-1] == 0x777))
# Mixed sizes: each stream keeps its own (server at 8 or 32, PC driver at 16 here).
for fpp, code, lat in ((8, 0, 80), (32, 2, 80)):
    b2 = body([tx(MASTER, 0, 5, [0, 1], fpp=fpp), tx(SERV, 1, 6, [2], fpp=16), tx(SERV, 2, 7, [3], fpp=fpp)],
              [rx(MASTER, 0, [(0, 0)], fpp=fpp), rx(SERV, 1, [(0, 1)], fpp=16)])
    regs, ntx, nrx = run(exe, b2)
    l2 = {}
    h2 = {k: bytearray(48) for k in range(4)}
    for a, v in regs:
        if a == 13:
            h2[v >> 14 & 3][v >> 8 & 63] = v & 0xFF
        elif a != 12:
            l2[a] = v
    want18 = code | 1 << 2 | code << 4 | code << 8 | 1 << 10
    checks.append(('%d and 16 samples mixed: all taken, register 18 %#x, delay %d, headers' % (fpp, want18, lat),
                   (ntx, nrx) == (3, 2) and l2[18] == want18 and l2[2] == lat
                   and struct.unpack_from('<HH', h2[0], 44) == (fpp, 5)
                   and struct.unpack_from('<HH', h2[1], 44) == (16, 6)
                   and struct.unpack_from('<HH', h2[2], 44) == (fpp, 7)))
# Clock stream: as master, LV1 asks for a transmit stream with no channel to the server (16 samples). It is taken and
# switched on with 0 channels, all silent (code 8): the block sends the header only.
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 3, [])], []))
l3 = {a: v for a, v in regs if a not in (12, 13)}
checks.append(('stream without channels (clock stream): taken, on with 0 channels, all silent',
               (ntx, nrx) == (1, 0) and l3[8] == 0x20 and l3[23] == 0xFFFF))
# Clock stream beside real audio (github.com/normanalie/OpenStagebox/issues/17): what a master gets once inputs are patched, if LV1 keeps a
# separate clock stream. Both are taken, each with its own header; the clock stream may also run at 8 or
# 32 samples per packet (server buffer), which only shows in register 18 and in its header.
for fpp, code in ((8, 0), (16, 1), (32, 2)):
    regs, ntx, nrx = run(exe, body([tx(SERV, 0, 4, list(range(16))), tx(SERV, 1, 3, [], fpp=fpp)], [rx(SERV, 2, [(0, 0)])]))
    l5 = {a: v for a, v in regs if a not in (12, 13)}
    h5 = bytes(v & 0xFF for a, v in regs if a == 13 and v >> 14 == 1)
    checks.append(('16 channels and a clock stream of %d samples: both taken, header of the clock stream' % fpp,
                   (ntx, nrx) == (2, 1) and (l5[8], l5[9]) == (0x30, 0x20) and l5[23] == 0 and l5[24] == 0xFFFF
                   and l5[18] == (1 | code << 2 | 1 << 8) and h5[:6] == SERV and h5[12:28] == bytes.fromhex('89080105030001100100010000000000')
                   and struct.unpack_from('<I', h5, 28)[0] == TOKEN and h5[32:44] == bytes(12)
                   and struct.unpack_from('<HH', h5, 44) == (fpp, 3)))
# Frame length: 11 channels of 32 samples fit (1456 bytes), 12 do not (1584).
regs, ntx, nrx = run(exe, body([tx(SERV, 0, 3, list(range(12)), fpp=32), tx(SERV, 1, 4, list(range(11)), fpp=32)], []))
l4 = {a: v for a, v in regs if a not in (12, 13)}
checks.append(('32 samples: 12 channels refused (frame too long), 11 taken', (ntx, nrx) == (1, 0) and l4[8] == 0x2B))
for mode in (3,):
    regs, ntx, nrx = run(exe, b, rate=96000, mode=mode)
    checks.append(('96 kHz, mode %d: everything off' % mode, (ntx, nrx) == (0, 0) and all(v == 0 for a, v in regs if a in (0, 8, 9, 10, 11))))


# Above 50 kHz in mode 2: the LV1 server gets all of its audio, whatever the order, another receiver what fits beside it;
# clock streams to all.
PC, REC = bytes.fromhex('0a00000a0b0d'), bytes.fromhex('0a00000a0b0e')


def sent(txs, rxs=(), rate=96000):
    """(destination, stream, channels) of the streams switched on, and streams received."""
    regs, ntx, nrx = run(exe, body(list(txs), list(rxs)), rate=rate)
    r, h = {}, {k: bytearray(48) for k in range(4)}
    for a, v in regs:
        if a == 13:
            h[v >> 14 & 3][v >> 8 & 63] = v & 0xFF
        else:
            r[a] = v
    return [(bytes(h[t][:6]), h[t][46], r[8 + t] & 31) for t in range(4) if r[8 + t] & 0x20], nrx, r


def both(name, txs, want, rxs=()):
    """The same streams taken when the configuration is listed the other way round. Those of the server (the first of `want`) and the clock
    streams are sent first, in the order listed, then the others, the last listed first."""
    for how, l in (('', txs), (', listed the other way', txs[::-1])):
        got = sent(l, rxs)[0]
        w = [x for x in [(t[:6], t[8], struct.unpack_from('<H', t, 18)[0]) for t in l] if x in want]
        after = [x for x in w if x[2] and x[0] != want[0][0]]
        w = [x for x in w if x not in after] + after[::-1]
        checks.append(('96 kHz, %s%s' % (name, how), got == w and len(got) == len(want)))


A, B = list(range(10)), list(range(10, 16))
server = [tx(SERV, 0, 1, A, 32, 0x40), tx(SERV, 1, 2, B, 32, 0x40)]
took = [(SERV, 1, 10), (SERV, 2, 6)]
driver = [tx(PC, 2, 3, A, 32, 0x380), tx(PC, 3, 4, B, 32, 0x380)]
both('16 inputs to the server, 10 to a computer: all', driver[:1] + server, took + [(PC, 3, 10)])
both('16 inputs to the server, 6 to a computer: all', driver[1:] + server, took + [(PC, 4, 6)])
got = sent(driver + server)[0]
checks.append(('96 kHz, 16 inputs to each: the server all, the computer its first stream', got == took + [(PC, 3, 10)]))
both('2 inputs to the server, 16 to a computer: all', driver + [tx(SERV, 0, 1, [0, 1], 32, 0)], [(SERV, 1, 2), (PC, 3, 10), (PC, 4, 6)])
unmarked = [tx(PC, 2, 3, A, 32, 0x40), tx(PC, 3, 4, B, 32, 0x40)]
fast = [tx(SERV, 0, 1, A, 8, 0x40), tx(SERV, 1, 2, B, 8, 0x40)]
both('no mark on what we send, the server feeds our outputs: the server', [tx(PC, 2, 3, list(range(11)), 32, 0x40)] + fast, took, [rx(SERV, 9, [(0xF00, 0)], 32, 0x20), rx(PC, 8, [(0, 1)], 32, 0x380)])
both('no mark at all: the most channels', [tx(PC, 2, 3, list(range(11)), 32)] + fast, took)
got = sent([tx(PC, 0, 3, [0, 1], 32), tx(SERV, 1, 1, [0, 1], 32)])[0]
checks.append(('96 kHz, no mark and the same number of channels: the first listed', got == [(PC, 3, 2), (SERV, 1, 2)]))
clocks = [tx(PC, 4, 5, [], 32, 0), tx(REC, 5, 6, [], 32, 0)]
both('clock streams of two other receivers: kept, no stream left for their audio', driver + clocks + server,
     took + [(PC, 5, 0), (REC, 6, 0)])
got, nrx, r = sent(driver + server, [rx(SERV, 9, [(0xF00 + i, i) for i in range(8)], 32, 0x20), rx(PC, 8, [(0, 1)], 32, 0x380)])
checks.append(('96 kHz: received streams not limited, 8 outputs, delay 160, 32 samples a packet',
               nrx == 2 and r[2] == 160 and r[18] == 0xA8A and r[0] == 1 and got == took + [(PC, 3, 10)]))
got = sent([tx(SERV, 0, 1, list(range(16)), 16), tx(SERV, 1, 2, [16, 17], 16), tx(SERV, 2, 3, [0], 16), tx(SERV, 3, 4, [], 16)])[0]
checks.append(('96 kHz: 18 channels at most, the clock stream after them kept', got == [(SERV, 1, 16), (SERV, 2, 2), (SERV, 4, 0)]))
got = sent([tx(PC, 0, 1, A, 32, 0x380), tx(SERV, 1, 2, A, 32), tx(REC, 2, 3, A, 32), tx(SERV, 3, 4, B, 32)], rate=48000)
checks.append(('48 kHz: four streams to three receivers, as before', [x[0] for x in got[0]] == [PC, SERV, REC, SERV] and got[2][2] == 80))
# The line: 4,000 bytes in 32 samples. The server with 11 + 5 channels and the clock stream of the recorder leave room for a stream of
# 11 channels with 16 samples a packet, and of 5 with 8.
for fpp, most in ((8, 5), (16, 11), (32, 11)):
    lv1 = [tx(SERV, 0, 1, list(range(11)), fpp), tx(SERV, 1, 2, list(range(11, 16)), fpp)]
    beside = [tx(REC, 2, 3, [], fpp, 0)]
    for n in (5, 11):
        want = [(SERV, 1, 11), (SERV, 2, 5), (REC, 3, 0)] + [(REC, 4, n)] * (n <= most)
        both('LV1 with %d samples a packet, 11 + 5 channels: %d to a recorder%s' % (fpp, n, '' if n <= most else ' refused'),
             lv1 + beside + [tx(REC, 3, 4, list(range(n)), 32, 0x380)], want)
eight = list(range(8))
both('8 inputs to each, the case of an SD8, 8 samples a packet', [tx(SERV, 0, 1, eight, 8), tx(REC, 1, 2, eight, 8, 0x380), tx(REC, 2, 3, [], 8, 0)],
     [(SERV, 1, 8), (REC, 2, 8), (REC, 3, 0)])
for name, ok in checks:
    print('  %-78s %s' % (name, 'right' if ok else 'WRONG'))
sys.exit(0 if all(ok for _, ok in checks) else 1)
