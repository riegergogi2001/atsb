#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The finished program of the unit with a network on each port (docs/redundancy.md): cables that go and come back while audio runs both ways and 48 V is on, both cables in one
network, and anything at all on both ports. It runs in same/unit.c, which has the processor and the registers but no gateware: that both copies of the audio meet is the matter of
sim/test_audio_rx.py.

usage: test_two_ports.py <library made of same/unit.c> <folder of the build> [seeds]

What must never happen is looked at in every turn: Two.look()."""
import contextlib
import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent / 'same'))
import compare  # noqa: E402
import world  # noqa: E402
from box import INPUTS, NAME, OUTPUTS  # noqa: E402
from scenes import FORM  # noqa: E402
sys.path.insert(0, str(Path(__file__).parent))
from box import BOX, GATE_INPUTS, GATE_OUTPUTS, INPUTS, NAME  # noqa: E402
from world import AUD, CONTROLLER, MDNS, STAGE_IP, STAGE_MAC, World, group_mac, name, nb  # noqa: E402

PORT, TX, MAILBOX, FROM_B, COUNT_B = 0x4C, 0x18, 0x80030000, 0x400, AUD + 28
AUD_CTL, RX_FLOW, RX_FLOW_B, TX_FLOW, OUTPUT, LEVEL = AUD, AUD + 28, AUD + 44, AUD + 32, AUD + 24, AUD + 27 * 4
STAGE_B, MAC_B = bytes([172, 31, 9, 20]), bytes.fromhex('001dc1000043')
HEARTBEAT, INFO = bytes([224, 0, 0, 233]), bytes([224, 0, 0, 231])


def checksum_right(f):
    return nb.csum(f[14:14 + 4 * (f[14] & 15)]) == 0


class Two(World):
    """The world with a second network. STAGE is in both, and is a sender with two networks."""

    def __init__(self, units, server_b=False, **k):
        self.server_b = server_b
        self.side, self.frames, self.own, self.same_net = 0, [[], []], 0, False
        self.targets, self.count_b, self.stage_cable, self.leaders = {}, [0] * 8, [1, 1], [1, 1]
        self.controls, self.messages, self.flow_writes, self.levels, self.mutes = [], [], [], {}, []
        self.requests, self.refuse, self.late = [], 0, 0     # (network, targets) of each request for a flow; so many are refused; the first audio comes so many ms after the answer
        self.waiting = {}                                    # flows whose first audio is still to come: when, samples a packet
        self.ours = [None, None]                             # address of the unit on each network
        self.there = [0, 0]                                  # when the cable of each port was last seen in
        super().__init__(units, **k)

    # ---- time
    def turn(self, ms):
        u = self.units
        if BOX == 's32':
            ms = max(ms, int(self.owed))                     # as World.turn() makes it
        for n in [n for n, (when, _) in self.waiting.items() if self.ms >= when]:
            self.flows[n] = self.waiting.pop(n)[1]
        for n in list(self.flows):                           # what STAGE sends on each network arrives as long as both cables are in
            to = self.targets.get(n, (1, 0))
            arrives = [to[s] and self.link >> s & 1 and self.stage_cable[s] for s in (0, 1)]
            packets = ms * self.rate // 1000 // (self.flows[n] or 16) + (1 if ms else 0)
            if not arrives[0]:
                self.heard[n] -= packets                     # World.turn() counts them for A
            if arrives[1]:
                self.count_b[n] += packets
            u.set(world.LOOK + 8 + n, 14900 << 16 | self.count_b[n] & 0xFFFF), u.set(world.SIZE + 8 + n, (self.flows[n] or 16) * 4)
            u.set(FROM_B + n, int.from_bytes(STAGE_B, 'little'))
        for side in (0, 1):
            if self.link >> side & 1:
                self.there[side] = self.ms + ms
        u.set(COUNT_B, sum(self.count_b) & 0xFFFF)
        u.set(PORT, self.own << 8)
        super().turn(ms)
        self.look()
        return self.fresh

    def look(self):
        """What must hold in every turn."""
        for address, value, frame in self.units.wrote:
            if frame is not None:
                side = value >> 16 & 1
                self.frames[side].append((self.ms, frame))
                assert self.link >> side & 1 or self.ms - self.there[side] <= 1100, 'a frame for a port without a cable'      # net.c looks at the link each half second
                if self.mac:
                    assert frame[6:12] == (self.mac if side == 0 else self.mac[:2] + bytes([self.mac[2] ^ 3]) + self.mac[3:]), 'the address of the other port'
                if frame[12:14] == b'\x08\0':
                    assert checksum_right(frame)
                    source = frame[26:30]
                    if any(source):
                        assert source != self.ours[side ^ 1], 'sent through the wrong port'
                        self.ours[side] = source
                if self.same_net and side == 0:
                    self.own = self.own + 1 & 255            # it comes in at the other port
            elif address & ~0xFF == 0 and address == AUD_CTL:
                self.controls.append((self.ms, value))
            elif address == MAILBOX + 8:
                self.messages.append(value)
            elif address in (RX_FLOW, RX_FLOW_B, TX_FLOW, OUTPUT):
                self.flow_writes.append((self.ms, address, value))
            elif address == LEVEL and value >> 16 >= GATE_INPUTS:
                self.levels[(value >> 16) - GATE_INPUTS] = value & 0xffff
                if not value & 0xffff:
                    self.mutes.append(self.ms)

    def quiet(self):
        """Forgets what was written until now."""
        self.controls, self.flow_writes, self.mutes, self.frames = [], [], [], [[], []]

    # ---- frames
    def give(self, *frames):
        first = len(self.sent)
        for f in frames:
            if self.link >> self.side & 1:
                self.units.frame(f, self.position + self.jitter & 0xffffffff, self.random.randrange(300), self.side)
            self.turn(0), self.turn(0), self.turn(0)
        return self.sent[first:]

    def stage_frame(self, side, source, port, d, to=None):
        ip = to or self.ours[side] or nb.IP_US
        mac = group_mac(ip) if to else self.unit_mac(side)
        return nb.udp(source, port, d, src=(STAGE_IP, STAGE_B)[side], dst=ip, mac=mac, from_mac=(STAGE_MAC, MAC_B)[side])

    def unit_mac(self, side):
        return self.mac[:2] + bytes([self.mac[2] ^ (3 * side)]) + self.mac[3:]

    def reply(self, side, *a, **k):
        if self.link >> side & 1 and self.stage_cable[side]:
            self.units.frame(self.stage_frame(side, *a, **k), self.position, 0, side)

    def hear(self, f):
        """What STAGE and the servers do about a frame of the unit."""
        side = self.units.wrote[-1][1] >> 16 & 1 if self.units.wrote and self.units.wrote[-1][0] == TX else next(v >> 16 & 1 for a, v, x in self.units.wrote if x is f)
        if side == 0:
            super().hear(f) if f[12:14] != b'\x08\0' or f[23] != 17 or f[36:38] == b'\0\x43' else self.datagram(0, f)
            return
        if f[12:14] == b'\x08\x06' and f[20:22] == b'\0\1' and f[38:42] in (STAGE_B, CONTROLLER_B) and any(f[28:32]) and self.stage_cable[1]:
            mac = MAC_B if f[38:42] == STAGE_B else CONTROLLER_MAC
            self.units.frame(nb.arp(2, mac, f[38:42], self.unit_mac(1), f[28:32], mac=self.unit_mac(1)), 0, 0, 1)
        if f[12:14] == b'\x08\0' and f[23] == 17 and any(f[26:30]):
            self.datagram(1, f)
        if self.server_b and f[23] == 17 and f[36:38] == b'\0\x43':
            d = nb.dhcp_msg(nb.OFFER if f[284] == nb.DISCOVER else nb.DACK, f[46:50], yiaddr=LEASE_B, server=CONTROLLER_B, extra=bytes([1, 4, 255, 255, 0, 0]), chaddr=self.unit_mac(1))
            self.units.frame(nb.udp(67, 68, d, src=CONTROLLER_B, dst=LEASE_B, mac=self.unit_mac(1), from_mac=CONTROLLER_MAC), 0, 0, 1)

    def datagram(self, side, f):
        source, port, length = struct.unpack('>HHH', f[34:40])
        d = f[42:34 + length]
        if port == 5353 and not d[2] & 0x80:
            self.find(side, d)
        elif port == 4455 and f[30:34] == (STAGE_IP, STAGE_B)[side]:
            self.request(side, d)
        elif port == 319 and d[32] == 1 and self.leader and self.leaders[side]:
            sender = self.leader[0]
            answer = self.time() + bytes(2) + d[22:30] + d[30:32]
            self.give_on(side, self.clock_frame(side, self.message(3, 0, answer, sender=sender, long=False)))

    def find(self, side, d):
        for label, texts in self.channels.items():
            full = name(label + '@' + 'STAGE._netaudio-chan._udp.local')
            if d[12:12 + len(full)].lower() == full.lower():
                text = b''.join(bytes([len(t)]) + t.encode() for t in texts)
                srv = struct.pack('>HHH', 0, 0, 4455) + name('stage.local')
                records = b''.join(full + struct.pack('>HHIH', kind, 0x8001, 120, len(x)) + x for kind, x in ((33, srv), (16, text)))
                self.reply(side, 5353, 5353, struct.pack('>6H', 0, 0x8400, 0, 2, 0, 0) + records, to=MDNS)

    def request(self, side, d):
        version, _, number, op, _ = struct.unpack('>5H', d[:10])
        handle = d[10:16]
        if op == 0x100:
            nets, slots = struct.unpack('>HH', d[20:24])
            self.requests.append((side, nets))
            if self.refuse:
                self.refuse -= 1
                self.reply(side, 4455, 14592, struct.pack('>5H', version, 10, number, op, 0x0315))
                return
            offsets = struct.unpack('>%dH' % nets, d[24:24 + 2 * nets])
            more = struct.unpack('>H', d[24 + 2 * nets + 2 * slots:26 + 2 * nets + 2 * slots])[0]
            ports = [struct.unpack('>H', d[o + 2:o + 4])[0] for o in offsets]
            flow = ports[0] - 14336
            self.flows[flow] = struct.unpack('>H', d[more + 4:more + 6])[0]
            self.targets[flow] = (1, 1) if nets == 2 else (side == 0, side == 1)
            if self.late:
                self.waiting[flow], self.late = (self.ms + self.late, self.flows.pop(flow)), 0
            handle = struct.pack('>HI', flow + 1, 77)
        elif op == 0x101:
            self.flows.pop(struct.unpack('>H', handle[:2])[0] - 1, None)
        self.reply(side, 4455, 14592, struct.pack('>5H', version, 16, number, op, 1) + handle)

    # ---- the clock: a leader with a cable in each network
    def clock_frame(self, side, f):
        return f if side == 0 else self.stage_frame(1, *struct.unpack('>HH', f[34:38]), f[42:14 + struct.unpack('>H', f[16:18])[0]], to=world.PTP)

    def give_on(self, side, *frames):
        before, self.side = self.side, side
        self.give(*frames)
        self.side = before

    def sync(self):
        sender, preferred, stratum = self.leader
        self.leads += 1
        who = dict(sender=sender, preferred=preferred, stratum=stratum)
        for side in (0, 1):
            if self.leaders[side]:
                self.give_on(side, self.clock_frame(side, self.message(0, self.leads, self.time(), **who)),
                             self.clock_frame(side, self.message(2, 0, struct.pack('>HH', 0, self.leads & 0xffff) + self.time(), long=False, **who)))

    # ---- a receiver of ours with two networks
    def wants_ours(self, side):
        """Its request for inputs 1 to 4, which a real one repeats every half minute, over the network that it has."""
        d = two_targets([1, 2, 3, 4], 16, 14337)
        frame = nb.udp(50000, 4455, struct.pack('>5H', 0x1102, 10 + len(d), 7, 0x100, 0) + d, src=(CONTROLLER, CONTROLLER_B)[side], dst=self.ours[side], mac=self.unit_mac(side),
                       from_mac=(nb.HOST, CONTROLLER_MAC)[side])
        self.give_on(side, frame)

    def wait(self, ms, step):
        for _ in range(0, ms, 30000):
            self.wants_ours(0 if self.link & 1 else 1)
            self.run(min(ms, 30000), step)

    # ---- questions
    def state(self, port, what=b'/s'):
        raw = self.web(b'GET ' + what, port)
        return json.loads(raw.partition(b'\r\n\r\n')[2])


CONTROLLER_B, CONTROLLER_MAC = bytes([172, 31, 9, 9]), bytes.fromhex('0a0000000002')
OWN_CHOICE, LEASE_B = bytes([169, 254, 57, 199]), bytes([172, 31, 9, 50])     # of the unit: on A without a server, on B with one


def two_targets(channels, samples, port):
    more = 30 + 2 * len(channels)
    d = struct.pack('>HIIHHHH', more + 20, 48000, 24, 2, len(channels), more + 28, more + 36) + struct.pack('>%dH' % len(channels), *channels)
    d += struct.pack('>HHHHH', more, 0x0a00, 2, samples, more + 24) + bytes(12) + b'amp\0a1\0\0'
    return d + struct.pack('>HH', 0x0802, port) + CONTROLLER + struct.pack('>HH', 0x0802, port) + CONTROLLER_B


def started(build, seed=0, link=3, **k):
    w = Two(compare.Units(build), seed=seed, link=1, **k)
    w.run(3000, 5)
    w.link = link
    w.run(20000, 5)
    return w


def kinds(frames):
    """What there is among frames: 'arp', 'dhcp' or a port."""
    return {'arp' if f[12:14] == b'\x08\x06' else f[23] if f[23] != 17 else 'dhcp' if f[36:38] == b'\0\x43' else struct.unpack('>H', f[36:38])[0] for _, f in frames}


def speaks_of_two(w):
    """Something that has left through A since quiet() says that the unit has two networks: the records of the channels, or that of the interfaces."""
    return any(b'nred=1' in f or f[36:38] == b'\x21\xfe' and f[68:70] == b'\0\x11' and len(f) > 42 + 96 for _, f in w.frames[0])


def with_audio(build, **k):
    """Follows the clock of STAGE, plays an output from it, sends a flow to a receiver with two networks, 48 V on input 3."""
    w = started(build, **k)
    assert w.state(41000)['nets'] == [2, 2] and w.ours[1][:2] == bytes([172, 31]), 'both in use'
    assert {5353, 8702, 8708} <= kinds(w.frames[1]), 'found over B too'
    w.leader = STAGE_MAC, 0, 100
    w.run(45000)
    w.channels['01'] = FORM[:-1] + ['nred=1', 'at2']
    w.patch((1, '01', 'STAGE'))
    w.run(4000)
    w.wants_ours(0)
    w.run(1500)
    w.web(b'PUT /48v/3/on?confirm=yes', 41001)
    w.run(1500)
    s, e = w.state(41002), w.state(41003, b'/e')
    assert (s['clock'], s['ways'][0], s['state'][0], s['p48'][2]) == (1, 3, 3, 1) and e['ways'][0] == 3 and e['slots'][0] == 4, (s, e)
    assert w.messages[-1] >> 16 & 0x80, 'the message to the preamps has 48 V on input 3'
    assert speaks_of_two(w), 'others are told of both networks'
    assert len(w.levels) == GATE_OUTPUTS and all(w.levels.values()), 'the outputs are open'
    return w


def test_cables(build):
    """Each cable out for 0.3 s, 5 s and 3 minutes, and back: ours, and that of the other unit. The audio is never closed, no flow ends, 48 V stays, the lock too."""
    w = with_audio(build)
    for whose in ('ours', 'his'):
        for side in (0, 1):
            for away in (300, 5000, 180000):
                w.quiet()
                messages, first = len(w.messages), w.ms
                if whose == 'ours':
                    w.link &= ~(1 << side)
                else:
                    w.stage_cable[side], w.leaders[side] = 0, 0
                w.wait(away, 1 if away < 10000 else 5)
                if whose == 'ours':
                    w.link |= 1 << side
                else:
                    w.stage_cable[side], w.leaders[side] = 1, 1
                w.wait(25000, 2)
                what = '%s, %s out for %d ms' % (whose, 'AB'[side], away)
                assert all(v & 3 == 3 for _, v in w.controls), (what, 'the audio was closed', w.controls)
                assert not w.mutes, (what, 'the outputs were muted', w.mutes[0], first)
                assert len(w.messages) == messages, (what, 'a message to the preamps')
                ended = [x for x in w.flow_writes if (x[1] in (RX_FLOW, RX_FLOW_B, TX_FLOW) and not x[2] & (0xF0000 if x[1] != TX_FLOW else 15)) or x[1] == OUTPUT]
                assert not ended, (what, 'a flow has ended', ended[0], first)
                s, e = w.state(42000 + first % 9000), w.state(52000 + first % 9000, b'/e')
                assert (s['clock'], s['nets'], s['ways'][0], s['state'][0], s['p48'][2], e['ways'][0]) == (1, [2, 2], 3, 3, 1, 3), (what, s, e)
    program = w.units.programs[0]
    print('two ports: %d s with a cable out or in, audio never closed, no flow ended, 48 V on; longest turn %d us, stack %d' % (
        w.ms // 1000, program.longest // 16, program.library.unit_deepest(program.unit)))


@contextlib.contextmanager
def reached_at(ip, mac):
    """net_bench.py speaks to the unit at this address."""
    own, own_mac, makers = nb.IP_US, nb.US, (nb.tcp, nb.udp, nb.ip)
    saved = [f.__defaults__ for f in makers]
    try:
        nb.IP_US, nb.US = ip, mac
        for f in makers:
            f.__defaults__ = tuple(ip if x == own else x for x in f.__defaults__)
        yield
    finally:
        nb.IP_US, nb.US = own, own_mac
        for f, defaults in zip(makers, saved):
            f.__defaults__ = defaults


def plays_on_both(w, what, port):
    """Output 1 comes over both networks, and a cable of A pulled for 10 s is not heard."""
    s = w.state(port)
    assert (s['nets'], s['ways'][0], s['state'][0], s['clock']) == ([2, 2], 3, 3, 1) and all(w.levels.values()), (what, s, w.requests)
    w.quiet()
    w.link = 2
    w.run(10000, 2)
    w.link = 3
    w.run(5000, 2)
    ended = [x for x in w.flow_writes if x[1] == OUTPUT]
    assert not w.mutes and not ended and all(v & 3 == 3 for _, v in w.controls), (what, 'a gap', w.mutes, ended, w.controls)


def found_again(build, server_a, server_b, port):
    """Both cables out, one of them back later than the other, a restart by a controller."""
    w = with_audio(build, dhcp=server_a, server_b=server_b)
    for what, links in (('both out', ((0, 3000), (3, 30000))), ('B back 20 s after A', ((0, 3000), (1, 20000), (3, 30000))), ('a restart', None)):
        w.requests.clear()
        if links:
            for w.link, ms in links:
                w.run(ms, 2)
        else:
            w.tell(0x90, struct.pack('>HH', 1, 0))
            w.run(33000, 2)
        port += 1
        plays_on_both(w, (what, 'server on A, B:', server_a, server_b), port)
    return port


def test_from_the_start(build):
    """When everything has to be found again, whichever network has an address first, the output comes over both again by itself. So does one that A alone brought, because its
    sender had refused once or was slow: after a while, without a gap and without anybody patching, and after a restart."""
    port = 47000
    for server_a, server_b in ((True, False), (True, True), (False, False), (False, True)):
        with reached_at(nb.IP_US if server_a else OWN_CHOICE, nb.US):
            port = found_again(build, server_a, server_b, port)
    for what in ('refuse', 'late'):
        w = with_audio(build)
        w.patch((1, '', ''))
        w.run(2000)
        w.requests.clear()
        setattr(w, what, 1 if what == 'refuse' else 4000)
        w.patch((1, '01', 'STAGE'))
        w.run(8000, 2)
        assert w.requests == [(0, 2), (0, 1)] and w.state(47100)['ways'][0] == 1, 'the contract: at once over A alone'
        w.quiet()
        w.run(26000 if what == 'late' else 62000, 2)
        assert w.requests == [(0, 2), (0, 1), (0, 2)] and not w.mutes, (what, w.requests, w.mutes)
        plays_on_both(w, (what, 'and nothing done'), 47102)
        w.tell(0x90, struct.pack('>HH', 1, 0))
        w.run(33000, 2)
        plays_on_both(w, (what, 'then a restart'), 47101)
    print('two ports: found again over both networks after both cables were out, after a restart, after a sender that refused or was slow')


def test_page_without_a(build):
    """A pulled: 48 V is still switched off, over B, and the message goes out."""
    w = with_audio(build)
    w.link = 2
    w.run(3000)
    w.side = 1
    with reached_at(w.ours[1], w.unit_mac(1)):
        s, d = w.state(43000), w.state(43001, b'/d')
        assert (s['nets'][0], s['p48'][2], d['port'], d['ipb']) == (0, 1, 1, list(w.ours[1])), (s, d)
        assert w.web(b'PUT /48v/4/on', 43002)[9:12] == b'428'
        w.web(b'PUT /48v/3/off', 43003)
        w.run(500)
        assert not w.messages[-1] & 0x80808080, 'the preamps are told'
    print('two ports: page and 48 V over B while A is out')


def test_one_network(build):
    """Both cables in one switch: within 2 s nothing leaves B but ARP and DHCP, the page says so, and A does not notice; apart again it comes back by itself."""
    w = with_audio(build)
    w.quiet()
    w.same_net = True
    w.run(2000)
    w.quiet()
    w.wait(60000, 2)
    assert kinds(w.frames[1]) <= {'arp', 'dhcp'}, kinds(w.frames[1])
    assert not w.controls and w.state(44000)['nets'] == [2, 4]
    assert not w.units.written[AUD_CTL] & 4 and w.units.written[AUD_CTL] & 3 == 3
    w.same_net = False
    w.run(12500, 2)
    s = w.state(44001)
    assert s['nets'] == [2, 2] and w.units.written[AUD_CTL] & 7 == 7 and s['clock'] == 1, s
    # B pulled and put back into its own network: what was once heard is no reason to doubt it now.
    for port in range(44010, 44013):
        w.link = 1
        w.run(3000, 2)
        w.link = 3
        for k in range(16):
            w.run(1000, 2)
            assert w.state(port + 10 * k)['nets'][1] != 4, (k, 'the same network, and nothing of ours was heard there')
        assert w.state(port + 200)['nets'] == [2, 2]
    # From the start: B never says a word but these.
    w = Two(compare.Units(build), link=3)
    w.same_net = True
    w.run(60000, 5)
    assert kinds(w.frames[1]) <= {'arp', 'dhcp'} and w.state(44002)['nets'] == [2, 4]
    # A switch whose port of B passes nothing on for the first 30 s: B is used meanwhile, with nobody there, and nobody is told of a second network.
    w = Two(compare.Units(build), link=3)
    w.run(30000, 5)
    assert w.state(44003)['nets'] == [2, 2]
    w.same_net = True
    w.run(60000, 5)
    assert w.state(44004)['nets'] == [2, 4] and not speaks_of_two(w)
    print('two ports: both cables in one network, B silent')


def test_cable_again(build):
    """The cable of B out while its address is still looked for: the next time everything begins anew, and takes no longer."""
    w = started(build, link=1)
    for link, ms in ((3, 6000), (1, 40000), (3, 16000)):
        w.quiet()
        w.link = link
        w.run(ms, 5)
    assert w.state(45000)['nets'] == [2, 2], w.state(45001)
    print('two ports: the cable of B in, out and in again')


def test_slow_port(build):
    """A port of B at 10 Mbit/s, which the gateware does not speak: as without a cable."""
    for speed in (1, 5):
        w = Two(compare.Units(build), link=1)
        w.speed_b = speed
        w.run(3000, 5)
        w.link = 3
        w.run(30000, 5)
        assert w.state(45100)['nets'] == [2, 0] and not w.frames[1] and not speaks_of_two(w)
        w.speed_b = 6
        w.run(20000, 5)
        assert w.state(45101)['nets'] == [2, 2]
    print('two ports: B at 10 Mbit/s is not used')


def test_only_b(build):
    """A cable in B alone: found, reached, and sends; then one in A."""
    w = Two(compare.Units(build), link=2)
    w.run(30000, 5)
    frames = [f for _, f in w.frames[1]]
    assert not w.frames[0] and {5353, 8702, 8708, 319} <= kinds(w.frames[1]), kinds(w.frames[1])
    assert w.units.written[AUD_CTL] & 7 == 7, 'leads there, and may send'
    assert frames[-1][26:28] == bytes([172, 31])
    print('two ports: with a cable in B alone')


def interfaces(w):
    """The record 0x0011 that the unit sends now: how each address was found, address, mask, router, speed of each network."""
    w.run(1000)
    first = len(w.sent)
    w.tell(0x13, bytes(8))
    w.run(300)
    d = next(f[42:] for f in w.sent[first:] if f[36:38] == b'\x21\xfe' and f[68:70] == b'\0\x11')
    return [(d[41 + 28 * k], d[48 + 28 * k:52 + 28 * k], d[52 + 28 * k:56 + 28 * k], d[60 + 28 * k:64 + 28 * k], int.from_bytes(d[36 + 28 * k:40 + 28 * k], 'big')) for k in range(2)]


def test_address_of_b(build):
    """A controller fixes the address of port B: used there at once and after the cable was out, said in the record, A not touched, no gap. Then automatic again."""
    w = with_audio(build)
    a, (_, own, mask, router, speed) = interfaces(w)
    assert (own, mask, router, speed, a[4]) == (w.ours[1], bytes([255, 255, 0, 0]), bytes(4), 100, 100), (own, mask, router, speed)
    order = lambda net, mode, ip=bytes(4), mask=bytes(4), router=bytes(4): w.tell(0x13, struct.pack('>2I2H', 0, 0, net, mode) + ip + mask + bytes(4) + router + bytes(8))
    wide, fixed, gate = bytes([255, 255, 0, 0]), bytes([172, 31, 60, 7]), bytes([172, 31, 0, 1])
    order(1, 2, a[1], a[2]), order(2, 2, fixed, wide), order(1, 2, fixed, bytes([255, 0, 255, 0]))
    assert interfaces(w)[1][1] == own, 'the address of A, a third network, a mask with a hole'
    w.quiet()
    order(1, 2, fixed, wide, gate)
    w.wait(20000, 2)
    assert interfaces(w) == [a, (3, fixed, wide, gate, 100)] and w.ours[1] == fixed, interfaces(w)
    for link, ms in ((1, 5000), (3, 25000)):
        w.link = link
        w.wait(ms, 2)
    assert w.state(48000)['nets'] == [2, 2] and w.state(48010)['ways'][0] == 3 and interfaces(w)[1][:2] == (3, fixed)
    assert not w.mutes and all(v & 3 == 3 for _, v in w.controls), 'A plays on'
    order(1, 0)
    w.wait(40000, 2)
    assert interfaces(w) == [a, (0, own, mask, router, 100)] and w.state(48020)['nets'] == [2, 2], interfaces(w)
    print('two ports: a fixed address for B, and automatic again, while A plays')


def test_traffic(build):
    """The second record of the heartbeat: what the audio takes on each port, bytes a second out and in, and its damaged packets. A flow of 4 channels each way, 16 samples a packet, 48 kHz."""
    w = with_audio(build)
    line = (75 + 3 * 4 * 16) * 3000
    w.units.set(AUD + 4, 7 << 16 | 5)
    for link, a, b in ((3, line, line), (1, line, 0)):
        w.link = link
        w.run(5000, 2)
        beat = [f[42:] for _, f in w.frames[0] if f[36:38] == b'\x22\x04'][-1]
        assert beat[48:52] == b'\0\x34\x80\0' and beat[60:68] == b'\0\x10\0\0\0\2\0\x10' and beat[100:104] == bytes((0, 24 + INPUTS + OUTPUTS, 0x80, 2)), beat[48:104].hex()
        assert struct.unpack('>8I', beat[68:100]) == (a, a, 0, 5, b, b, 0, 7), struct.unpack('>8I', beat[68:100])
    print('two ports: the traffic of each port in the heartbeat')


def test_rate_after_a_refusal(build):
    """A receiver at 96 kHz asks while the unit is at 48: refused with 0x0301. When the rate has changed everything that others have read of the old one is said anew, on both networks: the
    channels with their rate three times, the records of the rate and of the properties. The same request is right then. Whether a real receiver asks again by itself is not known."""
    w = started(build)
    first = len(w.sent)
    w.wants([1, 2, 0, 0], rate=96000)
    result = lambda: next(struct.unpack('>H', f[50:52])[0] for f in w.sent[first:] if f[34:36] == b'\x11\x67' and f[48:50] == b'\x01\0')
    assert result() == 0x0301 and w.state(49000, b'/e')['slots'] == [0] * 8
    w.quiet()
    w.tell(0x81, struct.pack('>II', 1, 96000))
    w.run(6000)
    for side in (0, 1):
        said = [f[42:] for _, f in w.frames[side] if f[36:38] == b'\x14\xe9' and f[44] & 0x80]
        for ch in range(1, INPUTS + 1):
            assert sum(b'%02d@%s' % (ch, NAME.encode()) in d and b'rate=96000' in d for d in said) >= 3, (side, ch)
        assert not any(b'rate=48000' in d for d in said), 'the old rate'
        records = [f[42:] for _, f in w.frames[side] if f[36:38] == b'\x21\xfe']
        assert any(d[26:28] == b'\0\x80' and d[36:44] == struct.pack('>II', 96000, 96000) for d in records)
        assert any(d[26:28] == b'\x01\x06' for d in records), 'the properties, which have the rate too'
    first = len(w.sent)
    w.wants([1, 2, 0, 0], rate=96000)
    assert result() == 1 and w.state(49010, b'/e')['slots'][0] == 4
    print('two ports: asked at the wrong rate, refused, and everything said anew when the rate is right')


def test_anything(build, seeds):
    """Random datagrams and cables on both ports for a while. The unit goes on, every frame of it is right, and nothing of that reaches gain or 48 V."""
    for seed in range(seeds):
        w = with_audio(build)
        r = w.random
        r.seed(seed)
        told = len(w.messages)
        ports = (319, 320, 4440, 4455, 5353, 8700, 8800, 14592, 14848, 68)
        kept = [two_targets([1, 2], 16, 14340), struct.pack('>HIIHHH', 0, 48000, 24, 1, 2, 60) + bytes(60)]
        for _ in range(4000):
            side = r.randrange(2)
            port = r.choice(ports)
            if port in (4440, 4455, 8800) and r.random() < 0.9:
                body = bytearray(r.choice(kept)) if r.random() < 0.7 else bytearray(r.randrange(256) for _ in range(r.randrange(80)))
                for _ in range(r.randrange(4)):
                    if body:
                        body[r.randrange(len(body))] = r.choice((0, 1, 2, 255, r.randrange(256)))
                code = r.choice((0x100, 0x101, 0x102, 0x1000, 0x1001, 0x1100, 0x1101, 0x2000, 0x2013, 0x2201, 0x2202, 0x3000, 0x3010, 0x3200))
                d = struct.pack('>5H', r.choice((0x1102, 0x2809)), 10 + len(body), r.randrange(65536), code, 0) + bytes(body)
            elif port in (319, 320):
                f = w.message(r.randrange(5), r.randrange(65536), w.time(), sender=r.choice((STAGE_MAC, w.mac or STAGE_MAC, bytes(6))), preferred=r.randrange(2), stratum=r.randrange(256))
                d = bytearray(f[42:])
                d[r.randrange(len(d))] = r.randrange(256)
                d = bytes(d)
            elif port == 8700:
                body = bytes(r.choice((0, 0, 1, 2, r.randrange(256))) for _ in range(r.choice((4, 8, 36))))
                d = struct.pack('>4H', 0xffff, 32 + len(body), 1, 0) + bytes(8) + b'Audinate' + struct.pack('>HHI', 0x073e, r.choice((0x13, 0x21, 0x61, 0x77, 0x81, 0x90, 0x63)), 0x64) + body
            else:
                d = bytes(r.randrange(256) for _ in range(r.randrange(200)))
            group = r.random() < 0.3 or port in (319, 320, 5353)
            to = {319: world.PTP, 320: world.PTP, 5353: MDNS}.get(port, INFO) if group else w.ours[side] or nb.IP_US
            f = nb.udp(r.choice((5000, port)), port, d, src=(CONTROLLER, CONTROLLER_B)[side], dst=to, mac=group_mac(to) if group else w.unit_mac(side), from_mac=CONTROLLER_MAC)
            w.give_on(side, f)
            if r.random() < 0.05:
                w.run(r.choice((1, 20, 300)), 1)
            if r.random() < 0.004:
                w.link = r.choice((3, 3, 3, 1, 2, 0))
                w.run(r.choice((100, 3000, 15000)), 2)
            if r.random() < 0.002:
                w.same_net ^= True
        assert len(w.messages) == told, 'a message to the preamps'
        w.link, w.same_net, w.leader = 3, False, None
        w.run(60000, 2)
        w.tell(0x77, struct.pack('>I', 1))                   # back to the defaults, whatever was set
        w.run(40000, 2)
        assert w.units.written[AUD_CTL] & 7 == 7, 'all right again'
    print('two ports: %d times 4,000 datagrams and cables at random, gain and 48 V untouched' % seeds)


def main():
    compare.load(sys.argv[1])
    build = sys.argv[2]
    test_cables(build), test_from_the_start(build), test_page_without_a(build), test_one_network(build), test_cable_again(build), test_slow_port(build), test_only_b(build)
    test_address_of_b(build), test_traffic(build), test_rate_after_a_refusal(build)
    test_anything(build, int(sys.argv[3]) if len(sys.argv) > 3 else 2)


if __name__ == '__main__':
    main()
