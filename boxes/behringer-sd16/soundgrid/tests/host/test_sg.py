#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Compares the control plane in C (fw/sg.c) with the reference fake_d.py, byte by byte.

A pseudo-random scenario (controllers, clock master, slaves) is played on the class FakeD of the reference, which is
the oracle, then on the host bench tests/host/sgtest.c. All the frames sent must be identical.

    test_sg.py <compiled bench> D|IONIC [seed] [number of actions]

Accepted limits of the comparison:
 - rates of 48 and 96 kHz only (at the others, the oracle rounds floats and can be off by one sample);
 - instants less than two samples away from a due date of the oracle are avoided;
 - with the IONIC identity, the oracle is set up as the firmware (name, channels, gateways that echo); the firmware
   reply is checked separately, gain, 48 V and meters by test_tunnel.py;
 - with the IONIC identity, the oracle announces and applies the limits of the audio block (see limited_caps and
   limited_set_config below);
 - IONIC uses the address taken from a Device DNA (02:53:<mode>:<CRC-32 of the DNA>), as on the board.
 - deliberate difference: no request is reserved for the owner (OWNER_ONLY of the reference emptied). On the board,
   with two LV1 systems, the one that manages the device commands it without having claimed it, and the guest
   identifies it (github.com/normanalie/OpenStagebox/issues/6). check_non_owner checks it separately.
 - deliberate difference (github.com/normanalie/OpenStagebox/issues/9): a master answers set_master naming another device as it answers
   set_master naming itself (switch scheduled, 0 while pending, 0x14 once done) and stays master until
   announce_master; rate 0 means "rate unchanged". Seen on a commercial device, 2026-12-15. The reference
   stood down at once and compared the rate, so LV1's repeated set_master(new, rate 0) got 0 forever.
   check_handover tests the LV1 sequence.
 - deliberate difference (github.com/normanalie/OpenStagebox/issues/5): a slave starts a configuration at the date its master publishes,
   as the Waves driver and the SGS server do: beacon word 8 = token about to start, word 9 = its date on
   the master counter (1 = no date yet). The reference estimated the date at a fixed lead after
   set_config and read words 10 and 11 (mute state, not a date). A master publishes words 8 and 9 while
   an activated configuration has not started, and word 5 = 1 in its first two beacons. A device that
   takes the master role publishes words 10 and 11 = (5, date): muted, sound back at that date, chosen by
   itself (LV1 sends no activate_config to a stagebox that becomes master). The old master announced
   (2, date) then (1, 1); a slave stays muted until a master publishes bit 4. The reference published (0, 1).
   A sync reply (op 3) carries the cookie of its request: a DSPRO slave numbers its requests and ignored
   replies with cookie 0, so it never locked to the stagebox (capture of 2026-12-17).
 - deliberate difference: a device that takes the master role forgets which token it activated in
   an earlier master period and which token the former master was running. The reference kept both: back to
   a configuration already activated once, activate_config got 0x25 and the configuration never started; or
   it started at set_config, before its date. check_master_again tests it. Not seen on hardware.
 - deliberate difference: a slave ignores a beacon that is more than 64 samples late (128 above 50 kHz), unless 8 come in a
   row. check_late_beacon tests it;
 - deliberate difference: a beacon that brings another rate changes the rate and nothing else, and the slave synchronises
   again from the next one on. So it is with any beacon or answer of the master stamped before our counter took a new rate,
   whoever asked for it. test_rate_change.py has the reason.
The reference with these differences: sg_reference.py.
"""
import os, random, struct, subprocess, sys, zlib

from sg_reference import BCAST, MAX_RX, MAX_TX, FakeD, fake_d, limited_caps, limited_set_config, s32

C1, C2 = bytes.fromhex('0a0000000001'), bytes.fromhex('0a0000000002')
MASTERS = [bytes.fromhex('001cd1aa0001'), bytes.fromhex('001cd1aa0002')]
SLAVES = [bytes.fromhex('001cd1bb0001'), bytes.fromhex('001cd1bb0002'), bytes.fromhex('001cd1bb0003')]
TOKENS = [0x11110001, 0x22220002, 0x33330003, 0x44440004]
RATES = [48000, 96000]
WRAP_SEED, WRAP_MS = 5, 0xffff0000         # this seed runs across the end of the 32-bit milliseconds, 49.7 days after a start
DNA = 0x1c0ffee12345678


def dna_mac(mode_byte, dna=DNA):
    """Address of the firmware (fw/mode.c): 02:53:<mode>:<low 24 bits of the CRC-32 of the DNA>."""
    c = zlib.crc32(struct.pack('<Q', dna & (1 << 57) - 1))
    return bytes([0x02, 0x53, mode_byte]) + (c & 0xffffff).to_bytes(3, 'big')


def header(ctx, sp, dp, op, mc, cookie=b'\0' * 8, minor=1):
    return struct.pack('<HHBBHHBBH', 0x0501, ctx, 1, minor, sp, dp, op, mc, 0x1234) + cookie


class Scenario:
    def __init__(self, identity, seed):
        self.rnd = random.Random(seed)
        self.identity = identity
        if identity == 'D':
            self.mac = bytes.fromhex('001cd1fd0001')
            self.dev = FakeD(self.mac, 0.0, log=lambda s: None)
            self.prop_ids = [0x20, 0x0e, 0x21, 0x30, 0x31]
        elif identity == 'IONIC':
            self.mac = dna_mac(0x3a)
            self.dev = FakeD(self.mac, 0.0, log=lambda s: None, inputs=18, outputs=18, name=b'IONIC16 ')   # services: those of the D
            self.dev.props = {}
            self.prop_ids = [0x0a, 0x09, 0x0c, 0x20, 0x31]
            # Gateways: a command comes back unchanged, a read without data gives the version, 1. Gain,
            # 48 V and meters: test_tunnel.py.
            def gateway1(dev, src, b, now):
                pid, ln, flags = struct.unpack_from('<IHH', b)
                data = b[8:8 + ln] if ln else struct.pack('<I', 1)
                return struct.pack('<IIHH', 0, pid, len(data), flags) + data
            fake_d.HANDLERS[(2, 0x16)] = gateway1
        if identity != 'D':
            self.dev.caps = limited_caps(18, 18)
            fake_d.HANDLERS[(1, 0x1e)] = limited_set_config
        self.dev.clock.local = (0.0, self.rnd.getrandbits(32))
        self.ms = 10
        self.ms0 = WRAP_MS if seed == WRAP_SEED else 0       # given to the firmware only: the oracle counts in seconds
        self.cmds, self.expect = [], []
        self.last_t1 = 0
        self.cookie = 0
        self.skipped_fw = 0

    # ------------------------------------------------------------ oracle
    def now(self):
        return (self.ms + 0.5) / 1000

    def near_deadline(self):
        d, now = self.dev, self.now()
        for t in (d.pending[1] if d.pending else None, d.switch):
            if t is not None and abs(now - t) * d.clock.rate < 2:
                return True
        return False

    def advance(self, ms):
        """Advances the time millisecond by millisecond, with a periodic call at each step."""
        for _ in range(ms):
            self.ms += 1
            if self.near_deadline():
                continue
            now = self.now()
            st = self.dev.clock.local_st(now)
            rate = self.dev.clock.rate
            out = self.dev.tick(now)
            for f in out:
                if f[1][10] == 0x02 and f[1][6] == 9:
                    self.last_t1, = struct.unpack_from('<I', f[1], 22)
            self.record('T %d %d' % (st, self.ms + self.ms0 & 0xffffffff), out, rate)

    def frame(self, src, dst, payload, vlan=False):
        while self.near_deadline():
            self.ms += 1
        now = self.now()
        st = self.dev.clock.local_st(now)
        rate = self.dev.clock.rate
        out = self.dev.handle(src, dst, payload, now)
        if self.dev.clock.rate != rate:
            # A beacon that changes the rate makes the local counter of the oracle jump (it applies the new rate from
            # its origin). A real counter is continuous.
            self.dev.clock.local = (now, st)
        raw = dst + src + (b'\x81\x00\xe0\x00' if vlan else b'') + b'\x89\x08' + payload
        self.record('H %d %d %s' % (st, self.ms + self.ms0 & 0xffffffff, raw.hex()), out, rate, payload)

    def record(self, cmd, out, rate_before, req=None):
        lines = []
        if self.dev.clock.rate != rate_before:
            lines.append('R %d' % self.dev.clock.rate)
        for f in out:
            dst, p, vlan = f[0], f[1], (f[2] if len(f) > 2 else None)
            tag = b'\x81\x00' + struct.pack('>H', vlan) if vlan is not None else b''
            lines.append('F ' + (dst + self.mac + tag + b'\x89\x08' + p).hex())
        # The firmware reply of the IONIC is not the oracle's: checked separately.
        skip = self.identity != 'D' and req is not None and req[6:11] == bytes([4, 0, 0x68, 0, 1]) and out
        self.skipped_fw += bool(skip)
        self.cmds.append(cmd)
        self.expect.append(None if skip else lines)

    # ------------------------------------------------------------ actions
    def req(self, src, svc, op, body=b'', dst=None, mc=0x02):
        self.cookie += 1
        h = header(self.rnd.choice([0, 3, 7]), svc, 0x64 + svc, op, mc, struct.pack('<Q', self.cookie))
        self.frame(src, self.mac if dst is None else dst, h + body)

    def ctrl(self):
        return C1 if self.rnd.random() < 0.85 else C2

    def a_presence(self): self.req(self.rnd.choice([C1, C2]), 0, 0x06, dst=BCAST)
    def a_claim(self): self.req(self.ctrl(), 0, 0x05, struct.pack('<I', 1))
    def a_release(self): self.req(self.ctrl(), 0, 0x0a)
    def a_set_state(self): self.req(self.ctrl(), 0, 0x08, struct.pack('<I', self.rnd.randrange(4)))
    def a_simple(self):
        svc, op = self.rnd.choice([(0, 2), (1, 0x10), (2, 0x10), (4, 1), (9, 4), (10, 1), (10, 3), (16, 0x30),
                                   (6, 0x10), (6, 0x11), (6, 0x12), (2, 0x12), (2, 0x12), (3, 1), (1, 0x55)])
        self.req(self.ctrl(), svc, op)

    def a_ping(self):
        h = header(3, 10, 10, 0x02, 0x0a, minor=2)
        self.frame(self.rnd.choice([C1, C2] + SLAVES), self.rnd.choice([BCAST, self.mac]), h)

    def a_property(self):
        pid, r = self.rnd.choice(self.prop_ids), self.rnd.random()
        if r < 0.5:
            body = struct.pack('<IHH', pid, 0, 0)
        elif r < 0.8 or self.identity != 'D':       # write (the echo of a block is checked separately)
            data = self.rnd.randbytes(self.rnd.choice([4, 4, 8, 20]))
            body = struct.pack('<IHH', pid, len(data), 8 | self.rnd.choice([0, 1])) + data
        else:                                       # read with a length: the data is not taken
            body = struct.pack('<IHH', pid, 4, 0) + self.rnd.randbytes(4)
        self.req(self.ctrl(), 2, 0x16, body)

    def clock_body(self):
        m = self.rnd.choice(MASTERS + MASTERS + [self.mac])
        return struct.pack('<6sBBII', m, self.rnd.choice([1, 6]), self.rnd.choice([1, 2, 8]),
                           self.rnd.choice(RATES + [48000, 0]), 1)

    def a_announce(self): self.req(self.ctrl(), 2, 0x11, self.clock_body())
    def a_set_master(self): self.req(self.ctrl(), 2, 0x20, self.clock_body())

    def a_set_config(self):
        rnd = self.rnd
        ntx, nrx = rnd.randrange(7), rnd.randrange(7)        # up to 6: beyond the 4 of the audio block
        b = struct.pack('<III6sH16sIHH', 2, rnd.choice(TOKENS), 48000, rnd.choice(MASTERS), 9,
                        rnd.randbytes(16), 1, ntx, nrx)
        for i in range(ntx):
            n = rnd.randrange(9)
            e = struct.pack('<6sHHHHHHH', rnd.choice(SLAVES), i, rnd.randrange(64), 0, rnd.choice([8, 16, 16, 32, 64]),
                            rnd.choice([0x80, 0x0380, 0x0380]), 0, n) + struct.pack('<%dH' % n, *[rnd.randrange(16) for _ in range(n)])
            b += e + b'\0' * (-len(e) % 4)
        for i in range(nrx):
            n = rnd.randrange(9)
            b += struct.pack('<6sHHHHH', rnd.choice(SLAVES), rnd.randrange(64), 0, rnd.choice([8, 16, 16, 32, 64]),
                             rnd.choice([0x80, 0x80, 0x0380, 0x20]), n)
            b += struct.pack('<%dH' % (2 * n), *[rnd.randrange(16) for _ in range(2 * n)])
        self.req(self.ctrl(), 1, 0x1e, b)

    def a_activate(self): self.req(self.ctrl(), 1, 0x1c, struct.pack('<I', self.rnd.choice(TOKENS)))
    def a_tables(self):
        op = self.rnd.choice([0x14, 0x18])
        self.req(self.ctrl(), 1, op, struct.pack('<HH', self.rnd.randrange(3), self.rnd.choice([1, 2, 16])))
    def a_rx_status(self):
        self.req(self.ctrl(), 1, 0x17, struct.pack('<HHI', 0, self.rnd.choice([0, 1, 2, 16]), 0))

    def a_beacon(self):
        rnd, d = self.rnd, self.dev
        src = d.master[0] if d.master and rnd.random() < 0.9 else rnd.choice(MASTERS)
        if src == self.mac:
            src = MASTERS[0]
        st = rnd.getrandbits(32) if rnd.random() < 0.1 or not d.clock.master else \
            (d.clock.master_st(self.now()) + rnd.randrange(-3, 4)) & 0xffffffff
        tstate = rnd.choice([0, 0, 1, 2, 5])
        tval = (st + rnd.choice([-4096, 512, 8192, 20480])) & 0xffffffff if tstate in (2, 5) else 1
        nxt = rnd.choice([0, 0] + TOKENS + [d.token, d.token])
        at = (st + rnd.choice([-4096, 512, 8192, 20480])) & ~511 & 0xffffffff if nxt and rnd.random() < 0.7 else 1
        body = struct.pack('<12I', st, 0, 0, 0, rnd.choice([d.clock.rate] * 6 + RATES), rnd.randrange(2), 0,
                           rnd.choice(TOKENS + [d.token, d.token]), nxt, at, tstate, tval)
        if rnd.random() < 0.1:
            body = body[:20]
        self.frame(src, BCAST, header(0, 9, 9, 0x01, 0x09, minor=4) + body, vlan=rnd.random() < 0.8)

    def a_sync_reply(self):
        rnd, d = self.rnd, self.dev
        src = d.master[0] if d.master and rnd.random() < 0.9 else rnd.choice(MASTERS)
        if src == self.mac:
            src = MASTERS[1]
        t1 = self.last_t1 if rnd.random() < 0.85 else rnd.getrandbits(32)
        t2 = rnd.getrandbits(32)
        body = struct.pack('<7I', rnd.choice([0] * 9 + [1]), t1, 0, t2, 0, (t2 + rnd.randrange(1, 9)) & 0xffffffff, 0)
        self.frame(src, self.mac, header(3, 9, 9, 0x03, 0x09, minor=4) + body, vlan=rnd.random() < 0.5)

    def a_sync_request(self):
        rnd = self.rnd
        t1 = rnd.choice([rnd.getrandbits(32), 0x1000, 0x1000])
        cookie = struct.pack('<Q', rnd.choice([0, rnd.getrandbits(64)]))
        self.frame(rnd.choice(SLAVES), self.mac, header(3, 9, 9, 0x02, 0x09, cookie, minor=4) + struct.pack('<I', t1) + b'\0' * 16,
                   vlan=True)

    def a_noise(self):
        rnd = self.rnd
        kind = rnd.randrange(5)
        h = header(3, 0, 0x64, 0x06, 0x02)
        if kind == 0:   self.frame(self.mac, BCAST, h)                              # our own address
        elif kind == 1: self.frame(C1, self.mac, h[:rnd.randrange(22)])             # too short
        elif kind == 2: self.frame(C1, self.mac, header(3, 0x64, 0, 0x06, 0x82) + b'\0' * 12)   # a reply
        elif kind == 3: self.frame(C1, SLAVES[0], header(3, 0, 0x64, 0x02, 0x02))   # for another one
        else:           self.frame(C1, self.mac, header(3, 1, 0x64, 0x10, 0x02))    # inconsistent ports

    def run(self, count):
        acts = [(self.a_presence, 6), (self.a_claim, 3), (self.a_release, 1), (self.a_set_state, 2),
                (self.a_simple, 10), (self.a_ping, 2), (self.a_property, 5), (self.a_announce, 3),
                (self.a_set_master, 3), (self.a_set_config, 4), (self.a_activate, 3), (self.a_tables, 4),
                (self.a_rx_status, 5), (self.a_beacon, 25), (self.a_sync_reply, 12), (self.a_sync_request, 4),
                (self.a_noise, 2)]
        fns, weights = zip(*acts)
        for _ in range(count):
            self.rnd.choices(fns, weights)[0]()
            self.advance(self.rnd.choice([0, 1, 1, 3, 10, 30, 120, 300]))


def run_bench(bench, cmds, args=(), env=None):
    r = subprocess.run([bench, *args], input='\n'.join(cmds) + '\n', capture_output=True, text=True,
                       env=None if env is None else {**os.environ, **env})
    if r.returncode:
        sys.exit('the bench failed (%d): %s' % (r.returncode, r.stderr[-400:]))
    got, cur = [], []
    for line in r.stdout.splitlines():
        if line == '.':
            got.append(cur); cur = []
        else:
            cur.append(line)
    return got


def describe(line):
    if not line.startswith('F '):
        return line
    f = bytes.fromhex(line[2:])
    o = 18 if f[12:14] == b'\x81\x00' else 14
    return '%s -> %s%s svc %d op %02x mc %02x corps %s' % (f[6:12].hex(), f[:6].hex(), ' (802.1Q)' if o == 18 else '',
                                                           f[o + 6], f[o + 10], f[o + 11], f[o + 22:].hex())


def check_non_owner(bench, identity, mac):
    """Issue 6: C1 claims the device, then C2, which has not claimed it, sends each of the requests once reserved for the
    owner: identification, state of the clock, configuration, state and tables of the streams, activation, then
    announcement and choice of the IONIC as master. Everything is accepted; a new claim by C2 stays refused (0x17) and
    the presence says "yours" only to C1."""
    def q(src, svc, op, body=b'', dst=mac):
        return (dst + src + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    cfg = struct.pack('<III6sH16sIHH', 2, TOKENS[0], 48000, MASTERS[0], 9, bytes(16), 1, 0, 0)
    us = struct.pack('<6sBBII', mac, 1, 1, 48000, 1)
    reqs = [(C1, 0, 0x05, b''), (C2, 0, 0x08, struct.pack('<I', 1)), (C2, 2, 0x12, b''), (C2, 1, 0x1e, cfg),
            (C2, 1, 0x17, struct.pack('<II', 0, 4)), (C2, 1, 0x14, struct.pack('<HH', 0, 4)),
            (C2, 1, 0x18, struct.pack('<HH', 0, 4)), (C2, 1, 0x1c, struct.pack('<I', TOKENS[0])),
            (C2, 2, 0x11, us), (C2, 2, 0x20, us), (C2, 0, 0x05, b'')]
    cmds = [q(*r) for r in reqs] + [q(C1, 0, 0x06, dst=BCAST), q(C2, 0, 0x06, dst=BCAST)]
    got = run_bench(bench, ['H 0 %d %s' % (i, c) for i, c in enumerate(cmds)], (identity, mac.hex()))

    def answer(g, src):                      # the reply to src, among the frames sent (there may be beacons)
        for x in g:
            f = bytes.fromhex(x[2:])
            if f[:6] == src and f[6:12] == mac and len(f) >= 40:
                return f
        return None
    rep = [answer(g, src) for g, src in zip(got, [r[0] for r in reqs] + [C1, C2])]
    st = [struct.unpack_from('<I', f, 36)[0] if f else None for f in rep]
    ours = [struct.unpack_from('<I', f, 40)[0] if f and len(f) >= 44 else None for f in rep[len(reqs):]]
    ok = st[:len(reqs) - 1] == [0] * (len(reqs) - 1) and st[len(reqs) - 1:] == [0x17, 0, 0] and ours == [1, 0]
    print('%s: requests of a host that has not claimed it (state, clock, streams, choice of the master) %s' % (
        identity, 'accepted' if ok else 'WRONG %s %s' % ([hex(x) if x is not None else x for x in st], ours)))
    return ok


def check_handover(bench, identity, mac):
    """Issue 9: LV1 moves the master away from the device. It sends the old master
    set_master(Y, class 1, prio 4, rate 0, enable 0) about 5 times a second until 0x14, and only then
    announce_master(Y). Seen on a commercial device (2026-12-15): the old master schedules a switch (beacon
    transition state 2 with its date, then 1), answers 0 while it is pending and 0x14 after, and keeps its
    beacons until announce_master(Y). Rate 0 means "unchanged". As a slave of another master, the same
    set_master(Y, rate 0) gets 0 (it follows Y) then 0x14, and the rate is kept."""
    Y, OTHER = MASTERS[0], MASTERS[1]
    def q(svc, op, body):
        return (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    def clock(m, cls, prio, rate, enable):
        return struct.pack('<6sBBII', m, cls, prio, rate, enable)

    def play(first):
        """announce_master(first), then a tick every 10 ms; set_master(Y, rate 0, enable 0) every 200 ms
        from 200 to 1000 ms, announce_master(Y) at 1100 ms, then 300 ms more."""
        cmds, kinds = ['H 480 10 ' + q(2, 0x11, first)], ['first']
        for ms in range(20, 1410, 10):
            if ms % 200 == 0 and ms <= 1000:
                cmds.append('H %d %d %s' % (48 * ms, ms, q(2, 0x20, clock(Y, 1, 4, 0, 0)))); kinds.append('set')
            elif ms == 1100:
                cmds.append('H %d %d %s' % (48 * ms, ms, q(2, 0x11, clock(Y, 1, 3, 48000, 0)))); kinds.append('announce')
            else:
                cmds.append('T %d %d' % (48 * ms, ms)); kinds.append('after' if ms > 1100 else 'tick')
        got = run_bench(bench, cmds, (identity, mac.hex()))
        frames = [[bytes.fromhex(x[2:]) for x in g if x[0] == 'F'] for g in got]
        sets = [struct.unpack_from('<I', r[0], 36)[0] if r else None for k, g in zip(kinds, frames) if k == 'set'
                for r in [[f for f in g if f[:6] == C1]]]
        def beacons(which):
            out = []
            for k, g in zip(kinds, frames):
                for f in g if k in which else ():
                    o = 18 if f[12:14] == b'\x81\x00' else 14
                    if f[:6] == BCAST and len(f) >= o + 70 and f[o + 6] == 9 and f[o + 10] == 0x01:
                        out.append(struct.unpack_from('<I', f, o + 62)[0])
            return out
        rates = [x for g in got[1:] for x in g if x[0] == 'R']
        return sets, rates, beacons(('set', 'tick')), beacons(('announce', 'after'))

    def show(sets):
        return '[%s]' % ', '.join('-' if x is None else hex(x) for x in sets)

    # 1. Master: 0 while the switch is pending, then 0x14; beacons until announce_master(Y).
    sets, rates, during, after = play(clock(mac, 1, 2, 48000, 0))
    n0 = sets.index(0x14) if 0x14 in sets else len(sets)
    ok1 = 1 <= n0 < len(sets) and sets == [0] * n0 + [0x14] * (len(sets) - n0) and not rates \
        and 2 in during and during[-1] == 1 and not after
    print('%s: master role given to another device (IONIC master) %s: answers %s, rate %s, beacons %d before '
          'announce_master(Y) (states %s), %d after' % (identity, 'right' if ok1 else 'WRONG', show(sets),
                                                     'changed %s' % rates if rates else 'kept', len(during),
                                                     sorted(set(during)), len(after)))
    # 2. Slave of another master: 0 (it now follows Y), then 0x14.
    sets, rates, _, _ = play(clock(OTHER, 1, 3, 48000, 0))
    ok2 = sets == [0] + [0x14] * (len(sets) - 1) and not rates
    print('%s: master role given to another device (IONIC slave) %s: answers %s, rate %s' % (
        identity, 'right' if ok2 else 'WRONG', show(sets), 'changed %s' % rates if rates else 'kept'))
    return ok1 and ok2


def check_master_again(bench, identity, mac):
    """Master a second time. The device is master with configuration T1 (its clock stream to the
    server, nothing patched), follows another master under which T2 starts, then is made master again and the
    controller comes back to T1: tokens are reused when the routing returns to an earlier state. What the
    former role left must not count. activate_config(T1) is accepted, although T1 was activated in the first
    master period: answered 0x25, T1 never started and the device kept sending T2. And T1 starts at its date,
    not at set_config, although the last beacon heard from the other master still carried T1."""
    M, T1, T2, MOFF = MASTERS[0], TOKENS[0], TOKENS[1], 1000
    def q(svc, op, body=b''):
        return (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    def cfg(token):                             # one transmit stream with no channel: the clock stream
        return q(1, 0x1e, struct.pack('<III6sH16sIHH', 2, token, 48000, M, 9, bytes(16), 1, 1, 0) +
                 struct.pack('<6sHHHHHHH', C2, 0, 1, 0, 16, 0, 0, 0))
    def announce(m):
        return q(2, 0x11, struct.pack('<6sBBII', m, 1, 2, 48000, 1))
    def activate(token):
        return q(1, 0x1c, struct.pack('<I', token))
    running = q(1, 0x17, struct.pack('<HHI', 0, 4, 1))

    def play(last):
        """`last`: running token in the last beacon heard from the other master. Returns, for the second master
        period, the running token before activate_config, the status of activate_config, the running token after."""
        cmds, st = [], [0]
        def frame(f):
            st[0] += 48
            cmds.append('H %d %d %s' % (st[0], st[0] // 48, f))
            return len(cmds) - 1
        def wait(ms):
            for _ in range(ms // 10):
                st[0] += 480
                cmds.append('T %d %d' % (st[0], st[0] // 48))
        def beacon(token, nxt=0, at=1):
            frame((BCAST + M + b'\x89\x08' + header(0, 9, 9, 0x01, 0x09, minor=4) +
                   struct.pack('<12I', st[0] + 48 + MOFF, 0, 0, 0, 48000, 0, 0, token, nxt, at, 0, 1)).hex())
        frame(announce(mac)); frame(cfg(T1)); frame(activate(T1)); wait(500)
        frame(announce(M)); beacon(T1); frame(cfg(T2))
        beacon(T1, T2, (st[0] + MOFF + 4096) & ~511); wait(200); beacon(last)
        frame(announce(mac)); wait(500); frame(cfg(T1)); wait(10)
        asked = [(frame(running), 40)]
        asked.append((frame(activate(T1)), 36))
        wait(500)
        asked.append((frame(running), 40))
        got = run_bench(bench, cmds, (identity, mac.hex()))
        return [struct.unpack_from('<I', bytes.fromhex(x[2:]), at)[0] for i, at in asked
                for x in got[i] if x[2:14] == C1.hex()]
    res = [play(T2), play(T1)]
    ok = res == [[T2, 0, T1]] * 2
    print('%s : master a second time, token already activated the first time %s%s' % (
        identity, 'right' if ok else 'WRONG', '' if ok else ' %s' % [[hex(x) for x in r] for r in res]))
    return ok


def check_late_beacon(bench, identity, mac):
    """Slave, locked. The network can only delay a beacon, which makes the clock of the master look late, never early: one late
    beacon changes nothing, 8 in a row are a new time base, and so is a single early one. Expectations written here, not
    taken from the reference."""
    M, MOFF, START = MASTERS[0], 5000000, 3000
    def frame(src, dst, h, body):
        return (dst + src + b'\x89\x08' + h + body).hex()

    def play(shift):
        """`shift`: samples added to each beacon from START on, the last one for good. Returns the clock state every 10 ms
        from START - 500 on, as (ms after START, state, error of the time base), and the requests for the time."""
        cmds, polls = ['H 480 10 ' + frame(C1, mac, header(3, 2, 0x66, 0x11, 2), struct.pack('<6sBBII', M, 1, 2, 48000, 1))], []
        for ms in range(20, START + 3000, 10):
            st = 48 * ms
            cmds.append('T %d %d' % (st, ms))
            # answers the request of this tick, if there was one: 2 samples each way
            cmds.append('H %d %d %s' % (st + 5, ms, frame(M, mac, header(3, 9, 9, 3, 9, minor=4), struct.pack('<7I', 0, st, 0, st + 2 + MOFF, 0, st + 3 + MOFF, 0))))
            if ms % 100 == 0:
                extra = shift[min((ms - START) // 100, len(shift) - 1)] if ms >= START else 0
                cmds.append('H %d %d %s' % (st + 6, ms, frame(M, BCAST, header(0, 9, 9, 1, 9, minor=4), struct.pack('<12I', st + 6 + MOFF + extra, 0, 0, 0, 48000, 0, 0, 0, 0, 1, 0, 1))))
            cmds.append('H %d %d %s' % (st + 7, ms, frame(C1, mac, header(3, 2, 0x66, 0x12, 2), b'')))
            polls.append((ms, len(cmds) - 1))
        got = run_bench(bench, cmds, (identity, mac.hex()))
        states = []
        for ms, i in polls:
            f = bytes.fromhex(got[i][0][2:])
            if ms >= START - 500:
                states.append((ms - START, struct.unpack_from('<I', f, 44)[0], s32(struct.unpack_from('<I', f, 72)[0] - (48 * ms + 7 + MOFF))))
        asks = sum(1 for ms, i in polls if ms >= START for g in got[i - 3:i + 1] for x in g if x[2:14] == M.hex() and len(x) == 2 + 2 * 60)
        return states, asks

    ok = True
    for name, shift, bad in (('one 70 samples late', [-70, 0], (0, 0)), ('7 in a row', [-70] * 7 + [0], (0, 0)), ('two apart', [-70, 0, -70, 0], (0, 0)),
                             ('8 in a row, for good', [-70], (700, 2000)), ('one 70 samples early', [70, 0], (0, 2000))):
        states, asks = play(shift)
        lost = [ms for ms, state, _ in states if state != 1]
        base = max(abs(e) for ms, _, e in states if ms < bad[0] or bad == (0, 0))
        right = (not lost and asks <= 4 and base <= 2) if bad == (0, 0) else (lost and lost[0] == bad[0] and lost[-1] < bad[1] and base <= 2)
        print('%s : beacons, %s: %s' % (identity, name, 'ok' if right else 'WRONG'), '(%s, %d requests, time base within %d)' % (
            'locked' if not lost else 'synchronises from %d to %d ms' % (lost[0], lost[-1]), asks, base))
        ok = ok and bool(right)

    # A new master, or a new rate told by a beacon, with a lower counter: not a late beacon. Locked on it 1.5 s later.
    for name, who, rate in (('new master', MASTERS[1], 48000), ('new rate', M, 96000)):
        cmds, st, k = ['H 480 10 ' + frame(C1, mac, header(3, 2, 0x66, 0x11, 2), struct.pack('<6sBBII', M, 1, 2, 48000, 1))], 480, 48
        m, off = M, MOFF
        for ms in range(20, 5000, 10):
            if ms == 2500 and who != M:
                m, off = who, 1000000
                cmds.append('H %d %d %s' % (st, ms, frame(C1, mac, header(3, 2, 0x66, 0x11, 2), struct.pack('<6sBBII', m, 1, 2, 48000, 1))))
            st += 10 * k
            cmds.append('T %d %d' % (st, ms))
            cmds.append('H %d %d %s' % (st + 5, ms, frame(m, mac, header(3, 9, 9, 3, 9, minor=4), struct.pack('<7I', 0, st, 0, st + 2 + off, 0, st + 3 + off, 0))))
            if ms % 100 == 0:
                if ms == 2500 and rate == 96000:
                    k, off = 96, 4990000
                cmds.append('H %d %d %s' % (st + 6, ms, frame(m, BCAST, header(0, 9, 9, 1, 9, minor=4), struct.pack('<12I', st + 6 + off, 0, 0, 0, 1000 * k, 0, 0, 0, 0, 1, 0, 1))))
            cmds.append('H %d %d %s' % (st + 7, ms, frame(C1, mac, header(3, 2, 0x66, 0x12, 2), b'')))
            if ms == 4000:
                asked, want = len(cmds) - 1, (1, st + 7 + off)
        f = bytes.fromhex(run_bench(bench, cmds, (identity, mac.hex()))[asked][0][2:])
        state = struct.unpack_from('<I', f, 44)[0], struct.unpack_from('<I', f, 72)[0]
        right = state[0] == 1 and abs(state[1] - want[1]) <= 2
        print('%s : beacons, %s with a lower counter: %s' % (identity, name, 'ok' if right else 'WRONG %s, want %s' % (state, want)))
        ok = ok and right
    return ok


def check_identify(bench, identity, mac):
    """Identification asked for just before the milliseconds wrap: shown for 10 s, then never again, not even when they have
    gone half way round, 24.9 days later."""
    ask = (mac + C1 + b'\x89\x08' + header(3, 0, 0x64, 0x08, 0x02) + struct.pack('<I', 1)).hex()
    cmds = ['H 0 %d %s' % (WRAP_MS + 60000, ask)]
    for later in (1, 9999, 10001, 20000, 1 << 31, (1 << 31) + 20000):
        ms = WRAP_MS + 60000 + later & 0xffffffff
        cmds += ['T 0 %d' % ms, 'I 0 %d' % ms]
    got = [g[-1] for g in run_bench(bench, cmds, (identity, mac.hex()))[2::2]]
    ok = got == ['I 1', 'I 1', 'I 0', 'I 0', 'I 0', 'I 0']
    print('%s : identification across the end of the milliseconds %s' % (identity, 'ok' if ok else 'WRONG %s' % got))
    return ok


def check_reflash(bench, identity, mac):
    """Update by LV1: any operation of service 4 other than get_version gets the error 0x27, and nothing else;
    get_version still works afterwards."""
    cmds = ['H 0 %d %s' % (i, (mac + C1 + b'\x89\x08' + header(3, 4, 0x68, op, 0x02) + b'\0' * 16).hex())
            for i, op in enumerate((0x02, 0x03, 0x10, 0x20, 0x01))]
    got = run_bench(bench, cmds, (identity, mac.hex()))
    ok = all(len(g) == 1 and bytes.fromhex(g[0][2:])[36:] == struct.pack('<I', 0x27) for g in got[:4]) \
        and len(got[4]) == 1 and bytes.fromhex(got[4][0][2:])[36:40] == bytes(4)
    print('%s: firmware update refused (error 0x27) %s' % (identity, 'right' if ok else 'WRONG'))
    return ok


def check_ionic(bench, mac):
    """What sets the IONIC apart from the oracle: firmware reply (vendor 21, device 0, version 1.17.133), gateways that
    echo, capabilities: MAX_TX transmit streams, MAX_RX receive (4 and 4 by default), of 8 to 32 samples, 18 x 18
    channels at each rate."""
    def q(svc, op, body=b''):
        return (mac + C1 + b'\x89\x08' + header(3, svc, 0x64 + svc, op, 0x02) + body).hex()
    def prop(pid, sub, data=b''):
        return q(2, 0x16, struct.pack('<IHH', pid, len(data), sub) + data)
    card = bytes.fromhex('0301020002000200020002000200020002000201')
    cmds = [q(4, 0x01), q(1, 0x10), prop(0x0a, 1), prop(0x0a, 4, bytes(16)), prop(0x09, 1, card), prop(0x0a, 6, b'\x01\x02\x03\x04'),
            (BCAST + C1 + b'\x89\x08' + header(3, 0, 0x64, 0x06, 0x02)).hex()]
    got = run_bench(bench, ['H 0 %d %s' % (i, c) for i, c in enumerate(cmds)], ('IONIC', mac.hex()))
    body = [bytes.fromhex(g[0][2:])[36:] if g else None for g in got]
    f = body[0]
    words = struct.unpack_from('<9H', f, 12)
    ok1 = f[:4] == bytes(4) and f[8:12] == bytes([17, 133, 133, 0]) and words == (0, 26, 21, 0, 0xabcd, 2, 21, 0, 1) \
        and len(f) % 4 == 0 and f[31] == len(f[32:].rstrip(b'\0')) + 1
    c = body[1]
    ok2 = struct.unpack_from('<6H', c, 8) == (MAX_TX, MAX_RX, 8, 32, 8, 32) and struct.unpack_from('<H', c, 34)[0] == 4 and \
        all(struct.unpack_from('<IIHHHH', c, 36 + 16 * i) == (1, r, 0, 18, 0, 18) for i, r in enumerate((44100, 48000, 88200, 96000)))
    ok3 = body[2] == struct.pack('<IIHHI', 0, 0x0a, 4, 1, 1) and body[4] == struct.pack('<IIHH', 0, 0x09, len(card), 1) + card
    ok4 = body[6][8:16] == struct.pack('<I', 8) + b'IONI'
    print('IONIC: firmware reply %s (vendor %d, device %d, version %d.%d.%d)' % (
        'right' if ok1 else 'WRONG', words[2], words[3], 1, f[8], f[9]))
    print('IONIC: capabilities %d x %d streams of 8 to 32, 18 x 18 channels at 4 rates %s, gateways send back %s, presence name %s' % (MAX_TX, MAX_RX, 
        'right' if ok2 else 'WRONG', 'yes' if ok3 else 'NO', 'right' if ok4 else 'WRONG'))
    return ok1 and ok2 and ok3 and ok4 and check_reflash(bench, 'IONIC', mac)


def check_longest_config(bench, mac):
    """The longest set_config that the receive queue lets through, 980 bytes of body, is kept whole: its last stream, which
    ends with it, is taken. The first stream only fills the place (446 channels: refused). One byte more is not looked
    at, and a stream that ends after 980 is unreadable, so refused."""
    def stream(n):
        e = struct.pack('<6sHHHHHHH', C2, 0, 1, 0, 16, 0, 0, n) + bytes(2 * n)
        return e
    def results(last, extra):
        body = struct.pack('<III6sH16sIHH', 2, TOKENS[0], 48000, MASTERS[0], 9, bytes(16), 1, 2, 0) + stream(446) + stream(last) + bytes(extra)
        f = mac + C1 + b'\x89\x08' + header(3, 1, 0x65, 0x1e, 0x02) + body
        r = bytes.fromhex(run_bench(bench, ['H 0 0 ' + f.hex()], ('IONIC', mac.hex()))[0][0][2:])
        return len(body), struct.unpack_from('<2H', r, 36 + 16)
    got = [results(2, 0), results(2, 1), results(3, 0)]
    ok = got == [(980, (0x27, 0)), (981, (0x27, 0)), (982, (0x27, 0x27))]
    print('IONIC: longest set_config, 980 bytes kept, the rest cut %s' % ('right' if ok else 'WRONG %s' % got))
    return ok


def main():
    bench, identity = sys.argv[1], sys.argv[2]
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    count = int(sys.argv[4]) if len(sys.argv) > 4 else 3000
    s = Scenario(identity, seed)
    s.run(count)
    got = run_bench(bench, s.cmds, (identity, s.mac.hex()))
    if len(got) != len(s.cmds):
        sys.exit('the bench handled %d commands of %d' % (len(got), len(s.cmds)))
    frames = replies = 0
    for i, (cmd, exp, g) in enumerate(zip(s.cmds, s.expect, got)):
        if exp is None:
            continue
        frames += sum(1 for x in exp if x[0] == 'F')
        replies += cmd[0] == 'H' and bool(exp)
        if exp != g:
            print('DIFFERENCE at command %d: %s' % (i, cmd[:60]))
            if cmd[0] == 'H':
                print('  received: ' + describe('F ' + cmd.split()[3]))
            for x in exp: print('  expected: ' + describe(x))
            for x in g:   print('  got:      ' + describe(x))
            sys.exit(1)
    ok = check_ionic(bench, s.mac) if identity == 'IONIC' else True
    ok = (identity != 'IONIC' or MAX_TX < 4 or check_longest_config(bench, s.mac)) and ok
    ok = check_non_owner(bench, identity, s.mac) and ok
    ok = check_handover(bench, identity, s.mac) and ok
    ok = check_master_again(bench, identity, s.mac) and ok
    ok = (not s.ms0 or check_identify(bench, identity, s.mac)) and ok
    ok = check_late_beacon(bench, identity, s.mac) and ok
    print('identity %s, seed %d: %d commands, %d frames sent as by the reference%s' % (
        identity, seed, len(s.cmds), frames, ' (%d firmware replies checked apart)' % s.skipped_fw if s.skipped_fw else ''))
    sys.exit(0 if ok and frames else 1)


if __name__ == '__main__':
    main()
