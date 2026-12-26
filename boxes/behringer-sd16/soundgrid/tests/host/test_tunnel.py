#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Gain, 48 V, output levels, power supply lamps, meters and capabilities of the IONIC 16 identity.

    test_tunnel.py <sgtest>        INPUTS=8: that of an SD8, which takes gain and 48 V for channels 1 to 8 only

+18 / +24 has no effect on outputs 9 to 12, the digital ones.

The reference is the small model below, written from the control facts of the IONIC module (fw/identity.h):
frames of property 0x45 must come back unchanged, except the information commands; gain and 48 V must reach
the message for the original controller, and the rest of the gain and the output levels the audio block. Wrong
checksum, unknown channel or command (9 and 10 too, HMX and impedance): no effect. How a gain moves: gaintest.c.
"""
import os, random, struct, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), *['..'] * 5, 'tools', 'diagnostics'))
import sd16_status

MAC = bytes.fromhex('02533aaabbcc')
C1 = bytes.fromhex('0a0000000001')
INPUTS = int(os.environ.get('INPUTS', 16))   # inputs with a preamp
BOX = b'sd%d' % INPUTS
CHANNELS = 28    # inputs and outputs that have a meter


def frame(cmd, data=b'', bad=0):
    odd = bytes([cmd]) + data.ljust(32, b'\0')
    odd += bytes([(sum(odd) + bad) & 255])
    return bytes(x for i, o in enumerate(odd) for x in (3 if i == 0 else 2, o))


class Model:
    """What must come back, and the preamp state that must result."""
    def __init__(self):
        self.step, self.mask = [1] * INPUTS + [0] * (16 - INPUTS), 0
        self.level = [8192] * 24                 # 8192: 0 dB

    def answer(self, prop, sub, tx):
        if prop == 0x46:
            if sub == 4:                         # peaks: inputs 1 to 16, silence, then outputs from index 18
                p = [int(8388608.0 * 10 ** (-6.0 * (c + 1) / 20)) for c in range(CHANNELS)]
                return (bytes(16) + struct.pack('<%dI' % (CHANNELS + 2), *p[:16], 0, 0, *p[16:])).ljust(512, b'\0')
            return tx or struct.pack('<I', 1)
        cmd, d = tx[1], tx[3:67:2]
        if (sum(tx[1:67:2]) & 255) != tx[67]:
            return tx
        if cmd == 5:
            return frame(5, bytes([1, *d[1:4], 1, 1, 1, 1, *d[8:]]))
        if cmd == 6:                             # temperature field: length of the preamp chain; d2: INT lamp green
            return frame(6, bytes([9 * INPUTS, d[1], 5, *d[3:]]))
        if cmd == 3:                             # one byte per line output: +24 dBu, or +18 = half
            self.level[16:24] = [8192 if x else 4096 for x in d[:8]]
        if d[0] < INPUTS:
            if cmd == 7 and d[1] < 64:           # above 60 dB: nothing. dB + 3: the last step of 2.5 dB (-2.5 to 45) not above, and the rest
                db = d[1] - 3
                self.step[d[0]] = max([0] + [n for n in range(20) if -2.5 + 2.5 * n <= db])
                self.level[d[0]] = round(8192 * 10 ** ((db + 2.5 - 2.5 * self.step[d[0]]) / 20))
            if cmd == 8:
                self.mask = self.mask & ~(1 << d[0]) | (d[1] == 1) << d[0]
        return tx

    def message(self):
        return ' '.join('%02x' % (s | (self.mask >> i & 1) << 7) for i, s in enumerate(self.step))


def header(svc, op, cookie):
    return struct.pack('<HHBBHHBBH', 0x0501, 3, 1, 1, svc, 0x64 + svc, op, 2, 0) + struct.pack('<Q', cookie)


def bench(prog, frames, ident='IONIC', mode=2):
    """Frames sent back for each request, the preamp bytes after it ('' if unchanged) and the levels written."""
    cmds = ''.join('H 0 %d %s\n' % (i, f.hex()) for i, f in enumerate(frames))
    r = subprocess.run([prog, ident, MAC.hex()], input=cmds, capture_output=True, text=True, check=True,
                       env={**os.environ, 'SGTEST_METERS': '1', 'SGTEST_PREAMPS': '1', 'SGTEST_MODE': str(mode)})
    out, cur, pre, lev = [], [], '', []
    for line in r.stdout.splitlines():
        if line == '.':
            out.append((cur, pre, lev)); cur, pre, lev = [], '', []
        elif line.startswith('F '):
            cur.append(bytes.fromhex(line[2:]))
        elif line.startswith('P '):
            pre = line[2:]
        elif line.startswith('L '):
            lev.append(tuple(int(x) for x in line[2:].split()))
    return out


def check_status(prog):
    """The status record: every word, nothing cleared by it, no other request changed by it."""
    errors, cfg = [], bytearray(44)
    struct.pack_into('<II', cfg, 0, 1, 0x1234)
    struct.pack_into('<HH', cfg, 40, 0, 1)
    cfg += struct.pack('<6sHHHHH', C1, 7, 0, 16, 0x20, 0)              # one received stream, whose losses LV1 polls
    def q(svc, op, body):
        return MAC + C1 + b'\x89\x08' + header(svc, op, 1) + body
    def prop(pid, data=b'', flags=0):
        return q(2, 0x16, struct.pack('<IHH', pid, len(data), flags) + data)
    us = q(2, 0x11, struct.pack('<6sBBII', MAC, 1, 2, 48000, 1))
    losses, meters = q(1, 0x17, struct.pack('<HHI', 0, 16, 1)), prop(0x46, flags=4)
    first = [us, q(1, 0x1e, bytes(cfg)), q(1, 0x1c, struct.pack('<I', 0x1234)), q(4, 2, b''), q(4, 2, b''), q(2, 0x7f, b'')]
    ask = sd16_status.request(MAC, C1)

    def play(frames):
        """What each of `frames` gives, once the configuration runs."""
        cmds = ['H 0 %d %s' % (i, f.hex()) for i, f in enumerate(first)] + ['T 20000 400'] + ['H 20000 401 ' + f.hex() for f in frames]
        out = subprocess.run([prog, 'IONIC', MAC.hex()], input='\n'.join(cmds) + '\n', capture_output=True, text=True, check=True, env={
            **os.environ, 'SGTEST_METERS': '1', 'SGTEST_LOSSES': '20003 0 0 0', 'SGTEST_CLEARS': '1'}).stdout
        return [x.splitlines() for x in out.split('.\n')[len(first) + 1:-1]]

    status, *after = play([ask, losses, meters])
    if len(status) != 1 or len(status[0]) != 2 + 2 * (36 + 12 + 84):
        errors.append('status record: one reply of 84 bytes and no counter cleared expected, got %s' % status)
    found = sd16_status.records(bytes.fromhex(status[0][2:]))
    want = dict(zip(sd16_status.FIELDS, [1, 21, 48000, 0x1234, 0x1234, 1, 2] + [0x5a000000 + i for i in range(14)]))
    if found != [want]:
        errors.append('status record: %s, want %s' % (found, want))
    if after != play([losses, meters]) or after[0][-1:] != ['C 1'] or after[1][-1:] != ['C 28'] or struct.pack('<4I', 0, 3, 0, 2).hex() not in after[0][0]:
        errors.append('losses and meters read after the status record: %s' % after)
    # With data, or another number: an IONIC gateway as before, data returned, else the version 1
    for frame, reply in ((prop(sd16_status.PROPERTY, b'\1\2\3\4'), struct.pack('<IIHH', 0, sd16_status.PROPERTY, 4, 0) + b'\1\2\3\4'),
                         (prop(sd16_status.PROPERTY + 1), struct.pack('<IIHHI', 0, sd16_status.PROPERTY + 1, 4, 0, 1))):
        got = play([frame])[0]
        if [bytes.fromhex(x[2:])[36:] for x in got] != [reply]:
            errors.append('property near the status record: %s, want %s' % (got, reply.hex()))
    print('status record: %s' % ('WRONG' if errors else '21 words, nothing cleared'))
    if found:
        print('    ' + sd16_status.show(found[0]).replace('\n', '\n    '))
    return errors


def main():
    rnd, model, errors = random.Random(5), Model(), []
    reqs = [(0x46, 1, b''), (0x45, 1, frame(5)), (0x45, 1, frame(6)), (0x46, 6, bytes(range(12))), (0x46, 7, b'\1\2\3\4'), (0x46, 4, bytes(16)),
            (0x45, 1, frame(8, b'\x0f\1')), (0x45, 1, frame(8, b'\x0e\1', bad=1)), (0x45, 1, frame(8, b'\x10\1')),
            (0x45, 1, frame(8, b'\x0d\2')), (0x45, 1, frame(8, b'\x0f\0')), (0x45, 1, frame(9, b'\1\1')),
            (0x45, 1, frame(7, b'\0\x17')), (0x45, 1, frame(7, b'\x0f\x3f\1')), (0x45, 1, frame(7, b'\5\0')),
            (0x45, 1, frame(3, b'\1\1\0\1\1\1\1\0' + b'\1' * 4)), (0x45, 1, frame(3, bytes(12), bad=1)), (0x45, 1, frame(3, bytes(12))),
            (0x45, 1, frame(3, b'\1' * 12)), (0x45, 1, frame(10, b'\1\1')), (0x45, 1, frame(10, b'\1\0')),
            # gains that the panel does not have; information requests that are not all zero
            (0x45, 1, frame(7, b'\2\x40')), (0x45, 1, frame(7, b'\2\x64')), (0x45, 1, frame(7, b'\2\xff')),
            (0x45, 1, frame(6, b'\1\2\3\4')), (0x45, 1, frame(5, bytes(range(1, 33))))]
    for g in range(64):
        reqs.append((0x45, 1, frame(7, bytes([g % 16, g]))))
    for _ in range(300):
        reqs.append((0x45, 1, frame(rnd.choice([3, 7, 7, 8, 8, 4, 9, 10]), bytes([rnd.randrange(18), rnd.randrange(3)]),
                                    bad=rnd.choice([0, 0, 0, 1]))))
    got = bench(sys.argv[1], [MAC + C1 + b'\x89\x08' + header(2, 0x16, i) + struct.pack('<IHH', prop, len(tx), sub) + tx
                              for i, (prop, sub, tx) in enumerate(reqs)])
    last, level = model.message(), [8192] * 24
    for (prop, sub, tx), (g, pre, lev) in zip(reqs, got):
        want = model.answer(prop, sub, tx)
        want = struct.pack('<IIHH', 0, prop, len(want), sub) + want
        last = pre or last
        for ch, v in lev:
            level[ch] = v
        if len(g) != 1 or g[0][36:].rstrip(b'\0') != want.rstrip(b'\0') or len(g[0]) - 36 < len(want) or last != model.message() or level != model.level:
            errors.append('property %02x sub %d tx %s:\n  got  %s | %s\n  want %s | %s' % (
                prop, sub, tx.hex(), g and g[0][36:].hex(), (last, level), want.hex(), (model.message(), model.level)))
    print('IONIC gateways: %d requests, %d as the model (reply, preamp message, digital levels)' % (len(reqs), len(reqs) - len(errors)))

    caps = MAC + C1 + b'\x89\x08' + header(1, 0x10, 1)
    # Operating modes: 2 announces the four rates, 3 only 44.1 and 48 kHz; the build string says which one runs,
    # and nothing else of the firmware reply changes (LV1 compares the version numbers).
    version = MAC + C1 + b'\x89\x08' + header(4, 0x01, 1)
    says = [bench(sys.argv[1], [version], mode=m)[0][0][0][36:] for m in (2, 3)]
    if [v.replace(b'grid %d)' % m, b'') for m, v in zip((2, 3), says)] != [says[0].replace(b'grid 2)', b'')] * 2 \
            or not all(b'(%s-soundgrid %d)\0' % (BOX, m) in v for m, v in zip((2, 3), says)):
        errors.append('firmware reply: %s' % says)
    for mode, n in ((2, 4), (3, 2)):
        for ident, (ni, no) in (('IONIC', (18, 18)),):
            c = bench(sys.argv[1], [caps], ident, mode)[0][0][0][36:]
            rates = [struct.unpack_from('<IIHHHH', c, 36 + 16 * i) for i in range(n)]
            ok = struct.unpack_from('<6H', c, 8) == (4, 4, 8, 32, 8, 32) and struct.unpack_from('<H', c, 34)[0] == n \
                and len(c) == 36 + 16 * n and rates == [(1, r, 0, ni, 0, no) for r in (44100, 48000, 88200, 96000)[:n]]
            print('get_caps %s, mode %d, %d rates: %s' % (ident, mode, n, 'ok' if ok else 'WRONG'))
            if not ok:
                errors.append('get_caps %s: %s' % (ident, c.hex()))
    # Sample rate: only the four that exist are taken, from the choice of the master and from a beacon, in every mode.
    # Another one changes nothing.
    other = bytes.fromhex('001cd1aa0001')
    def announce(who, rate):
        return MAC + C1 + b'\x89\x08' + header(2, 0x11, 1) + struct.pack('<6sBBII', who, 1, 2, rate, 1)
    def beacon(rate):
        return b'\xff' * 6 + other + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 0, 1, 4, 9, 9, 1, 9, 0, 0) + struct.pack('<12I', 1, 0, 0, 0, rate, 0, 0, 0, 0, 1, 0, 1)
    asked = [1, 32000, 47999, 96000, 192000, 88200, 0, 2 ** 32 - 1, 44100, 48001]
    for mode in (2, 3):
        for what, frames in (('master', [announce(MAC, r) for r in asked]), ('slave', [announce(other, r) for r in asked]),
                             ('beacon', [announce(other, 48000)] + [beacon(r) for r in asked])):
            out = subprocess.run([sys.argv[1], 'IONIC', MAC.hex()], input=''.join('H 0 0 %s\n' % f.hex() for f in frames), capture_output=True,
                                 text=True, check=True, env={**os.environ, 'SGTEST_MODE': str(mode)}).stdout
            got = [int(x[2:]) for x in out.splitlines() if x.startswith('R ')]
            print('rates taken, mode %d, %s: %s' % (mode, what, got))
            if got != [96000, 88200, 44100]:
                errors.append('rates taken in mode %d, %s: %s' % (mode, what, got))
    errors += check_status(sys.argv[1])
    for e in errors[:5]:
        print('ERROR: ' + e)
    print('OK' if not errors else 'FAILED')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
