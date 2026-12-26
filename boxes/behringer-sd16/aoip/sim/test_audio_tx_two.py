#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Audio packets that leave through both ports: the same bits at the same instant but for the bytes that differ, a check sequence for each, and each port
switched on and off, or given another receiver, while the other one goes on.
usage: test_audio_tx_two.py prepare|check <scene> <folder>, scenes: those of test_audio_tx.py, the tables of flows at each rate

What happens to the flows of a table, in their order, one after the other again if there are more:
  first    on both ports from the start
  second   gets port B on the way: header of B, then the flow with it. Port A does not notice
  third    port A only
  fourth   gets another receiver on port A while port B goes on: off on A, header, on again
In between AUD_SEND_B is off for a while: port B falls silent after a whole packet. The processor sends its longest frames all the time, through port A in this bench."""
import struct
import sys

from audio_model import CTL, OFF, SEC, SEC_POS, Commands, tick_ns
from box import INPUTS
from frames import checksum, fcs_ok, play
from test_audio_tx import END, START, STOP, WHO, S, head, scene

PAUSE, AGAIN = 170, 240                                      # AUD_SEND_B off, on
COMES, OTHER, BACK = 290, 360, 420                           # port B for the second flow; the fourth leaves port A, and is there again
# AUD_SEND_B goes off in the middle of a packet: us from sample PAUSE on
MIDDLE = {'48000': -88, '44100': -260 if INPUTS == 32 else -250, '96000eight': -30, '96000sixteen': -55, '96000mixed': -35, '96000many': 6, '88200mixed': 15}
DIFFER = [*range(6), 8, *range(24, 34), 36, 37]              # bytes in which the packets on port B are others


def head_a(n, inputs, size):
    """The header of flow n & 7 on port A; with 8 more for its other receiver. Our own port stays that of the flow: port B has it from here."""
    a = head([b''], n, inputs, size)
    return a[:34] + struct.pack('>H', 14848 + (n & 7)) + a[36:]


def head_b(f, a):
    """The header of flow f on port B, from that on A: other receiver, our address there, another port."""
    ip = a[14:24] + bytes(2) + bytes([172, 31, 9, 1]) + bytes([172, 31, 200, 40 + f])
    ip = ip[:10] + struct.pack('>H', checksum(ip)) + ip[12:]
    return bytes([2, 0, 0, 0, 2, f]) + a[6:8] + bytes([a[8] ^ 3]) + a[9:14] + ip + a[34:36] + struct.pack('>H', 15000 + f) + a[38:]


def parts(table):
    """{flow: 'first' ..}"""
    return {f: ('first', 'second', 'third', 'fourth')[i % 4] for i, f in enumerate(table)}


def prepare(name, d):
    rate, table, offset = scene(name)
    c = Commands(rate)
    c.at(5)
    c.write(OFF, offset)
    c.write(SEC_POS, S * rate)
    c.write(SEC, S)
    late = max(3, rate // 16000)                             # samples in 5 us and more
    for f, part in parts(table).items():
        inputs, size = table[f]
        a = head_a(f, inputs, size)
        c.tx_flow(f, a, inputs, size)
        if part != 'second':
            c.tx_head_b(f, head_b(f, a))
        c.tx_ports(f, len(inputs), size, b=part in ('first', 'fourth'))
    c.at(START, 100).write(CTL, 6)
    c.at(PAUSE, 16 * MIDDLE[name]).write(CTL, 2)
    c.at(AGAIN, 50).write(CTL, 6)
    c.at(STOP - 200).read(CTL)
    for f, part in parts(table).items():
        inputs, size = table[f]
        if part == 'second':
            c.at(COMES, 20 * f).tx_head_b(f, head_b(f, head_a(f, inputs, size)))
            c.tx_ports(f, len(inputs), size)
        if part == 'fourth':
            c.at(OTHER, 20 * f).tx_ports(f, len(inputs), size, a=False)
            c.at(OTHER + late, 20 * f)
            for i, b in enumerate(head_a(8 + f, inputs, size)):
                c.write(10, f << 14 | i << 8 | b)
            c.at(BACK, 20 * f).tx_ports(f, len(inputs), size)
    for j in range(20, END - 40, 5):
        c.at(j, 7).frame(842)
    c.at(STOP + 2).write(CTL, 4)                             # AUD_SEND_B alone sends nothing
    c.save(d + '/cmd.txt', END)
    play(d + '/frames.hex', [])
    play(d + '/frames_b.hex', [])


def packets(path, rate, table, offset, port):
    """{(flow, sample counter of its first sample): (time, frame)}, every byte of each checked."""
    got, spare = {}, []
    for line in open(path):
        quiet, at, frame = line.split()
        at, frame = int(at) - 640, bytes.fromhex(frame)
        assert fcs_ok(frame) and int(quiet) >= 48, (path, 'check sequence or gap', at)
        if frame[:4] == b'\xaa\x55\xaa\x55':
            assert port == 0
            continue
        frame = frame[:-4]
        n = frame[33] - (40 if port else 30)
        f = n & 7
        inputs, size = table[f]
        a = head_a(n, inputs, size)
        assert frame[:43] == (head_b(f, a) if port else a), (port, n, frame[:43].hex())
        assert checksum(frame[14:34]) == 0 and len(frame) == 51 + 3 * len(inputs) * size
        date = int.from_bytes(frame[43:47], 'big') * rate + int.from_bytes(frame[47:51], 'big')
        j = date - offset & 0xffffffff
        for k in range(size):
            for s, i in enumerate(inputs):
                p = 51 + 3 * (k * len(inputs) + s)
                assert int.from_bytes(frame[p:p + 3], 'big') == (i << WHO | j + k if i else 0), (port, f, j, k, s)
        assert (f, j) not in got
        got[f, j] = at, frame
        spare += [(tick_ns(j + k + 32, rate) - at) / 1000 - 0.08 * (51 + 3 * len(inputs) * (k + 1)) for k in range(size)]
    return got, min(spare)


def check(name, d):
    rate, table, offset = scene(name)
    a, spare = packets(d + '/sent.txt', rate, table, offset, 0)
    b, spare_b = packets(d + '/sent_b.txt', rate, table, offset, 1)
    for key in set(a) & set(b):                              # both ports: one packet
        (at, x), (at_b, y) = a[key], b[key]
        assert at == at_b and all(x[i] == y[i] for i in range(len(x)) if i not in DIFFER), (key, at, at_b)
        assert [i for i in range(43) if x[i] != y[i]], key
    # Around a change either is right: a packet that is due waits for the rounds before it, 200 us at most, and the header of port B takes 2 samples to write.
    waits, writes = 12 * -(-rate // 48000) - min(0, MIDDLE[name]) * rate // 1_000_000, 6
    off = tick_ns(PAUSE, rate) + 1000 * MIDDLE[name] + 63
    assert any(at + 1000 < off < at + 80 * len(y) - 1000 for at, y in b.values()), 'AUD_SEND_B did not go off in the middle of a packet'
    count = {}
    for f, part in parts(table).items():
        size = table[f][1]
        ends = {j + size for g, j in set(a) | set(b) if g == f}
        assert max(ends) - min(ends) == size * (len(ends) - 1), f'flow {f}: a packet is missing on both ports'
        for port, there, on in (0, a, lambda t: part != 'fourth' or t < OTHER or t > BACK), \
                               (1, b, lambda t: (t < PAUSE or t > AGAIN) and (part in ('first', 'fourth') or part == 'second' and t > COMES)):
            for t in ends:                                   # t: when the packet is due
                if any(-waits <= t - x < writes for x in (PAUSE, AGAIN, COMES, OTHER, BACK)):
                    continue
                assert ((f, t - size) in there) == on(t), f'flow {f} ({part}), port {"AB"[port]}, due at sample {t}: {"missing" if on(t) else "should not be there"}'
            count[part, port] = count.get((part, port), 0) + sum(g == f for g, _ in there)
        if part == 'fourth':                                 # the other receiver, from then on and never before
            assert {x[33] >= 38 for (g, j), (_, x) in a.items() if g == f and j > BACK} == {True}
            assert {x[33] >= 38 for (g, j), (_, x) in a.items() if g == f and j < OTHER - size} == {False}
    assert min(spare, spare_b) > 0, 'the input ring has been overwritten'
    sent = int(open(d + '/read.txt').readline())
    assert sent >> 16 == 0 and 0 < sent & 0xffff < len(set(a) | set(b))
    print(f'OK transmission to both ports {name}: {len(a)} packets through A, {len(b)} through B, {len(set(a) & set(b))} of them the same at the same instant, '
          f'the ring keeps each sample for {min(spare, spare_b):.0f} us more')


if __name__ == '__main__':
    {'prepare': prepare, 'check': check}[sys.argv[1]](*sys.argv[2:])
