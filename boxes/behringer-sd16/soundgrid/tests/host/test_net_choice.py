#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The IP address set over the web (fw/net_choice.c, PUT /ip/ of fw/web_api.c): tried first, changed over, back when nobody comes, and what
the OUT switch says. usage: test_net_choice.py <nettest>"""
import json
import sys
from net_bench import *

EXE = sys.argv[1]
ZERO = bytes(4)
NONE, TRY, SET, TAKEN, BACK = range(5)   # `ipset` of the details
SETUP = bytes([192, 168, 10, 100])
port = [2000]


def quad(text):
    return bytes(map(int, text.split('.')))


def ask(b, line, to=None):
    """(code, JSON) of a request to the present address, or to `to`."""
    port[0] += 1
    c = Client(b, port[0], isn=port[0] * 77777 & 0xffffffff, to=to or b.ip())
    code, _, body = answer(c.run(line + b' HTTP/1.1\r\nHost: 192.0.2.3\r\n\r\n'))
    return code, json.loads(body) if body[:1] == b'{' else None


def details(b):
    return ask(b, b'GET /d')[1]


def silent(b, to):
    """Nobody answers at `to`."""
    return not b.rx(tcp(3999, 1, 0, SYN, dst=to)) and not b.rx(arp(1, HOST, IP_HOST, bytes(6), to))


def unit(**k):
    b = Bench(EXE)
    lease(b, lease=0xffffffff, extra=b'\x01\x04\xff\xff\xff\0')
    return b


def arps(got):
    return [(f.op, f.spa, f.tpa) for _, f in got if f.type == b'\x08\x06']


def moved(b, new):
    """Lets the unit try and take `new`; the frames until then."""
    got = b.seconds(12)
    assert b.ip() == new, (b.ip(), new)
    return got


def test_set():
    b, new = unit(), quad('203.0.113.77')
    assert details(b)['ipset'] == NONE
    code, s = ask(b, b'PUT /ip/203.0.113.77/24')
    assert code == 200 and s, 'the state comes with it, as after every change'
    assert details(b)['ipset'] == TRY and b.ip() == IP_US, 'the old address goes on while the new one is tried'
    got = b.seconds(1)
    assert arps(got) == [(1, ZERO, new)] and b.ip() == IP_US and silent(b, new)
    moved(b, new)
    assert silent(b, IP_US), 'the old one is gone'
    d = details(b)
    assert (d['ip'], d['mask'], d['router'], d['lease'], d['ipset']) == (list(new), [255, 255, 255, 0], [0] * 4, 0, SET), d
    got = b.seconds(300)
    assert b.ip() == new and not got, 'opened there: it stays, without a question for a server'
    # And the next one from there, with another mask; the state of the unit is not touched.
    ask(b, b'PUT /ip/198.51.97.9/20'), moved(b, quad('198.51.97.9'))
    d = details(b)
    assert d['mask'] == [255, 255, 240, 0] and d['ipset'] == SET
    b.close()


def test_nobody_comes():
    """A typing error: 60 s without a request at the new address, then the one before comes back."""
    for before, start in ((IP_US, unit), (quad('203.0.113.50'), lambda: fixed_unit(b'203.0.113.50/16'))):
        b = start()
        mask = details(b)['mask']
        ask(b, b'PUT /ip/198.51.100.9/8'), moved(b, quad('198.51.100.9'))
        b.seconds(45)
        assert b.ip() == quad('198.51.100.9')
        b.seconds(12)
        if before == IP_US:                  # from the server again, which the bench has to play
            assert b.ip() != quad('198.51.100.9')
            lease_again(b)
        else:
            b.seconds(8)
        assert b.ip() == before and silent(b, quad('198.51.100.9')), b.ip()
        d = details(b)
        assert d['ipset'] == BACK and d['mask'] == mask, d
        b.seconds(100)
        assert b.ip() == before
        b.close()
    # Whatever comes to somebody else, or to the old address, does not count as opened.
    b = unit()
    ask(b, b'PUT /ip/198.51.100.9/8'), moved(b, quad('198.51.100.9'))
    for _ in range(60):
        b.seconds(1)
        for to in (IP_US, IP_HOST):
            assert not b.rx(tcp(3998, 1, 0, SYN, dst=to))
        b.rx(tcp(3997, 1, 0, SYN, dst=quad('198.51.100.9')))      # a scanner that only knocks opens nothing
    assert b.ip() != quad('198.51.100.9')
    b.close()


def lease_again(b):
    for _ in range(40):
        for _, f in b.seconds(1):
            if f.type == b'\x08\0' and f.proto == 17:
                kind, xid, _, _ = dhcp_read(f)
                b.rx(udp(67, 68, dhcp_msg(OFFER if kind == DISCOVER else DACK, xid, lease=0xffffffff, extra=b'\x01\x04\xff\xff\xff\0')))
        if b.ip() == IP_US:
            return
    assert 0, 'no lease'


def fixed_unit(what):
    b = unit()
    ask(b, b'PUT /ip/' + what), b.seconds(12), details(b)
    return b


def test_taken():
    """Another device has it: the old address was never given up, and the page is told."""
    new = quad('203.0.113.77')
    for f in (arp(2, HOST, new, US, ZERO), arp(1, HOST, new, bytes(6), IP_HOST), arp(1, HOST, ZERO, bytes(6), new)):
        for when in (0, 1, 2):
            b = unit()
            ask(b, b'PUT /ip/203.0.113.77/24')
            for _ in range(4 + 10 * when):
                b.tick(100)
            assert not b.rx(f), 'no answer for it'
            assert details(b)['ipset'] == TAKEN and b.ip() == IP_US
            assert not arps(b.seconds(100)) and b.ip() == IP_US and silent(b, new)
            b.close()
    # Somebody takes it after the change-over: defended once, then a link-local one, and as nobody has opened the page, back.
    b = fixed_unit(b'203.0.113.50/24')
    ask(b, b'PUT /ip/203.0.113.77/24'), moved(b, new)
    assert len(b.rx(arp(2, HOST, new, US, IP_HOST))) == 1 and not b.rx(arp(2, HOST, new, US, IP_HOST)) and b.ip() == ZERO
    b.seconds(10)
    assert b.ip()[:2] == b'\xa9\xfe'
    b.seconds(60)
    assert b.ip() == quad('203.0.113.50') and details(b)['ipset'] == BACK
    # Another device that asks for something else is no reason.
    ask(b, b'PUT /ip/203.0.113.78/24'), b.seconds(1)
    b.rx(arp(1, HOST, IP_HOST, bytes(6), quad('203.0.113.79'))), b.rx(arp(2, HOST, quad('203.0.113.79'), US, ZERO))
    moved(b, quad('203.0.113.78'))
    b.close()


def test_automatic():
    b = fixed_unit(b'203.0.113.50/24')
    assert b.ip() == quad('203.0.113.50')
    assert ask(b, b'PUT /ip/auto')[0] == 200
    lease_again(b)
    assert details(b)['ipset'] == SET and details(b)['lease'] > 0
    b.seconds(200)
    assert b.ip() == IP_US
    # No server there: an address of our own choice, and no return, however long nobody comes.
    b = fixed_unit(b'203.0.113.50/25')
    ask(b, b'PUT /ip/auto'), b.seconds(200)
    assert b.ip()[:2] == b'\xa9\xfe' and details(b)['mask'] == [255, 255, 0, 0] and details(b)['ipset'] == SET
    b.close()


def test_refused():
    """What no single host can have: nothing changes, not even a question goes out."""
    b = unit()
    bad = [b'0.0.0.0/24', b'0.1.2.3/8', b'127.0.0.1/8', b'224.0.0.1/24', b'239.1.1.1/8', b'240.0.0.1/8', b'255.255.255.255/24', b'203.0.113.0/24', b'203.0.113.255/24', b'203.0.0.0/16',
           b'203.0.255.255/16', b'198.51.100.127/25', b'198.51.100.128/25', b'203.0.113.3/7', b'203.0.113.3/0', b'203.0.113.3/31', b'203.0.113.3/32', b'203.0.113.3/33', b'203.0.113.3/99', b'203.0.113.3/255.255.255.0',
           b'203.0.113.3', b'203.0.113.3/', b'203.0.113/24', b'203.0.113.3.4/24', b'203.0.113.256/24', b'203.0.113.999/24', b'203.0.113.0003/24', b'203.0..3/24', b'.1.2.3/24', b'203.0.113.-3/24', b'203.0.113.3/24/',
           b'203.0.113.3/24x', b'203.0.113.3/ 24', b'203,0,113,3/24', b'a.b.c.d/24', b'automatic', b'auto/', b'', b'/24', b'203.0.113.3 /24']
    for x in bad:
        assert ask(b, b'PUT /ip/' + x)[0] in (400, 404), x
        assert details(b)['ipset'] == NONE and b.ip() == IP_US, x
    assert not b.seconds(10)
    for line in (b'GET /ip/203.0.113.77/24', b'PATCH /ip/203.0.113.77/24', b'POST /ip/203.0.113.77/24', b'PUT /ip', b'PUT /Ip/203.0.113.77/24'):
        assert ask(b, line)[0] in (400, 404), line
    for good in (b'203.0.113.128/24', b'203.0.255.0/16', b'1.0.0.1/8', b'223.255.255.254/24', b'198.51.100.129/25', b'203.0.113.1/30', b'198.151.100.200/24'):
        assert ask(b, b'PUT /ip/' + good)[0] == 200, good
    # Another web site cannot do it.
    c = Client(b, 3990)
    assert b' 403 ' in c.run(b'PUT /ip/203.0.113.77/24 HTTP/1.1\r\nHost: evil.example\r\n\r\n')[:20]
    b.close()


def test_switch():
    """Turning the OUT switch goes back to what the position says; staying where it is changes nothing. Allowed in every position."""
    b = unit()
    ask(b, b'PUT /ip/203.0.113.77/24'), moved(b, quad('203.0.113.77')), details(b)
    b.ask('B 0')
    assert b.ip() == quad('203.0.113.77'), 'said again on every turn'
    b.ask('B 640aa8c0')
    assert b.ip() == ZERO
    moved(b, SETUP)
    assert details(b)['ipset'] == NONE and details(b)['mask'] == [255, 255, 255, 0]
    ask(b, b'PUT /ip/198.51.100.7/28'), moved(b, quad('198.51.100.7')), details(b)
    b.ask('B 0')
    lease_again(b)
    assert details(b)['ipset'] == NONE and details(b)['mask'] == [255, 255, 255, 0]
    # In the middle of a try, and before anybody has opened the new one: no return from there later on.
    for wait in (2, 20):
        b = unit()
        ask(b, b'PUT /ip/203.0.113.77/24'), b.seconds(wait)
        b.ask('B 640aa8c0'), b.seconds(100)
        assert b.ip() == SETUP and details(b)['ipset'] == NONE, wait
        b.close()


def test_setup_position_kept():
    """On 9-16 the web may set gain and 48 V next to a host, also at an address chosen there, and only there."""
    b = unit()
    b.ask('B 640aa8c0'), b.seconds(8)
    ask(b, b'PUT /ip/198.51.100.7/24'), moved(b, quad('198.51.100.7'))
    b.ask('D 1 1 1 3 0 0 0 48000 2')
    assert ask(b, b'GET /s')[1]['locked'] == 0
    b.ask('B 0')
    lease_again(b)
    ask(b, b'PUT /ip/203.0.113.77/24'), moved(b, quad('203.0.113.77'))
    b.ask('D 1 1 1 3 0 0 0 48000 2')
    assert ask(b, b'GET /s')[1]['locked'] == 2, 'an address chosen on 1-8 gives no more rights'
    b.close()


def test_nothing_else():
    """Gain, 48 V and outputs stay as they are, and another change-over of the port is announced from the new address."""
    b = unit()
    b.ask('D 0 1 1 3 0 0 0 48000 2')
    for line in (b'PUT /gain/3/20', b'PUT /48v/4/on?confirm=yes', b'PUT /out/2/18'):
        assert ask(b, line)[0] == 200
    b.ask('Q')
    before = b.said
    ask(b, b'PUT /ip/203.0.113.77/24'), moved(b, quad('203.0.113.77')), b.seconds(70), b.seconds(5)
    b.ask('Q')
    assert b.said == before, (before, b.said)
    b = fixed_unit(b'203.0.113.50/24')
    f, = b.tick(1, port=1)
    assert (f.op, f.spa, f.tpa) == (1, quad('203.0.113.50'), quad('203.0.113.50'))
    b.close()


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-40s OK' % name)
