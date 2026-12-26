# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The network and the hardware around the unit for scenes.py: a DHCP server, a sender STAGE that is searched, asked and heard, a leader of the
clock, a browser, a controller. Nothing here is a measure of what is right, the other tests are that: it only has to lead the program everywhere."""
import json
import random
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'base/sd16/tests/host'))
import net_bench as nb  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from box import BOX  # noqa: E402

STATUS, MS, ST, CONTROL, MCU, PLL, MB, ADDA, MCU_N, DNA, CHECK = 0x0c, 0x04, 0x08, 0x34, 0x38, 0x48, 0x50, 0x54, 0x5c, 0x64, 0x78
AUD = 0x80
LOOK, SIZE, PEAK = 0x100, 0x200, 0x300                       # places of unit_set() for the audio block
STAGE_IP, STAGE_MAC = bytes([10, 1, 2, 20]), bytes.fromhex('001dc1000042')
CONTROLLER = bytes([10, 1, 2, 9])
MDNS, PTP = bytes([224, 0, 0, 251]), bytes([224, 0, 1, 129])


def group_mac(ip):
    return bytes([1, 0, 0x5e, ip[1] & 127, ip[2], ip[3]])


def name(text):
    return b''.join(bytes([len(p)]) + p.encode() for p in text.split('.')) + b'\0'


class World:
    def __init__(self, units, switch=0, link=1, dhcp=True, seed=0):
        self.units, self.random = units, random.Random(seed)
        self.link, self.dhcp, self.per_ms = link, dhcp, 1 if BOX == 's32' else 2
        self.owed = 0                                        # ms, of an S32: what its last turns took longer than the time that went by
        self.ms, self.position, self.rate = 0, 0, 48000
        self.sent, self.fresh = [], []                       # frames of the unit
        self.ip, self.mac = None, None
        self.channels = {}                                   # what STAGE has: name: (number, text entries)
        self.answers = 1                                     # its result for a request of a flow, None: it is silent
        self.flows, self.heard = {}, [0] * 8                 # what it sends: number of the flow: samples a packet; packets of each
        self.handles, self.busy = 0, 0
        self.leader = None                                   # (sender, preferred, stratum) of a leader that is there
        self.leads = 0                                       # number of its Sync
        self.jitter = 0
        self.speed_b = 6                                     # of port B, as its PHY has it: 1 and 5 are 10 Mbit/s, 2 and 6 100
        for register, value in ((MCU, switch << 14), (MCU_N, 7), (PLL, 48000), (ADDA, 128 << 16), (DNA, 0x12345678), (DNA + 4, 0x80abcdef),
                                (AUD + 12, 200 << 16)):
            units.set(register, value)
        self.turn(0)

    # ---- time
    def turn(self, ms):
        """One turn of the main loop, `ms` later than the last."""
        u = self.units
        if BOX == 's32':                                     # its registers are behind SPI, and a turn lasts as long as it lasts
            ms, self.owed = max(ms, int(self.owed)), max(0, self.owed - max(ms, int(self.owed)))
        self.ms += ms
        now = u.written.get(ST, 48000)
        if now != self.rate:
            self.rate = now
        self.position = self.position + self.rate * ms // 1000 & 0xffffffff
        u.ms = self.ms
        u.set(MS, self.ms), u.set(ST, self.position), u.set(STATUS, self.link | 5 << 16 | self.speed_b << 19)
        if u.written.get(MB) == 1:
            u.set(MB, 0)                                     # the original controller has taken its message
        packets = 0
        for n, samples in self.flows.items():
            self.heard[n] += ms * self.rate // 1000 // (samples or 16) + (1 if ms else 0)
            u.set(LOOK + n, 14900 << 16 | self.heard[n] & 0xffff), u.set(SIZE + n, (samples or 16) * 4)
        packets = sum(self.heard) & 0xffff
        u.set(AUD, packets << 16 | self.ms & 0xffff)
        self.busy = max(0, self.busy - 1)
        self.fresh = u.turn(not self.busy)
        if BOX == 's32':
            self.owed += u.programs[0].last / 16000
        for f in self.fresh:
            self.sent.append(f)
            self.hear(f)
        return self.fresh

    def run(self, ms, step=1):
        """Time goes by. Returns the frames of the unit."""
        first, end = len(self.sent), self.ms + ms
        k = 0
        while self.ms < end:
            k += 1
            self.turn(step if k % self.per_ms == 0 else 0)
            if self.leader and k % (125 * self.per_ms) == 0:
                self.sync()
        return self.sent[first:]

    def give(self, *frames):
        """Frames for the unit, one after the other, each with the turns that it needs. Returns what the unit sends meanwhile."""
        first = len(self.sent)
        for f in frames:
            self.units.frame(f, self.position + self.jitter & 0xffffffff, self.random.randrange(300))
            self.turn(0), self.turn(0), self.turn(0)
        return self.sent[first:]

    # ---- the network
    def hear(self, f):
        if self.mac is None:
            self.mac = nb.US = f[6:12]
        if f[12:14] != b'\x08\0' or f[23] != 17:
            return
        head = 14 + 4 * (f[14] & 15)
        source, port, length = struct.unpack('>HHH', f[head:head + 6])
        d = f[head + 8:head + length]
        if port == 67 and self.dhcp:
            kind, xid, _, _ = nb.dhcp_read(nb.Sent(f))
            extra = bytes([1, 4, 255, 255, 255, 0, 3, 8]) + nb.IP_HOST + nb.IP_HOST
            lease = self.dhcp if self.dhcp is not True else 600
            self.units.frame(nb.udp(67, 68, nb.dhcp_msg(nb.OFFER if kind == nb.DISCOVER else nb.DACK, xid, lease=lease, extra=extra)), 0, 0)
        elif port == 5353 and not d[2] & 0x80:
            self.found(d)
        elif port == 4455:
            self.asked(d)
        elif port == 319 and d[32] == 1 and self.leader:
            self.delay_answer(d)

    def found(self, d):
        """STAGE answers the search for one of its channels or bundles."""
        for label, texts in self.channels.items():
            service = 'bund' if label.isdigit() and len(label) < 2 else 'chan'
            full = name('%s@STAGE._netaudio-%s._udp.local' % (label, service))
            if d[12:12 + len(full)].lower() != full.lower():
                continue
            text = b''.join(bytes([len(t)]) + t.encode() for t in texts)
            srv = struct.pack('>HHH', 0, 0, 4455) + name('stage.local')
            records = b''.join(full + struct.pack('>HHIH', kind, 0x8001, 120, len(x)) + x for kind, x in ((33, srv), (16, text)))
            self.units.frame(self.stage(5353, 5353, struct.pack('>6H', 0, 0x8400, 0, 2, 0, 0) + records, MDNS), 0, 0)

    def stage(self, source, port, d, to=None):
        ip = to or nb.IP_US
        return nb.udp(source, port, d, src=STAGE_IP, dst=ip, mac=group_mac(ip) if to else None, from_mac=STAGE_MAC)

    def asked(self, d):
        version, length, number, op, _ = struct.unpack('>5H', d[:10])
        if self.answers is None:
            return
        handle = d[10:16]
        if op == 0x100:
            slots, to = struct.unpack('>HH', d[22:26])
            more = struct.unpack('>H', d[26 + 2 * slots:28 + 2 * slots])[0]
            flow = struct.unpack('>H', d[to + 2:to + 4])[0] - 14336
            if self.answers & 0x7fff == 1 or self.answers & 0x8000:
                self.flows[flow] = struct.unpack('>H', d[more + 4:more + 6])[0]
            self.handles += 1
            handle = struct.pack('>HI', flow + 1, self.handles)
        elif op == 0x101:
            self.flows.pop(struct.unpack('>H', handle[:2])[0] - 1, None)
        self.units.frame(self.stage(4455, 14592, struct.pack('>5H', version, 16, number, op, self.answers) + handle), 0, 0)

    # ---- the clock
    def message(self, control, number, extra=b'', sender=STAGE_MAC, preferred=0, stratum=100, long=True):
        d = bytearray(124)
        d[1] = d[3] = d[21] = d[29] = 1
        d[4:9], d[22:28], d[30:32], d[32], d[35] = b'_DFLT', sender, struct.pack('>H', number & 0xffff), control, 12
        d[20] = 1 if control < 2 else 2
        d[67], d[77], d[54:60] = stratum, preferred, sender
        d[40:40 + len(extra)] = extra
        port = 319 if control < 2 else 320
        return self.stage(port, port, bytes(d if long else d[:60]), PTP)

    def time(self, ahead=0):
        """The time of the leader at the position of now, in seconds and ns."""
        date = 5000 * self.rate + self.position + ahead
        return struct.pack('>II', date // self.rate & 0xffffffff, date % self.rate * 10 ** 9 // self.rate)

    def sync(self):
        sender, preferred, stratum = self.leader
        self.leads += 1
        who = dict(sender=sender, preferred=preferred, stratum=stratum)
        self.give(self.message(0, self.leads, self.time(), **who),
                  self.message(2, 0, struct.pack('>HH', 0, self.leads & 0xffff) + self.time(), long=False, **who))

    def delay_answer(self, d):
        sender = self.leader[0]
        self.units.frame(self.message(3, 0, self.time() + bytes(2) + d[22:28] + struct.pack('>HH', 1, struct.unpack('>H', d[30:32])[0]), sender=sender, long=False), 0, 0)

    # ---- a controller
    def ask(self, code, content=b'', port=4440, version=0x2809, number=0x1234):
        return self.give(nb.udp(50000, port, struct.pack('>5H', version, 10 + len(content), number, code, 0) + content))

    def tell(self, kind, content=b''):
        head = struct.pack('>4H', 0xffff, 32 + len(content), 1, 0) + bytes(8) + b'Audinate' + struct.pack('>HHI', 0x073e, kind, 0x64)
        return self.give(nb.udp(50000, 8700, head + content))

    def look(self, *questions):
        q = b''.join(name(n) + struct.pack('>HH', kind, 1) for n, kind in questions)
        return self.give(nb.udp(5353, 5353, struct.pack('>6H', 0, 0, len(questions), 0, 0, 0) + q, dst=MDNS, mac=group_mac(MDNS)))

    def patch(self, *pairs):
        texts, items = b'', b''
        for out, channel, unit in pairs:
            at = 12 + 6 * len(pairs) + len(texts)
            items += struct.pack('>3H', out, at, at + len(channel) + 1)
            texts += channel.encode() + b'\0' + unit.encode() + b'\0'
        return self.ask(0x3010, bytes([len(pairs), len(pairs)]) + items + texts)

    def labels(self, code, size, *pairs):
        items, texts, at = b'', b'', 12 + size * len(pairs)
        for channel, text in pairs:
            items += (b'\0\0' if size == 6 else b'') + struct.pack('>HH', channel, at + len(texts))
            texts += text.encode('latin1') + b'\0'
        return self.ask(code, bytes([len(pairs), len(pairs)]) + items + texts)

    def wants(self, channels, port=14337, samples=16, ip=CONTROLLER, rate=None, op=0x100):
        """A request of a receiver for a flow of our inputs."""
        more = 28 + 2 * len(channels)
        d = struct.pack('>HIIHHH', more + 20, rate or self.rate, 24, 1, len(channels), more + 28) + struct.pack('>%dH' % len(channels), *channels)
        d += struct.pack('>HHHHH', more, 0x0a00, 2, samples, more + 24) + bytes(12) + b'amp\0a1\0\0' + struct.pack('>HH', 0x0802, port) + ip
        return self.ask(op, d, 4455, 0x1102)

    def group(self, number, channels):
        at = 16
        r = struct.pack('>HHIIHH', number, 2, 0, 0, 0, len(channels)) + struct.pack('>%dH' % len(channels), *channels)
        return self.ask(0x2201, struct.pack('>BBHH', 1, 1, at, 0) + r + struct.pack('>HH', 44, 0) + bytes(20))

    # ---- a browser: what nb.Client wants
    def rx(self, frame):
        return self.tcp(self.give(frame) + self.run(3))

    def tick(self, ms=0, link=1, port=0):
        return self.tcp(self.run(max(1, ms), 5 if ms > 50 else 1))

    @staticmethod
    def tcp(frames):
        return [nb.Sent(f) for f in frames if f[12:14] == b'\x08\0' and f[23] == 6]

    def web(self, line, port, body=b''):
        c = nb.Client(self, port, isn=port * 77777 & 0xffffffff)
        raw = c.run(line + b' HTTP/1.1\r\nHost: 192.0.2.3\r\nAccept: */*\r\n\r\n' + body)
        c.close()
        if hasattr(self.units, 'answers'):
            head, _, said = raw.partition(b'\r\n\r\n')
            self.units.answers.append((head[:12], json.loads(said)) if said[:1] == b'{' else (head[:12], None))
        return raw


def unzipped(raw):
    head, _, body = raw.partition(b'\r\n\r\n')
    return b'\n'.join(sorted(l for l in head.split(b'\r\n') if not l.lower().startswith(b'content-length'))), zlib.decompress(body, 47)
