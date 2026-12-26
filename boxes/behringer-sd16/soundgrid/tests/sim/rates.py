# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenario `rates` of test_top.py: 44.1, 96, then 48 kHz as clock master, with everything running.

The models of the converters number their samples and the server of the bench dates its own, each with its channel
in the top bits: a sample lost, repeated, stale, or of another channel or rate cannot pass for the right one. The
controller changes the rate, then sends a new configuration a little later, as LV1 does. At 96 kHz a computer asks
for 16 inputs too and is listed first: only its clock stream may be sent. With the clock stream of a recorder that
makes 4 streams, the most there can be: the longest preparation of a switch.
"""
import os
import struct

SERV, PC, REC = bytes.fromhex('0a00000a0b0c'), bytes.fromhex('0a00000a0b0d'), bytes.fromhex('0a00000a0b0e')
C1 = bytes.fromhex('0a0000000001')
A, B = list(range(10)), list(range(10, 16))
INPUTS = int(os.environ.get('INPUTS', 16))       # 8 on an SD8: the channels above them are sent, silent
RX = [(SERV, 7, [(0xF00 + i, i) for i in range(8)])]
# (rate, token, samples per packet, delay of the outputs, streams asked for, result of each)
STEPS = [
    (44100, 0x11110001, 16, 80, [(SERV, 0, 1, A), (SERV, 1, 2, B), (PC, 2, 3, [])], [0, 0, 0]),
    (96000, 0x22220002, 32, 160, [(PC, 0, 4, A), (PC, 1, 5, B), (SERV, 2, 1, A), (SERV, 3, 2, B), (PC, 4, 3, []), (REC, 5, 6, [])],
     [0x27, 0x27, 0, 0, 0, 0]),
    (48000, 0x33330003, 16, 80, [(SERV, 0, 1, A), (SERV, 1, 2, B), (PC, 2, 3, [])], [0, 0, 0]),
]
NOTHING = b''


def frames(mac, hdr, cfg_body, pause, slave, steps=STEPS, rx=RX, settle=70):
    """The commands of the controller, and at 96 kHz the time requests of a slave; `hdr`, `cfg_body`, `pause` and the
    requests `slave` come from test_top.py. `settle`: the pause between a change of rate and the configuration, in which the inputs come back."""
    def req(svc, op, body, cookie):
        return mac + C1 + b'\x89\x08' + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body
    out = []
    for i, (rate, token, fpp, _, txs, _) in enumerate(steps):
        out += [('rate %d' % rate, req(2, 0x11, struct.pack('<6sBBII', mac, 1, 2, rate, 1), 0x10 * i + 1), True),
                # Longer than the fade before the change: the configuration that follows starts after 11 ms here, 235 ms on the unit.
                ('pause', pause, settle if i else 0),
                ('set_config %08x' % token, req(1, 0x1e, cfg_body(token, txs, rx, fpp), 0x10 * i + 2), True),
                ('activate_config %08x' % token, req(1, 0x1c, struct.pack('<IH', token, 0), 0x10 * i + 3), True),
                # At the start the outputs wait from the first packet on, later from the change of rate.
                ('pause', pause, 350 if i else 550),
                # LV1 polls the losses: the first answer clears what the change itself has lost
                ('get_rx_status', req(1, 0x17, struct.pack('<HHI', 0, 16, 1), 0x10 * i + 4), True), ('pause', pause, 90),
                ('get_rx_status', req(1, 0x17, struct.pack('<HHI', 0, 16, 1), 0x10 * i + 5), True)]
        out += slave if rate == 96000 and 96000 not in [s[0] for s in steps[:i]] else []       # their cookies are numbers from 0x100 on, once
    return out


def report(res):
    for name, ok, detail in res:
        print('  %-14s %-86s %s' % ('rates', name, 'right' if ok else 'WRONG %s' % (detail,)))
    return ['rates: ' + name for name, ok, _ in res if not ok]


def audio(got):
    """(destination, stream, date, token, samples per packet, {channel: 24-bit samples}) of each audio packet."""
    for f in got:
        if f[12:14] == b'\x89\x08' and f[20:25] == b'\x01\x00\x01\x00\x00':
            date, fpp, stream = struct.unpack_from('<IHH', f, 40)
            n = (len(f) - 48) // (4 * fpp) if len(f) > 60 else 0
            s = [round(x * (1 << 23)) & 0xffffff for x in struct.unpack_from('<%df' % (n * fpp), f, 48)]
            yield f[:6], stream, date, struct.unpack_from('<I', f, 28)[0], fpp, [s[c * fpp:(c + 1) * fpp] for c in range(n)]


RAMP = 512                                # samples that an input takes from silence to 0 dB (rtl/audio/level.v)


def check_inputs(packets, steps):
    """Every sample sent, those between a change of rate and the next configuration too: from the change until the converter link
    works again an input is digital silence, then it comes back with its ramp, then it is exact. In the wrong speed the ADC gives
    anything, up to full scale (converters.v: 0x555555). Returns results for report()."""
    runs, res = {}, []
    for dst, stream, date, token, fpp, chans in packets:
        inputs = next((t[3] for t in next(s for s in steps if s[1] == token)[4] if (t[0], t[2]) == (dst, stream)), [])
        for inp, s in zip(inputs, chans):
            runs.setdefault(inp, {}).update({date + j: v for j, v in enumerate(s)})
    wrong, silent, ramps = [], [], 0
    for inp, at in sorted(runs.items()):
        dates = sorted(at)
        right = lambda d: at[d] >> 20 == inp and at[d] & 0xfffff
        exact = {d for d in dates if right(d) and any((at.get(d + k, 0) - at[d] - k) & 0xffffff == 0 for k in (-1, 1))}
        begin = None                      # first sample after a silence
        for i, d in enumerate(dates):
            if not at[d]:
                begin = None
                silent.append(d)
                continue
            if i and dates[i - 1] == d - 1 and not at[d - 1]:
                begin, ramps = d, ramps + 1
            if begin is not None and d < begin + RAMP:
                # The ADC numbers its samples: what this one was follows from the first one behind the ramp
                n = at.get(begin + RAMP)
                if n is None:
                    continue              # the streams stop within the ramp
                x = inp << 20 | (n - (begin + RAMP - d)) & 0xfffff
                x -= (x >> 23) << 24
                v = at[d] - (at[d] >> 23 << 24)
                if n >> 20 != inp or abs(v - x * (d - begin + 1) / RAMP) > abs(x) / RAMP + 2:
                    wrong.append((inp + 1, d, hex(at[d]), 'ramp'))
            elif d not in exact:
                wrong.append((inp + 1, d, hex(at[d])))
    res.append(('all inputs, changes of rate included: %d samples sent that no input gave, %d of silence' % (len(wrong), len(silent)), not wrong and silent, wrong[:4]))
    res.append(('each input comes back with a ramp after a change: %d ramps' % ramps, ramps >= INPUTS * (len(steps) - 1), ''))
    return res


def check_streams(got, mac, steps=STEPS, rx=RX):
    """Replies, then every packet sent under each token: receivers, dates, samples of the 16 inputs."""
    replies = {}
    for f in got:
        if f[6:12] == mac and f[12:14] == b'\x89\x08' and f[14 + 11] & 0x80:
            replies[struct.unpack_from('<Q', f, 28)[0]] = f[36:]
    packets = list(audio(got))
    res = check_inputs(packets, steps)
    for i, (rate, token, fpp, _, txs, want) in enumerate(steps):
        name = '%g kHz' % (rate / 1000)
        r = replies.get(0x10 * i + 2, NOTHING)
        results = struct.unpack_from('<%dH' % len(txs), r, 16) if len(r) >= 16 + 2 * len(txs) else ()
        res.append(('%s: results of set_config %s' % (name, ['%x' % x for x in want]), list(results) == want, results))
        clean = struct.pack('<IIHH', 0, token, len(rx), len(rx)) + b''.join(struct.pack('<7I', k, 0, 0, 0, 0, 0, 8) for k in range(len(rx)))
        r = replies.get(0x10 * i + 5, NOTHING)[:len(clean)]
        res.append(('%s: nothing lost, and get_rx_status says so' % name, r == clean, r.hex()))
        start = struct.unpack_from('<I', replies[0x10 * i + 3], 4)[0]
        mine = [p for p in packets if p[3] == token]
        # Up to the next change of rate, where the streams stop for a few ms. What follows, until the next
        # configuration, is this one at the other rate.
        d = [p[2] for p in mine if p[1] == 1]
        end = next((d[k - 1] for k in range(1, len(d)) if d[k] != d[k - 1] + fpp), d[-1])
        mine = [p for p in mine if p[2] <= end]
        seen = {(p[0], p[1]) for p in mine}
        res.append(('%s: the accepted streams are sent, and no other' % name, seen == {(t[0], t[2]) for t, w in zip(txs, want) if not w}, seen))
        for (dst, _, stream, chans), w in zip(txs, want):
            if w:
                continue
            pk = [p for p in mine if p[1] == stream]
            dates = [p[2] for p in pk]
            whole = all(b - a == fpp for a, b in zip(dates, dates[1:]))
            span = len(dates) * fpp / rate * 1000
            # The first packets may be missing when the switch does not fit between two packets (fw/audio.c): the writes take 0.4 ms, which
            # are 5 packets of 8 samples at 96 kHz.
            res.append(('%s, stream %d: from its date, one packet every %d samples for %.0f ms' % (name, stream, fpp, span),
                        bool(pk) and 0 <= dates[0] - start <= max(2 * fpp, rate // 2000) and whole and span > 24 and all(p[4] == fpp for p in pk), (dates[:2], start, span)))
            if not chans:
                res.append(('%s, stream %d: clock stream, no channel' % (name, stream), all(p[5] == [] for p in pk), ''))
                continue
            ok, bad = True, None
            for c, inp in enumerate(chans):
                # The inputs go silent at the change, up to 16 samples before the stream stops: in its last packet, or the last two of 8 samples.
                s = [v for p in pk[:-max(1, 16 // fpp)] for v in p[5][c]]
                if inp >= INPUTS:
                    ok, bad = ok and bool(s) and not any(s), bad or 'input %d of a box with %d is not silent' % (inp + 1, INPUTS)
                    continue
                k = [j for j in range(len(s)) if s[j] >> 20 != inp or (j and (s[j] - s[j - 1]) & 0xfffff != 1)]
                if k:
                    ok, bad = False, (inp, k[0], len(k), [hex(x) for x in s[max(0, k[0] - 2):k[0] + 3]])
            res.append(('%s, stream %d: inputs %d to %d, every sample of the ADC once and in order' % (name, stream, chans[0] + 1, chans[-1] + 1), ok, bad))
        # All inputs belong to the same instant, across both ADCs and both streams.
        by_date, streams = {}, {(t[0], t[2]): t[3] for t in txs}
        for p in mine:
            for inp, ch in zip(streams[p[0], p[1]], p[5]) if p[2] < end else ():
                if inp >= INPUTS:
                    continue
                by_date.setdefault(p[2], set()).add(ch[0] & 0xfffff)
        res.append(('%s: the %d inputs of a date were converted together' % (name, INPUTS), by_date and all(len(v) == 1 for v in by_date.values()), ''))
    return report(res)


def check_converters(d, got):
    """dac.txt: what the DAC played; spi.txt: what was written to the converters."""
    rows = [[int(x) for x in l.split()] for l in open(os.path.join(d, 'dac.txt'))]
    res = []
    # The rate at each frame, from the time between frames, gives the three periods.
    period = [b[0] - a[0] for a, b in zip(rows, rows[1:])] + [0]
    fast = [i for i, p in enumerate(period) if 10000 < p < 10900]
    bounds = [(0, fast[0]), (fast[0], fast[-1] + 1), (fast[-1] + 1, len(rows))]
    for i, ((lo, hi), (rate, _, _, delay, _, _)) in enumerate(zip(bounds, STEPS)):
        part = rows[lo:hi]
        name = '%g kHz' % (rate / 1000)
        # the controller takes up to 1 ms here to see the change and mute (100 ms on the board)
        loud = [k for k, r in enumerate(part) if r[2] and (not i or k > 1.5 * rate // 1000)]
        # playing: channel c shows {c, date}, the date right behind the master counter
        good = [all(v == (c << 20 | (r[1] - x) & 0xfffff) for c, v in enumerate(r[3:])) for r in part for x in [r[1] - r[3 + 7] & 0xfffff]]
        lag = [(r[1] - r[3 + 7]) & 0xfffff for r in part]
        # The program fades the outputs before it changes the clocks: 128 samples, then silence up to the change, 192 samples after
        # the start of the fade (fw/outputs.c). Less silence is no margin; more would be sound thrown away.
        end = len(part) - 40 if i == 2 else next(k for k in range(len(part) - 1, 0, -1) if any(part[k][3:])) - 130
        if i < 2:
            last = [[v - (1 << 24) if v >> 23 else v for v in r[3:]] for r in part[end - 5:]]
            step = max(abs(a - b) for x, y in zip(last, last[1:]) for a, b in zip(x, y))
            silent = next((k for k, r in enumerate(reversed(part)) if any(r[3:])), len(part))
            res.append(('%s: outputs faded before the clocks change: silent for the last %d samples, steps of %d at most' % (name, silent, step),
                        50 <= silent <= 80 and step <= (1 << 23) // 128 + 2, ''))
        first = next((k for k in range(len(part)) if good[k] and delay <= lag[k] < delay + 8), None)
        run = first is not None and all(good[first:end]) and len(set(lag[first:end])) <= 2
        res.append(('%s: 8 outputs, each sample of the server once and in order, %s samples behind the clock'
                    % (name, sorted(set(lag[first:end])) if first is not None else '?'), run and len(part) - first > 15 * rate // 1000,
                    (first, len(part))))
        if first is None:
            continue
        # Before the sound: a fade of what was playing (150 samples at most), then nothing at all, then the fade-in of
        # the stream, 128 samples
        quiet = part[300 if i else 0:first - 130]
        res.append(('%s: silence before that, %.1f ms' % (name, len(quiet) / rate * 1000), all(not any(r[3:]) for r in quiet) and (not i or len(quiet) > 5 * rate // 1000),
                    [r for r in quiet if any(r[3:])][:2]))
        res.append(('%s: analogue outputs muted at the change, unmuted on the right speed' % name, bool(loud) and (not i or loud[0] > 5 * rate // 1000),
                    loud[:1]))
    errs = int(open(os.path.join(d, 'pre.txt')).read().split()[-1])
    res.append(('converters: no set-up or hold time broken while the outputs are open', errs == 0, errs))

    spi = [l.split() for l in open(os.path.join(d, 'spi.txt'))]
    t1, t2 = rows[bounds[1][0]][0], rows[bounds[2][0]][0]
    # At 96 kHz the FPGA drops a frame of its own when the controller uses its register bus: the DAC writes nothing before
    # the 24th bit. No other frame may be short.
    cut = [x for x in spi if x[1] == 'DAC' and int(x[2]) < 24 and t1 <= int(x[0]) < t2]
    res.append(('converters: every frame has 24 bits or was cut by the FPGA (%d), none while the outputs are open' % len(cut),
                all((x[2] == '24' or x in cut) and x[4] == '0' for x in spi), spi))
    dac = [[x[3] for x in spi if x[1] == 'DAC' and x not in cut and a <= int(x[0]) < b] for a, b in ((0, t1), (t1, t2), (t2, 1 << 62))]
    single, double = ['300281', '3003c0', '300280'], ['300281', '3003c1', '300280']
    triples = [[l[k:k + 3] for k in range(0, len(l), 3)] for l in dac]
    res.append(('DAC at 44.1 and 48 kHz: single speed only', triples[0] and triples[2] and all(t == single for t in triples[0] + triples[2]), dac))
    # The FPGA stops as soon as the controller uses its register bus, also between two of its three frames, and does the
    # whole sequence again later: one or two frames of ours may be followed by a complete sequence, never end the list.
    rest, whole = dac[1], []
    while rest:
        n = next((k for k in (0, 1, 2) if rest[:k] == double[:k] and rest[k:k + 3] in (single, double)), None)
        if n is None:
            break
        whole.append(rest[n:n + 3])
        rest = rest[n + 3:]
    res.append(('DAC at 96 kHz: power down, 0x03 = 0xC1, release, last after each set-up by the controller',
                not rest and whole and whole[-1] == double and single in whole, dac[1]))
    res.append(('ADC: 0x01 = 0x8B from the controller, nothing else', {x[3] for x in spi if x[1] == 'ADC'} == {'9e018b'}, ''))
    return report(res)
