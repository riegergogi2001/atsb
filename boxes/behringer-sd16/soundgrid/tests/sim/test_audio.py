#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Checks the bench of the audio path (sim/tb_audio.v): format of the packets sent, then the signal found again on the
outputs after the loop, and transmit streams 1 to 3.
Usage: test_audio.py <folder of the bench> [samples per packet: 8, 16 (default) or 32; or four values separated by
commas, transmit streams 0 to 3, stream 0 also giving the reception] [96: the bench was built with -DK96]"""
import math
import struct
import sys
import zlib

SIZES = [int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else [16]
SIZES = SIZES * 4 if len(SIZES) == 1 else SIZES
FPP = SIZES[0]
K96 = len(sys.argv) > 3
LAT, TOKEN, STREAM = 160 if K96 else 80 if FPP == 32 else 48, 0x12345678, 7
TONE = [round(0x200000 * math.sin(2 * math.pi * i / 32)) >> 2 for i in range(32)]     # -24 dB



def level(k):
    """What input k (odd) sends: its fixed ADC value in the bench at the gain written there, 8192 + 256 k."""
    return ((k + 1) << (16 if k < 8 else 11)) * (8192 + 256 * k) + 4096 >> 13


def half(v):
    """Output 7 plays at half level, rounded."""
    return v + 1 >> 1


def main():
    d = sys.argv[1]
    checks = []
    # one line per complete frame; the last one, cut by the end of the simulation, is left out
    every = [bytes.fromhex(x) for x in open(d + '/audio_tx.txt').read().split('\n')[:-1]]
    ok_crc = all(zlib.crc32(f[:-4]) == struct.unpack('<I', f[-4:])[0] for f in every)
    checks.append(('CRC of the %d packets sent' % len(every), ok_crc and len(every) > 100))
    frames = [f for f in every if f[5] == 0x01]                                   # stream 0, looped back
    others = {k: [f for f in every if f[5] == 0x10 + k] for k in (1, 2, 3)}
    # Rounds of 8 dates: a stream leaves when its size divides the next date, in the order 0 to 3.
    t_of = lambda f: struct.unpack_from('<I', f, 40)[0]
    end_of = lambda f: t_of(f) + SIZES[[0x01, 0x11, 0x12, 0x13].index(f[5])]
    order = [(end_of(f), [0x01, 0x11, 0x12, 0x13].index(f[5])) for f in every]
    checks.append(('packets of streams 0 to 3 in the order of their rounds (sizes %s)' % SIZES,
                   order == sorted(order) and len(set(order)) == len(order)))
    hdr = bytes.fromhex('025344380001001cd1aabbcc8908' '0105' '0300' '0110' '0100' '0100' '00' '00' '0000')
    ok_hdr = all(f[:28] == hdr and struct.unpack_from('<I', f, 28)[0] == TOKEN and f[32:40] == bytes(8)
                 and struct.unpack_from('<HH', f, 44) == (FPP, STREAM) and len(f) == 48 + 3 * 4 * FPP + 4 for f in frames)
    checks.append(('header, token, stream, length (3 channels)', ok_hdr))
    ts = [struct.unpack_from('<I', f, 40)[0] for f in frames]
    checks.append(('dates multiples of %d, one after the other' % FPP, all(t % FPP == 0 for t in ts)
                   and all(b - a == FPP for a, b in zip(ts, ts[1:]))))
    # Channels 0 and 2: the test signal, exact and continuous from one packet to the next. Channel 1: silence.
    ok_s, phase = True, None
    for f in frames[1:]:
        s = struct.unpack('<%df' % (3 * FPP), f[48:-4])
        if any(s[FPP:2 * FPP]):
            ok_s = False
        for ch in (0, 2):
            for i in range(FPP):
                v = round(s[ch * FPP + i] * (1 << 23))
                t = struct.unpack_from('<I', f, 40)[0] + i
                if phase is None:
                    phase = (TONE.index(v) - t) % 32 if TONE.count(v) == 1 else None
                elif v != TONE[(t + phase) % 32]:
                    ok_s = False
    checks.append(('float samples are the test signal, silence on the missing channel', ok_s and phase is not None))

    # Streams 1 to 3: same date as the packet of stream 0 of the period, header, length, channels.
    # Even inputs = test signal, odd ones = fixed value of the ADC (level).
    def chan(k, f, i):
        if k % 2:
            return [level(k)] * FPP
        t = struct.unpack_from('<I', f, 40)[0]
        return [TONE[(t + j + phase) % 32] for j in range(FPP)]
    def chan_k(k, f, n):
        if k % 2:
            return [level(k)] * n
        t = struct.unpack_from('<I', f, 40)[0]
        return [TONE[(t + j + phase) % 32] for j in range(n)]
    # Stream 3: no channel (clock stream of the master): header only, padded to 60 bytes, plus the FCS.
    inputs = [list(range(10)), list(range(10, 16))] if K96 else [[1], list(range(5, 16)) if SIZES[2] == 32 else list(range(16))]
    for k, ins in ((1, inputs[0]), (2, inputs[1]), (3, [])):
        fl, fk = others[k], SIZES[k]
        span = (ts[-1] - ts[0]) if ts else 0
        ok = phase is not None and abs(len(fl) * fk - len(frames) * FPP) <= max(fk, FPP)
        tk = [struct.unpack_from('<I', f, 40)[0] for f in fl]
        ok = ok and all(t % fk == 0 for t in tk) and all(b - a == fk for a, b in zip(tk, tk[1:]))
        for f in fl:
            n = len(ins)
            ok = ok and len(f) == (48 + 4 * fk * n if n else 60) + 4 and (n or not any(f[48:60])) and f[6:28] == frames[0][6:28] and f[28:40] == frames[0][28:40] \
                and struct.unpack_from('<HH', f, 44) == (fk, STREAM + k)
            if ok and n and f is not fl[0]:
                s = struct.unpack('<%df' % (n * fk), f[48:-4])
                for c, inp in enumerate(ins):
                    ok = ok and [round(v * (1 << 23)) for v in s[c * fk:(c + 1) * fk]] == chan_k(inp, f, fk)
        checks.append(('stream sent %d: %d channel(s) %s, %d samples, dates, header, stream %d' % (k, len(ins), ins, fk, STREAM + k), ok))

    lines = open(d + '/audio_dac.txt').read().split('\n')[:-1]
    hurt = lines.index('X')                                  # the damaged packet is on the wire
    rows = [[int(x) for x in line.split()] for line in lines if line != 'X']
    # The start of the stream fades in over 128 samples.
    live = [r for r in rows[:hurt] if ts[2] + LAT + 140 <= r[0] < ts[2] + 1000]        # the loop is cut at 25 ms
    # Output 6 = channel 0 of the stream, output 1 = channel 2. The output gives the sample dated `delay` earlier, plus
    # the time through the sequencer (one or two samples).
    delays = [x for x in range(LAT, LAT + 4)
              if all(r[1 + 1] == TONE[(r[0] - x + phase) % 32] and r[1 + 6] == half(r[1 + 1]) for r in live)]
    checks.append(('outputs 7 and 2: signal found again (7 at -6 dB), delay %s samples (set: %d)' % (delays, LAT),
                   len(delays) == 1 and len(live) > 500))
    # Damaged packet: counted, none of its samples played; the outputs fade during that packet, then come back over 128
    # samples (the last bits of the fade take some more). No step: from one sample to the next, never more than the signal itself does plus 1/16 of its peak.
    x = delays[0] if delays else LAT
    after = rows[hurt:hurt + LAT + 215]           # the loop is cut 5 ms later
    sent = lambda r, o: (half if o == 6 else int)(TONE[(r[0] - x + phase) % 32])
    good = lambda r, o: r[1 + o] == sent(r, o)
    for o in (6, 1):
        bad = [i for i, r in enumerate(after) if not good(r, o)]
        gap = range(bad[0], bad[0] + FPP) if bad else []
        fade = all(abs(after[i][1 + o]) <= abs(after[i - 1][1 + o]) for i in gap)
        checks.append(('damaged packet: output %d, %d samples replaced by a fade' % (o + 1, FPP), len(bad) >= FPP - 1 and fade))
        peak = (half if o == 6 else int)(max(TONE))
        steps = [abs(b[1 + o] - a[1 + o]) for a, b in zip(after, after[1:])]
        slope = max(abs(sent(b, o) - sent(a, o)) for a, b in zip(after, after[1:]))
        back = bad and bad[-1] - bad[0] < FPP + 190
        checks.append(('fade-in of output %d after the gap: exact again after %d samples, largest step %.3f of the peak (signal: %.3f)'
                       % (o + 1, bad[-1] - bad[0] + 1 - FPP if bad else 0, max(steps) / peak, slope / peak), back and max(steps) <= slope + peak / 16 + 2))
    checks.append(('damaged packet: counted once, one gap on each of the 3 outputs that it fed; stream 0: 1 gap, 1 packet lost, cleared',
                   open(d + '/audio_err.txt').read().split() == ['1', '3', '1,1', '0,0', '0,0', '0,0', '0']))
    checks.append(('other outputs silent', all(r[1 + c] == 0 for r in rows for c in (0, 2, 3, 4, 5, 7))))
    # Peaks: even inputs = test signal (0x080000), odd ones = ADC value of the channel, outputs 1 and 6 = that signal
    # received, other outputs at zero. Outputs 3 to 7 once read bits of other channels (overflow of the rank).
    pk = [int(x) for x in open(d + '/audio_pk.txt').read().split()]
    want = [0x080000 if i % 2 == 0 else level(i) for i in [*range(8, 16), *range(8)]] + [0x080000 if o in (1, 6) else 0 for o in range(8)]
    checks.append(('peaks of the 16 inputs and the 8 outputs %s' % ('' if pk == want else [hex(x) for x in pk]),
                   pk == want))
    tail = [r for r in rows if r[0] > rows[-1][0] - 150]
    checks.append(('silence after the end of the packets', all(v == 0 for r in tail for v in r[1:])))
    # 128 dates in the transmit buffer; a date is written about 16 cycles after its tick.
    age, late = (int(x) for x in open(d + '/audio_age.txt').read().split())
    checks.append(('transmit buffer: oldest sample sent %d dates old (128 kept), %d after the packet was due' % (age, late), 0 < age < 126))
    for name, ok in checks:
        print('  %-58s %s' % (name, 'right' if ok else 'WRONG'))
    sys.exit(0 if all(ok for _, ok in checks) else 1)


main()
