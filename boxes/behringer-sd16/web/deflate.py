# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""gzip for the web page, smaller than zlib makes it: the page lies in program memory, where every byte counts, and is packed once for
each build, so time does not matter. The same text always gives the same bytes. Any browser unpacks it: only how matches are chosen and
where a code table ends differs from zlib.

For each place in the text all useful matches are known (matches()). The cheapest way through the text follows from what each symbol
costs (cheapest()), and what the symbols cost from the way taken, so both are worked out in turns. Names: RFC 1951.
"""
import heapq
import math
import struct
import zlib

LENGTHS = [(3 + i, 0) for i in range(8)] + [(11 + (i % 4) * (2 << i // 4) + 8 * ((1 << i // 4) - 1), 1 + i // 4) for i in range(20)] + [(258, 0)]
DISTANCES = [(1 + i, 0) for i in range(4)] + [(1 + (2 + i % 2 << 1 + i // 2), 1 + i // 2) for i in range(26)]
ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
END = 256
SYMBOL = [max(i for i, (low, _) in enumerate(LENGTHS) if low <= n) for n in range(3, 259)]      # of a length, from 3 on


def distance_symbol(d):
    if d < 5:
        return d - 1
    n = (d - 1).bit_length() - 2
    return 2 * n + (d - 1 >> n)


def matches(data):
    """For each place: (length, distance) with the nearest distance for every length that is possible there."""
    last, found = {}, []
    for i in range(len(data)):
        here, best = [], 2
        for j in reversed(last.get(data[i:i + 3], ())):
            if i - j > 32768 or best == 258:
                break
            if data[j + best:j + best + 1] != data[i + best:i + best + 1]:
                continue
            n = 0
            while n < 258 and i + n < len(data) and data[i + n] == data[j + n]:
                n += 1
            here += [(k, i - j) for k in range(best + 1, n + 1)]
            best = max(best, n)
        last.setdefault(data[i:i + 3], []).append(i)
        found.append(here)
    return found


def cheapest(data, begin, end, found, literal, distance):
    """The way from `begin` to `end` with the fewest bits: a list of (length, distance), distance 0 for one byte as it is."""
    cost, step = [0.0] + [math.inf] * (end - begin), [None] * (end - begin + 1)
    for i in range(begin, end):
        at = cost[i - begin]
        c = at + literal[data[i]]
        if c < cost[i - begin + 1]:
            cost[i - begin + 1], step[i - begin + 1] = c, (1, 0)
        for n, d in found[i]:
            if i + n > end:
                break
            s, t = SYMBOL[n - 3], distance_symbol(d)
            c = at + literal[257 + s] + LENGTHS[s][1] + distance[t] + DISTANCES[t][1]
            if c < cost[i - begin + n]:
                cost[i - begin + n], step[i - begin + n] = c, (n, d)
    way, i = [], end - begin
    while i:
        way.append(step[i])
        i -= step[i][0]
    return way[::-1]


def count(data, begin, way):
    """How often each literal or length symbol and each distance symbol comes on the way."""
    literal, distance, i = [0] * 286, [0] * 30, begin
    literal[END] = 1
    for n, d in way:
        if d:
            literal[257 + SYMBOL[n - 3]] += 1
            distance[distance_symbol(d)] += 1
        else:
            literal[data[i]] += 1
        i += n
    return literal, distance


def code_lengths(counts, limit):
    """Bits of the best prefix code for the counts, none longer than `limit` (package-merge)."""
    coins = sorted((c, (s,)) for s, c in enumerate(counts) if c)
    bits = [0] * len(counts)
    if len(coins) < 2:                    # a code of one symbol has one bit
        for _, s in coins:
            bits[s[0]] = 1
        return bits
    row = coins
    for _ in range(limit - 1):
        row = list(heapq.merge(coins, [(a[0] + b[0], a[1] + b[1]) for a, b in zip(row[::2], row[1::2])]))
    for _, symbols in row[:2 * len(coins) - 2]:
        for s in symbols:
            bits[s] += 1
    return bits


def runs(bits):
    """Code lengths as (symbol, extra bits, their value), with runs shortened where that pays."""
    out, i = [], 0
    while i < len(bits):
        n = 1
        while i + n < len(bits) and bits[i + n] == bits[i]:
            n += 1
        i += n
        v = bits[i - 1]
        if v:
            out.append((v, 0, 0))
            n -= 1
        while n >= (3 if v or n < 11 else 11):
            k = min(n, 6 if v else 138 if n > 10 else 10)
            if v and 0 < n - k < 3 and n > 6:
                k = n - 3                 # 7 as 4 + 3, not as 6 + 1
            out.append((16, 2, k - 3) if v else (18, 7, k - 11) if k > 10 else (17, 3, k - 3))
            n -= k
        out += [(v, 0, 0)] * n
    return out


class Bits:
    """Bits in the order of deflate: the first one is the lowest of a byte."""
    def __init__(self):
        self.value = self.n = 0

    def put(self, value, n):
        self.value |= value << self.n
        self.n += n

    def code(self, symbol, bits):
        """One symbol of the code with these lengths, highest bit first."""
        n, code = bits[symbol], 0
        for k in range(1, n + 1):
            code = code + sum(1 for b in bits if b == k - 1 and b) << 1
        code += sum(1 for b in bits[:symbol] if b == n)
        self.put(int(format(code, '0%db' % n)[::-1], 2), n)


def head(literal, distance):
    """What a block says of its two codes: the runs, the code for them, how many of its lengths are told."""
    nl, nd = max(i for i, b in enumerate(literal) if b) + 1, max([i for i, b in enumerate(distance) if b] + [0]) + 1
    rows = runs(literal[:nl] + distance[:nd])
    bits = code_lengths([sum(1 for r in rows if r[0] == s) for s in range(19)], 7)
    return nl, nd, rows, bits, max(4, max(i for i, s in enumerate(ORDER) if bits[s]) + 1)


def size(counts):
    """Bits of a block with these counts."""
    literal, distance = code_lengths(counts[0], 15), code_lengths(counts[1], 15)
    _, _, rows, bits, told = head(literal, distance)
    return (17 + 3 * told + sum(bits[s] + n for s, n, _ in rows) + sum(c * b for c, b in zip(counts[0], literal)) +
            sum(c * b for c, b in zip(counts[1], distance)) + sum(c * LENGTHS[s][1] for s, c in enumerate(counts[0][257:])) +
            sum(c * DISTANCES[s][1] for s, c in enumerate(counts[1])))


def price(counts):
    """What each symbol costs, in parts of a bit; one that did not come costs as if it had come once."""
    total = sum(counts) or 1
    return [math.log2(total / max(c, 1)) for c in counts]


def block(data, begin, end, found, turns):
    """The best way found through one block, as (bits, way)."""
    literal, distance = [8.0] * 286, [5.0] * 30
    best = None
    for _ in range(turns):
        way = cheapest(data, begin, end, found, literal, distance)
        counts = count(data, begin, way)
        bits = size(counts)
        if best and bits >= best[0]:
            # Going round in circles: half of the old prices keeps it moving.
            literal = [(a + b) / 2 for a, b in zip(literal, price(counts[0]))]
            distance = [(a + b) / 2 for a, b in zip(distance, price(counts[1]))]
        else:
            literal, distance = price(counts[0]), price(counts[1])
        if not best or bits < best[0]:
            best = bits, way
    return best


def blocks(data, found, step=256, turns=4):
    """Where a new code table pays: the ends of the blocks, from a grid of `step` bytes, each then moved to its best place."""
    grid = list(range(0, len(data), step)) + [len(data)]
    # The way through the whole text prices every piece well enough for the choice.
    way = block(data, 0, len(data), found, turns)[1]
    places, at = [0], 0
    for n, _ in way:
        at += n
        places.append(at)
    cuts = sorted({min(places, key=lambda p: abs(p - g)) for g in grid})
    index = {p: i for i, p in enumerate(places)}
    best, came = {0: 0}, {}
    for j, end in enumerate(cuts[1:], 1):
        best[end], came[end] = min((best[b] + size(count(data, b, way[index[b]:index[end]])), b) for b in cuts[:j])
    ends = [len(data)]
    while came[ends[-1]]:
        ends.append(came[ends[-1]])
    return ends[::-1]


def deflate(data, turns=30):
    found = matches(data)
    out, begin, ends = Bits(), 0, blocks(data, found)
    for end in ends:
        way = block(data, begin, end, found, turns)[1]
        counts = count(data, begin, way)
        literal, distance = code_lengths(counts[0], 15), code_lengths(counts[1], 15)
        nl, nd, rows, bits, told = head(literal, distance)
        out.put(int(end == len(data)) | 2 << 1, 3)
        out.put(nl - 257 | nd - 1 << 5 | told - 4 << 10, 14)
        for s in ORDER[:told]:
            out.put(bits[s], 3)
        for s, n, value in rows:
            out.code(s, bits)
            out.put(value, n)
        for n, d in way:
            if d:
                s, t = SYMBOL[n - 3], distance_symbol(d)
                out.code(257 + s, literal)
                out.put(n - LENGTHS[s][0], LENGTHS[s][1])
                out.code(t, distance)
                out.put(d - DISTANCES[t][0], DISTANCES[t][1])
            else:
                out.code(data[begin], literal)
            begin += n
        out.code(END, literal)
    return out.value.to_bytes((out.n + 7) // 8, 'little')


def gzip(data):
    """`data` as a gzip file without a name or a date."""
    packed = b'\x1f\x8b\x08\0\0\0\0\0\x02\xff' + deflate(data) + struct.pack('<II', zlib.crc32(data), len(data))
    assert zlib.decompress(packed, 31) == data
    return packed
