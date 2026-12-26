# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""AES3 receiver for the benches: from the moments when a wire changes to frames, written from the standard (AES3-1992,
amendments 1 and 2) and not from the transmitter. It gets no clock: like a real receiver it works out the length of a
half bit from the line, and finds the subframes by the preambles, the only places with a pulse of three halves.

    frames(edges)       [(time, sub A, sub B)...]: every frame, each subframe a Sub; raises Malformed at the first fault
    blocks(frames)      [(first frame, status bytes)...]: complete blocks of 192 frames, CRC and flags checked
"""
from collections import namedtuple

Sub = namedtuple('Sub', 'pcm valid user status')
# Lengths of the pulses of each preamble, in half bits
PREAMBLES = {(3, 3, 1, 1): 'X', (3, 2, 1, 2): 'Y', (3, 1, 1, 3): 'Z'}


class Malformed(Exception):
    pass


def crcc(data):
    """Annex B: x^8 + x^4 + x^3 + x^2 + 1, all ones at first, bits in the order of transmission. Bit 0 of the byte
    returned is sent first."""
    reg = [1] * 8                            # reg[7] is the x^8 end
    for i in range(8 * len(data)):
        back = reg[7] ^ (data[i >> 3] >> (i & 7) & 1)
        reg = [back, reg[0], reg[1] ^ back, reg[2] ^ back, reg[3] ^ back, reg[4], reg[5], reg[6]]
    return sum(b << i for i, b in enumerate(reversed(reg)))


# The two examples of annex B
assert crcc(bytes([0x3D, 0x02, 0, 0, 0x02]) + bytes(18)) == int('11011001'[::-1], 2)
assert crcc(bytes([0x01]) + bytes(22)) == int('01001100'[::-1], 2)


def lengths(edges):
    """Time and length in half bits of each pulse. The half bit is followed slowly, as a PLL would; a pulse that is not
    a whole number of them within a quarter is a fault."""
    start = sorted(b - a for a, b in zip(edges[:400], edges[1:400]))
    unit = start[len(start) // 16]           # the shortest ones are single halves
    for a, b in zip(edges, edges[1:]):
        n = round((b - a) / unit)
        if not 1 <= n <= 3 or abs((b - a) / unit - n) > 0.25:
            raise Malformed('pulse of %.2f half bits at %d' % ((b - a) / unit, a))
        unit += (((b - a) / n) - unit) / 64
        yield a, n


def subframe(pulses, i):
    """Subframe that starts at pulse i: (its preamble, Sub, index after it)."""
    kind = PREAMBLES.get(tuple(n for _, n in pulses[i:i + 4]))
    if not kind:
        raise Malformed('no preamble at %d: %s' % (pulses[i][0], [n for _, n in pulses[i:i + 4]]))
    i += 4
    bits = []
    while len(bits) < 28:
        n = pulses[i][1]
        if n == 2:
            bits.append(0); i += 1
        elif n == 1 and pulses[i + 1][1] == 1:
            bits.append(1); i += 2
        else:
            raise Malformed('bit %d of the subframe is not biphase mark at %d' % (len(bits) + 4, pulses[i][0]))
    if sum(bits) & 1:
        raise Malformed('parity at %d' % pulses[i][0])
    return kind, Sub(sum(b << k for k, b in enumerate(bits[:24])), not bits[24], bits[25], bits[26]), i


def frames(edges):
    pulses, out = list(lengths(edges)), []
    i = next(k for k in range(len(pulses)) if tuple(n for _, n in pulses[k:k + 4]) in ((3, 3, 1, 1), (3, 1, 1, 3)))
    since = None                             # frames since the start of the block
    while i + 130 < len(pulses):
        t = pulses[i][0]
        kind, a, i = subframe(pulses, i)
        if kind == 'Y':
            raise Malformed('second subframe where the first one belongs at %d' % t)
        if since is not None and (kind == 'Z') != (since == 192):
            raise Malformed('block of %d frames at %d' % (since, t))
        since = 1 if kind == 'Z' else None if since is None else since + 1
        second, b, i = subframe(pulses, i)
        if second != 'Y':
            raise Malformed('no second subframe at %d' % t)
        out.append((t, kind == 'Z', a, b))
    return out


def blocks(fr):
    out = []
    starts = [k for k, f in enumerate(fr) if f[1]]
    for k in starts:
        part = fr[k:k + 192]
        if len(part) < 192:
            break
        sides = []
        for s in (2, 3):
            data = bytes(sum(part[8 * i + b][s].status << b for b in range(8)) for i in range(24))
            if crcc(data[:23]) != data[23]:
                raise Malformed('CRC of the channel status at %d: %s' % (part[0][0], data.hex()))
            sides.append(data)
        if sides[0] != sides[1]:
            raise Malformed('the two channels do not say the same at %d' % part[0][0])
        out.append((k, sides[0]))
    return out


RATES = {44100: (0b10, 0), 48000: (0b01, 0), 88200: (0b00, 0b1010), 96000: (0b00, 0b0010)}   # bits "6 7" and "6543"


def says(status):
    """Rate in Hz that a channel status gives, once everything else in it is what these outputs send: professional, linear PCM,
    no emphasis, two-channel mode, 24 bits in the 24-bit range."""
    bit = lambda byte, *n: [status[byte] >> k & 1 for k in n]
    if bit(0, 0, 1, 2, 3, 4, 5) != [1, 0, 1, 0, 0, 0] or bit(1, 0, 1, 2, 3) != [0, 0, 0, 1] or status[1] >> 4 \
            or bit(2, 0, 1, 2) != [0, 0, 1] or bit(2, 3, 4, 5) != [1, 0, 1] or bit(2, 6, 7) != [0, 0] or any(bit(4, 0, 1, 2, 7)) \
            or any(status[5:23]) or status[3]:
        raise Malformed('channel status %s' % status.hex())
    b6, b7 = bit(0, 6, 7)
    got = (b6 << 1 | b7, status[4] >> 3 & 15)
    return next((r for r, v in RATES.items() if v == got), None)


def wires(path, column=0):
    """aes.txt: the moments when each pair changes, and whether its two wires are opposite whenever it runs. Both wires low:
    the output is off. The pulses cut by its start and its end are left out. `column`: which number of the line is the time;
    5 is the cycle of the PLL in tb_top."""
    edges, last, mirrored = ([], []), [None, None], True
    for line in open(path):
        v = line.split()
        t = int(v[column])
        for k in (0, 1):
            a, b = v[1 + 2 * k], v[2 + 2 * k]
            mirrored &= a != b or a == '0'
            on = a != b
            if on and last[k] and a != last[k]:
                edges[k].append(t)
            last[k] = a if on else None
    return edges, mirrored
