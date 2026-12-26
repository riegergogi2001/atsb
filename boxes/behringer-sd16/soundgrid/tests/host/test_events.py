#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The event log of the SD16 (fw/events.c, event_watch.c, peaks.c), read as the web page reads it. usage: test_events.py <nettest>"""
import json
import struct
import sys
from net_bench import *

EXE = sys.argv[1]
START, LINK, CLOCK, RATE, DAMAGED, GAP, LOST, SILENCE, CLIP, V48, QUEUE, SILENCE_AES, PORT = range(1, 14)


class Log(Bench):
    def __init__(self):
        super().__init__(EXE)
        lease(self, lease=0xffffffff)
        self.port = 1024
        self.seen = [1, 0, 0, 0, 0]

    def events(self):
        """(ms, kind, detail, how many, seconds) of every entry, the oldest first."""
        self.port += 1
        code, _, d = answer(Client(self, self.port, isn=self.port).run(GET % b'/e'))
        assert code == 200 and len(d) == 196 and 0 <= self.ms - struct.unpack('<I', d[:4])[0] < 2000
        e = [struct.unpack_from('<IBBBB', d, i) for i in range(4, 196, 8)]
        k = next((i for i, x in enumerate(e) if x[1]), len(e))
        assert all(x[1] for x in e[k:]) and not any(x[1] for x in e[:k]), 'empty entries come first'
        return e[k:]

    def look(self, ms, **k):
        """What main.c does every 50 ms."""
        names = ['links', 'damaged', 'gaps', 'queue', 'cuts']
        for n, v in k.items():
            self.seen[names.index(n)] = v
        self.ask('E %d %d %d %d %x %d' % (*self.seen, ms))


def test_log():
    b = Log()
    assert b.events() == []
    b.ask('N 5 0 0 100')
    assert b.events() == [], 'none happened'
    # Joined while they follow each other within 2 s, by kind and detail.
    for ms, kind, detail, n in ((1000, 5, 0, 1), (1500, 6, 0, 1), (2900, 5, 0, 2), (4800, 5, 0, 1), (4900, 5, 1, 1), (7900, 5, 0, 1)):
        b.ask('N %d %d %d %d' % (kind, detail, n, ms))
    assert b.events() == [(1000, 5, 0, 4, 3), (1500, 6, 0, 1, 0), (4900, 5, 1, 1, 0), (7900, 5, 0, 1, 0)], b.events()
    b.ask('N 7 2 60000 8000'), b.ask('N 7 2 60000 8001')
    assert b.events()[-1] == (8000, 7, 2, 255, 0)
    # A fault that goes on is one line, and does not push out the rest.
    for ms in range(10000, 200000, 500):
        b.ask('N 6 0 1 %d' % ms)
    e = b.events()
    assert len(e) == 6 and e[-1] == (10000, 6, 0, 255, 189), e
    for ms in range(200000, 600000, 1000):
        b.ask('N 6 0 1 %d' % ms)
    assert 7 <= len(b.events()) <= 8
    # Full: the oldest go.
    for i in range(30):
        b.ask('N 9 %d 1 %d' % (i % 24, 700000 + 5000 * i))
    e = b.events()
    assert len(e) == 24 and [x[0] for x in e] == [700000 + 5000 * i for i in range(6, 30)]
    # Two readers see the same, and across the end of the milliseconds events still join.
    assert b.events() == e
    b.ask('N 1 1 1 4294967000'), b.ask('N 1 1 1 100')
    assert b.events()[-1] == (4294967000, 1, 1, 2, 0)
    b.close()


def test_long():
    """A fault that goes on, at every pace that joins and across the end of the milliseconds: the time it lasted stops at 255 s,
    where the entry is closed and the next one goes on from there. Nothing may hang: the bench stops after 5 s."""
    for first in (1000, 0xffffffff - 100000):
        for pace in (50, 999, 1000, 1001, 1300, 1999, 2000, 2001, 2500, 2999):
            b = Log()
            b.ms = first
            times = range(0, 600001, pace)
            for t in times:
                b.ask('N 6 0 1 %d' % (first + t & 0xffffffff))
            b.ms = first + times[-1] & 0xffffffff
            # What the list must say, from the times alone: joined while less than 3 s from the last whole second, closed at 255.
            want = []
            for t in times:
                if want and want[-1][2] < 255 and t - want[-1][0] - 1000 * want[-1][2] < 3000:
                    want[-1][1] += 1
                else:
                    want.append([t, 1, 0])
                want[-1][2] = min(255, (t - want[-1][0]) // 1000)
            assert b.events() == [(first + t & 0xffffffff, 6, 0, min(255, n), s) for t, n, s in want[-24:]], (first, pace, b.events()[-3:], want[-3:])
            assert pace > 2000 or 3 <= len(want) <= 4 and all(s == 255 for _, _, s in want[:-1])
            b.close()
    # The last step can pass 255 s by up to 2: from 254 to 256.
    b = Log()
    for t in [*range(0, 254001, 2000), 256500]:
        b.ask('N 6 0 1 %d' % (1000 + t))
    b.ms = 260000
    assert b.events() == [(1000, 6, 0, 129, 255)], b.events()
    # A time before that of the entry, by a reader that took its clock earlier: another entry, no endless count.
    b.ask('N 7 0 1 300000'), b.ask('N 7 0 1 299990')
    b.ms = 300500
    assert [x[0] for x in b.events()[1:]] == [300000, 299990]
    b.close()


def test_watch():
    b = Log()
    b.ask('D 0 0 0 3 0 0 0 48000 2')
    # What the counters hold at the start is not an event. The mode, the link and the rate are.
    b.look(1000, damaged=7, gaps=8, queue=9, cuts=0x00101403)
    assert [(k, d) for _, k, d, _, _ in b.events()] == [(START, 2), (LINK, 1), (RATE, 48)]
    n = len(b.events())

    def new(ms, **k):
        nonlocal n
        b.look(ms, **k)
        e = b.events()
        was, n = n, len(e)
        return [x[1:4] for x in e[was:]]
    assert new(2000) == []
    assert new(5000, damaged=9) == [(DAMAGED, 0, 2)] and new(9000, gaps=0x8000) == [(GAP, 0, 255)] and new(12000, queue=10) == [(QUEUE, 0, 1)]
    assert new(20000, damaged=65535) == [(DAMAGED, 0, 255)]
    assert new(30000, damaged=1) == [(DAMAGED, 0, 2)], 'the counter wraps'
    assert new(35000, cuts=0x00548c04) == [(SILENCE, 5, 1)] and new(40000, cuts=0x00000004) == []
    assert new(45000, cuts=0x08000001) == [(SILENCE, 0x80, 255)]
    assert json.loads(get(b, b'/s', 900)[2])['silence'] == 0x123, 'the longest is kept'
    assert new(46000, cuts=0x20000003) == [(SILENCE_AES, 2, 2)]
    b.ask('D 0 1 1 3 0 0 0 96000 2')
    assert new(50000) == [(CLOCK, 3, 1), (RATE, 96, 1)]
    b.ask('D 0 0 0 3 0 0 0 96000 2')
    assert new(55000, links=2) == [(LINK, 0, 1), (LINK, 3, 1), (CLOCK, 0, 1)]
    # Change-over to B, B gone as well, A back, change-over to A. The link of the port in use alone, bit 3, is no event.
    assert new(56000, links=14) == [(PORT, 1, 1)] and new(56100, links=4) == [(LINK, 2, 1)]
    assert new(57000, links=5) == [(LINK, 1, 1)] and new(57100, links=9) == [(PORT, 0, 1)] and new(57200, links=1) == []
    # 48 V: only what changes, after the fact.
    b.ask('V 3 1'), b.ask('V 15 1')
    assert new(60000) == [(V48, 0x83, 1), (V48, 0x8f, 1)]
    b.ask('V 3 0')
    assert new(65000) == [(V48, 3, 1)] and new(70000) == []
    b.close()


def test_clips():
    b = Log()
    b.look(1000)
    n = len(b.events())
    # Whoever reads the peak, LV1, the page or nobody: the clip is noted, and both still get the peak.
    b.ask('P 4 8388607'), b.ask('H 4'), b.look(2000)
    b.ask('P 20 8388608'), get(b, b'/s', 901), b.look(5000)
    b.ask('P 9 8388607'), b.ask('P 10 8388606')
    for i in range(28):
        b.look(8000 + 50 * i)
    e = b.events()[n:]
    assert [(k, d, c) for _, k, d, c, _ in e] == [(CLIP, 4, 1), (CLIP, 20, 1), (CLIP, 9, 1)] and 8000 <= e[2][0] < 9200, e
    b.ask('H 9')
    assert b.said == 'peak 8388607'
    assert json.loads(get(b, b'/s', 902)[2])['in'][9:11] == [0, 0]
    b.close()


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-40s OK' % name)
