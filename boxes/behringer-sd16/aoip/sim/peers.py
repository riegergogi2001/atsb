# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The other hosts of the simulated network of test_system.py, as far as they answer by themselves: a DHCP server, a unit STAGE-A
that both takes a flow of ours and sends one to us, and a real clock leader out of a capture. They read the frames of the unit as they
come (cosim.Sim) and know the time only from its Sync and Follow_Up, as real ones do."""
import random
import struct

from cosim import STEP, nb
from frames import checksum, pcap

RATE = 48000                                                 # of everybody at first; Peers.rate is the one in use
HOST_PORT = 50000                                            # the controller asks from here
STAGE, STAGE_MAC, STAGE_IP = 'STAGE-A', bytes.fromhex('001dc1000042'), bytes([198, 18, 2, 20])
STAGE_AUDIO, STAGE_LISTENS = 14900, 14337                    # its audio leaves from the first, ours goes to the second
WAITS = 150_000, 400_000                                     # ns from the last sample of a packet of STAGE-A until it comes: a sender, then a few switches
MASK = bytes([255, 255, 255, 0])
PTP_GROUP, MDNS_GROUP = bytes([224, 0, 1, 129]), bytes([224, 0, 0, 251])


def group_mac(ip):
    return bytes([1, 0, 0x5e, ip[1] & 127, ip[2], ip[3]])


def dns_name(name):
    return b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\0'


def sample(date, channel):
    """What STAGE-A sends for its channel `channel` at `date`: positive, and different for every date and channel."""
    return channel << 20 | date & 0xfffff


class Peers:
    def __init__(self, sim):
        self.sim = sim
        self.mac = self.xid = None                           # of the unit, once it has asked for an address
        self.leased = 0                                      # time of the acknowledgement of its address
        self.syncs, self.clock, self.delays = {}, [], []     # Sync by number; (departure, network time in ns) of each; answers to Delay_Req
        self.audio, self.alive = [], 0                       # (time, payload, target) of the audio of the unit; its signs of life
        self.bundle = []                                     # (time, payload, the 42 bytes before it) of its audio to a multicast group
        self.answers, self.records, self.mdns, self.groups = [], [], [], set()
        self.flow, self.fed = None, []                       # what the unit asked of STAGE-A; (date, time it was sent) of each packet
        self.rate = self.says = RATE                         # the sample rate of the audio of STAGE-A; the one that its records say
        self.random = random.Random(1)
        self.given = []                                      # the handle of each flow that STAGE-A has given
        self.stopped = 0                                     # flows that the unit has ended
        self.leader = self.ours = None                       # frames of a real leader, once it has come; our time then
        sim.hear.append(self.hear)
        sim.each.append(self.feed)

    # ---- what the unit sends
    def hear(self, at, f):
        if f[12:14] != b'\x08\0':
            return
        head = 14 + 4 * (f[14] & 15)
        assert not checksum(f[14:head]), 'the IPv4 header checksum of a frame of the unit is wrong: ' + f[:head].hex()
        if f[23] == 2:
            self.groups.add((f[head], f[head + 4:head + 8]))  # IGMP: type and group
        if f[23] != 17:
            return
        sport, dport, length = struct.unpack('>HHH', f[head:head + 6])
        data = f[head + 8:head + length]
        if dport == 67:
            self.address(f)
        elif dport == 319 and data[32] == 0:
            self.syncs[data[30:32]] = at
        elif dport == 320 and data[32] == 2 and data[42:44] in self.syncs:
            self.clock.append((self.syncs[data[42:44]], int.from_bytes(data[44:48], 'big') * 10 ** 9 + int.from_bytes(data[48:52], 'big')))
        elif dport == 320 and data[32] == 3:
            self.delays.append((data[58:60], int.from_bytes(data[40:44], 'big') * 10 ** 9 + int.from_bytes(data[44:48], 'big')))
        elif dport == 5353:
            self.mdns.append(data)
            if not data[2] & 0x80:
                self.found(data)
        elif dport == 4455 and f[30:34] == STAGE_IP:
            self.asked(data)
        elif dport == STAGE_LISTENS:
            self.audio.append((at, data, f[:6] + f[30:34]))
        elif dport == 4321:
            self.bundle.append((at, data, f[:42]))
        elif dport == STAGE_AUDIO:
            self.alive += data == b'KEEPALIVE\0'
        elif dport in (8702, 8708):
            self.records.append((dport, data))
        elif dport == HOST_PORT:
            self.answers.append((sport, data))

    def address(self, f):
        """The DHCP server: one address, for whoever asks; mask and router only if they are asked for too, as a MikroTik server does."""
        self.mac = nb.US = f[6:12]
        kind, self.xid, _, options = nb.dhcp_read(nb.Sent(f))
        extra = b''.join(bytes([code, 4]) + value for code, value in ((1, MASK), (3, nb.IP_HOST)) if code in options.get(55, b''))
        self.sim.send(nb.udp(67, 68, nb.dhcp_msg(nb.OFFER if kind == nb.DISCOVER else nb.DACK, self.xid, lease=0xffffffff, extra=extra)))
        if kind == nb.REQUEST:
            self.leased = self.sim.now

    def time(self, at):
        """The network time in ns at `at`, as the last Sync of the unit and its Follow_Up give it: of the last one before a real
        leader came, who has another time."""
        left, said = self.ours or self.clock[-1]
        return said + at - left

    def time_then(self, at):
        """The same after the run, for any moment of it: from the last Sync before `at`. The time moves a little when the rate changes."""
        left, said = next((c for c in reversed(self.clock) if c[0] <= at), self.clock[0])
        return said + at - left

    def when(self, date):
        """When sample `date` of the network begins."""
        left, said = self.ours or self.clock[-1]
        return left + date * 10 ** 9 // self.rate - said

    # ---- STAGE-A
    def found(self, question):
        """The search of the unit for a channel of STAGE-A: the records of that channel."""
        for channel in (1, 2):
            name = dns_name('%02d@%s._netaudio-chan._udp.local' % (channel, STAGE))
            if name not in question:
                continue
            texts = ['txtvers=2', 'dbcp1=0x1102', 'id=%d' % channel, 'nchan=4', 'fpp=16,16', 'enc=24', 'rate=%d' % self.says, 'latency_ns=1000000', 'at2']
            txt = b''.join(bytes([len(t)]) + t.encode() for t in texts)
            srv = struct.pack('>HHH', 0, 0, 4455) + dns_name('stage-a.local')
            records = b''.join(name + struct.pack('>HHIH', kind, 0x8001, 120, len(d)) + d for kind, d in ((33, srv), (16, txt)))
            self.sim.send(nb.udp(5353, 5353, struct.pack('>6H', 0, 0x8400, 0, 2, 0, 0) + records, src=STAGE_IP, dst=MDNS_GROUP,
                                 mac=group_mac(MDNS_GROUP), from_mac=STAGE_MAC))

    def asked(self, d):
        """A request of the unit for a flow from STAGE-A: it is given, and the audio begins. Each flow has a handle of its own, as with real senders: after
        a change of the rate the unit may ask for the new flow before it ends the old one, and that end must not reach the new one."""
        version, length, number, op, result = struct.unpack('>5H', d[:10])
        assert (version, length, result) == (0x1102, len(d), 0), d.hex()
        handle = d[10:16]
        if op == 0x0100:
            slots, to = struct.unpack('>HH', d[22:26])
            more = struct.unpack('>H', d[26 + 2 * slots:28 + 2 * slots])[0]
            flow = {'channels': struct.unpack('>%dH' % slots, d[26:26 + 2 * slots]), 'samples': struct.unpack('>H', d[more + 4:more + 6])[0],
                    'port': struct.unpack('>H', d[to + 2:to + 4])[0], 'name': d[struct.unpack('>H', d[10:12])[0]:].split(b'\0')[0].decode()}
            assert d[to:to + 2] == b'\x08\x02' and d[to + 4:to + 8] == nb.IP_US and struct.unpack('>IIH', d[12:22]) == (self.says, 24, 1), d.hex()
            if self.rate != self.says:                       # with the first new flow its audio goes over too
                self.rate, self.flow, self.fed = self.says, None, []
            if not self.flow:
                self.given.append(struct.pack('>HI', len(self.given) + 1, 7 + len(self.given)))
                self.flow = dict(flow, handle=self.given[-1], date=-(-self.time(self.sim.now) * self.rate // 10 ** 9 // flow['samples']) * flow['samples'])
            handle = self.flow['handle']
        assert handle in self.given, 'a flow that STAGE-A never gave: ' + d.hex()
        if op == 0x0101:
            if self.flow and self.flow['handle'] == handle:
                self.flow = None
            self.stopped += 1
        reply = struct.pack('>5H', version, 16, number, op, 1) + handle
        self.sim.send(nb.udp(4455, 14592, reply, src=STAGE_IP, from_mac=STAGE_MAC))

    def feed(self):
        """The audio of STAGE-A that is due before the next stop, each packet as late as the network makes it."""
        flow = self.flow
        while flow and self.when(flow['date'] + flow['samples']) + WAITS[0] < self.sim.now + 2 * STEP:
            date, n = flow['date'], flow['samples']
            words = [sample(date + k, c) if c else 0 for k in range(n) for c in flow['channels']]
            payload = struct.pack('>BII', 2, *divmod(date, self.rate)) + b''.join(w.to_bytes(3, 'big') for w in words)
            at = self.when(date + n) + self.random.choice(WAITS + (self.random.randrange(*WAITS),))
            self.sim.send(nb.udp(STAGE_AUDIO, flow['port'], payload, src=STAGE_IP, from_mac=STAGE_MAC, checksum=False), at)
            self.fed.append((date, at))
            flow['date'] += n
        if self.leader and self.sim.now >= self.leader[0]:
            for frame in self.leader[1]:
                self.sim.send(frame)
            self.leader = (self.leader[0] + 2_000_000, self.leader[1])

    def change_rate(self, rate):
        """STAGE-A goes over to another sample rate: its records say so at once. What it sends goes on until the unit ends it."""
        self.says = rate

    def wants(self, channels, samples=16):
        """STAGE-A asks the unit for a flow of its inputs `channels`, as a receiver does."""
        more = 28 + 2 * len(channels)
        d = struct.pack('>HIIHHH', more + 20, self.says, 24, 1, len(channels), more + 28) + struct.pack('>%dH' % len(channels), *channels)
        d += struct.pack('>HHHHH', more, 0x0a00, 2, samples, more + 24) + bytes(12) + b'amp\0a1\0\0' + struct.pack('>HH', 0x0802, STAGE_LISTENS) + STAGE_IP
        self.sim.send(nb.udp(HOST_PORT, 4455, struct.pack('>5H', 0x1102, 10 + len(d), 0x4d2, 0x0100, 0) + d, src=STAGE_IP, from_mac=STAGE_MAC))

    def delay_request(self, number):
        """STAGE-A measures its way to the unit. Returns the number of the frame (cosim.Sim.arrived)."""
        d = bytearray(124)
        d[1] = d[3] = d[20] = d[21] = d[29] = d[32] = 1
        d[4:9], d[22:28], d[30:32] = b'_DFLT', STAGE_MAC, struct.pack('>H', number)
        return self.sim.send(nb.udp(319, 319, bytes(d), src=STAGE_IP, dst=PTP_GROUP, mac=group_mac(PTP_GROUP), from_mac=STAGE_MAC))

    def real_leader(self, capture):
        """From now on a real leader is on the network: its first Sync and Follow_Up, every 2 ms, which is less than the unit
        listens before it leads itself in this simulation. STAGE-A goes on with the time that it had, as one that does not follow."""
        frames = pcap(capture)
        sync = next(f for f in frames if f[36:38] == b'\x01\x3f' and len(f) == 166)
        follow_up = next(f for f in frames if f[36:38] == b'\x01\x40' and f[42 + 42:42 + 44] == sync[42 + 30:42 + 32])
        self.leader, self.ours = (self.sim.now, (sync, follow_up)), self.clock[-1]
        return sync[6:12]

    def leader_leaves(self):
        self.leader = None
