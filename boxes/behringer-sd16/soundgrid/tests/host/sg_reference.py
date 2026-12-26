# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
# Partly a port of WavesProtocol, Copyright (c) 2026 shaneyake, MIT licence: THIRD_PARTY_NOTICES.md
"""The reference of test_sg.py: fake_d.py of the WavesProtocol project, with the differences that the firmware has on purpose.
The list and the reasons are in test_sg.py. Import `FakeD` from here, not from fake_d."""
import os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '..', '..', '..', 'third_party', 'WavesProtocol'))
import fake_d
from fake_d import FakeD, BCAST

fake_d.OWNER_ONLY = set()                  # deliberate difference, see test_sg.py
_clk_set_master = FakeD.clk_set_master


def clk_set_master(self, src, b, now):
    """Deliberate difference, see test_sg.py (github.com/normanalie/OpenStagebox/issues/9)."""
    m, _, _, rate, _ = struct.unpack_from('<6sBBII', b)
    if m != self.mac and self.is_master:
        if self.trans[0] == 2:
            return self.status(fake_d.OK)
        if self.trans[0] == 1:
            return self.status(fake_d.E_BUSY)
        self.schedule_switch(now)
        return self.status(fake_d.OK)
    if m != self.mac and not rate and self.master and self.master[0] == m:
        return self.status(fake_d.E_BUSY)
    return _clk_set_master(self, src, b, now)


FakeD.clk_set_master = fake_d.HANDLERS[(fake_d.S_CLOCK, 0x20)] = clk_set_master

# The oracle counts in floating-point seconds: (t + 0.1) can pass the wanted instant by a hair and delay a transmission
# by a millisecond. Its periods are shortened by one nanosecond.
fake_d.SYNC_INTERVAL = fake_d.BEACON_INTERVAL = 0.1 - 1e-9

# ---------------------------------------------------------------------------------------------
# Deliberate difference from fake_d (2026-12-14, measured with a commercial device): once locked, the slave no longer
# sets its time base from the raw time of the beacons, which ignores the travel time and the transmission delay of the
# master (about 3 ms on that device), but from the filtered difference of the beacons (the largest of the last 8) plus
# a correction measured by the precise exchanges (the shortest round trip, then a slow average); it makes one exchange
# again per second. Same logic as fw/sg.c.
u32, s32 = fake_d.u32, fake_d.s32


class BeaconClock(fake_d.Clock):
    dev = None
    changed_st = None                          # local counter when it took the present rate

    def set_rate(self, now, rate):
        was = self.rate
        super().set_rate(now, rate)
        if self.rate != was:
            self.changed_st = self.local_st(now)

    def stale(self, now):
        """A frame received now has a time stamp from before the change of rate, or of that instant."""
        if self.changed_st is not None and s32(self.changed_st - self.local_st(now)) < 0:
            self.changed_st = None
        return self.changed_st is not None

    def sync(self, now, st, rate=None):
        d = self.dev
        if rate is None or d is None:
            return super().sync(now, st, rate)
        bo = u32(st - self.local_st(now))
        # Too low: late on the way, ignored by the filter; 8 in a row, or one too high: another time base.
        off = s32(bo - d.bfilt) if d.bwin else 0
        d.blow = d.blow + 1 if off < -64 * (1 + (self.rate > 50000)) else 0
        if off > 64 * (1 + (self.rate > 50000)) or d.blow == 8:
            d.bwin, d.blow = [], 0
            if d.synced and not d.is_master:
                d.start_sync(now)
        d.bwin = (d.bwin + [bo])[-8:]
        d.bfilt = bo
        for w in d.bwin:
            if s32(w - d.bfilt) > 0:
                d.bfilt = w
        if d.synced and d.has_bcorr and not d.is_master:
            self.master = (now, u32(self.local_st(now) + d.bfilt + d.bcorr))
        else:
            self.master = (now, st)


_start_sync = FakeD.start_sync


def start_sync(self, now):
    self.has_bcorr, self.best_rtt, self.bwin, self.blow = False, 0x7fffffff, [], 0
    self.sync_t1 = None                    # an answer still on its way is of the former time base
    _start_sync(self, now)


def sync_reply(self, b, now):
    st, t1, _, t2, _, t3, _ = struct.unpack_from('<7I', b)
    if st or (not self.sync_left and not self.synced) or self.is_master or t1 in self.sync_used:
        return
    if self.strict_sync and t1 != self.sync_t1:
        return
    self.sync_used.add(t1)
    self.sync_t1 = None
    t4 = self.clock.local_st(now)
    rtt = s32(t4 - t1) - s32(t3 - t2)
    moff = u32(t3 + (rtt >> 1) - t4)
    if self.bwin:
        c = s32(moff - self.bfilt)
        if not self.has_bcorr or rtt < self.best_rtt:
            self.bcorr, self.has_bcorr = c, True
        elif rtt <= self.best_rtt + 4:
            self.bcorr += int((c - self.bcorr) / 8)          # C division: towards zero
        self.best_rtt = min(self.best_rtt, rtt)
    if self.synced:
        if self.has_bcorr:
            self.clock.master = (now, u32(t4 + self.bfilt + self.bcorr))
        return
    self.clock.sync(now, u32(t3 + (rtt >> 1)))
    self.sync_left -= 1
    if not self.sync_left:
        self.synced = True
        self.changed()


_tick = FakeD.tick


def tick(self, now):
    if self.master is not None and not self.is_master and self.synced and not self.sync_left \
            and now >= self.sync_next and self.clock.heard is not None:
        self.sync_left = 1                     # a follow-up exchange, once per second
        out = _tick(self, now)
        self.sync_left = 0
        self.sync_next = now + 1.0 - 1e-9
        return out
    return _tick(self, now)


FakeD.start_sync, FakeD.sync_reply, FakeD.tick = start_sync, sync_reply, tick
_init = FakeD.__init__


def init(self, *a, **k):
    _init(self, *a, **k)
    self.bwin, self.blow, self.bfilt, self.has_bcorr, self.bcorr, self.best_rtt = [], 0, 0, False, 0, 0x7fffffff
    self.clock.__class__ = BeaconClock
    self.clock.dev = self


FakeD.__init__ = init


# Deliberate difference (github.com/normanalie/OpenStagebox/issues/5), see test_sg.py: the slave switches on words 8 and 9 of the beacon.
_handle, _st_set_config, _become_master = FakeD.handle, FakeD.st_set_config, FakeD.become_master


def handle(self, src, dst, p, now):
    # Deliberate difference: the counter of a real unit takes another rate some ms after the request (the outputs fade first). What
    # a clock frame received until then says of the time is of no use, that of the beacon that brought the rate too.
    if len(p) >= 42 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x01) and not p[11] & 0x80 \
            and self.master and src == self.master[0] and src != self.mac:
        rate, clock = struct.unpack_from('<I', p, 38)[0], self.clock
        if rate in (44100, 48000, 88200, 96000) and rate != clock.rate:
            clock.set_rate(now, rate)
            self.start_sync(now)
            self.changed()
        if clock.stale(now):
            clock.heard = now
            return []
    if len(p) >= 46 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x03) and self.master and src == self.master[0] \
            and self.clock.stale(now):
        return []
    if len(p) >= 70 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x01) \
            and not p[11] & 0x80 and self.master and src == self.master[0] and src != self.mac:
        st, nxt, at = struct.unpack_from('<I', p, 22)[0], *struct.unpack_from('<II', p, 54)
        if not self.is_master and nxt == self.token and self.running != self.token and at != 1 and \
                not (self.pending and self.pending[0] == nxt and self.activation == (nxt, at)):
            rate = struct.unpack_from('<I', p, 38)[0] or self.clock.rate      # that of this beacon
            self.pending, self.activation = (nxt, now + s32(at - st) / rate), (nxt, at)
            self.changed()
        p = p[:62] + bytes(8) + p[70:]          # words 10 and 11: mute state, not a date
    out = _handle(self, src, dst, p, now)
    if len(p) >= 26 and struct.unpack_from('<HHB', p, 6) == (fake_d.S_SYNC, fake_d.S_SYNC, 0x02) and out:
        # Cookie of the request sent back in the reply (the DSPRO numbers its requests).
        out = [(d, f[:14] + p[14:22] + f[22:]) + tuple(r) for d, f, *r in out]
    return out


def st_set_config(self, src, b, now):
    out = _st_set_config(self, src, b, now)
    if self.master is not None and not self.is_master and not struct.unpack_from('<I', out)[0]:
        self.pending = None                    # the date will come from the beacon of the master
    return out


def become_master(self, now, cls, prio, rate):
    taking = not self.is_master
    out = _become_master(self, now, cls, prio, rate)
    if taking:
        # Deliberate difference: the former role says nothing about what runs now. See fw/sg.c.
        self.activated, self.net_token = 0, None
        # Sound back at a date set by us (state 5): the slaves of the former master are muted.
        self.sticky = 2
        cur = self.now_st(now)
        at = u32((cur + fake_d.ACTIVATE_LEAD * self.clock.rate // 48000 + 511) & ~511)
        self.trans, self.unmute = (5, at), now + u32(at - cur) / self.clock.rate
    return out


_st_activate = FakeD.st_activate


def st_activate(self, src, b, now):
    out = _st_activate(self, src, b, now)
    if self.is_master and self.trans[0] == 5 and self.pending:
        self.unmute = self.pending[1]
    return out


def master_tick(self, now):
    out = []
    if self.switch and now >= self.switch:
        self.switch, self.trans = None, (1, 1)
        self.changed()
    if self.trans[0] == 5 and self.pending is None and now >= getattr(self, 'unmute', 0):
        self.trans = (0, 1)
    if now >= self.next_beacon:
        self.next_beacon = max(self.next_beacon + fake_d.BEACON_INTERVAL, now - fake_d.BEACON_INTERVAL)
        sticky = 1 if getattr(self, 'sticky', 0) else 0
        if sticky:
            self.sticky -= 1
        nxt, at = (self.pending[0], self.activation[1]) if self.pending else (0, 1)
        hdr = struct.pack('<HHHHHBBH', 0x0501, 0, 0x0401, fake_d.S_SYNC, fake_d.S_SYNC, 0x01, 0x09, 0) + b'\0' * 8
        body = struct.pack('<12I', self.now_st(now), 0, 0, 0, self.clock.rate, sticky, 0, self.running,
                           nxt, at, self.trans[0], self.trans[1])
        out.append((BCAST, hdr + body, fake_d.SYNC_VLAN))
    return out


FakeD.handle, FakeD.st_set_config, FakeD.become_master, FakeD.master_tick, FakeD.st_activate = \
    handle, st_set_config, become_master, master_tick, st_activate
fake_d.HANDLERS[(fake_d.S_STREAM, 0x1c)] = st_activate
fake_d.HANDLERS[(fake_d.S_STREAM, 0x1e)] = st_set_config

# Deliberate difference from fake_d (github.com/normanalie/OpenStagebox/issues/1): with the IONIC identity, stream.get_caps announces the limits of the
# audio block (4 transmit streams, 4 receive; 8 to 32 samples per packet, as the D), and the reply to set_config gives
# 0x27 to the streams that it will not take. Packet size: per stream, 8, 16 or 32. Same rule as fw/sg_config.c
# (fpp_code, tx_take, rx_accepted), written here independently. Above 50 kHz one receiver comes first (the_receiver), with
# 18 channels at most; the others get what the line and the 4 streams have left (left_over). The stream limits of a test image (fw/sg.h, SG_MAX_TX and SG_MAX_RX) are given through the
# environment, as to the compiled bench.
MAX_TX, MAX_RX = int(os.environ.get('SG_MAX_TX', 4)), int(os.environ.get('SG_MAX_RX', 4))
SIZES, MAX_CH, REFUSED = (8, 16, 32), 16, 0x27


def limited_caps(inputs, outputs):
    b = bytearray(fake_d.build_caps(inputs, outputs))
    struct.pack_into('<2H', b, 8, MAX_TX, MAX_RX)
    return bytes(b)


def the_receiver(cfg):
    """Address of the receiver that comes first above 50 kHz: the server. It sends us a stream marked 0x0020, or our
    streams to it are not marked 0x0380 (host driver); failing that the most channels, then the first listed."""
    best = {}
    for i, t in enumerate(cfg['tx']):
        if t['channels']:
            sends = any(x['src_mac'] == t['dst_mac'] and x['stream_flags'] == 0x20 for x in cfg['rx'])
            old = best.get(t['dst_mac'], (sends, False, 0, -i))
            best[t['dst_mac']] = (sends, old[1] or t['stream_flags'] != 0x380, old[2] + len(t['channels']), old[3])
    return max(best, key=best.get) if best else None


def on_the_line(t):
    """Mb/s that a stream takes at 96 kHz: 72 bytes around the samples, at least 84 in all."""
    return max(84, 72 + 4 * len(t['channels']) * t['fpp']) * 8 * 96000 / t['fpp'] / 1e6


def fits_a_frame(t):
    return len(t['channels']) <= MAX_CH and t['fpp'] in SIZES and 48 + 4 * len(t['channels']) * t['fpp'] <= 1514   # 0 channels: clock stream


def left_over(cfg, first):
    """Streams, and Mb/s of the 96 that audio may take, which the first receiver and the clock streams leave."""
    kept, audio = [], 0
    for t in filter(fits_a_frame, cfg['tx']):
        if not t['channels']:
            kept.append(t)
        elif t['dst_mac'] == first and audio + len(t['channels']) <= 18:
            audio += len(t['channels'])
            kept.append(t)
    return MAX_TX - len(kept), 96 - sum(map(on_the_line, kept))


def limited_set_config(dev, src, b, now):
    r = FakeD.st_set_config(dev, src, b, now)
    if struct.unpack_from('<I', r)[0]:
        return r
    cfg = fake_d.parse_set_config(b)
    res, taken, audio = [], 0, 0
    first = the_receiver(cfg) if dev.clock.rate > 50000 else None
    streams, line = left_over(cfg, first) if first else (0, 0)
    for t in cfg['tx']:
        ok = taken < MAX_TX and fits_a_frame(t)
        if ok and first and t['channels']:
            if t['dst_mac'] == first:
                ok = audio + len(t['channels']) <= 18
                audio += ok * len(t['channels'])
            else:
                ok = streams > 0 and on_the_line(t) <= line + 1e-6
                streams, line = (streams - 1, line - on_the_line(t)) if ok else (streams, line)
        taken += ok
        res.append(0 if ok else REFUSED)
    taken = 0
    for x in cfg['rx']:
        ok = taken < MAX_RX and x['fpp'] in SIZES
        taken += ok
        res.append((0x0b if x['stream_flags'] == fake_d.ROUTED_RX_FLAGS else 0) if ok else REFUSED)
    return r[:16] + struct.pack('<%dH' % len(res), *res)
