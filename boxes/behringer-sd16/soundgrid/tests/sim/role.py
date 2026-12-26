# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenario `role` of test_top.py: the unit is the clock master and sends its 16 inputs, another device takes the clock over, then the unit gets it
back. The streams run again a few ms after each change, while the outputs are still muted: every sample sent must come from the
converters, in order: a converter frame seated again would cost the inputs a sample."""
import struct

import rates

TOKEN = 0x51515151


def frames(mac, hdr, cfg_body, announce_us, server, controller, pause, slave):
    """`announce_us`, `cfg_body`, `hdr`, `slave` (time requests): those of test_top.py; `server`, `controller`: addresses."""
    def req(svc, op, body, cookie):
        return mac + controller + b'\x89\x08' + hdr(svc, 0x64 + svc, op, 0x02, cookie) + body
    other = struct.pack('<6sBBII', server, 1, 2, 48000, 1)
    return [announce_us,
            ('set_config', req(1, 0x1e, cfg_body(TOKEN, [(server, 0, 4, list(range(16)))], []), 2), True),
            ('activate_config', req(1, 0x1c, struct.pack('<IH', TOKEN, 0), 3), True),
            ('pause', pause, 200)] + slave + [
            ('pause', pause, 200),
            ('announcement: another master', req(2, 0x11, other, 4), True),
            ('pause', pause, 50),
            announce_us,
            ('pause', pause, 300)]


def check(got, mac):
    """Each sample against the number that the model of the ADC gave it. One difference between that number and the date is allowed for
    each time the streams start: the converter frame does not move under them."""
    res, wrong, runs, last = [], [], [], None
    count = 0
    for _, _, date, _, fpp, chans in rates.audio(got):
        if last is None or date != last + fpp:
            runs.append(set())
        last = date
        for ch, s in enumerate(chans):
            for j, v in enumerate(s):
                count += 1
                if v >> 20 != ch:
                    wrong.append((ch + 1, date + j, hex(v)))
                else:
                    runs[-1].add((v - date - j) & 0xfffff)
    res.append(('16 inputs through two changes of the clock role: %d samples, %d that no input gave' % (count, len(wrong)),
                count > 16000 and not wrong, wrong[:3]))
    res.append(('streams started %d times, samples in order in each run' % len(runs), len(runs) >= 2 and all(len(r) == 1 for r in runs), [len(r) for r in runs]))
    for name, ok, detail in res:
        print('  %-14s %-86s %s' % ('role', name, 'right' if ok else 'WRONG %s' % (detail,)))
    return ['role: ' + name for name, ok, _ in res if not ok]
