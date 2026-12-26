# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The scenes of test_audio_rx.py: frames, commands of the processor, and what they must lead to.

  capture0, capture1 ..  packets of a real unit, 50 at a time, the first scene with the hole that the capture has
  flows    7 flows at once with 4 to 100 samples a packet, one slot on several outputs, a new second, the end of the 32 bits;
           damaged, cut, late, early, repeated and foreign packets, and three right behind each other
  switch   the switch closes in the middle of a stream, opens again with another time: silence in between, right again afterwards
  rate44100, rate48000, rate88200, rate96000
           all outputs (12, or 8 of an SD8) from two flows across a new second, two of them from the same slot; lost packets, some of a sender one or two
           seconds away; the switch closes for a moment, opens again with a pair of the time that is two seconds old, and closes;
           nothing old is played after the opening: the new time is such that whatever was left in the rings would be
  chase44100, chase48000, chase88200, chase96000
           all outputs from one slot: packets of 64 samples and the shortest that there are, right behind each other
  burst88200, burst96000
           8 flows of 1 to 8 slots without a pause on the line for 11 ms and more, packets of 1 to 64 samples in any order, between them damaged
           ones with other samples and frames for others: whatever comes during a copy must not reach the packet that is copied
  latency48000, latency96000
           the latency changes again and again while a packet is copied, so that the outputs come to play just the dates that are being written
  edge48000, edge96000
           the shortest packet right behind a long one, with one sample to spare and its end before, at and after the beginning of a sample
  now48000, now96000
           packets with the one sample that is being played, their copy before, during and after the reading and emptying of its place: too late,
           and never written, while other outputs play on
  delays48000, delays96000
           four flows: one quick, one with twice the delay, one that comes once too late, one without packets. Delay and late packets of each are taken in the middle, and once
           more at the end, when the third flow has been silent since; the port has its own least time to spare meanwhile
  early88200, early96000
           a computer as the sender, packets of 32 samples: first as late as one was seen under load, then with its last samples up to 38 ahead of the clock, as was seen too; with the
           most latency that rx.c takes. Then 40 to 47 ahead: the ends of the packets are lost, which is heard and counted. (Still
           further their first sample is more than 16 ahead: the whole packet is taken for one of another time)
  short48000, middle48000, long48000, and the same at 96000
           packets of 16, 32 and 64 samples with the latency that rx_flow.c takes by itself for 1 ms chosen, each as late as a sender and a few
           switches make it: no gap, no late packet, and how much time was left
In every scene the block RAMs of the rings behave as their data sheet has it: no place may be used from both sides at once."""
import random
import re
import struct

from audio_model import CTL, LATENCY, LOOK, OFF, PEAK_SEL, RATE, SEC, SEC_POS, Commands, Player, tick_ns
from box import GATE_OUTPUTS, OUTPUTS, READS, RESTS
from frames import MAC, OTHER, group_mac, pcap, play, udp

GROUP = bytes([239, 255, 201, 92])
SIZES = {'short': 16, 'middle': 32, 'long': 64}
# ns, at most: from the last sample of a packet until it leaves (sim/test_system.py: 55 us for ours), and what the network keeps it beside its own
# length: two ports of 100 Mbit/s that each finish a longest frame of somebody else first, 123 us, or one and ten of a gigabit.
LEAVES, WAITS = 100_000, 250_000
SECOND_FLOW = min(OUTPUTS, 12) - 3                                # scenes rate*: the first output of the other flow; the one before it plays the same as its neighbour
READ = 62.5 * READS                                          # ns from the beginning of a sample until its outputs are read, one each 62.5 ns
CLOSE = 740                                                  # scenes rate*: the switch closes there for a moment


def packet(words, date_sec, smp):
    return struct.pack('>BII', 2, date_sec, smp) + b''.join(w.to_bytes(3, 'big') for w in words)


class Scene:
    """Frames, commands and what they must lead to, on one time axis: the sample counter."""

    def __init__(self, lat, end, rate=RATE):
        self.c, self.lat, self.end, self.rate = Commands(rate), lat, end, rate
        self.frames, self.frames_b, self.events, self.maps = [], [], [], {}
        self.bad, self.port, self.first_lat = 0, [0] * 8, lat

    def tick(self, j):
        return tick_ns(j, self.rate)

    def open(self, j, off, extra=20, old=0):
        """`off`: sample number of the network, counted from its beginning, minus the sample counter. The pair {second, its start} that
        the gateware gets is `old` seconds old. Returns when the outputs are ready: a packet that comes then may or may not be taken."""
        self.c.at(j, extra)
        self.c.write(OFF, off)
        sec = (j + off) // self.rate - old
        self.c.write(SEC_POS, sec * self.rate)
        self.c.write(SEC, sec)
        self.c.write(CTL, 1)
        # 2,048 places of the ring, as many in a sample as its steps leave cycles: 11.6 samples at 48 kHz, 9.3 of an S32.
        cycles = 16_000_000 / self.rate
        samples, left = divmod(2048, cycles - RESTS - 1)
        ready = j + samples + (RESTS + 1 + left) / cycles
        self.events.append((self.tick(0) + ready * 62.5 * cycles, 'open', off))
        return ready

    def latency(self, j, lat, extra):
        """Another latency, written `extra` cycles after the beginning of sample j: the outputs play by it from the next sample on."""
        self.c.at(j, extra).write(LATENCY, lat)
        self.lat = lat
        self.events.append((self.tick(j + 1), 'latency', lat))

    def delays(self, j, extra):
        """Delay and late packets of every flow are taken `extra` cycles after the beginning of sample j. At the end of every scene that happens too."""
        self.c.at(j, extra).delays()
        self.events.append((self.tick(j) + 62.5 * extra, 'delays', None))

    def close(self, j, extra=20):
        self.c.at(j, extra).write(CTL, 0)
        self.events.append((self.tick(j) + 62.5 * extra, 'close', 0))

    def frame(self, end_ns, frame, fault=0, flow=None, date=0, slots=1, words=()):
        """A frame whose last bit comes at end_ns; `flow`: it must be taken."""
        start = int((end_ns - 80 * (len(frame) + 12)) / 10)
        if self.frames and start < self.frames[-1][0] + 8 * (len(self.frames[-1][1]) + 24):
            start = self.frames[-1][0] + 8 * (len(self.frames[-1][1]) + 24)
        self.frames.append((start, frame, fault))
        end_ns = 10 * start + 80 * (len(frame) + 12) + 100
        if flow is not None and fault == 1:
            self.bad += 1
        elif flow is not None:
            self.events.append((end_ns, 'take', (flow, date & 0xffffffff, slots, words)))
            self.port[flow] = int.from_bytes(frame[34:36], 'big')

    def output(self, o, flow, slot):
        self.c.output(o, flow, slot)
        self.maps.setdefault(flow, {})[o] = slot

    def save(self, d):
        for reg in (CTL, OFF, LATENCY, SEC_POS):
            self.c.at(self.end - 4, 40 * reg).read(reg)
        for f in range(8):
            self.c.at(self.end - 3, 40 * f)
            self.c.write(LOOK, f)
            self.c.read(SEC)
            self.c.read(LOOK)
        self.c.at(self.end - 1, 20).delays()
        self.c.save(d + '/cmd.txt', self.end)
        play(d + '/frames.hex', self.frames)
        play(d + '/frames_b.hex', self.frames_b)

    def expected(self):
        p, lines, events = Player(self.first_lat), [], sorted(self.events, key=lambda e: e[0])
        j = 0
        for j in range(self.end):
            now = self.tick(j)
            while events and events[0][0] < now + READ + 1000:
                at, what, v = events.pop(0)
                if what == 'open':
                    p.off, p.on = v, True
                elif what == 'latency':
                    p.lat = v
                elif what == 'delays':
                    p.taken.append(p.delays.take())
                elif what == 'close':
                    p.on, p.ring = False, [{} for _ in p.ring]
                else:
                    flow, date, slots, words = v
                    p.take(j if at >= now else j - 1, flow, date, slots, words, self.maps.get(flow, {}))
            lines.append(p.step(j))
        p.taken.append(p.delays.take())
        return p, lines


def capture(real, part):
    """Its last sample is taken 150 us before each packet comes, as from a unit nearby."""
    s = Scene(96, 50 * 16 + 340)
    part = real[50 * part:50 * part + 50]
    dates = [sec * RATE + smp for sec, smp in (struct.unpack('>II', p[43:51]) for p in part)]
    off = dates[0] - 60
    s.c.at(3).write(LATENCY, 96)
    s.c.rx_flow(2, 8, GROUP)
    for o in range(8):
        s.output(o, 2, 7 - o if o != 3 else 1)
    s.open(20, off)
    for p, date in zip(part, dates):
        words = [int.from_bytes(p[i:i + 3], 'big') for i in range(51, len(p), 3)]
        s.frame(tick_ns(date + 16 - off + 7) + 5000, p, 0, 2, date, 8, words)
    return s


def flows(_):
    r = random.Random(7)
    s = Scene(100, 1500)
    second = (1 << 32) // RATE                               # sample 23296 of it is number 0
    off = second * RATE + 23296 - 500
    s.c.at(3).write(LATENCY, s.lat)
    #      flow: slots, samples, group, {output: slot}
    kinds = {0: (2, 16, None, {0: 0, 1: 1, 2: 1}), 1: (1, 4, None, {3: 0}), 3: (8, 48, GROUP, {4: 7}), 5: (3, 16, None, {6: 2}),
             7: (1, 100, None, {5: 0}), 6: (8, 16, None, {}), 2: (4, 8, bytes([239, 255, 0, 7]), {7: 3})}
    for f, (slots, _, group, outs) in kinds.items():
        s.c.rx_flow(f, slots, group)
        for o, slot in outs.items():
            s.output(o, f, slot)
    s.open(20, off)
    todo = []
    for f, (slots, size, group, _) in kinds.items():
        step = 64 if f == 7 else size                        # of its 100 samples only 64 are used
        port = 4321 if group else 14336 + f
        for n, date in enumerate(range(off + 48, off + 1500 - 90, step)):
            words = [f << 21 | slot << 18 | (date + k & 0xffff) << 2 for k in range(size) for slot in range(slots)]
            when = date - off + size + 3 + r.choice((0, 0, 1, 5, 12))
            if f == 7:
                when = date - off + 64 + 2                   # ahead of time: 34 samples more than there are yet
            sec, smp = divmod(date, RATE)
            fault, take, data = 0, f, packet(words, sec, smp)
            twice = False
            if f == 5:
                kind = n % 29
                if kind == 11:
                    fault = 1                                # damaged
                elif kind == 14:
                    data, take = b'\x01' + data[1:], None    # another kind of packet
                elif kind == 17:
                    when += 90                               # the first samples are too late
                elif kind == 20:
                    when += 105                              # all of them are
                elif kind == 23:
                    twice = True
                elif kind == 26:                             # sender with another time
                    sec += 1
                    data = packet(words, sec, smp)
            frame = udp(port, data, sport=40000 + f, **({'dst': group} if group else {}))
            if f == 5 and n % 29 == 8:                       # UDP says more than there is
                frame, take = udp(port, data, sport=1, length=8 + len(data) + 60), None
            when = tick_ns(when) + r.randrange(9500, 14000)
            for t in range(1 + twice):
                todo.append((when + 40000 * t, frame, fault, take, sec * RATE + smp, slots, words))
    # Strangers: other group, group address without the group, other port, not for us, a flow that is off.
    noise = packet([0x7fffff] * 64, *divmod(off + 300, RATE))
    for i, f in enumerate((udp(4321, noise, dst=bytes([239, 255, 201, 93])), udp(4321, noise, dst=bytes([239, 254, 201, 92]), to=group_mac(GROUP)),
                           udp(4322, noise, dst=GROUP), udp(14336, noise, to=OTHER), udp(14340, noise), udp(14344, noise), udp(4321, noise),
                           udp(14336, noise, dst=GROUP), udp(14336, noise, cut=0x2000), MAC + OTHER + b'\x08\x00' + bytes(300))):
        todo.append((tick_ns(300 + 9 * i) + 11000, f, 0, None, 0, 1, ()))
    for t in sorted(todo, key=lambda t: t[0]):
        s.frame(*t)
    return s


def switch(_):
    s = Scene(48, 1580)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 2)
    s.output(0, 0, 0)
    s.output(5, 0, 1)
    offs = {0: 0x10000, 700: 0x10000 + 1024 + 16 * 13}       # the time jumps by whole laps of the ring and a little
    s.open(150, offs[0])
    s.close(600)
    s.open(700 if RESTS == 152 else 702, offs[700])          # the outputs are ready in the middle between two packets, 11.6 samples later or, of an S32, 9.3
    s.close(1290)
    for j in range(32, 1480, 16):                            # packets come all the time, before the lock and after it too
        off = offs[0 if j < 700 else 700]
        words = [v for k in range(16) for v in (0x700000 | j + k, 0x900000 | j + k)]
        date = j - 16 + off
        s.frame(tick_ns(j + 5) + 11000, udp(14336, packet(words, *divmod(date, RATE))), 0, 0, date, 2, words)
    return s


def rates(rate):
    s = Scene(100 if rate < 50000 else 180, 1500, rate)
    size = 16 if rate < 50000 else 32
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(1, 8)
    s.c.rx_flow(6, 5, GROUP)
    for o in range(OUTPUTS):                                 # of an SD16 outputs 8 and 9 (the last analogue, the first digital one) play the same, of an SD8 4 and 5
        s.output(o, 1 if o < SECOND_FLOW else 6, min(o, SECOND_FLOW - 2) if o < SECOND_FLOW else (o - SECOND_FLOW) % 4 + 1)
    # Closed for 5 samples only, while the rings are full. The new time is the old one plus some seconds and a little, so chosen that what
    # they held would be played again if they were not emptied: the places and laps are the same modulo 1024. A second ends at sample
    # 1200, and one between 60 and 690.
    late = 11 * rate - 1200
    ready = [0, s.open(CLOSE + 5, late, old=2)]
    jump = next(m * rate + e for m in range(1, 9) for e in range(-1140, -510) if (m * rate + e - CLOSE + int(ready[1])) % 1024 == 0)
    ready[0] = s.open(12, late - jump)
    s.close(CLOSE)
    s.close(1220)
    s.c.at(1480)
    # Peaks since the start: of outputs 9 to 12, then of 1 to 4. The 48 of an S32 have half of the registers each, its outputs from 16 on.
    for half, place in ((2, 24), (2, 16)) if GATE_OUTPUTS == 16 else ((1, 24), (0, 24)):
        s.c.write(PEAK_SEL, half)
        for n in range(place, place + 4):
            s.c.read(n)
    lost = away = across = ahead = 0
    for n, j in enumerate(range(size, 1400, size)):
        if any(abs(j - r) < 14 for r in ready):
            continue
        now = j + late - (jump if j < CLOSE + 5 else 0)
        # Packets begin where those of a real unit do, at multiples of 8 of all samples. Flow 6 comes from a sender that is ahead of us.
        for f, slots, port, ip, date in (1, 8, 14337, {}, now // 8 * 8 - size), (6, 5, 4321, {'dst': GROUP}, now // 8 * 8 + 16):
            sec, smp = divmod(date, rate)
            words = [f << 20 | slot << 17 | date + k & 0x1ffff for k in range(size) for slot in range(slots)]
            if n % 11 == 5 + f % 2:
                lost += 1
                continue
            across += smp + size > rate
            ahead += sec > (now + 11) // rate
            s.frame(s.tick(j + 3) + 2000 * f, udp(port, packet(words, sec, smp), sport=50000 + f, **ip), 0, f, date, slots, words)
            if n % 7 == 3 and f == 6:                        # the same with another second: a sender that follows another clock
                for k in 1, -1, 2, -2:
                    away += 1
                    s.frame(0, udp(port, packet([0x7fffff] * 20, sec + k, smp), sport=1, **ip), 0, f, date + k * rate, slots, [0x7fffff] * 20)
                s.port[f] = 50000 + f
    assert lost > 5 and away > 15 and (across or rate % 48000 == 0) and (ahead or rate == 44100), (lost, away, across, ahead)
    return s


def chase(rate):
    s = Scene(230, 1500, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(4, 1)
    for o in range(OUTPUTS):
        s.output(o, 4, 0)
    burst = 64, 3, 64, 64, 3, 3
    off = 3 * rate - 700
    s.open(12, off)
    date = 130 + off
    while date - off + sum(burst) < 1300:
        for n, size in enumerate(burst):                     # the last sample of the burst is 8 ahead of its time when the first packet comes
            words = [date + k & 0x3fffff for k in range(size)]
            s.frame(s.tick(date - off + sum(burst) - 8) + 1000 if n == 0 else 0, udp(14340, packet(words, *divmod(date, rate)), sport=7), 0, 4, date, 1, words)
            date += size
    return s


def burst(rate):
    r = random.Random(rate)
    s = Scene(200, 1500, rate)
    s.c.at(3).write(LATENCY, s.lat)
    slots = 8, 1, 6, 2, 4, 3, 1, 5                           # of each flow; the last one is multicast
    for f, n in enumerate(slots):
        s.c.rx_flow(f, n, GROUP if f == 7 else None)
    for o in range(OUTPUTS):
        s.output(o, o % 8, r.randrange(slots[o % 8]))
    off = 3 * rate - 700
    begin = int(s.open(12, off)) + 4
    word = lambda f, slot, date: f << 20 | slot << 17 | date & 0x1ffff
    ports = [dict(port=14336 + f, sport=6000 + f) for f in range(7)] + [dict(port=4321, sport=6007, dst=GROUP)]

    def send(f, date, size, fault=0, at=0):
        words = [word(f, slot, date + k) ^ (0x7fffff if fault == 1 else 0) for k in range(size) for slot in range(slots[f])]
        s.frame(at, udp(payload=packet(words, *divmod(date, rate)), **ports[f]), fault, f, date, slots[f], words)

    # The one with the least time to spare comes in the middle of a sample, where nobody can doubt which one it is.
    send(1, begin - 197 + off, 16, at=s.tick(begin) + 5000)
    due = [begin - 150 + off] * 8
    while True:
        now = off + int((10 * s.frames[-1][0] + 80 * (len(s.frames[-1][1]) + 24)) * rate / 1e9)
        if now - off > 1300:
            return s
        f = min(range(8), key=lambda f: (due[f], r.random()))
        size = min(r.choice((1, 3, 8, 16, 32, 32, 64, 64)), 480 // slots[f])
        due[f] = max(due[f], now - 175)
        kind = r.random()
        if kind < 0.15 or due[f] > now - 20:
            f = r.randrange(8)
            send(f, now - 100, min(r.choice((1, 3, 32, 64)), 480 // slots[f]), fault=1)
        elif kind < 0.2:
            s.frame(0, udp(14344, bytes(r.choice((18, 300)))))
        else:
            send(f, due[f], size, fault=r.choice((0, 2)))
            due[f] += size


def latency(rate):
    r = random.Random(rate)
    s = Scene(200, 4000, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 1)
    for o in range(OUTPUTS):
        s.output(o, 0, 0)
    off = 3 * rate - 700
    size, begin = (64, 2300) if rate < 50000 else (50, 2700)
    # The outputs are read from READ + 0.2 us after the beginning of a sample on, one each 62.5 ns. The copy, 10 ns for each output of a date, begins
    # 0.2 us after the end of the packet and is under way then. Every other time the latency becomes such that both are at the same date.
    for n, j in enumerate(range(int(s.open(12, off)) + 6, s.end - 270, 6)):
        end, date = begin + r.randrange(500), j - s.lat + 2 + off
        words = [(n + 1 & 63) << 17 | date + k & 0x1ffff for k in range(size)]
        s.frame(s.tick(j) + end, udp(14336, packet(words, *divmod(date, rate)), sport=9), 0, 0, date, 1, words)
        s.latency(j, s.lat - 2 - int(READ - end) // (10 * GATE_OUTPUTS) - r.randrange(6) if n % 2 == 0 else 200, 124)
    return s


def edge(rate):
    s = Scene(100, 1500, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 1)
    s.c.rx_flow(1, 1)
    for o in range(OUTPUTS):
        s.output(o, 1 if o % 3 else 0, 0)
    off = 3 * rate - 700
    s.first = first = int(s.open(12, off)) + 6
    for n, j in enumerate(range(first, 1400, 8)):
        end = s.tick(j) + 400 - 13 * n                       # of the short one; the long one goes right before it
        for f, size, date, before in (0, 64, j - s.lat + 20 + off, 80 * 84), (1, 1, j - 1 - s.lat + 1 + off, 0):
            words = [f << 20 | date + k & 0xfffff for k in range(size)]
            s.frame(end - before, udp(14336 + f, packet(words, *divmod(date, rate)), sport=9), 0, f, date, 1, words)
    return s


def now(rate):
    step = 1 if rate < 50000 else 2                          # a line of 100 Mbit/s has room for one of these packets in 7 us
    size, sweep = 8 * step, range(int(READ) - 1500, int(READ) + 2000, 5)         # the outputs are read from READ + 0.2 us on, emptied until READ + 1.6, or 2.1 of an S32
    s = Scene(100, 0, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 1)
    s.c.rx_flow(1, 1)
    for o in range(OUTPUTS):
        s.output(o, 0 if o % 4 == 3 else 1, 0)
    off = 3 * rate - 700
    first = int(s.open(12, off)) + 6
    s.end = first + step * len(sweep) + 20
    for n, end in enumerate(sweep):
        j = first + step * n
        date = j - s.lat + off
        s.frame(s.tick(j) + end, udp(14337, packet([0x7fffff], *divmod(date, rate)), sport=9), 0, 1, date, 1, [0x7fffff])
        if n % 8 == 0:                                       # in the pause after it
            date = j + 1 - size + off
            words = [date + k & 0x3fffff | 0x100000 for k in range(size)]
            s.frame(s.tick(j) + 19500, udp(14336, packet(words, *divmod(date, rate)), sport=9), 0, 0, date, 1, words)
    return s


def way(size, rate):
    r = random.Random(size + rate)
    s = Scene(max(-(-rate // 1000), size + (24 if rate < 50000 else 48)), 2400, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 4)
    for o in range(OUTPUTS):
        s.output(o, 0, o % 4)
    off, sample = 3 * rate - 700, 1e9 / rate
    s.sent, s.longest = 0, 0
    for date in range((int(s.open(12, off)) // size + 1) * size, s.end - 300, size):
        words = [slot << 17 | date + off + k & 0x1ffff for k in range(size) for slot in range(4)]
        frame = udp(14336, packet(words, *divmod(date + off, rate)), sport=9)
        taken = s.tick(date + size)
        end = taken + r.choice((0, LEAVES)) + r.choice((0, WAITS, r.randrange(WAITS))) + 80 * (len(frame) + 12)
        j = int((end - s.tick(0)) / sample)                  # never where a sample begins: which one it is would be a matter of nanoseconds
        end = max(s.tick(j) + 1500, min(s.tick(j + 1) - 1500, end))
        s.frame(end, frame, 0, 0, date + off, 4, words)
        s.sent, s.longest = s.sent + 1, max(s.longest, end - taken)
    return s


def delays(rate):
    s = Scene(100, 1300, rate)
    s.c.at(3).write(LATENCY, s.lat)
    for f in range(4):
        s.c.rx_flow(f, 2)
    for o in range(OUTPUTS):
        s.output(o, o % 4, o // 4 % 2)
    off = 3 * rate - 700
    first = int(s.open(12, off)) + 6
    s.middle = 700
    for n, j in enumerate(range(first, 1200, 16)):           # `j`: the packets come there, in the middle of a sample, a third of one apart
        for f, ago in (0, 24 + n % 5), (1, 48 + n % 7), (2, 40 if n != 12 else 130):
            if f == 2 and j > s.middle - 20 or abs(j - s.middle) < 3:
                continue
            date = j + 4 * f - ago + off
            words = [f << 20 | slot << 17 | date + k & 0x1ffff for k in range(16) for slot in range(2)]
            s.frame(s.tick(j + 4 * f) + 5000, udp(14336 + f, packet(words, *divmod(date, rate)), sport=9), 0, f, date, 2, words)
    s.delays(s.middle, 100)
    return s


def early(rate):
    size, lat = 32, 216                                      # the most that found() of fw/rx.c takes
    s = Scene(lat, 2600, rate)
    s.c.at(3).write(LATENCY, s.lat)
    s.c.rx_flow(0, 2)
    for o in range(OUTPUTS):
        s.output(o, 0, o % 2)
    off = 3 * rate - 700
    s.turns = first, _, far = int(s.open(12, off)) // size * size + 10 * size, 1000, 1700
    for date in range(first, 2300, size):
        # Between the first sample and the end of the packet: 212 (2.2 ms at 96 kHz) at first, less and less from 1000 on, until its last sample is 38 ahead, then more.
        ago = 212 if date < 1000 else max(212 - (date - 1000) // size * 24, size - 1 - 38) if date < far else size - 1 - 40 - (date - far) // size % 8
        words = [slot << 17 | date + off + k & 0x1ffff for k in range(size) for slot in range(2)]
        s.frame(s.tick(date + ago) + 5000, udp(14336, packet(words, *divmod(date + off, rate)), sport=9), 0, 0, date + off, 2, words)
    return s


def build(name, path):
    """The scene called `name`; `path`: the capture for the scenes with packets of a real unit."""
    scene, number = re.match(r'([a-z]+)(\d*)', name).groups()
    if scene == 'capture':
        return capture(pcap(path), int(number))
    if scene in SIZES:
        return way(SIZES[scene], int(number))
    return {'flows': flows, 'switch': switch, 'rate': rates, 'chase': chase, 'burst': burst, 'latency': latency, 'edge': edge, 'now': now, 'delays': delays, 'early': early}[scene](int(number or 0))
