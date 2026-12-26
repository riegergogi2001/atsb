# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What the audio block must do, written a second time in Python: when a sample begins, what the outputs play, and the values that the
registers of fw/hal.h take. Used by test_audio_tx.py, test_audio_rx.py and test_top.py. Every time is for a sample rate, 48 kHz unless said
otherwise."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tests'))         # for whoever imports this: box.py
from box import GATE_OUTPUTS, tx_slot  # noqa: E402

RATE = 48000
CTL, OFF, LATENCY, SEC_POS, SEC, LOOK, OUTPUT, RX_FLOW, TX_FLOW, TX_SLOT, TX_HEAD, RX_FLOW_B, TX_HEAD_B = range(13)
FROM_B, COUNT_B = 6, 7                                       # read; the first five of the list above read other things than they write
PEAK_SEL = 29
LOOK_DELAY = 16                                              # beside the flow in LOOK


def tick_cycle(j, rate=RATE):
    """Cycle of 16 MHz at whose end the sample counter becomes j."""
    return -(-j * 16_000_000 // rate)


def tick_ns(j, rate=RATE):
    return 31.25 + 62.5 * (tick_cycle(j, rate) - 1)


def signed(v, bits=24):
    return v - (1 << bits) if v >> (bits - 1) else v


class Commands:
    """What the processor does, for cmd.txt of the bench."""

    def __init__(self, rate=RATE):
        self.lines, self.rate = [], rate

    def at(self, sample, extra=0):
        self.now = tick_cycle(sample, self.rate) + extra
        return self

    def write(self, reg, value):
        self.lines.append((self.now, 0, reg, value & 0xffffffff))
        self.now += 4

    def read(self, reg):
        self.lines.append((self.now, 1, reg, 0))
        self.now += 4

    def delays(self):
        """Takes delay and late packets of every flow: 8 values."""
        for f in range(8):
            self.write(LOOK, f | LOOK_DELAY)
            self.read(SEC)

    def link_b(self, there):
        self.lines.append((self.now, 4, 0, there))

    def frame(self, n):
        self.lines.append((self.now, 2, 0, n))

    def tx_flow(self, f, head, inputs, samples):
        self.write(TX_FLOW, f << 8)
        for s, i in enumerate(inputs):
            self.write(TX_SLOT, f << 8 | s << 5 | tx_slot(i))
        for i, b in enumerate(head):
            self.write(TX_HEAD, f << 14 | i << 8 | b)
        self.write(TX_FLOW, f << 8 | (16 if samples == 16 else 0) | len(inputs))

    def rx_flow(self, f, slots, group=None, reg=RX_FLOW):
        self.write(reg, f << 24 | slots << 16 | (1 << 20 | (group[1] == 254) << 21 | group[2] << 8 | group[3] if group else 0))

    def tx_ports(self, f, slots, samples, b=True, a=True):
        """The size of a flow again, with the ports through which it leaves."""
        self.write(TX_FLOW, f << 8 | (not a) << 6 | b << 5 | (16 if samples == 16 else 0) | slots)

    def tx_head_b(self, f, head):
        """All 43 bytes: the gateware takes those that can differ."""
        for i, b in enumerate(head):
            self.write(TX_HEAD_B, f << 14 | i << 8 | b)

    def output(self, o, flow, slot):
        self.write(OUTPUT, o << 8 | 128 | flow << 4 | slot)

    def save(self, path, end):
        lines = sorted(self.lines, key=lambda l: l[0]) + [(tick_cycle(end, self.rate), 3, 0, 0)]
        with open(path, 'w') as f:
            f.writelines('%d %d %d %x\n' % l for l in lines)


class Output:
    """One output: level.v at 0 dB with its fades, and the count that makes it silent."""

    def __init__(self):
        self.gain, self.prev, self.tail, self.alive, self.gaps = 8192, 0, 0, 0, 0

    def play(self, sample):
        """`sample` = None: it is missing."""
        there = sample is not None
        self.gaps += there and 0 < self.alive < 255
        live = there or self.alive > 0
        self.alive = 255 if there else max(0, self.alive - 1)
        source = self.tail if there else self.prev
        fade = 0 if not live else source - 1 if 0 < source < 16 else source - (source >> 4)
        v = (sample * self.gain + 4096 >> 13 if there else 0) + fade
        v = max(-1 << 23, min((1 << 23) - 1, v))
        self.gain = min(8192, self.gain + 64) if there else 0
        self.prev, self.tail = v, fade
        return v


class Counts:
    """What is counted of the packets of one port."""

    def __init__(self):
        self.kept = self.late = 0
        self.least, self.count, self.size = 255, [0] * 8, [0] * 8


class Delays:
    """Largest delay and late packets of each flow since they were last taken. Of a packet that both networks bring, the first copy alone."""

    def __init__(self):
        self.last, self.owner = [0] * 8, [0] * 8             # date of the last packet counted, of 10 bits, and its port
        self.sums = [[0, 0] for _ in range(8)]

    def packet(self, flow, port, date, age, lat):
        """`age`: date of the first sample minus the time at which the packet had come, in samples."""
        sums = self.sums[flow]
        if not -255 <= age <= 16:                            # another time: its date says nothing
            sums[1] += self.owner[flow] == port
        elif self.owner[flow] == port or 0 < (date - self.last[flow]) % 1024 < 512:
            self.last[flow], self.owner[flow] = date, port
            sums[0], sums[1] = max(sums[0], -age), sums[1] + (age + lat < 1)

    def take(self):
        """As the gateware gives them: {delay, late packets}."""
        words = [delay << 16 | late for delay, late in self.sums]
        self.sums = [[0, 0] for _ in range(8)]
        return words


class Player(Counts):
    """The outputs of the audio block (12, of which an SD8 uses 8 and the others must stay silent, or 16), with the counts of port A. take() a packet when its last bit has come, step() once per sample."""

    def __init__(self, lat):
        super().__init__()
        self.lat, self.off, self.on = lat, 0, False
        self.out, self.ring = [Output() for _ in range(GATE_OUTPUTS)], [{} for _ in range(GATE_OUTPUTS)]
        self.b = Counts()                                    # of port B
        self.early = 0                                       # packets of both whose end was more than 255 samples ahead
        self.delays, self.taken = Delays(), []               # `taken`: what each reading of them gave

    def take(self, sample, flow, date, slots, words, outputs, of=None):
        """`sample`: counter when it ended; `outputs`: {output: slot} of this flow; `of`: the counts of its port."""
        of = of or self
        if not self.on:
            return
        age = signed(date - (sample + self.off) & 0xffffffff, 32)
        self.delays.packet(flow, of is self.b, sample + self.off + age, age, self.lat)
        if not -255 <= age <= 16:
            of.late += 1
            return
        rel = age + self.lat
        of.kept += 1
        of.count[flow] += 1
        of.size[flow] = min(512, len(words))
        of.late += rel < 1
        of.least = min(of.least, max(0, min(254, rel)))
        self.early += rel + min(64, -(-len(words) // slots)) - 1 > 255
        for o, slot in outputs.items():
            for k, v in enumerate(words[slot::slots][:64]):
                if 1 <= rel + k <= 255:
                    self.ring[o][date + k & 0xffffffff] = signed(v)

    def step(self, sample):
        play = sample + self.off - self.lat & 0xffffffff
        return [out.play(ring.pop(play, None) if self.on else None) for out, ring in zip(self.out, self.ring)]
