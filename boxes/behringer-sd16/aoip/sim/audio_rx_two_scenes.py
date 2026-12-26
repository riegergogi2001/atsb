# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The scenes of test_audio_rx_two.py: the same audio from two networks, one on each port.

  pull44100, pull48000, pull88200, pull96000
           1 ms of latency. Network A is out for 16 packets and comes back, then B; then single packets are missing on one side or the other. The
           copies are 0 to 500 us apart (above 48 kHz 700), sometimes A first, sometimes B. The cable goes in the middle of a frame. One flow is unicast, one a
           group that is 239.255 on A and 239.254 on B
  slow48000    the same 700 us apart, with 2 ms of latency
  damaged  every second packet of A and the others of B damaged, with other samples in them, or cut in the middle
  same     two packets that end from 5 cycles of 100 MHz apart to the same one and 5 the other way, of different flows, each of which comes
           once on each side
  big      8 slots x 60 samples on A, more than half of the packet memory, with the same and a small flow on B beside it; then nothing comes at A and
           B alone brings them; then A comes back
  past     the borders of the packet memory: packets of B come and are copied while one of A goes past 256 samples, at every distance from 10 us before to 12
           after, and in steps of 20 ns around the same instant; then the other way round
  both48000, both96000
           both lines without a pause: 8 flows, packets of 1 to 64 samples, 64 and the shortest behind each other; flows 6 and 7 on B only
  strange  B brings another time, flows and groups that nobody asked for, our own packets, damaged ones, all with other samples: nothing is noticed
  delays48000, delays96000
           delay and late packets of each flow, of the first copy alone: B always behind A, some of its copies too late, which is no loss; then A too late and B in time;
           then both too late, one loss each; then A out. A flow on A alone and one on B alone beside it. Taken after each part
  handover48000, handover96000
           all outputs go from a flow on A alone to one with the same audio on both networks, and back, again and again while both play: each time 9 us behind a packet of the flow that they
           leave, as take_over() in fw/rx_flow.c does it. The packets of the other flow come 40 or 80 us before or after those of the first. Not one sample may be missing
  lost48000, lost96000
           the control: like pull, but some packets are missing on both sides. It must be heard
"""
import random
import re

from audio_model import COUNT_B, FROM_B, LATENCY, LOOK, OFF, RX_FLOW_B, SEC, SEC_POS, CTL, Player
from audio_rx_scenes import READ, Scene, packet
from box import OUTPUTS
from frames import MAC, MAC_B, group_mac, play, sent_by, udp

GROUP, GROUP_B = bytes([239, 255, 201, 92]), bytes([239, 254, 201, 92])
PEER_B = bytes([172, 31, 5, 6])                              # the sender on network B
CUT, WRONG = 4, 1                                            # faults of sim/rmii.v
LATE = {44100: 500, 48000: 500, 88200: 700, 96000: 700}      # us, the most that the copies are apart at 1 ms


def word(flow, slot, date):
    return flow << 20 | slot << 17 | date & 0x1ffff


def outputs(what):
    """{output: (flow, slot)} for every output of the box: `what` says it for the 12 of an SD16. The 8 of an SD8 play what 1 to 4 and 9 to 12 play there, so that no
    flow is without one."""
    return {o: what(o if OUTPUTS >= 12 or o < 4 else o + 4) for o in range(OUTPUTS)}


def words_of(flow, slots, date, size):
    return [word(flow, slot, date + k) for k in range(size) for slot in range(slots)]


class Two(Scene):
    """A scene with a line for each port. Whatever a packet carries, word() says what is right for its flow, slot and date."""

    def __init__(self, lat, end, rate, flows, groups=(), outputs=None, b_only=()):
        """`flows`: {flow: slots}; `groups`: those that are multicast. Every output plays the slot of `outputs`, {output: (flow, slot)}."""
        super().__init__(lat, end, rate)
        self.flows, self.groups, self.said = flows, groups, [[], []]
        self.audio, self.start = {}, None                    # {flow: the one whose audio it carries}, itself if it is not there; the outputs at the start, if they change
        self.bad_b, self.lines = 0, [[], []]                 # damaged on B; for each port (end, frame, fault, flow, date, words)
        self.c.at(3).write(LATENCY, lat)
        self.c.link_b(1)
        for f, slots in flows.items():
            if f not in b_only:
                self.c.rx_flow(f, slots, GROUP if f in groups else None)
            self.c.rx_flow(f, slots, GROUP_B if f in groups else None, reg=RX_FLOW_B)
        order = list(flows)
        for o in range(OUTPUTS):
            f, slot = outputs[o] if outputs else (order[o % len(order)], o // len(order) % flows[order[o % len(order)]])
            self.output(o, f, slot)
        self.off = 3 * rate - 700
        self.first = int(self.open(12, self.off)) + 4

    def put(self, port, end, flow, date, size, fault=0, other=0, sec=0):
        """A packet of `flow` with its last bit at `end` ns, or as soon after it as the line is free. `date` counts like the sample counter. `other`: xor of
        its samples; `sec`: seconds that it is away from our time."""
        words = [w ^ other for w in words_of(self.audio.get(flow, flow), self.flows[flow], date + self.off, size)]
        group = flow in self.groups
        s, smp = divmod(date + self.off, self.rate)
        ip = dict(to=MAC_B, src=PEER_B) if port else {}
        if group:
            ip.update(dst=GROUP_B if port else GROUP)
            ip.pop('to', None)
        frame = udp(4321 if group else 14336 + flow, packet(words, s + sec, smp), sport=6000 + 100 * port + flow, **ip)
        self.lines[port].append((end, frame, fault, flow, date + self.off + sec * self.rate, words))

    def handover(self, at, flow):
        """All outputs play the same slot of `flow` from `at` ns on, one after the other as the processor writes them."""
        if self.start is None:
            self.start = {f: dict(m) for f, m in self.maps.items()}
        slots = {o: slot for m in self.maps.values() for o, slot in m.items()}
        j = int((at - self.tick(0)) * self.rate / 1e9)
        self.c.at(j, int((at - self.tick(j)) / 62.5))
        for o, slot in slots.items():
            self.output(o, flow, slot)
        self.events.append((at, 'handover', (flow, slots)))

    def raw(self, port, end, frame):
        self.lines[port].append((end, frame, 0, None, 0, ()))

    def lay(self):
        """Puts the frames of each line in order, one behind the other. Never an end where a sample begins or its outputs are read: which side it falls on would be
        a matter of nanoseconds."""
        for port, line in enumerate(self.lines):
            free, out = 0, []
            for end, frame, fault, flow, date, words in sorted(line, key=lambda l: l[0]):
                long = 80 * (len(frame) + 12)
                start = max(int((end - long) / 10), free)
                free = start + 8 * (len(frame) + 24)
                out.append((start, frame, fault))
                end = 10 * start + long + 100
                if flow is None:
                    continue
                if fault & (WRONG | CUT):
                    if port:
                        self.bad_b += 1
                    else:
                        self.bad += 1
                    continue
                self.said[port].append((end, flow, date & 0xffffffff, words))
                self.events.append((end, 'take', (port, flow, date & 0xffffffff, self.flows[flow], words)))
            if port:
                self.frames_b = out
            else:
                self.frames = out

    def clear(self, end):
        """`end` moved to where nobody can doubt in which sample it is, and whether its outputs have been read."""
        sample = 1e9 / self.rate
        j = int((end - self.tick(0)) / sample)
        return max(self.tick(j) + 1500, min(self.tick(j) + READ - 1500, end))

    def save(self, d):
        self.lay()
        for i, reg in enumerate((CTL, OFF, LATENCY, SEC_POS, COUNT_B)):
            self.c.at(self.end - 6, 40 * i).read(reg)
        for f in range(8):
            for port in 0, 1:
                self.c.at(self.end - 5 + port, 20 * f)
                self.c.write(LOOK, f | port << 3)
                self.c.read(SEC)
                self.c.read(LOOK)
                self.c.read(FROM_B)
        self.c.at(self.end - 3).delays()
        self.c.save(d + '/cmd.txt', self.end)
        play(d + '/frames.hex', self.frames)
        play(d + '/frames_b.hex', self.frames_b)

    def expected(self):
        """The model hears both ports: what the outputs play, and what each port counts."""
        self.lay()
        p, lines, events = Player(self.first_lat), [], sorted(self.events, key=lambda e: e[0])
        maps = self.start or self.maps
        for j in range(self.end):
            now = self.tick(j)
            while events and events[0][0] < now + READ + 1000:
                at, what, v = events.pop(0)
                if what == 'open':
                    p.off, p.on = v, True
                elif what == 'delays':
                    p.taken.append(p.delays.take())
                elif what == 'handover':
                    maps = {v[0]: v[1]}
                else:
                    port, flow, date, slots, words = v
                    p.take(j if at >= now else j - 1, flow, date, slots, words, maps.get(flow, {}), p.b if port else None)
            lines.append(p.step(j))
        p.taken.append(p.delays.take())
        return p, lines


def pull(rate, lat=None, apart=None, control=False):
    r = random.Random(rate + (lat or 0))
    size = 16
    s = Two(lat or -(-rate // 1000), 2200, rate, {0: 8, 5: 3}, groups=(5,), outputs=outputs(lambda o: (0, o) if o < 8 else (5, o % 3)))
    first = (s.first // size + 1) * size
    apart = apart or LATE[rate]
    skews = [0, 8, 40, 400, apart, apart, 400, 40, 8, 0]
    for n, date in enumerate(range(first, s.end - 200, size)):
        taken = s.tick(date + size)
        skew = 1000 * skews[n // 6 % len(skews)] * (-1 if n // 60 % 2 else 1)      # B is that much later than A
        out = 0 if 20 <= n < 36 else 1 if 56 <= n < 72 else None                   # that network is out
        if n > 80:
            out = r.choice((0, 1, None))
        for flow, slots in s.flows.items():
            took = 80 * (75 + 3 * slots * size) + 10_000 * (flow == 5)
            for port, later in (0, max(0, -skew)), (1, max(0, skew)):
                if out == port and n not in (20, 56) or control and n in (30, 31, 90):
                    continue
                s.put(port, s.clear(taken + 15_000 + took + later), flow, date, size, fault=CUT if out == port and n in (20, 56) else 0)
    return s


def damaged(rate):
    r = random.Random(3)
    s = Two(48, 1500, 48000, {0: 8, 5: 3}, groups=(5,), outputs=outputs(lambda o: (0, o) if o < 8 else (5, o % 3)))
    for n, date in enumerate(range((s.first // 16 + 1) * 16, 1300, 16)):
        for flow in s.flows:
            for port in 0, 1:
                fault = (0 if n % 2 == port else r.choice((WRONG, WRONG, CUT)))
                s.put(port, s.clear(s.tick(date + 16) + 60_000 + 40_000 * (flow == 5) + 1000 * r.randrange(200)), flow, date, 16, fault=fault, other=0x3fffff if fault else 0)
    return s


def same(rate):
    r = random.Random(5)
    s = Two(150, 2100, 48000, {0: 8, 1: 8}, outputs={o: (o % 2, o // 2) for o in range(OUTPUTS)})
    s.apart = []
    for n, date in enumerate(range(s.first + 2, 1700, 16)):
        size, end = 16, s.clear(s.tick(date + 16) + 60_000)
        end -= end % 20
        for turn in 0, 1:                                    # flow 0 on A with flow 1 on B, then the other way round; now and then only one of the two times
            apart = 20 * (n % 5 - 2)
            for port in 0, 1:
                if n % 7 == 3 + turn:
                    continue
                s.put(port, end + 120_000 * turn + (apart if port else 0), port ^ turn, date, size if n % 3 else 16)
            s.apart.append(apart)
    return s


def big(rate):
    s = Two(180, 3400, 48000, {0: 8, 1: 2}, outputs=outputs(lambda o: (0, o) if o < 8 else (1, o % 2)))
    s.gone, s.back = 1300, 2400                              # nothing comes at A in between
    for size, flow in (60, 0), (16, 1):
        for date in range(s.first + 2, s.end - 300, size):
            end = s.clear(s.tick(date + size) + 170_000 + 50_000 * flow)
            if not s.tick(s.gone) < end < s.tick(s.back):
                s.put(0, end, flow, date, size)
            s.put(1, end + 30_000 * flow + 10_000, flow, date, size)
    return s


def past(rate):
    # Long ones: flow 0, 480 samples; flow 2, 320, whose last ones are copied so late that a packet of the other port may be there already.
    s = Two(200, 3300, 48000, {0: 8, 1: 1, 2: 5}, outputs=outputs(lambda o: (o // 5 * 2, o % 5) if o < 10 else (1, 0)))
    # The sample of rank 256 comes that long before the end of the first one; the next packet can follow after `step`.
    cross, step = 80 * (1491 + 4 - 51 - 3 * 257), 160_000
    first = 80 * (192 + 4 - 3)                               # the small one, 64 dates of one slot: from its first sample to its end
    # At the crossing the small one ends, or its first sample comes: in turns, and both of them for each of the 20 ns steps, in which the same cycle is.
    sweep = [(500 * i, first * (i % 2)) for i in range(-20, 25)] + [(20 * i, there) for i in range(-9, 10) for there in (0, first)]
    half = 1600                                              # from then on the long ones come at B
    for part, since in (0, s.first + 4), (1, half + 40):
        begin = s.tick(since) // 160 * 160 + 200_000
        for k, (d, there) in enumerate(sweep):
            end = begin + 2 * k * step
            now = int((end - s.tick(0)) * 48e3 / 1e9)
            assert end + step < s.tick(half - 30 if part == 0 else s.end - 60)
            s.put(part, end, 0, now - 100, 60)
            s.put(1 - part, end - cross + d + there, 1, now - 100, 64)
            s.put(part, end + step, 2, now - 100, 64)
            s.put(1 - part, end + step + d + first, 1, now - 100, 64)              # its first sample while the long one is copied
    return s


def both(rate):
    r = random.Random(rate)
    slots = {0: 1, 1: 8, 2: 1, 3: 2, 4: 5, 5: 1, 6: 4, 7: 1}
    s = Two(200, 1700, rate, slots, groups=(3,), b_only=(6, 7), outputs={o: (o % 8, (o // 8 + 3 * o) % slots[o % 8]) for o in range(OUTPUTS)})
    for port, flows in (0, [0, 1, 2, 3, 4, 5]), (1, list(range(8))):
        due, at, turn = {f: s.first - 100 for f in flows}, s.tick(s.first) + 5000, 0
        while at < s.tick(1400):
            now = s.first + int((at - s.tick(s.first)) * rate / 1e9)
            f = min(flows, key=lambda f: (due[f], r.random()))
            size = r.choice((64, 64, 3, 1)) if slots[f] == 1 else r.choice((64, 64, 16, 1) if slots[f] < 4 else (32, 16, 3, 1))
            due[f] = max(due[f], now - 150)
            if due[f] > now - 16:                            # nothing due: the shortest that there is, of a time that is over
                f, size, date = flows[0], 3, now - 40
            else:
                date, due[f] = due[f], due[f] + size
            s.put(port, at, f, date, size)
            at += 80 * (75 + 3 * slots[f] * size)
    return s


def strange(rate):
    r = random.Random(9)
    s = Two(100, 1500, 48000, {0: 8, 5: 3}, groups=(5,), outputs=outputs(lambda o: (0, o) if o < 8 else (5, o % 3)))
    for n, date in enumerate(range(s.first + 2, 1300, 16)):
        end = s.clear(s.tick(date + 16) + 60_000)
        for flow in s.flows:
            s.put(0, end + 45_000 * (flow == 5), flow, date, 16)
        kind = n % 8
        bad = packet([0x7fffff ^ n] * 128, *divmod(date + s.off, 48000))
        end += r.randrange(-40, 40) * 1000
        if kind == 0:
            s.put(1, end, 0, date, 16, other=0x3fffff, sec=r.choice((-1, 2, 40, 1)))
        elif kind == 1:
            s.raw(1, end, udp(14336 + 3, bad, to=MAC_B))                           # nobody asked for that flow
        elif kind == 2:
            s.raw(1, end, udp(4321, bad, dst=GROUP))                               # the group of the other network
        elif kind == 3:
            s.raw(1, end, sent_by(MAC, udp(14336, bad, to=MAC_B)))                 # our own
        elif kind == 4:
            s.raw(1, end, udp(14336, bad))                                         # to our address on port A
        elif kind == 5:
            s.put(1, end, 0, date, 16, other=0x3fffff, fault=WRONG)
        elif kind == 6:
            s.put(1, end, 5, date, 16, other=0x3fffff, fault=CUT)
        else:
            s.raw(1, end, udp(4321, bad, dst=GROUP, to=group_mac(GROUP_B)) if n % 16 == 7 else udp(4321, bad, dst=GROUP_B[:3] + b'\x5d'))       # another group
        if kind == 3:                                        # and our own on port A, from the address of port B
            s.raw(0, end + 100_000, sent_by(MAC_B, udp(14336, bad)))
    return s


def delays(rate):
    lat = 100
    s = Two(lat, 1900, rate, {0: 2, 1: 2, 2: 2}, b_only=(2,), outputs={o: (o % 3, o // 3 % 2) for o in range(OUTPUTS)})
    # Of flow 0 for each part, in samples: how long after its first sample a packet has come on A and on B. None: not at all.
    parts = [((30, 60), (30, 110)), ((120, 50), (105, 40)), ((125, 135), (30, 40)), ((None, 70), (None, 66))]
    begin, long = s.first + 4, 400
    for n, date in enumerate(range(begin, begin + long * len(parts) - 160, 16)):
        part, k = divmod(date - begin, long)
        if k > long - 160:                                   # the last ones of a part have come before it is taken
            continue
        for port, ago in enumerate(parts[part][n % 4 == 3]):
            if ago is not None:
                s.put(port, s.tick(date + ago) + 5000, 0, date, 16)
        s.put(0, s.tick(date + 36) + 5000, 1, date, 16)
        s.put(1, s.tick(date + 44) + 5000, 2, date, 16)
    for part in range(1, len(parts)):
        s.delays(begin + part * long - 10, 20)
    return s


def handover(rate):
    size = 16 if rate < 50000 else 32
    s = Two(120, 1900, rate, {0: 2, 1: 2}, outputs={o: (0, o % 2) for o in range(OUTPUTS)})
    s.audio, plays = {1: 0}, 0
    for n, date in enumerate(range((s.first // size + 1) * size, 1700, size)):
        base = s.tick(date + size) + 200_000
        ends = [s.clear(base), s.clear(base + (40_000, -40_000, 80_000, -80_000)[n // 6 % 4])]
        assert abs(ends[0] - ends[1]) > 25_000
        s.put(0, ends[0], 0, date, size)
        s.put(0, ends[1], 1, date, size)
        s.put(1, ends[1] + 2000, 1, date, size)
        if n % 3 == 2:
            s.handover(ends[plays] + 9000 + 100, 1 - plays)
            plays = 1 - plays
    return s


def build(name):
    scene, rate = re.match(r'([a-z]+)(\d*)', name).groups()
    rate = int(rate or 0)
    if scene == 'slow':
        return pull(rate, 96, 700)
    if scene == 'lost':
        return pull(rate, control=True)
    return {'pull': pull, 'damaged': damaged, 'same': same, 'big': big, 'past': past, 'both': both, 'strange': strange, 'delays': delays, 'handover': handover}[scene](rate)
