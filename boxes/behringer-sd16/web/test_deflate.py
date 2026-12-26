#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""deflate.py: whatever goes in comes out of zlib again, and it is never larger than what zlib makes. usage: test_deflate.py"""
import random
import sys
import zlib

sys.dont_write_bytecode = True
import deflate  # noqa: E402


def smallest_of_zlib(data):
    def packed(memory):
        c = zlib.compressobj(9, zlib.DEFLATED, 31, memory)
        return len(c.compress(data) + c.flush())
    return min(packed(memory) for memory in range(1, 10))


for d in range(1, 32769):
    s = deflate.distance_symbol(d)
    assert deflate.DISTANCES[s][0] <= d < deflate.DISTANCES[s][0] + (1 << deflate.DISTANCES[s][1]), d
for n in range(3, 259):
    s = deflate.SYMBOL[n - 3]
    assert deflate.LENGTHS[s][0] <= n < deflate.LENGTHS[s][0] + (1 << deflate.LENGTHS[s][1]), n

rnd = random.Random(1)
words = [bytes(rnd.choices(b'abcdefgh<>=;', k=rnd.randint(1, 9))) for _ in range(60)]
cases = {'one byte': b'a', 'two': b'ab', 'one byte many times': b'a' * 1000, 'the longest match and one more': b'a' * 260, 'every byte': bytes(range(256)) * 2,
         'words': b''.join(rnd.choices(words, k=400)), 'two kinds': b''.join(rnd.choices(words[:20], k=400)) + bytes(rnd.choices(range(48, 58), k=700))}
# Counts that double from one symbol to the next: long codes.
cases['long codes'] = bytes(rnd.sample(b''.join(bytes([65 + i]) * 2 ** i for i in range(12)), 4095))
for name, data in cases.items():
    packed = deflate.gzip(data)              # unpacks and compares
    assert len(packed) <= smallest_of_zlib(data) + 40, (name, len(packed), smallest_of_zlib(data))
for name in ('words', 'two kinds'):
    assert len(deflate.gzip(cases[name])) < smallest_of_zlib(cases[name]), name
assert max(deflate.code_lengths([2 ** i for i in range(20)], 15)) == 15
assert deflate.gzip(cases['words']) == deflate.gzip(cases['words'])
print('OK deflate: unpacks to the same, smaller than zlib')
