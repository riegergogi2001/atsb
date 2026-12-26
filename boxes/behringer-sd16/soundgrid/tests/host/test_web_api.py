#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The requests of the web that change something (fw/web_api.c, web.c), alone and next to the commands of LV1. usage: test_web_api.py <nettest>"""
import itertools
import json
import random
import struct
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


class Host:
    """An LV1 on the network: the SoundGrid requests that claim the unit, show that the host is there and release it."""
    def __init__(self, unit, mac=bytes.fromhex('0a0000000001')):
        self.u, self.mac = unit, mac

    def ask(self, op, body=b'', service=0):
        f = US + self.mac + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, service, 0x64 + service, op, 2, 0, 1) + body
        self.u.ask('X %d %s' % (self.u.ms, f.hex()))

    def claim(self): self.ask(5)
    def here(self): self.ask(6)
    def release(self): self.ask(10)
    def polls(self): self.ask(0x12, struct.pack('<I', 1), 2)       # clock.get_status, 5 times a second like the presence

    def stays(self, seconds):
        """The host is there for `seconds`: it says so 5 times a second."""
        for _ in range(5 * seconds):
            self.u.tick(200), self.here()


ON, UP = b'PUT /48v/4/on?confirm=yes', b'PATCH /gain/4/up'
REFUSED = (b'PUT /gain/4/30', UP, b'PATCH /gain/4/down', b'PUT /48v/5/on?confirm=yes', ON)


def test_controlled_by_lv1():
    """While a host uses the unit, gain and 48 V on are its own: LV1 does not follow what the web changes."""
    u = Unit(); lv1 = Host(u)
    u.send(ON), u.send(b'PUT /gain/4/20')
    lv1.here(), lv1.ask(7)
    s = u.send(b'GET /s')[1]
    assert (s['lv1'], s['locked']) == (0, 0) and u.send(UP)[0] == 200, 'a host that only looks does not lock'
    lv1.claim()
    for wait in (0, 1, 60):                  # from the claim on, before the first sign of life too
        lv1.stays(wait)
        before = u.does()
        for line in REFUSED:
            assert u.send(line)[0] == 423, line
        assert u.does() == before and u.send(b'PUT /48v/4/on')[0] == 428, 'nothing changed'
        s = u.send(b'GET /s')[1]
        assert (s['lv1'], s['locked'], s['p48'][3], s['gain'][3]) == (1, 2, 1, 21), s
    # Off is always possible, and what LV1 does not set by itself goes on.
    assert u.send(b'PUT /48v/4/off')[1]['p48'] == [0] * 16 and u.does()[0] == 0
    assert u.send(ON)[0] == 423 and u.does()[0] == 0, 'and not on again'
    assert u.send(b'PUT /out/1/18')[1]['ref'][0] == 18 and u.send(b'PUT /identify')[0] == 200 and u.send(b'PUT /clear')[0] == 200
    # LV1 itself is not locked.
    u.ask('C %d 3 1' % PHANTOM), u.ask('C %d 3 13' % GAIN)
    s = u.send(b'GET /s')[1]
    assert (s['p48'][3], s['gain'][3]) == (1, 10), s
    # Another host does not take the place of the first one, nor keep it.
    other = Host(u, bytes.fromhex('0a0000000002')); other.claim(), other.stays(12)
    assert u.send(b'GET /s')[1]['lv1'] == 0, 'the owner is silent, whoever else is there'
    lv1.here()
    assert u.send(UP)[0] == 423
    # Not driven at all comes first: then 48 V is shown as off, whoever controls the unit.
    u.ask('D 1 1 1 1 0 0 0 48000 2')
    s = u.send(b'GET /s')[1]
    assert (s['lv1'], s['locked'], s['p48']) == (1, 1, [0] * 16) and u.send(UP)[0] == 423
    u.ask('D 1 1 1 3 0 0 0 48000 2')
    lv1.release()
    s = u.send(b'GET /s')[1]
    assert (s['lv1'], s['locked']) == (0, 0) and u.send(UP)[1]['gain'][3] == 11, 'free at once'
    u.close()


def test_lv1_goes_silent():
    """A host that crashed, or whose cable is out, never releases the unit: the web is free again after 10 s."""
    u = Unit(); lv1 = Host(u)
    lv1.claim(), lv1.stays(3)
    u.seconds(9)
    assert u.send(UP)[0] == 423
    u.seconds(2)
    assert u.send(b'GET /s')[1]['lv1'] == 0
    assert u.send(UP)[0] == 200 and u.send(ON)[1]['p48'][3] == 1 and u.send(b'PUT /48v/3/on?confirm=yes')[0] == 200
    # It is back: locked at once, and nothing changes by itself, neither on nor off.
    before = u.does()
    lv1.here()
    assert u.send(UP)[0] == 423 and u.send(ON)[0] == 423
    lv1.stays(30)
    assert u.does() == before and before[0] == 0b1100, before
    assert u.send(b'PUT /48v/4/off')[1]['p48'] == [0, 0, 1] + [0] * 13
    # Off by the web while it was away: it does not come on when the host returns, only by its command.
    u.seconds(11)
    assert u.send(b'PUT /48v/3/off')[0] == 200
    lv1.here(), lv1.stays(30)
    assert u.does()[0] == 0
    u.ask('C %d 2 1' % PHANTOM)
    assert u.does()[0] == 0b100
    # The milliseconds go round after 49 days: a host that was silent for as long is not there again.
    u.ms = 0xffffff00; lv1.here()
    assert u.send(UP)[0] == 423
    u.seconds(9)
    assert u.send(UP)[0] == 423
    u.seconds(2)
    assert u.send(UP)[0] == 200
    u.ms += 0xffffffff - 5000; u.ms &= 0xffffffff; u.tick(0)
    assert u.send(UP)[0] == 200, 'not there once more after a whole turn'
    u.close()


def together(u, seconds, *signs):
    """Hosts side by side: their signs come in this order, spread over 200 ms, again and again."""
    for _ in range(5 * seconds):
        for sign in signs:
            u.tick(200 // len(signs)), sign()
        u.tick(200 % len(signs))


def free(u):
    s = u.send(b'GET /s')[1]
    code = u.send(b'PUT /gain/4/20')[0]
    assert (s['lv1'], s['locked'], code) in ((0, 0, 200), (1, 2, 423)), (s['lv1'], s['locked'], code)
    return code == 200


A, B, M, L = (bytes.fromhex('0a00000000%02x' % n) for n in (1, 2, 3, 4))


def test_host_at_work_without_a_claim():
    """A computer in place of the one that has claimed the unit gets no claim, but works with it all the same: it polls the clock and says that
    it is there. Only both signs, from one address, lock the web."""
    # A host that only lists the unit; the live view of ATSB Flasher, which says that it is no host; both next to each other.
    for signs in ('b.here',), ('m.polls',), ('b.here', 'm.polls'), ('m.polls', 'b.here', 'm.polls'):
        u = Unit()
        hosts = {'b': Host(u, B), 'm': Host(u, M)}
        together(u, 30, *(getattr(hosts[x[0]], x[2:]) for x in signs))
        assert free(u), signs
        u.close()
    # The owner has gone without a word, and the other host never claims, or in vain.
    for claims in (False, True):
        u = Unit(); a, b = Host(u, A), Host(u, B)
        u.send(ON)
        a.claim(), together(u, 3, a.polls, a.here), u.seconds(11)
        assert free(u)
        if claims:
            b.claim()
        together(u, 1, b.here, b.polls)
        before = u.does()
        for line in REFUSED:
            assert u.send(line)[0] == 423, line
        assert not free(u) and u.does() == before
        together(u, 60, b.here, b.polls)
        assert not free(u) and u.send(b'PUT /48v/4/off')[1]['p48'] == [0] * 16, 'off is always possible'
        together(u, 1, b.here, b.polls)
        u.seconds(9)
        assert not free(u)
        u.seconds(2)
        assert free(u), '10 s after the last sign'
        u.close()
    # The owner leaves while the other one works: with a word, or without one.
    for word in (True, False):
        u = Unit(); a, b = Host(u, A), Host(u, B)
        a.claim(), together(u, 5, a.polls, b.here, b.polls, a.here)
        assert not free(u)
        if word:
            a.release()
        for _ in range(20):
            together(u, 1, b.here, b.polls)
            assert not free(u), 'no gap'
        u.close()
    # A sign that stops: 10 s later it is no host at work any more, whatever else it goes on with.
    for goes_on in ('here', 'polls'):
        u = Unit(); b = Host(u, B)
        together(u, 3, b.here, b.polls)
        together(u, 8, getattr(b, goes_on))
        assert not free(u)
        together(u, 3, getattr(b, goes_on))
        assert free(u), goes_on
        u.close()
    # It is alone and releases the unit, though it never had it: free at once.
    u = Unit(); b = Host(u, B)
    together(u, 3, b.here, b.polls)
    Host(u, L).release()
    assert not free(u), 'the word of another host is not its own'
    b.release()
    assert free(u)
    u.close()


def test_hosts_in_step():
    """Hosts whose signs keep the same order for minutes, next to an ATSB Flasher and a host that only lists: found in every order, without a gap."""
    for order in itertools.permutations(range(6)):
        if order[0]:                         # the others are the same circles
            continue
        u = Unit(); a, b, m, l = (Host(u, x) for x in (A, B, M, L))
        signs = [(a.polls, a.here, b.polls, b.here, m.polls, l.here)[i] for i in order]
        together(u, 4, *signs)
        for _ in range(3):
            assert not free(u), order
            together(u, 4, *signs)
        # One of the two goes; the other one is enough, from the first moment on.
        rest = [x for x in signs if x not in (a.polls, a.here)]
        for _ in range(4):
            together(u, 3, *rest)
            assert not free(u), order
        together(u, 11, m.polls, l.here)
        assert free(u), order
        u.close()


def test_lv1_comes_during_a_request():
    """The hold of 2 s ends with the request, so what counts is the moment when it is carried out."""
    for came in ('claim', 'here'):
        u = Unit(); lv1 = Host(u)
        if came == 'here':
            lv1.claim(), u.seconds(11)
        text = ON + b' HTTP/1.1\r\n' + HOST + b'\r\n'
        c = Client(u, 51000)
        u.rx(c.frame(ACK | PSH, text[:30])); c.seq += 30     # the first line is there, the request not complete
        getattr(lv1, came)()
        u.tick(200)
        out = u.rx(c.frame(ACK | PSH, text[30:])) + u.tick(5)
        assert any(b' 423 ' in x.data for x in out) and u.does()[0] == 0, came
        u.close()


def test_setup_position():
    """OUT on 9-16: the web sets gain and 48 V also while LV1 is there. What the gateware does not drive stays locked."""
    u = Unit(); lv1 = Host(u)
    lv1.claim()
    assert u.send(UP)[0] == 423
    u.ask('B 640aa8c0')
    u.seconds(8), lv1.here()
    def send(line):
        u.port += 1
        c = Client(u, u.port, isn=u.port * 77777 & 0xffffffff, to=bytes([192, 168, 10, 100]))
        code, _, body = answer(c.run(line + b' HTTP/1.1\r\n' + HOST + b'\r\n'))
        return code, json.loads(body) if body[:1] == b'{' else None
    code, s = send(b'PUT /48v/4/on?confirm=yes')
    assert code == 200 and (s['lv1'], s['locked'], s['p48'][3]) == (1, 0, 1), (code, s)
    assert send(b'PUT /48v/5/on')[0] == 428, 'never without the confirmation'
    assert send(b'PUT /gain/4/20')[1]['gain'][3] == 20 and send(UP)[1]['gain'][3] == 21
    d = send(b'GET /d')[1]
    assert (d['ip'], d['mask'], d['router'], d['lease']) == ([192, 168, 10, 100], [255, 255, 255, 0], [0] * 4, 0), d
    b = Host(u, B)
    together(u, 12, b.polls, b.here)
    s = send(b'GET /s')[1]
    assert (s['lv1'], s['locked']) == (1, 0) and send(UP)[0] == 200, 'nor next to a host without a claim'
    u.ask('D 1 1 1 1 0 0 0 48000 2')
    assert send(UP)[0] == 423 and send(b'GET /s')[1]['locked'] == 1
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
    """An LV1 that has not claimed the unit, or has left it: the last command wins, and the state says what LV1 believes."""
    u = Unit()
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


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.startswith('test_'):
            test()
            print('  %-40s OK' % name)
