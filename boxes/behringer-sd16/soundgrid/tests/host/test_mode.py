#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Pure parts of the firmware, against their description (https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/docs/developer/firmware-architecture.md).

    test_mode.py <fwtest>

 - Start-up: after a first write of 0x0E, 1 s without a change of bits 15:14. OUT 1-8 and 9-16: normal
   mode; 17-24 and the impossible value 3: safe mode. Error without a write after 15 s.
 - LEDs at start-up: as many flashes as the number of the mode.
 - Address: 02:53:<mode>:<low 24 bits of the CRC-32 of the 8 little-endian bytes of the DNA>, worked out here with
   zlib.
 - State of port A: whole sequences through the control plane and led_state(): hears nothing, converters without a
   clock, audio cut at a high rate, locked preamps, silent clock master, identification.
 - LEDs: independent model of the table of patterns, with A or B in use, compared on states and times drawn at random; safety of
   bit 2 (never set with a link on the port in use, except in error and during the identification: the controller would stop
   reading gain and 48 V); port B without a link off, unless it is the one in use.
"""
import random, subprocess, sys, zlib, struct

WAIT, ERR_MCU, NORMAL, SAFE = 0, 2, 4, 5


def run(prog, lines):
    r = subprocess.run([prog], input='\n'.join(lines) + '\n', capture_output=True, text=True, check=True)
    return r.stdout.split('\n')[:-1]


def mode_cases():
    """(name, [(writes of 0x0E, 0x0E, ms)], mode expected after each step)"""
    return [('silent controller', [(0, 0, 0), (0, 0, 14999), (0, 0, 15000)], [WAIT, WAIT, ERR_MCU]),
            ('1-8', [(1, 0, 100), (1, 0, 1099), (1, 0, 1100)], [WAIT, WAIT, NORMAL]),
            ('9-16, other bits set', [(1, 0x18024000, 20), (1, 0x18024000, 1019), (1, 0x18024000, 1020)], [WAIT, WAIT, NORMAL]),
            ('17-24', [(1, 0x28000, 20), (1, 0x28000, 1019), (1, 0x28000, 1020)], [WAIT, WAIT, SAFE]),
            ('3, impossible', [(1, 0xc000, 20), (1, 0xc000, 1020)], [WAIT, SAFE]),
            # the controller's own start: 0 first, the real position later
            ('0 then 17-24', [(1, 0, 50), (2, 0x8000, 900), (2, 0x8000, 1050), (2, 0x8000, 1899), (2, 0x8000, 1900)],
             [WAIT, WAIT, WAIT, WAIT, SAFE]),
            ('0 then 9-16', [(1, 0, 50), (2, 0x4000, 1049), (2, 0x4000, 2048), (2, 0x4000, 2049)], [WAIT, WAIT, WAIT, NORMAL]),
            ('0 read before any write does not count', [(0, 0, 100), (0, 0, 3000), (1, 0x8000, 3100), (1, 0x8000, 4100)],
             [WAIT, WAIT, WAIT, SAFE]),
            ('late first write', [(0, 0, 14900), (1, 0x8000, 14950), (1, 0x8000, 15949), (1, 0x8000, 15950)],
             [WAIT, WAIT, WAIT, SAFE]),
            # asked on while the unit runs: a new position is in force after a second too
            ('turned while running', [(1, 0, 100), (1, 0, 1100), (2, 0x4000, 5000), (2, 0x4000, 5999), (2, 0x4000, 6000), (3, 0, 7000), (4, 0x4000, 7100), (4, 0x4000, 8099), (4, 0x4000, 8100)],
             [WAIT, NORMAL, WAIT, WAIT, NORMAL, WAIT, WAIT, WAIT, NORMAL]),
            ('bouncing switch', [(1, 0x4000, 0), (2, 0, 800), (3, 0x8000, 1600), (4, 0x4000, 1700), (5, 0x4000, 2699), (5, 0x4000, 2700)],
             [WAIT, WAIT, WAIT, WAIT, WAIT, NORMAL])]


def mac_ref(mode_byte, dna):
    c = zlib.crc32(struct.pack('<Q', dna & (1 << 57) - 1))
    return bytes([2, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


# ---------------------------------------------------------------- model of the LEDs
GREEN, RED, OFF = 'green', 'red', 'off'


def model_port(err, ident, used, link, innet, cerr, deaf, other, port, ms):
    """Colour asked of the MCU for a port, from the table of priorities. `used`: the port in use, `link`: its link, `other`: that
    of the other one."""
    if err:
        t = ms % 2500
        return RED if t < 1500 and t % 500 < 250 else OFF
    if ident:                                     # A and B alternately
        return GREEN if (ms + (250 if port == 'B' else 0)) % 500 < 250 else OFF
    if port != used:                              # a link or none, nothing else
        if other:
            return RED if ms % 2000 < 250 else GREEN
        return OFF if port == 'B' else RED   # the controller needs "linked" for A when B is in use: A cannot be off
    if not link:
        return RED
    if deaf:
        return GREEN if ms % 2000 < 250 else RED
    if cerr:
        return GREEN if ms % 1000 < 500 else RED
    if not innet:
        return RED if ms % 2000 < 250 else GREEN
    return GREEN


def seen_by_mcu(code_s, code_d, link):
    """What the original MCU makes of the pair (no link, fault), after the safety of the gateware (LED A only, by
    the link of the port in use; pass link=1 for B)."""
    s = code_s | (not link)
    return GREEN if (s, code_d) == (0, 0) else OFF if (s, code_d) == (1, 1) else RED


# ---------------------------------------------------------------- state of port A from the control plane and the counters
IDENT, IN_ERROR, OUTSIDE, DEAF = 2, 5, 6, 8         # enum led_pattern, port A
OWN, C1, OTHER = bytes.fromhex('02533a000001'), bytes.fromhex('0a0000000001'), bytes.fromhex('001cd1aa0001')


class Play:
    """A unit that works: every counter that should move does, unless the case holds it."""
    def __init__(self, mode=NORMAL, ms=1000):
        self.mode, self.ms, self.lines, self.regs = mode, ms, ['N %d' % (3 if mode == SAFE else 2)], dict(links=9, tdm=0, good=0, pre=3)

    def frame(self, svc, op, body, src=C1, dst=OWN, ports=None):
        sp, dp = ports or (svc, 0x64 + svc)
        f = dst + src + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, sp, dp, op, 2, 0, 1) + body
        self.lines.append('H %d %d %s' % (48 * self.ms & 0xffffffff, self.ms, f.hex()))

    def master(self, who, rate):
        self.frame(2, 0x11, struct.pack('<6sBBII', who, 1, 2, rate, 1))

    def run(self, ms, **held):
        """`ms` milliseconds, one update every 50; `held`: registers that keep this value. Returns the line of the last update."""
        for _ in range(ms // 50):
            self.ms = (self.ms + 50) & 0xffffffff
            self.regs = {**self.regs, 'tdm': self.regs['tdm'] + 2400 & 0xffff, 'good': self.regs['good'] + 3 & 0xffff, **held}
            self.lines.append('T %d %d' % (48 * self.ms & 0xffffffff, self.ms))
            self.lines.append('W %d %d %d 0 0 %d %d %d' % (self.ms, self.mode, self.regs['links'], self.regs['tdm'], self.regs['good'], self.regs['pre']))
        return len(self.lines) - 1


def state_cases():
    """(name, play, [(line, pattern of port A expected there[, that of port B])])"""
    out = []
    def case(name, play, want):
        out.append((name, play, want))
    p = Play(); want = [(p.run(500), OUTSIDE)]
    want += [(p.run(4900, good=9), OUTSIDE), (p.run(200, good=9), DEAF), (p.run(1000, good=9, links=0), 3), (p.run(4900, good=9, links=9), OUTSIDE),
             (p.run(200, good=9), DEAF), (p.run(50, good=10), OUTSIDE)]
    case('hears nothing for 5 s with a link', p, want)
    # B in use (bits 0 link A, 1 link B, 2 B in use, 3 link of the port in use): it shows what A does otherwise, and A its link.
    p = Play(); case('the same on port B in use, A without a link, then with one', p, [
        (p.run(500, links=14), 3, OUTSIDE), (p.run(5200, good=9, links=14), 3, DEAF), (p.run(100, good=9, links=15), OUTSIDE, DEAF),
        (p.run(100, links=15), OUTSIDE, OUTSIDE), (p.run(100, links=5), OUTSIDE, 3), (p.run(100, links=4), 3, 3), (p.run(100, links=0), 3, 4),
        (p.run(100, links=2), 3, OUTSIDE), (p.run(100, links=11), OUTSIDE, OUTSIDE)])
    p = Play(WAIT); case('the same before the mode is known', p, [(p.run(5200, good=0), DEAF)])
    p = Play(); case('no converter frame for 2 s', p, [(p.run(500), OUTSIDE), (p.run(1900, tdm=5), OUTSIDE), (p.run(200, tdm=5), IN_ERROR), (p.run(50), OUTSIDE)])
    p = Play(WAIT); p.run(3000, tdm=5); p.mode = NORMAL
    case('the 2 s count from the choice of the mode', p, [(p.run(1900, tdm=5), OUTSIDE), (p.run(200, tdm=5), IN_ERROR)])
    for mode, rate, there in ((SAFE, 96000, IN_ERROR), (SAFE, 88200, IN_ERROR), (SAFE, 48000, OUTSIDE), (NORMAL, 96000, OUTSIDE)):
        p = Play(mode); p.master(OWN, rate)
        p.frame(1, 0x1e, struct.pack('<II', 1, 0x1234) + bytes(36)); p.frame(1, 0x1c, struct.pack('<I', 0x1234))
        case('a configuration runs at %d Hz, mode %d' % (rate, mode), p, [(p.run(100), OUTSIDE), (p.run(1500), there)])
    p = Play(); case('preamps locked until power-off', p, [(p.run(500), OUTSIDE), (p.run(50, pre=5), IN_ERROR)])
    p = Play(SAFE); case('safe mode is not an error', p, [(p.run(3000, pre=0), OUTSIDE)])
    p = Play(); p.run(500); p.master(OTHER, 48000)
    want = [(p.run(2900), OUTSIDE), (p.run(200), IN_ERROR)]
    p.frame(9, 1, struct.pack('<12I', 48 * p.ms, 0, 0, 0, 48000, 0, 0, 0, 0, 1, 0, 1), OTHER, b'\xff' * 6, (9, 9))
    want += [(p.run(2900), OUTSIDE), (p.run(200), IN_ERROR)]
    p.master(OWN, 48000)
    case('clock slave, no beacon of the master for 3 s', p, want + [(p.run(100), OUTSIDE)])
    p = Play(ms=0xffff0000); p.frame(0, 8, struct.pack('<I', 1)); want = [(p.run(9900), IDENT), (p.run(10100), OUTSIDE)]
    p.ms = (p.ms + (1 << 31)) & 0xffffffff
    case('identification asked for once, at ms = 0xFFFF0000', p, want + [(p.run(100), OUTSIDE)])
    return out


def check_state(prog):
    """Each case in a process of its own: led.c remembers when something last moved."""
    errors = []
    for name, p, want in state_cases():
        got = run(prog, p.lines)
        seen = [([int(x) for x in got[i].split()[2:2 + len(w)]], w) for i, *w in want]
        ok = all(a == b for a, b in seen)
        print('port A, %s: %s' % (name, 'ok' if ok else 'WRONG, patterns (got, want) %s' % seen))
        if not ok:
            errors.append('port A, ' + name)
    return errors


def main():
    prog = sys.argv[1]
    errors = []
    lines, expect, names = [], [], []
    for name, steps, want in mode_cases():
        lines.append('R'); expect.append('ok'); names.append(name)
        for (n, r, ms), w in zip(steps, want):
            lines.append('S %d %x %d' % (n, r, ms)); expect.append('mode %d' % w); names.append(name)
    got = run(prog, lines)
    bad = [(n, l, e, g) for n, l, e, g in zip(names, lines, expect, got) if e != g]
    print('choice of the mode: %d cases, %s' % (len(mode_cases()), 'right' if not bad else 'WRONG'))
    for n, l, e, g in bad[:5]:
        errors.append('mode, %s: %s -> %s, expected %s' % (n, l, g, e))

    # LEDs at start-up: rising edges of "lit" over the 4 s, for both modes; off at the end
    for n in (2, 3):
        lit = [g == 'flash 0' for g in run(prog, ['F %d %d' % (n, t) for t in range(0, 4000, 50)])]
        count = sum(b and not a for a, b in zip([False] + lit, lit))
        print('LEDs at start-up, mode %d: %d flashes' % (n, count))
        if count != n or lit[-10:] != [False] * 10:
            errors.append('LEDs at start-up, mode %d' % n)

    rnd = random.Random(7)
    dnas = [0, 1, (1 << 57) - 1, 0x1c0ffee12345678, 0xffffffffffffffff] + [rnd.getrandbits(57) for _ in range(50)]
    lines = ['M %x %x' % (m, d) for d in dnas for m in (0x38, 0x49)]
    got = run(prog, lines)
    want = ['mac ' + mac_ref(m, d).hex() for d in dnas for m in (0x38, 0x49)]
    ok = got == want and len({g for g in got}) == len(got) - 2      # DNA with 57 bits at 1 and with 64 bits at 1: same address
    print('address from the DNA: %d cases, %s' % (len(lines), 'as zlib.crc32' if ok else 'WRONG'))
    if not ok:
        errors.append('adresses : ' + str([(g, w) for g, w in zip(got, want) if g != w][:3]))

    cases = []
    for _ in range(4000):
        v = [int(rnd.random() < p) for p in (0.1, 0.1, 0.5, 0.7, 0.7, 0.5, 0.2, 0.2, 0.5)]
        ms = rnd.randrange(1 << 20)
        cases.append((v, ms))
    for ms in range(0, 5000, 50):                     # regular sequences
        for used in (0, 1):
            cases.append(([1, 0, used, 1, 1, 1, 0, 0, 0], ms))
            cases.append(([0, 1, used, 1, 1, 1, 0, 0, 1], ms))
            cases.append(([0, 0, used, 1, 1, 0, 0, 0, 0], ms))
            cases.append(([0, 0, used, 1, 1, 1, 1, 0, 1], ms))
            cases.append(([0, 0, used, 1, 1, 1, 1, 1, 1], ms))
    got = run(prog, ['L %s %d' % (' '.join(map(str, v)), ms) for v, ms in cases])
    nbad = bit2 = boff = 0
    for (v, ms), g in zip(cases, got):
        err, ident, used, link, _, innet, cerr, deaf, other = v
        reg = int(g.split()[1])
        a = seen_by_mcu(reg >> 2 & 1, reg & 1, link)
        b = seen_by_mcu(reg >> 3 & 1, reg >> 1 & 1, 1)      # B: not forced by the gateware
        wa, wb = (model_port(err, ident, 'AB'[used], link, innet, cerr, deaf, other, p, ms) for p in 'AB')
        # No link on the port in use: green on A is impossible (the gateware forces "no link"); during the identification it
        # becomes red (the only difference accepted). B lights up in green without a link.
        if not link and wa == GREEN:
            wa = RED
        if (a, b) != (wa, wb):
            nbad += 1
            if nbad < 4:
                errors.append('LED %s at %d ms: R_LED %x, A %s (expected %s), B %s (expected %s)' % (v, ms, reg, a, wa, b, wb))
        if link and not err and not ident and reg >> 2 & 1:
            bit2 += 1
        if not used and not other and not err and not ident and (reg >> 3 & 1, reg >> 1 & 1) != (1, 1):
            boff += 1
    print('LED: %d states, %d as in the table; bit 2 set with a link, outside error and identification: %d times; '
          'B without a link and not off: %d times' % (len(cases), len(cases) - nbad, bit2, boff))
    if nbad or bit2 or boff:
        errors.append('LED')
    errors += check_state(prog)
    for e in errors:
        print('ERROR: ' + e)
    print('OK' if not errors else 'FAILED')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
