#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Audio packets that leave: every field against the capture of a real unit, every sample, a new second, the switch.
usage: test_audio_tx.py prepare|check <scene> <folder> <dante_audio_multicast.pcap>

  48000, 44100     32 slots, the most that txflow.c gives up to 48 kHz; one flow gets another receiver on the way
  96000eight, 96000sixteen, 96000mixed, 96000many, 88200mixed
                   the fullest tables of flows that docs/interfaces.md allows above 48 kHz: packets of 8 samples, of 16, and both
In all of them the processor sends its longest frames all the time."""
import re
import struct
import sys

from audio_model import CTL, OFF, RATE, SEC, SEC_POS, Commands, tick_ns
from box import GATE_INPUTS, INPUTS, ours
from frames import checksum, fcs_ok, pcap, play

S = 0x12345678                                               # second; it ends at sample START + 150
START, STOP, END = 60, 580, 640                             # AUD_SEND opens, closes, end; sample counter
ALL = list(range(1, 17))
# Flow: the inputs in its slots, samples in a packet
SLOW = {0: (ALL[:8], 16), 1: ([9, 0, 16, 1], 8), 2: ([3], 8), 3: ([10, 11, 12, 13, 14], 16), 4: ([15, 15], 16), 5: (ALL[7::-1], 8), 7: ([16, 1, 0, 2], 16)}
FAST = {'eight': {1: (ALL[:4], 8), 3: (ALL[4:8], 8), 4: (ALL[8:12], 8), 6: (ALL[12:], 8)},
        'sixteen': {0: (ALL[:8], 16), 3: (ALL[8:], 16), 7: ([16, 0, 3, 5, 7, 9], 16)},
        'mixed': {0: (ALL[:8], 16), 2: ([11], 8), 5: (ALL[8:], 16), 7: ([4, 0, 13], 16)},
        # The worst for the ring: the last packet as late as can be, and in it the input that is stored first
        'many': {f: (inputs, 16) for f, inputs in enumerate((ALL[1:4], ALL[4:7], ALL[7:10], ALL[10:12], ALL[12:14], ALL[14:], ALL[:1]))}}
AGAIN = 340                                                  # flow 2 of SLOW gets another receiver and other channels there
IN2 = [16, 12]


def round_bytes(table):
    """What one round of all flows takes on the line, and the same with packets of 8 samples counted twice: they leave twice as often."""
    each = [(75 + 3 * len(inputs) * size, size) for inputs, size in table.values()]
    return sum(n for n, _ in each), sum(n * 16 // size for n, size in each)


if INPUTS == 32:                                             # up to 48 kHz each input once, in 8 flows of 4; above, half of them, the odd ones of the upper 16 and the even ones of the lower
    SLOW, IN2 = {f: (list(range(4 * f + 1, 4 * f + 5)), 8 if f % 3 else 16) for f in range(8)}, [32, 12]
    ours = lambda i: i + 16 if i % 2 else i                  # noqa: E731
for table in FAST.values() if INPUTS == 32 else (SLOW, *FAST.values()):       # an SD8 sends the same flows, from the inputs that it has
    table.update({f: ([ours(i) for i in inputs], size) for f, (inputs, size) in table.items()})
if INPUTS != 32:
    IN2 = [ours(i) for i in IN2]
WHO = 18 if INPUTS == 32 else 19                             # the place of the input in a sample of the bench, above the time

for table in FAST.values():
    assert round_bytes(table)[0] <= 1300 and round_bytes(table)[1] <= 1400 and max(round_bytes(table)) > 1270, round_bytes(table)


def head(real, f, inputs, samples):
    """The 43 bytes that the processor writes. Flow 0: those of the real unit."""
    if f == 0 and len(real) == 51 + 3 * len(inputs) * samples:
        return real[:43]
    n = 9 + 3 * len(inputs) * samples
    ip = struct.pack('>BBHHHBBH4s4s', 0x45, 0xb8, 28 + n, 0, 0, 64, 17, 0, bytes([192, 168, 7, 20]), bytes([192, 168, 7, 30 + f]))
    ip = ip[:10] + struct.pack('>H', checksum(ip)) + ip[12:]
    return bytes([2, 0, 0, 0, 1, f]) + bytes.fromhex('02533d1234560800') + ip + struct.pack('>HHHH', 14848 + f, 14336 + f, 8 + n, 0) + b'\x02'


def scene(name):
    """Sample rate, flows, network sample number - sample counter."""
    rate, table = re.match(r'(\d+)(\w*)', name).groups()
    return int(rate), FAST[table] if table else SLOW, (S + 1) * int(rate) - (START + 150) & 0xffffffff


def prepare(name, d, real):
    rate, table, offset = scene(name)
    c = Commands(rate)
    c.at(5)
    c.write(OFF, offset)
    c.write(SEC_POS, (S - 3) * rate)                         # three seconds old: it must catch up
    c.write(SEC, S - 3)
    for f, (inputs, size) in table.items():
        c.tx_flow(f, head(real, f, inputs, size), inputs, size)
    c.at(START, 200 if rate == RATE else 100).write(CTL, 2)
    if table is SLOW:
        c.at(AGAIN).tx_flow(2, head(real, 9, IN2, 16), IN2, 16)
    c.at(STOP - 200).read(CTL)
    # Frames of the processor all the time, 842 bytes, the longest it sends: 69 us on the wire each.
    for j in range(20, END - 40, 5):
        c.at(j, 7).frame(842)
    # Closed while a packet is under way: 40 us after the round that begins at STOP - 1, at 48 kHz.
    c.at(STOP + 2).write(CTL, 0)
    c.save(d + '/cmd.txt', END)
    play(d + '/frames.hex', [])
    play(d + '/frames_b.hex', [])


def check(name, d, real):
    rate, table, offset = scene(name)
    second = (S + 1) * rate
    seen, wait, spare, last_end, own, across = {}, [], [], 0, 0, 0
    sent = {i for inputs, _ in table.values() for i in inputs} - {0}
    assert sent <= set(range(1, INPUTS + 1)) and len(sent) == min(INPUTS, 16 if table is not SLOW else 32), 'every input of the box, or as many as the line has room for'
    for line in open(d + '/sent.txt'):
        quiet, at, frame = line.split()
        at, frame = int(at) - 640, bytes.fromhex(frame)
        assert fcs_ok(frame) and int(quiet) >= 48, 'FCS or gap'
        if frame[:4] == b'\xaa\x55\xaa\x55':
            own += 1
            continue
        frame = frame[:-4]
        # Each field alone, as a receiver reads it
        assert frame[12:15] == b'\x08\x00\x45' and frame[23] == 17
        assert checksum(frame[14:34]) == 0, 'IPv4 checksum'
        ip_len, udp_len, udp_sum, two, sec, smp = *struct.unpack('>H', frame[16:18]), *struct.unpack('>HHBII', frame[38:51])
        assert (ip_len, udp_len, udp_sum, two) == (len(frame) - 14, len(frame) - 34, 0, 2)
        f = frame[33] - 30 if frame[26:29] == bytes([192, 168, 7]) else 0
        if f == 0 and frame[:6] == real[:6]:                 # beside the real packet: only the time and the samples differ
            assert frame[:43] == real[:43] and len(frame) == len(real) == 435
        inputs, size = (IN2, 16) if f == 9 else table[f]
        assert frame[:43] == head(real, f, inputs, size)
        assert len(frame) == 51 + 3 * len(inputs) * size
        date = sec * rate + smp & 0xffffffff
        assert smp < rate and date % size == 0 and sec in (S, S + 1), (f, sec, smp)
        across += smp + size > rate                          # its second is that of its first sample
        flow = seen.setdefault(f, [])
        assert not flow or date == (flow[-1] + size & 0xffffffff), f'flow {f}: a packet is missing or twice'
        flow.append(date)
        j = date - offset & 0xffffffff                       # sample counter of the first sample
        assert START < j < END, 'a sample from before the switch'
        for n in range(size):
            for s, i in enumerate(inputs):
                p = 51 + 3 * (n * len(inputs) + s)
                got = int.from_bytes(frame[p:p + 3], 'big')
                assert got == (i << WHO | j + n if i else 0), f'flow {f} date {date} sample {n} slot {s}: {got:06x}'
        wait.append((at - tick_ns(j + size - 1, rate)) / 1000)
        assert wait[-1] > 0
        # The ring keeps 32 dates: until the place of each sample is taken again, from the end of its last byte on the line
        spare += [(tick_ns(j + n + 32, rate) - at) / 1000 - 0.08 * (51 + 3 * len(inputs) * (n + 1)) for n in range(size)]
        last_end, last_start = at + 80 * (len(frame) + 12), at
    for f, dates in seen.items():
        size = 16 if f == 9 else table[f][1]
        begin, end = (AGAIN if f == 9 else START), (AGAIN if f == 2 and table is SLOW else STOP)
        late = 10 * -(-rate // 48000)                        # samples in the 200 us
        # Off means at once: the packet of a round that still waited, up to 200 us behind the others, does not leave any more.
        assert (dates[0] - offset & 0xffffffff) - begin < 40 and end - (dates[-1] - offset & 0xffffffff) <= size + 9 + late, f'flow {f}'
        assert second % size or second & 0xffffffff in dates or f == 9, 'no packet begins with the new second'
    assert set(seen) == set(table) | ({9} if table is SLOW else set())
    assert (across > 0) == (second % 16 != 0), 'packets across the new second: at 44.1 and 88.2 kHz only'
    stop = tick_ns(STOP + 2, rate) + 300
    assert last_start < stop < last_end or rate != RATE, 'the switch did not fall into a packet'
    assert min(spare) > 0 and max(wait) < 17e6 / rate, 'the input ring has been overwritten'
    n = sum(map(len, seen.values()))
    log = open(d + '/vvp.log').read()
    hits = int(log.split('input ring: ')[1].split()[0])
    count = int(open(d + '/read.txt').read())
    assert 0 < count & 0xffff < n and count >> 16 == 0
    assert hits > 0, 'no collision in the input ring: that protection has not been tried'
    print(f'OK transmission {name}: {n} packets of {len(seen)} flows, {own} frames of the processor between them, last sample to start of packet '
          f'{min(wait):.0f} to {max(wait):.0f} us, the ring keeps each sample for {min(spare):.0f} us more, {across} packets across the second, {hits} collisions in the input ring harmless')


if __name__ == '__main__':
    what, name, folder, capture = sys.argv[1:]
    {'prepare': prepare, 'check': check}[what](name, folder, pcap(capture)[0])
