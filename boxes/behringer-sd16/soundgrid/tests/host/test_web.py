#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The web page of the SD16 and the TCP under it (fw/net_tcp.c, web.c, web_state.c, peaks.c), with losses, repetitions and
frames out of order. usage: test_web.py <nettest>"""
import gzip
import json
import random
import shutil
import subprocess
import sys
from net_bench import *

EXE = sys.argv[1]


def start():
    b = Bench(EXE)
    lease(b, lease=0xffffffff)
    return b


def test_page_and_errors():
    b = start()
    code, h, body = get(b, b'/', 1025)
    page = gzip.decompress(body)
    assert code == 200 and h['Content-Encoding'] == 'gzip' and h['Content-Type'] == 'text/html' and page.startswith(b'<!doctype html>')
    assert h['X-Frame-Options'] == 'DENY', 'another site must not lay the page under its own buttons'
    assert b'AbortSignal.timeout' not in page, 'missing in browsers before 2022'
    assert b'http:' not in page and b'https:' not in page and b'POST' not in page
    assert all(x in page for x in (b"'/s'", b"'/e'", b"'/d'", b"method:'PUT'"))
    if shutil.which('node'):                 # its parts are joined without line ends: a missing semicolon is a dead page
        script = page.partition(b'<script>')[2].partition(b'</script>')[0]
        r = subprocess.run(['node', '--check', '--input-type=commonjs', '-'], input=script, capture_output=True)
        assert r.returncode == 0, r.stderr.decode().split('    at')[0][-300:]
    code, h, body = get(b, b'/s', 1026)
    assert code == 200 and h['Cache-Control'] == 'no-store' and h['Content-Type'] == 'application/json' and json.loads(body)
    assert not any(k.startswith('Access-Control') for k in h), 'no other site may read it'
    for i, path in enumerate((b'/x', b'/ss', b'/ee', b'/dd', b'/S', b'/index.html', b'//', b'/?', b'*', b'')):
        assert get(b, path, 1030 + i)[::2] == (404, b''), path
    # A control byte ends the request, wherever it is; TAB belongs to HTTP. A segment longer than our window is dropped.
    host = b'Host: 192.0.2.3\r\n'
    for i, (req, code) in enumerate(((b'GET / \x01', 404), (b'\x01' * 256, 404), (b'GET / HTTP/1.1\r\nA: \0', 404), (b'GET / HTTP/1.1\r\nA:\tb\r\n' + host + b'\r\n', 200))):
        assert answer(Client(b, 1150 + i).run(req))[0] == code, req
    c = Client(b, 1160)
    assert not b.rx(c.frame(ACK, b'x' * 257)) and b.rx(c.frame(ACK, b'x' * 256))[0].ack == c.seq + 256 & 0xffffffff
    c.seq += 256
    b.rx(c.frame(RST))
    b.close()


def test_request_in_pieces():
    b = start()
    long = b'GET / HTTP/1.1\r\nCookie: ' + b'x' * 1500 + b'\r\nHost: 192.0.2.3\r\n\r\n'
    page = get(b, b'/', 2000)
    for i, (req, piece) in enumerate(((GET % b'/', 1), (GET % b'/', 7), (GET % b'/', 17), (long, 256), (long, 255), (b'GET / HTTP/1.0\nHost:1\n\n', 5))):
        assert answer(Client(b, 2001 + i).run(req, piece)) == page, piece
    b.close()


def ask(b, path, port):
    code, _, body = get(b, path, port)
    assert code == 200
    return json.loads(body)


def test_state():
    b = start()
    b.ask('D 1 1 1 3 7 9 0 96000 2')
    for ch in range(16):
        b.ask('V %d %d' % (ch, ch in (0, 15)))
        b.ask('G %d %d' % (ch, 8 * ch))
    b.ask('G 0 6'), b.ask('G 15 126')
    # One bit less for each channel: 6 dB. Then full scale, almost nothing, nothing.
    for ch in range(20):
        b.ask('P %d %d' % (ch, (1 << 22 >> ch % 12) + 1))
    b.ask('P 23 8388608'), b.ask('P 22 8388351'), b.ask('P 21 300'), b.ask('P 24 %d' % (1 << 21)), b.ask('P 27 8388608')
    s = ask(b, b'/s', 3000)
    assert s['firmware'].startswith('Dec ') and s['firmware'].endswith('(sd16-soundgrid 2)')
    assert [s[k] for k in ('safe', 'locked', 'lv1', 'clock', 'rate', 'identify', 'damaged', 'gaps', 'silence')] == [0, 2, 1, 3, 96000, 0, 7, 9, 0], s
    assert s['gain'] == [0] + [4 * c - 3 for c in range(1, 15)] + [60] and s['p48'] == [1] + [0] * 14 + [1] and s['ref'] == [24] * 8
    assert s['lv1gain'] == [-4] * 16 and s['lv1p48'] == [-1] * 16 and s['reserve'] == [255] * 4
    level = s['in'] + s['out']
    assert all(abs(level[c] + 6.02 * (c % 12 + 1)) <= 1.3 for c in range(20)), level
    assert level[20] == -94 and -90 < level[21] < -87 and level[22:] == [-1, 0], level
    assert s['aes'] == [-11, -94, -94, 0], s['aes']
    b.ask('S ff280700')
    b.seconds(1)
    assert ask(b, b'/s', 3002)['reserve'] == [0, 7, 40, 255] and ask(b, b'/s', 3003)['reserve'] == [255] * 4
    for i, (flags, want) in enumerate((('0 0 0 5', (1, 0, 0)), ('0 0 1 0', (1, 0, 2)), ('1 0 0 1', (1, 1, 0)), ('0 0 0 3', (0, 0, 0)))):
        b.ask('D %s 0 0 0 48000 %d' % (flags, 2 + i % 2))
        s = ask(b, b'/s', 3010 + i)
        assert (s['locked'], s['lv1'], s['clock'], s['safe']) == want + (i % 2,), (flags, s)
        assert s['p48'] == ([1] + [0] * 14 + [1] if i == 3 else [0] * 16), 'locked: nothing is on, whatever was asked for'
    b.ask('D 0 0 0 0 0 0 %d 48000 2' % (b.ms + 10000))
    assert ask(b, b'/s', 3100)['identify'] == 1
    b.close()


def test_details():
    b = start()
    b.ask('D 1 1 1 3 7 9 0 96000 2'), b.ask('L 9a050301 300'), b.ask('L 9a050301 21')
    s = ask(b, b'/d', 3200)
    assert s['ip'] == list(IP_US) and bytes(s['mac']) == US and s['link'] == [1, 0] and s['speed'] == [2, 3] and s['port'] == 0 and s['changes'] == 3 and s['crc'] == 5 and s['switch'] == 2 and s['preamps'] == 3
    # Words 1 to 11 of the bench are 0x01020304 times their number plus one.
    word = lambda n: 0x01020304 * (n + 1)
    assert s['pll'] == word(1) & 0x3ffff and s['control'] == [word(2) & 0xffff, word(2) >> 16]
    assert (s['phase'], s['phases']) == (word(4) & 3, word(4) >> 8 & 255) and s['cell'] == [word(6) & 255, word(6) >> 8 & 255] and s['adc'] == word(7) & 0xffff
    assert (s['rx'], s['tx'], s['lost'], s['worst']) == (word(9) >> 16, word(9) & 0xffff, 321, 255), s
    for i, (word, want) in enumerate(((0xffff01, (1, 0, 0, 0)), (0x3, (1, 1, 0, 0)), (0x6, (0, 1, 1, 0)), (0xf, (1, 1, 1, 1)))):
        b.ask('L %x 0' % word)
        s = ask(b, b'/d', 3230 + i)
        assert (*s['link'], s['port'], s['aes']) == want, s
    # The least reserve is kept over readings, until it is cleared; the state shows the present one.
    for i, (spare, worst) in enumerate((('ffff3040', 0x30), ('ffffffff', 0x30), ('ff20ffff', 0x20), ('ffffff60', 0x20))):
        b.ask('S ' + spare), get(b, b'/s', 3210 + i)
        assert ask(b, b'/d', 3220 + i)['worst'] == worst
    b.close()


def test_address():
    """What the DHCP server said, and what is shown without one."""
    for i, (options, mask, router) in enumerate(((b'', [0] * 4, [0] * 4), (b'\x01\x04\xff\xff\xfe\0\x03\x08\x0a\1\2\1\x0a\1\2\2', [255, 255, 254, 0], [10, 1, 2, 1]))):
        b = Bench(EXE)
        lease(b, lease=5000, extra=options)
        s = ask(b, b'/d', 3300)
        assert (s['mask'], s['router']) == (mask, router) and 4990 <= s['lease'] <= 5000, s
        b.seconds(100)
        assert 4890 <= ask(b, b'/d', 3301)['lease'] <= 4900
        b.close()
    b = Bench(EXE)
    lease(b, lease=0xffffffff)
    assert ask(b, b'/d', 3302)['lease'] == 9999999
    b.close()


def test_address_from_a_server_that_must_be_asked():
    """Some servers send netmask and router only to a client that asks for them (option 55), and in each answer anew: so every question
    asks, that for an address, that for the one offered, and those for more time, to the server alone and to everybody."""
    has = {1: b'\xff\xff\xfe\0', 3: bytes([10, 1, 2, 1])}
    b = Bench(EXE)

    def serve(seconds, kind):
        """Waits for the next question and answers it: only with what it asks for."""
        s, f = next((s, f) for s, f in b.seconds(seconds) if f.type == b'\x08\0')
        _, xid, _, o = dhcp_read(f)
        extra = b''.join(bytes([c, len(has[c])]) + has[c] for c in o.get(55, b'') if c in has)
        b.rx(udp(67, 68, dhcp_msg(kind, xid, lease=600, t1=100, t2=200, extra=extra)))
        return f.dst

    def shown(port):
        s = ask(b, b'/d', port)
        return s['mask'], s['router']
    known = [255, 255, 254, 0], [10, 1, 2, 1]
    assert serve(1, OFFER) == BCAST and serve(1, DACK) == BCAST and shown(3310) == known, shown(3311)
    assert serve(101, DACK) == HOST and shown(3312) == known, shown(3313)
    b.seconds(199)                           # its answers are lost until everybody is asked
    assert serve(3, DACK) == BCAST and shown(3314) == known, shown(3315)
    b.close()


def test_peaks_for_all():
    b = start()
    b.ask('P 5 %d' % (1 << 20))

    def at_once(port):
        """The state, without time going by."""
        c = Client(b, port)
        frames = b.rx(c.frame(ACK | PSH, GET % b'/s'))
        while not c.ended:
            frames = b.rx(c.take(frames))
        return json.loads(answer(c.got)[2])
    first = at_once(3400)
    assert first['in'][5] == -17 or first['in'][5] == -18, first['in']
    # A second reader right behind sees the same, and LV1 still gets the peak, whole.
    b.ask('P 5 %d' % (1 << 22))
    assert at_once(3401)['in'] == first['in']
    b.ask('H 5')
    assert b.said == 'peak %d' % (1 << 22), b.said
    b.ask('H 5')
    assert b.said == 'peak 0'
    assert at_once(3404)['in'] == first['in'], 'what LV1 clears is its own'
    b.seconds(1)
    assert ask(b, b'/s', 3402)['in'][5] in (-5, -6), 'what LV1 has read reaches the page too'
    b.seconds(1)
    assert ask(b, b'/s', 3403)['in'][5] == -94
    # Also when nobody looked for a long time, whatever the low half of the milliseconds is.
    for i in range(6):
        b.ask('P 5 %d' % (1 << 22))
        b.seconds(11 * (i + 1))
        assert ask(b, b'/s', 3410 + 2 * i)['in'][5] in (-5, -6), i
        b.seconds(1), ask(b, b'/s', 3411 + 2 * i)
    b.close()


def test_losses():
    b = start()
    page = get(b, b'/', 4000)
    rng, failed = random.Random(5), 0
    for i in range(150):
        done = Client(b, 4100 + i, isn=rng.randrange(1 << 32))
        try:
            raw = done.run(GET % b'/', loss=lambda: rng.random() < 0.12)
        except AssertionError as e:                      # the SD16 gives up after 3 repetitions, or a request takes too long: rare
            assert str(e) in ('given up', 'no whole answer'), e
            failed += 1
            b.seconds(6)
            continue
        assert answer(raw) == page
        b.seconds(6)
    # A segment and its acknowledgement get through 77 times in 100, so 4 tries fail 26 times in 10,000. The page has 29 segments, not 4 as
    # it once had: 11 of 150 are to be expected.
    assert failed <= 16, failed
    b.close()


def test_repetitions_and_order():
    b = start()
    c = Client(b, 5000)
    req = GET % b'/'
    first, second = req[:30], req[30:]
    # Second half first: not taken, nothing answered. Then the first one, a repetition of it, a piece further on.
    c.seq += 30
    assert not b.rx(c.frame(ACK | PSH, second))
    c.seq -= 30
    r, = b.rx(c.frame(ACK, first))
    assert r.ack == c.seq + 30 & 0xffffffff and not r.data
    assert b.rx(c.frame(ACK, first))[0].ack == r.ack
    c.seq += 40
    assert b.rx(c.frame(ACK, second[10:]))[0].ack == r.ack
    c.seq -= 10
    r, = b.rx(c.frame(ACK | PSH, second))
    assert len(r.data) == 192
    assert not b.rx(c.frame(ACK | PSH, second)), 'request again: the answer is on its way already'
    # An acknowledgement of a part, of nothing, of too much: waits. Then repeated by the timer, the same.
    c.seq += len(second)
    for a in (0, 191, 193, 5000):
        c.ack = r.seq + a & 0xffffffff
        assert not b.rx(c.frame())
    assert not b.tick(299)
    again, = b.tick(1)
    assert again.raw == r.raw
    c.ack = r.seq + 192
    n, = b.rx(c.frame())
    assert n.seq == c.ack and not b.rx(tcp(5000, c.seq, r.seq + 192, ACK)), 'old acknowledgement twice'
    # Nobody answers: 3 repetitions, then an end, and the place is free.
    got = [f for _, f in b.seconds(10)]
    assert [bool(f.data) for f in got] == [True] * 3 + [False] and got[-1].flags == RST | ACK, len(got)
    assert get(b, b'/s', 5001)[0] == 200
    # A late copy of a request that was answered does nothing.
    c = Client(b, 5002)
    f = c.frame(ACK | PSH, GET % b'/e')
    c.take(b.rx(f))
    assert not b.rx(c.frame()) and [x.flags for x in b.rx(f)] == [RST | ACK]
    b.close()


def test_connections():
    b = start()
    idle = [Client(b, 6000 + i) for i in range(20)]      # opened ahead, never used: they take no place
    for c in idle:
        assert not b.rx(c.frame())
    one, two = Client(b, 6100), Client(b, 6101)
    r = b.rx(one.frame(ACK, b'GET / '))
    assert r and not b.rx(two.frame(ACK | PSH, GET % b'/s')), 'one at a time'
    assert not b.rx(two.frame(RST | ACK)), 'the end of another one'
    one.seq += 6
    assert not b.rx(tcp(6100, one.seq + 1, one.ack, RST)) and len(b.rx(one.frame(ACK, b'H'))) == 1, 'RST with a wrong number'
    one.seq += 1
    assert not b.rx(one.frame(RST))
    assert answer(two.run(GET % b'/s'))[0] == 200, 'the place is free after RST'
    # A request that never ends holds the place for 3 s.
    slow = Client(b, 6102)
    assert b.rx(slow.frame(ACK, b'GET / '))
    got = b.seconds(4)
    assert [(s, f.flags) for s, f in got] == [(3, RST | ACK)], got
    # Closed by the browser before its request was whole; then with the request in the same segment.
    c = Client(b, 6103)
    assert b.rx(c.frame(ACK | FIN, b'GET'))[0].ack == c.seq + 4 & 0xffffffff
    c = Client(b, 6104)
    f = c.frame(ACK | PSH | FIN, GET % b'/e')
    c.seq += len(GET % b'/e') + 1
    r, = b.rx(f)
    assert r.ack == c.seq & 0xffffffff and r.flags & FIN and r.data
    c.ack = r.seq + len(r.data) + 1
    assert not b.rx(c.frame())
    # Not for us, or not a request.
    c = Client(b, 6105)
    for what, f in {'port': tcp(6105, 1, 0, SYN, dport=81), 'SYN and FIN': tcp(6105, 1, 0, SYN | FIN), 'SYN and ACK': tcp(6105, 1, 0, SYN | ACK),
                    'wrong number': tcp(6105, c.seq, c.ack + 1, ACK, b'GET'), 'no ACK': tcp(6105, c.seq, c.ack, 0, b'GET'), 'checksum': tcp(6105, 1, 0, SYN, bad=1),
                    'header too long': tcp(6105, 1, 0, SYN, off=15), 'header too short': tcp(6105, 1, 0, SYN, off=4),
                    'broadcast': tcp(6105, 1, 0, SYN, mac=BCAST)}.items():
        assert not b.rx(f), what
    f = c.frame(ACK | PSH, GET % b'/e')
    for n in range(len(f)):
        assert not b.rx(f[:n]), 'cut at %d' % n
    # Opened ahead by a browser: good for 4 s at least, then a reset, at once, and a new one works. The answer took nothing from the place.
    for i, (wait, good) in enumerate(((3, 1), (9, 0), (100, 0))):
        early = Client(b, 6200 + i)
        b.seconds(wait)
        r, = b.rx(early.frame(ACK | PSH, GET % b'/e'))
        assert bool(r.data) == bool(good) and bool(r.flags & RST) != bool(good), wait
        if good:
            early.take([r]), b.rx(early.frame())
        assert get(b, b'/e', 6250 + i)[0] == 200
    # Our address goes: the connection is forgotten without a word.
    assert b.rx(c.frame(ACK, b'GET'))
    assert b.seconds(9, link=0) == []
    b.close()


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-40s OK' % name)
