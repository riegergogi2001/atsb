#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The requests of the web that change something (fw/web_api.c, web.c), alone and next to the commands of LV1. usage: test_web_api.py <nettest>"""
import json
import random
import sys
from net_bench import *

EXE = sys.argv[1]
NORMAL, SAFE, LOCKED = '0 1 1 3 0 0 0 48000 2', '0 1 1 1 0 0 0 48000 3', '0 1 1 5 0 0 0 48000 2'
HOST = b'Host: 192.0.2.3\r\n'
GAIN, PHANTOM, LEVEL = 7, 8, 3                           # controller commands of LV1


class Unit(Bench):
    def __init__(self, state=NORMAL):
        super().__init__(EXE)
        lease(self, lease=0xffffffff)
        self.ask('D ' + state)
        self.port = 1024

    def send(self, line, headers=HOST, piece=256):
        """The code, and the state that came with it."""
        self.port += 1
        raw = Client(self, self.port, isn=self.port * 77777 & 0xffffffff).run(line + b' HTTP/1.1\r\n' + headers + b'\r\n', piece)
        code, _, body = answer(raw)
        assert (code == 200) == bool(body), (line, code)
        return code, json.loads(body) if body and body[:1] == b'{' else None

    def does(self):
        """(48 V, messages to the controller, levels of the outputs, gains in half dB from -3)"""
        self.ask('Q')
        v = self.said.split()[1:]
        return int(v[0], 16), int(v[1]), [int(x) for x in v[2:10]], [int(x) for x in v[10:]]


def test_every_request():
    u = Unit()
    for line, field, ch, want in ((b'PUT /gain/3/24', 'gain', 2, 24), (b'PUT /gain/16/-3', 'gain', 15, -3), (b'PUT /gain/1/60', 'gain', 0, 60), (b'PUT /gain/1/0', 'gain', 0, 0),
                                  (b'PATCH /gain/3/up', 'gain', 2, 25), (b'PATCH /gain/3/down', 'gain', 2, 24), (b'PUT /48v/16/on?confirm=yes', 'p48', 15, 1),
                                  (b'PUT /48v/16/off', 'p48', 15, 0), (b'PUT /out/8/18', 'ref', 7, 18), (b'PUT /out/8/24', 'ref', 7, 24)):
        before = u.send(b'GET /s')[1]
        code, s = u.send(line)
        assert code == 200 and s[field][ch] == want, (line, code, s and s[field])
        before[field][ch] = want
        assert all(s[k] == before[k] for k in ('gain', 'p48', 'ref', 'lv1gain', 'lv1p48')), 'something else changed too: %s' % line
    # All of them reach what LV1 uses.
    u.send(b'PUT /48v/2/on?confirm=yes'), u.send(b'PUT /out/3/18')
    v48, messages, levels, gains = u.does()
    assert v48 == 2 and levels == [0, 0, 4096, 0, 0, 0, 0, 8192] and gains[2] == 54 and gains[15] == 0, (v48, levels, gains)
    assert u.send(b'PUT /identify')[1]['identify'] == 1
    u.seconds(9)
    assert u.send(b'GET /s')[1]['identify'] == 1
    # Steps stop at the ends.
    u.send(b'PUT /gain/5/60'), u.send(b'PUT /gain/6/-3')
    assert u.send(b'PATCH /gain/5/up')[0] == 400 and u.send(b'PATCH /gain/6/down')[0] == 400
    assert u.does()[3][4:6] == [126, 0]
    u.close()


def test_clear():
    u = Unit('0 1 1 3 7 9 0 48000 2')
    u.ask('N 9 2 1 5'), u.ask('L 1 30'), u.ask('S ffffff05'), u.ask('E 1 7 9 0 11000 100')
    s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
    assert (s['damaged'], s['gaps'], s['silence'], d['lost'], d['worst']) == (7, 9, 0x44, 30, 5), (s, d)
    s, d = u.send(b'PUT /clear')[1], u.send(b'GET /d')[1]
    assert (s['damaged'], s['gaps'], s['silence'], d['lost'], d['worst']) == (0, 0, 0, 0, 255), (s, d)
    u.port += 1
    assert not any(answer(Client(u, u.port).run(GET % b'/e'))[2][4:]), 'the event log'
    u.ask('D 0 1 1 3 8 11 0 48000 2'), u.ask('E 1 8 11 0 11400 200')
    s = u.send(b'GET /s')[1]
    assert (s['damaged'], s['gaps'], s['silence']) == (1, 2, 0x45), s
    u.close()


def test_48v_needs_the_confirmation():
    u = Unit()
    for line, code in ((b'PUT /48v/1/on', 428), (b'PUT /48v/1/on?', 428), (b'PUT /48v/1/on?confirm=', 428), (b'PUT /48v/1/on?confirm=no', 428), (b'PUT /48v/1/on?confirm=yess', 428),
                       (b'PUT /48v/1/on?confirm=yes&', 428), (b'PUT /48v/1/on?Confirm=yes', 428), (b'PUT /48v/1/one', 428), (b'PUT /48v/1/1', 400), (b'PUT /48v/1/', 400),
                       (b'PUT /48v/0/on?confirm=yes', 400), (b'PUT /48v/17/on?confirm=yes', 400), (b'PUT /48v/001/on?confirm=yes', 400), (b'PUT /48v//on?confirm=yes', 400),
                       (b'PATCH /48v/1/on?confirm=yes', 404), (b'GET /48v/1/on?confirm=yes', 404), (b'POST /48v/1/on?confirm=yes', 404)):
        assert u.send(line)[0] == code, line
    assert u.does()[:2] == (0, 0), 'nothing on, no message to the controller'
    u.close()


def test_locked():
    for state in (SAFE, LOCKED):
        u = Unit(NORMAL)
        u.send(b'PUT /48v/4/on?confirm=yes'), u.send(b'PUT /gain/4/20')
        u.ask('D ' + state)
        before = u.does()
        for line in (b'PUT /gain/4/30', b'PATCH /gain/4/up', b'PATCH /gain/4/down', b'PUT /48v/5/on?confirm=yes', b'PUT /48v/4/on?confirm=yes'):
            assert u.send(line)[0] == 423, line
        assert u.does() == before
        code, s = u.send(b'GET /s')
        assert s['locked'] == 1 and s['p48'] == [0] * 16 and s['safe'] == (state == SAFE)
        assert u.send(b'PUT /48v/4/off')[0] == 200 and u.does()[0] == 0, 'off is always possible'
        assert u.send(b'PUT /out/1/18')[0] == 200, 'the outputs are not locked'
        u.close()


def test_other_web_sites():
    u = Unit()
    line = b'PUT /gain/3/24'
    for headers, code in ((b'', 403), (b'Host: evil.example\r\n', 403), (b'Host: 192.0.2.3.nip.io\r\n', 403), (b'Host: sd16\r\n', 403), (b'Host:\r\n', 403), (b'Host: [fe80::1]\r\n', 403),
                          (b'Host: 192.0.2.3\r\nHost: evil.example\r\n', 403), (b'Host: evil.example\r\nHost: 192.0.2.3\r\n', 403), (b'X-Host: 192.0.2.3\r\n', 403), (b'Hos: 1\r\nHostt: 1\r\n', 403),
                          (b'Host: 192.0.2.3x\r\n', 403), (b'Host : 192.0.2.3\r\n', 403)):
        before = u.does()
        for one in (line, b'GET /s', b'GET /', b'PUT /48v/1/on?confirm=yes'):
            assert u.send(one, headers)[0] == code, (one, headers)
        assert u.does() == before, headers
    # What a page of another site may send without asking first, and the question itself.
    for one in (b'POST /gain/3/24', b'HEAD /gain/3/24', b'OPTIONS /gain/3/24', b'GET /gain/3/24', b'GET /identify', b'GET /clear', b'POST /48v/3/off'):
        assert u.send(one)[0] == 404, one
    assert u.does()[3][2] == 6
    for headers in (HOST, b'Host: 192.0.2.3:80\r\n', b'host:192.0.2.3\r\n', b'HOST: 192.0.2.3\r\n', b'A: b\r\nHost: 192.0.2.3\r\nC: d.e\r\nOrigin: http://x.y\r\n'):
        assert u.send(line, headers)[0] == 200, headers
        assert u.send(line, headers, piece=1)[0] == 200, headers
    # As long as a phone makes them, with a body that nobody asked for.
    assert u.send(b'PUT /gain/3/11', HOST + b'User-Agent: ' + b'x' * 700 + b'\r\nContent-Length: 2\r\n')[1]['gain'][2] == 11
    u.close()


def test_malformed():
    """Lines that are nearly right, then random ones. Whatever is answered with an error has changed nothing."""
    u = Unit()
    bad = [b'PUT /gain/3/61', b'PUT /gain/3/-4', b'PUT /gain/3/', b'PUT /gain/3', b'PUT /gain/', b'PUT /gain', b'PUT /gain/3/2x', b'PUT /gain/3/240', b'PUT /gain/3/--2', b'PUT /gain/3/+2',
           b'PUT /gain/3/-', b'PUT /gain/0/0', b'PUT /gain/17/0', b'PUT /gain/99/0', b'PUT /gain/-1/0', b'PUT /gain/:/0', b'PUT /gain/3/up', b'PATCH /gain/3/7', b'PATCH /gain/3/upp',
           b'PATCH /identify', b'PATCH /clear', b'PATCH /out/1/18', b'PUT /out/0/18', b'PUT /out/9/18', b'PUT /out/1/20', b'PUT /out/1/', b'PUT /identify/', b'PUT /clear/x', b'PUT /', b'PUT  /gain/3/24',
           b'put /gain/3/24', b'PUT /Gain/3/24', b'PUT /gain/3/24?x', b'PUT /gain/3/24/', b'PUT /gain/3/' + b'2' * 200, b'PUT /gain/3/24' + b'/' * 400, b'PUT /' + b'\xff' * 300,
           b'X PUT /gain/3/24', b'PUT http://192.0.2.3/gain/3/24', b'']
    rng = random.Random(3)
    good = [b'PUT /gain/3/24', b'PUT /48v/3/on?confirm=yes', b'PATCH /gain/9/down', b'PUT /out/3/18']
    for _ in range(1500):
        line = bytearray(rng.choice(good))
        for _ in range(rng.randrange(1, 3)):
            at = rng.randrange(len(line))
            line[at:at + rng.randrange(2)] = bytes([rng.choice(b'/ ?=-0123456789yesonPUT\x7f\xe9')]) * rng.randrange(3)
        bad.append(bytes(line))
    refused = 0
    for line in bad:
        before = u.does()
        code = u.send(line)[0]
        assert code in (200, 400, 404, 428), (line, code)
        if code != 200:
            refused += 1
            assert u.does() == before, line
        elif u.does()[0]:
            # A 48 V that came on had the whole word.
            assert b'on?confirm=yes ' in line + b' ', line
            u.send(b'PUT /48v/%d/off' % (u.does()[0].bit_length()))
    assert refused > 1200, refused
    # A header does not go on with the first line.
    before = u.does()
    assert answer(Client(u, 59000).run(b'PUT /gain/3/\r\n24 HTTP/1.1\r\n' + HOST + b'\r\n'))[0] == 400 and u.does() == before
    # Nothing is done before the request is complete: the line alone, then the end of the connection.
    before = u.does()
    for i, part in enumerate((b'PUT /gain/3/33 HTTP/1.1\r\n', b'PUT /gain/3/33 HTTP/1.1\r\n' + HOST, b'PUT /48v/3/on?confirm=yes HTTP/1.1\r\n' + HOST)):
        c = Client(u, 60000 + i)
        u.rx(c.frame(ACK | PSH, part))
        c.seq += len(part)
        u.rx(c.frame(RST) if i else c.frame(ACK | FIN))
        assert u.does() == before, part
    u.close()


def test_once():
    """A request is carried out once, however often its answer or itself has to be sent again."""
    u = Unit()
    req = b'PATCH /gain/3/up HTTP/1.1\r\n' + HOST + b'\r\n'
    c = Client(u, 50000)
    f = c.frame(ACK | PSH, req)
    r = u.rx(f)
    assert r and u.does()[3][2] == 8
    for _ in range(3):
        u.rx(f), u.tick(700)
    assert u.does()[3][2] == 8, 'one step only'
    # Its answer never arrives, the unit gives up. Meanwhile somebody switches 48 V off that such a request had switched on: when the
    # first host repeats itself then, nothing may come on again.
    u.seconds(8)
    on = Client(u, 50001)
    f = on.frame(ACK | PSH, b'PUT /48v/3/on?confirm=yes HTTP/1.1\r\n' + HOST + b'\r\n')
    assert u.rx(f) and u.does()[0] == 4
    u.seconds(8)
    assert u.send(b'PUT /48v/3/off')[0] == 200 and u.does()[0] == 0
    u.rx(f), u.tick(5)
    assert u.does()[0] == 0, '48 V came back by itself'
    # The same with other connections in between that heard nothing either: only the last one of them is remembered, an old one by its age.
    # A host that hears nothing repeats its request for minutes.
    copies = []
    for i, line in enumerate((b'PUT /48v/3/on?confirm=yes', b'PATCH /gain/7/up')):
        c = Client(u, 50100 + i)
        copies.append(c.frame(ACK | PSH, line + b' HTTP/1.1\r\n' + HOST + b'\r\n'))
        assert u.rx(copies[-1])[0].data, line
        u.seconds(8)
        c = Client(u, 50150 + i)
        assert u.rx(c.frame(ACK | PSH, GET % b'/s'))[0].data
        u.seconds(8)
    assert u.does()[0] == 4 and u.does()[3][6] == 8
    assert u.send(b'PUT /48v/3/off')[0] == 200
    for wait in (0, 1, 3, 10, 60):
        u.seconds(wait)
        for f in copies:
            assert [x.flags for x in u.rx(f)] == [RST | ACK], 'told to stop'
            u.tick(5)
    assert u.does()[0] == 0 and u.does()[3][6] == 8, 'an old request was carried out again'
    # Losses everywhere: each step that was answered was done once.
    rng, want = random.Random(8), 0
    u.send(b'PUT /gain/3/0')
    for i in range(50):
        c = Client(u, 51000 + i, isn=rng.randrange(1 << 32))
        before = u.does()[3][2]
        try:
            c.run(req, loss=lambda: rng.random() < 0.2)
        except AssertionError as e:
            assert str(e) in ('given up', 'no whole answer'), e
        u.seconds(8)
        assert u.does()[3][2] - before in (0, 2), i
        if u.does()[3][2] > 100:
            u.send(b'PUT /gain/3/0')
    u.close()


def test_with_lv1():
    """The last command wins, and the state says what LV1 believes."""
    u = Unit('1 1 1 3 0 0 0 48000 2')
    u.ask('C %d 2 43' % GAIN), u.ask('C %d 2 0' % PHANTOM), u.ask('C %d 1 1' % LEVEL)
    s = u.send(b'GET /s')[1]
    assert (s['gain'][2], s['lv1gain'][2], s['p48'][2], s['lv1p48'][2]) == (40, 40, 0, 0) and s['ref'] == [24, 18] + [24] * 6, s
    assert s['lv1gain'][3] == -4 and s['lv1p48'][3] == -1
    s = u.send(b'PUT /gain/3/10')[1]
    assert (s['gain'][2], s['lv1gain'][2]) == (10, 40), 'LV1 still shows 40'
    s = u.send(b'PUT /48v/3/on?confirm=yes')[1]
    assert (s['p48'][2], s['lv1p48'][2]) == (1, 0)
    # LV1 goes on from its own value; a gain that is none is not taken for one.
    u.ask('C %d 2 44' % GAIN), u.ask('C %d 2 200' % GAIN), u.ask('C %d 2 0' % PHANTOM)
    s = u.send(b'GET /s')[1]
    assert (s['gain'][2], s['lv1gain'][2], s['p48'][2], s['lv1p48'][2]) == (41, 41, 0, 0), s
    # The web leaves the other outputs alone, a command of LV1 names them all.
    assert u.send(b'PUT /out/5/18')[1]['ref'] == [24, 18, 24, 24, 18, 24, 24, 24]
    u.ask('C %d 0 0' % LEVEL)
    assert u.send(b'GET /s')[1]['ref'] == [24] + [18] * 7
    # Nothing is sent again by itself: one message for each switch of 48 V, whoever made it, and none in the time after it.
    messages = u.does()[1]
    u.seconds(30)
    assert messages == 3 and u.does()[1] == messages, messages
    # Both at once, in any order: always the last one.
    rng = random.Random(4)
    for i in range(200):
        ch, g, on = rng.randrange(16), rng.randrange(-3, 61), rng.randrange(2)
        if rng.randrange(2):
            u.ask('C %d %d %d' % (GAIN, ch, g + 3)), u.ask('C %d %d %d' % (PHANTOM, ch, on))
        else:
            u.send(b'PUT /gain/%d/%d' % (ch + 1, g)), u.send(b'PUT /48v/%d/%s' % (ch + 1, b'on?confirm=yes' if on else b'off'))
        v48, _, _, gains = u.does()
        assert gains[ch] == 2 * (g + 3) and v48 >> ch & 1 == on, i
    u.close()


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-40s OK' % name)
