# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The hosts of the two networks of test_pull.py. On each a DHCP server and one unit with a single port: PLAIN-A sends to an output of ours and takes two of our inputs, PLAIN-B
takes two. STAGE-A of peers.py is in both networks: it sends the same to both, takes three inputs from both, and can lead the clock on both. On B a stranger can come who leads
with another time.

The hosts that lead have a crystal of their own; the time of everybody is that of the leader, or that of our unit while it leads."""
import struct

from cosim import STEP, nb
from peers import HOST_PORT, MDNS_GROUP, PTP_GROUP, STAGE, STAGE_AUDIO, STAGE_IP, STAGE_LISTENS, STAGE_MAC, WAITS, Peers, dns_name, group_mac, sample

UNIT_B, SERVER_B, STAGE_B = (bytes([203, 0, 113, x]) for x in (3, 9, 20))
STAGE_MAC_B = bytes.fromhex('001dc1000043')
PLAIN = 'PLAIN-A'                                            # its channel 1 has the number PLAIN_CHANNEL in sample()
PLAIN_CHANNEL = 3
PLAIN_IP = bytes([198, 18, 2, 30]), bytes([203, 0, 113, 30])     # PLAIN-A, PLAIN-B
PLAIN_MAC = bytes.fromhex('001dc1000050'), bytes.fromhex('001dc1000051')
PLAIN_LISTENS, PLAIN_AUDIO = 14338, 14901
STRANGER_MAC = bytes.fromhex('001dc10000aa')
SECOND_IP = bytes([10, 1, 2, 4])                             # what the server of A gives port B, when both cables end there
SPREAD = 120_000                                             # ns that the copies on B come after those on A
WAY = 3_000, 4_000                                           # ns from the leader to our unit on each network
SYNC = 12_000_000                                            # ns between two Syncs of a leader, as often as those of our unit (sim/system.mk.txt)
CRYSTAL = 10                                                 # ppm by which the clock of a leader is fast


class Leader:
    """A clock with a port on one or both networks. `begin`: its time at 0 of the simulation, ns."""

    def __init__(self, mac, stratum, begin, sides):
        self.mac, self.stratum, self.begin, self.sides = mac, stratum, begin, sides
        self.next, self.number, self.left = 0, 0, []         # the next Sync; Syncs whose Follow_Up is to come: (number of the frame, number of the Sync, network)

    def time(self, at):
        return self.begin + at + at * CRYSTAL // 10 ** 6

    def at(self, time):
        """The inverse: when it has this time."""
        gone = time - self.begin
        return gone - gone * CRYSTAL // 10 ** 6


def request(d):
    """What a request for a flow says: targets, channels, samples a packet, name of the one who asks."""
    nets, slots = struct.unpack('>2H', d[20:24])
    offsets, base = struct.unpack('>%dH' % nets, d[24:24 + 2 * nets]), 24 + 2 * nets
    more = struct.unpack('>H', d[base + 2 * slots:base + 2 * slots + 2])[0]
    assert all(d[at:at + 2] == b'\x08\x02' for at in offsets) and struct.unpack('>I', d[16:20])[0] == 24, d.hex()
    return dict(to=[(d[at + 4:at + 8], struct.unpack('>H', d[at + 2:at + 4])[0]) for at in offsets], channels=struct.unpack('>%dH' % slots, d[base:base + 2 * slots]),
                samples=struct.unpack('>H', d[more + 4:more + 6])[0], name=d[struct.unpack('>H', d[10:12])[0]:].split(b'\0')[0].decode(), rate=struct.unpack('>I', d[12:16])[0])


class TwoNetworks(Peers):
    def __init__(self, sim, rate):
        super().__init__(sim)
        self.rate = self.says = rate
        self.mac_b, self.leased_b = None, 0                  # address of port B; when it got its lease
        self.audio_b, self.clock_b, self.syncs_b = [], [], {}    # of our unit on B, as audio, clock and syncs of Peers on A
        self.plain, self.asks = ([], []), []                 # audio of our unit to PLAIN-A and to PLAIN-B; (time, network) of its Delay_Reqs
        self.said_b = []                                     # (time, kind) of every frame of B: "arp", the UDP port, or the protocol
        self.plain_flow, self.plain_fed = None, []           # as flow and fed of Peers, for the audio of PLAIN-A
        self.leaders, self.led = [], None                    # those on the networks now; the one whose time everybody has
        self.one_net = False                                 # the cable of port B ends in the switch of network A
        sim.hear.append(self.hear_a)
        sim.hear_b.append(self.hear_b)
        sim.each.append(self.lead)

    # ---- time
    def lead_from(self, mac, stratum, begin, sides, ours=True):
        """A leader comes. `ours`: everybody has his time from now on."""
        self.leaders.append(Leader(mac, stratum, begin, sides))
        if ours:
            self.led = self.leaders[-1]
        return self.leaders[-1]

    def time(self, at):
        return self.led.time(at) if self.led else super().time(at)

    def time_then(self, at):
        return self.led.time(at) if self.led else super().time_then(at)

    def when(self, date):
        return self.led.at(date * 10 ** 9 // self.rate) if self.led else super().when(date)

    def clock_message(self, leader, side, kind, number, stamp, more=b''):
        """0 Sync, 2 Follow_Up, 3 answer to a Delay_Req; `stamp` in ns, `more` behind it."""
        d = bytearray(124)
        d[1] = d[3] = d[21] = d[29] = 1
        d[4:9], d[22:28], d[29], d[30:32], d[32], d[35] = b'_DFLT', leader.mac, 1 + side, struct.pack('>H', number), kind, 12
        d[20], d[54:60], d[67] = 2 if kind else 1, leader.mac, leader.stratum
        time = struct.pack('>II', *divmod(stamp, 10 ** 9))
        body = struct.pack('>HH', 0, number) + time if kind == 2 else time + more
        d[40:40 + len(body)] = body
        port, source = 320 if kind else 319, (STAGE_IP, STAGE_B)[side]
        return self.tell(nb.udp(port, port, bytes(d[:60] if kind else d), src=source, dst=PTP_GROUP, mac=group_mac(PTP_GROUP), from_mac=leader.mac), side)

    def lead(self):
        """The Syncs that are due, and the Follow_Up of each once it has come: it says when that one left."""
        for l in self.leaders:
            for frame, number, side in [x for x in l.left if x[0] in self.sim.arrived]:
                l.left.remove((frame, number, side))
                self.clock_message(l, side, 2, number, l.time(self.sim.arrived[frame] - WAY[side]))
            if self.sim.now < l.next:
                continue
            l.next, l.number = self.sim.now + SYNC, l.number + 1
            for side in l.sides:
                l.left.append((self.clock_message(l, side, 0, l.number, l.time(self.sim.now)), l.number, side))

    # ---- what the unit sends
    def across(self, f, side):
        """A switch gives what is for a group or for everybody to its other ports."""
        if self.one_net and f[0] & 1:
            self.sim.send(f, side=side ^ 1)

    def tell(self, f, side):
        """The same for a host's frame to a group. Returns the number of the frame on its own network."""
        number = self.sim.send(f, side=side)
        self.across(f, side)
        return number

    def arp_answer(self, f, side, hosts):
        if f[20:22] == b'\0\1' and any(f[28:32]) and f[38:42] in hosts:
            mac = hosts[f[38:42]]
            self.sim.send(nb.arp(2, mac, f[38:42], f[6:12], f[28:32], mac=f[6:12]), side=side)

    def hear_a(self, at, f):
        self.across(f, 0)
        if f[12:14] == b'\x08\x06':
            return self.arp_answer(f, 0, {STAGE_IP: STAGE_MAC, PLAIN_IP[0]: PLAIN_MAC[0]})
        if f[23] != 17:
            return
        port, data = struct.unpack('>H', f[36:38])[0], f[42:34 + struct.unpack('>H', f[38:40])[0]]
        if port == 319 and data[32] == 1:
            self.delay_answer(at, data, 0)
        elif port == 4455 and f[30:34] == PLAIN_IP[0]:
            self.asked_plain(data)
        elif port == PLAIN_LISTENS:
            assert f[:6] + f[30:34] == PLAIN_MAC[0] + PLAIN_IP[0], 'audio for PLAIN-A goes to somebody else'
            self.plain[0].append((at, data))

    def hear_b(self, at, f):
        self.across(f, 1)
        kind = 'arp' if f[12:14] == b'\x08\x06' else struct.unpack('>H', f[36:38])[0] if f[23] == 17 else f[23]
        self.said_b.append((at, kind))
        assert self.mac is None or f[6:12] == self.mac[:2] + bytes([self.mac[2] ^ 3]) + self.mac[3:], 'the Ethernet address on port B'
        if kind == 'arp':
            return None if self.one_net else self.arp_answer(f, 1, {STAGE_B: STAGE_MAC_B, PLAIN_IP[1]: PLAIN_MAC[1]})
        data = f[42:34 + struct.unpack('>H', f[38:40])[0]]
        if kind == 67:
            return self.lease_b(f)
        assert f[26:30] == UNIT_B, 'the address of the unit on B'
        if kind in (STAGE_LISTENS, PLAIN_LISTENS):
            host = kind == PLAIN_LISTENS
            assert f[:6] + f[30:34] == ((STAGE_MAC_B + STAGE_B), (PLAIN_MAC[1] + PLAIN_IP[1]))[host], 'audio on B goes to somebody else'
            (self.plain[1] if host else self.audio_b).append((at, data))
        elif kind == 319 and data[32] == 0:
            self.syncs_b[data[30:32]] = at
        elif kind == 320 and data[32] == 2 and data[42:44] in self.syncs_b:
            self.clock_b.append((self.syncs_b[data[42:44]], int.from_bytes(data[44:48], 'big') * 10 ** 9 + int.from_bytes(data[48:52], 'big')))
        elif kind == 319 and data[32] == 1:
            self.delay_answer(at, data, 1)
        elif kind == 4455 and f[30:34] == STAGE_B:
            self.asked(data, 1)

    def delay_answer(self, at, d, side):
        self.asks.append((at, side))
        for l in self.leaders:
            if side in l.sides:
                self.clock_message(l, side, 3, l.number, l.time(at + WAY[side]), bytes(2) + d[22:32])

    def lease_b(self, f):
        """The DHCP server of network B, or that of A when the cable ends there."""
        address, server = (SECOND_IP, nb.IP_HOST) if self.one_net else (UNIT_B, SERVER_B)
        a_mac, nb.US = nb.US, f[6:12]
        try:
            self.mac_b = f[6:12]
            kind, xid, _, _ = nb.dhcp_read(nb.Sent(f))
            answer = nb.dhcp_msg(nb.OFFER if kind == nb.DISCOVER else nb.DACK, xid, yiaddr=address, server=server, lease=0xffffffff)
            self.sim.send(nb.udp(67, 68, answer, src=server, dst=address), side=1)
        finally:
            nb.US = a_mac
        if kind == nb.REQUEST:
            self.leased_b = self.sim.now

    def join_networks(self):
        """The cable of our port B is put into the switch of network A: what hangs on network B is out of reach."""
        self.one_net = True
        for l in self.leaders:
            l.sides = (0,)

    # ---- the senders
    def found(self, question):
        """The records of the channels searched. STAGE-A has every channel on one network more."""
        for unit, ip, mac, channels, more in ((STAGE, STAGE_IP, STAGE_MAC, (1, 2), ['nred=1']), (PLAIN, PLAIN_IP[0], PLAIN_MAC[0], (1,), [])):
            for channel in channels:
                name = dns_name('%02d@%s._netaudio-chan._udp.local' % (channel, unit))
                if name not in question:
                    continue
                texts = ['txtvers=2', 'id=%d' % channel, 'nchan=4', 'fpp=16,16', 'enc=24', 'rate=%d' % self.says, 'latency_ns=1000000'] + more + ['at2']
                txt = b''.join(bytes([len(t)]) + t.encode() for t in texts)
                srv = struct.pack('>HHH', 0, 0, 4455) + dns_name(unit.lower() + '.local')
                records = b''.join(name + struct.pack('>HHIH', kind, 0x8001, 120, len(d)) + d for kind, d in ((33, srv), (16, txt)))
                self.tell(nb.udp(5353, 5353, struct.pack('>6H', 0, 0x8400, 0, 2, 0, 0) + records, src=ip, dst=MDNS_GROUP, mac=group_mac(MDNS_GROUP), from_mac=mac), 0)

    def begins(self, flow):
        """The date from which on it is sent."""
        n = flow['samples']
        return -(-self.time(self.sim.now) * self.rate // 10 ** 9 // n) * n

    def asked(self, d, side=0):
        """A request to STAGE-A: the same flow to both of our ports."""
        version, _, number, op, _ = struct.unpack('>5H', d[:10])
        assert op == 0x0100, 'the unit ends or changes a flow of STAGE-A'
        flow = request(d)
        (a, port), (b, port_b) = flow['to']
        assert (a, b, port, flow['rate']) == (nb.IP_US, UNIT_B, port_b, self.rate), flow
        if not self.flow:
            self.flow = dict(flow, port=port, date=self.begins(flow))
        reply = struct.pack('>5H', version, 16, number, op, 1) + struct.pack('>HI', 1, 7)
        self.sim.send(self.stage_udp(side, 4455, 14592, reply), side=side)

    def asked_plain(self, d):
        """A request to PLAIN-A: it has one network, and must be asked as if there was no other."""
        version, _, number, op, _ = struct.unpack('>5H', d[:10])
        assert op == 0x0100, 'the unit ends or changes the flow of PLAIN-A'
        flow = request(d)
        assert [ip for ip, port in flow['to']] == [nb.IP_US] and flow['rate'] == self.rate, flow
        if not self.plain_flow:
            self.plain_flow = dict(flow, port=flow['to'][0][1], date=self.begins(flow))
        self.sim.send(nb.udp(4455, 14592, struct.pack('>5H', version, 16, number, op, 1) + struct.pack('>HI', 2, 9), src=PLAIN_IP[0], from_mac=PLAIN_MAC[0]))

    def stage_udp(self, side, *what, **k):
        return nb.udp(*what, src=(STAGE_IP, STAGE_B)[side], dst=(nb.IP_US, UNIT_B)[side], mac=(nb.US, self.mac_b)[side], from_mac=(STAGE_MAC, STAGE_MAC_B)[side], **k)

    def feed(self):
        """The audio of both senders that is due before the next stop, each packet as late as the network makes it. What STAGE-A sends to B does not reach us once our cable
        is no longer there."""
        for flow, number, fed in ((self.flow, 0, self.fed), (self.plain_flow, PLAIN_CHANNEL - 1, self.plain_fed)):
            while flow and self.when(flow['date'] + flow['samples']) + WAITS[0] < self.sim.now + 2 * STEP:
                date, n = flow['date'], flow['samples']
                payload = struct.pack('>BII', 2, *divmod(date, self.rate)) + b''.join((sample(date + k, c + number) if c else 0).to_bytes(3, 'big') for k in range(n) for c in flow['channels'])
                at = self.when(date + n) + self.random.randrange(*WAITS)
                if fed is self.fed:
                    self.sim.send(self.stage_udp(0, STAGE_AUDIO, flow['port'], payload, checksum=False), at)
                    if not self.one_net:
                        self.sim.send(self.stage_udp(1, STAGE_AUDIO, flow['port'], payload, checksum=False), at + self.random.randrange(SPREAD), side=1)
                else:
                    self.sim.send(nb.udp(PLAIN_AUDIO, flow['port'], payload, src=PLAIN_IP[0], from_mac=PLAIN_MAC[0], checksum=False), at)
                fed.append((date, at))
                flow['date'] += n

    # ---- the receivers
    def wants_flow(self, side, channels, targets, samples=16):
        """A request over network `side` for inputs of the unit, for the (address, port) of `targets`."""
        nets = len(targets)
        more = 26 + 2 * nets + 2 * len(channels)
        d = struct.pack('>HIIHH', more + 20, self.says, 24, nets, len(channels)) + b''.join(struct.pack('>H', more + 28 + 8 * k) for k in range(nets))
        d += struct.pack('>%dH' % len(channels), *channels) + struct.pack('>HHHHH', more, 0x0a00, 2, samples, more + 24)
        d += bytes(12) + b'amp\0a1\0\0' + b''.join(struct.pack('>HH', 0x0802, port) + ip for ip, port in targets)
        d = struct.pack('>5H', 0x1102, 10 + len(d), 0x4d2, 0x0100, 0) + d
        source, mac = next((ip, mac) for ip, mac in ((STAGE_IP, STAGE_MAC), (PLAIN_IP[0], PLAIN_MAC[0]), (PLAIN_IP[1], PLAIN_MAC[1])) if ip in [t[0] for t in targets])
        self.sim.send(nb.udp(HOST_PORT, 4455, d, src=source, dst=(nb.IP_US, UNIT_B)[side], mac=(nb.US, self.mac_b)[side], from_mac=mac), side=side)

    def all_want(self):
        """STAGE-A asks for inputs 1, 2 and 16 on both networks, PLAIN-A for 3 and 4, PLAIN-B for 5 and 6."""
        self.wants_flow(0, [1, 2, 16], [(STAGE_IP, STAGE_LISTENS), (STAGE_B, STAGE_LISTENS)])
        self.wants_flow(0, [3, 4], [(PLAIN_IP[0], PLAIN_LISTENS)])
        self.wants_flow(1, [5, 6], [(PLAIN_IP[1], PLAIN_LISTENS)])
