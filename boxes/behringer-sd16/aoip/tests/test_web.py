#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The web page of this firmware: its state, details and flows, 48 V, the lock. usage: test_web.py <webbench> <tests/host of the sd16 target>

Then the tests of the sd16 target for what is reused from it, as they are, on this program: addresses, TCP, the requests that change
something. Left out there: what belongs to SoundGrid and LV1, the event log, the fields that this page does not have. A request goes
through the whole of it, frame by frame; nothing goes on a network."""
import gzip
import json
import random
import re
import sys
from contextlib import contextmanager
from pathlib import Path

EXE, SD16 = sys.argv[1], Path(sys.argv[2])
sys.dont_write_bytecode = True
sys.path.insert(0, str(SD16))
from net_bench import *  # noqa: E402,F403
sys.path.insert(0, str(Path(__file__).parent))
import version  # noqa: E402
from box import ANALOGUE, GATE_INPUTS, INPUTS, NAME, OUTPUTS  # noqa: E402

V, STAMP = version.version(), version.stamp(Path(EXE).parent / 'build.h')
BUILD = version.build_text(Path(EXE).parent / 'build.h')

HOST_LINE = b'Host: 198.18.2.3\r\n'
FREE, LOCKED = 3, 0                                      # R_PRE: released and driven; not yet released


import net_bench as nb  # noqa: E402
space = globals()


class Unit(Bench):
    def __init__(self, pre=FREE):
        super().__init__(EXE)
        lease(self, lease=0xffffffff)
        self.set(pre)
        self.port = 1024

    def set(self, pre=FREE, damaged=0, gaps=0, identify=0):
        self.ask('D 0 0 0 %d %d %d %d 0 0' % (pre, damaged, gaps, identify))

    def send(self, line, headers=HOST_LINE):
        self.port += 1
        code, _, body = answer(Client(self, self.port, isn=self.port * 77777 & 0xffffffff).run(line + b' HTTP/1.1\r\n' + headers + b'\r\n'))
        return code, json.loads(body) if body[:1] == b'{' else body

    def does(self):
        self.ask('Q')
        v = self.said.split()[1:]
        return int(v[0], 16), int(v[1]), [int(x) for x in v[2:10]], [int(x) for x in v[10:]]


def test_page():
    b = Unit()
    code, h, body = get(b, b'/', 1025)
    page = gzip.decompress(body)
    assert code == 200 and h['Content-Encoding'] == 'gzip' and h['X-Frame-Options'] == 'DENY' and page.startswith(b'<!doctype html>')
    # The label of the firmware comes from the unit (fw/version.h), the page does not spell it.
    assert b'http:' not in page and b'https:' not in page and b'POST' not in page and b'Dante' not in page
    assert all(x in page for x in (b"'/s'", b"'/d'", b"'/e'", b"method:'PUT'", b'<title>%b</title>' % NAME.encode(), b'S32 AoIP port contributors' if NAME == 'S32' else b'%b port: Rieger Gerg&#337;' % NAME.encode()))
    # The names of other units are never put in as HTML. Our own name is: device_init() makes it of hexadecimal digits.
    assert b'append(x)' in page and not re.search(rb'innerHTML[^;]*from', page)
    # Nothing of another box: no other name, no sockets of digital outputs where there are none.
    assert not any(other in page for other in (b'SD16', b'SD8', b'S32') if other != NAME.encode()) and (b'if(n>23)break;' in page) == (NAME == 'SD8') and (b'S.muteall&&' in page) == (NAME == 'S32')
    assert b'n<%d;' % (GATE_INPUTS + (OUTPUTS if OUTPUTS > 8 else 12)) in page and b'n<%d?' % GATE_INPUTS in page
    # Nothing of the SoundGrid firmware of the same box.
    assert not any(x in page for x in (b'LV1', b'lv1', b'Events', b'S.silence'))
    for i, path in enumerate((b'/x', b'/ss', b'/S', b'/index.html', b'/?', b'*', b'')):
        assert get(b, path, 1030 + i)[::2] == (404, b''), path
    b.close()


def test_after_start():
    """48 V is off, whatever was before, and stays off until it is asked for in full."""
    u = Unit()
    assert u.does()[0] == 0
    s = u.send(b'GET /s')[1]
    assert s['p48'] == [0] * INPUTS and s['gain'] == ([0] * 16 + [-3] * 16)[:INPUTS] and s['ref'] == [24] * ANALOGUE and s['locked'] == 0 and 'safe' not in s
    assert (s['firmware'], s['label'], s['rate']) == (BUILD, V['LABEL'], 48000) and STAMP == version.sources(), 'fw/version.h'
    assert u.does()[:2] == (0, 0), 'looking changes nothing'
    u.close()


def test_state():
    u = Unit()
    zero = u.send(b'GET /s')[1]
    assert (zero['clock'], zero['state'], zero['damaged'], zero['gaps']) == (0, [0] * OUTPUTS, 0, 0)
    # clock: 0 nobody leads, 1 following and locked, 2 following and not yet, 3 we lead; as the sd16 target numbers them.
    for role, locked, err, clock, ns in ((1, 1, -65536, 1, -20833), (2, 1, 0, 3, 0), (1, 0, 2 ** 31 - 1, 2, 999999), (1, 0, -2 ** 31, 2, -999999), (1, 1, 3, 1, 0),
                                         (0, 0, 0, 0, 0), (0, 1, 0, 0, 0)):
        u.ask('C %d %d %d 65536 -196608' % (role, locked, err))
        s = u.send(b'GET /s')[1]
        assert (s['clock'], s['offset']) == (clock, ns), s
    u.set(damaged=65535, gaps=7)
    s = u.send(b'GET /s')[1]
    assert (s['damaged'], s['gaps']) == (65535, 7), s
    first = GATE_INPUTS                                  # as the gateware counts, the channel of output 1
    for ch in range(first + 4):
        u.ask('P %d %d' % (ch, (1 << 22 >> ch % 12) + 1))
    u.ask('P %d 8388608' % (first + 7))
    if NAME != 'S32':                                    # channel 24 is an input there; an SD8 has no digital outputs and must not show them
        u.ask('P 24 8388608'), u.ask('P 27 4194305')     # the digital outputs, 9 and 12
    u.seconds(1)
    level = (s := u.send(b'GET /s')[1])['in'] + s['out']
    there = [*range(INPUTS), *range(first, first + ANALOGUE)]
    assert len(level) == len(there) and all(abs(l + 6.02 * (c % 12 + 1)) <= 1.3 for c, l in zip(there, level) if c < first + 4), level
    assert s['out'][4:] == [-94, -94, -94, 0] + [-94] * (ANALOGUE - 8), s
    assert s['aes'][:3] == [0, -94, -94] and -8 <= s['aes'][3] <= -5 if OUTPUTS > ANALOGUE else s['aes'] == [], s
    u.set(identify=u.ms + 10000)
    assert u.send(b'GET /s')[1]['identify'] == 1
    if NAME == 'S32':                                    # the button MUTE ALL; no other box has the field
        assert s['muteall'] == 0 and u.ask('N 1') is not False and u.send(b'GET /s')[1]['muteall'] == 1
    else:
        assert 'muteall' not in s
    for pre in range(4):
        u.set(pre)
        s = u.send(b'GET /s')[1]
        assert s['locked'] == 1 - (pre >> 1 & 1)
    assert s['behind'] == 48
    u.close()


def hexed(s):
    return s.encode('latin1').hex() or '-'


def test_details():
    u = Unit()
    d = u.send(b'GET /d')[1]
    assert d['name'] == NAME + '-010203' and d['ip'] == list(IP_US) and bytes(d['mac']) == US and d['from'] == [''] * OUTPUTS and d['latency'] == 1, d
    assert (d['label'], d['version'], d['built'], d['commit']) == (V['LABEL'], V['VERSION']) + STAMP, 'fw/version.h'
    assert (d['link'], d['speed'], d['port'], d['reserve'], d['worst']) == ([0, 0], [0, 0], 0, 255, 255), d
    u.ask('C 1 1 100 65536 -196608')
    names = [('01', 'AVIO-1'), ('Left', 'x' * 31), ('c' * 31, 'u' * 31), ('a"b\\c', '<b>\n\x7f\xe9'), ('', ''), ('07', "it's"), ('08', 'SD16-abcdef'), ('9', '9'),
             ('', ''), ('10', 'AVIO-1'), ('11', 'x'), ('12', 'last'), ('13', 'y'), ('', ''), ('', ''), ('16', 'z')][:OUTPUTS]
    for i, (c, n) in enumerate(names):
        u.ask('O %d %d %s %s' % (i, i % 5, hexed(c), hexed(n)))
    # The words of the hardware (web_hw()): 0x01020304 times their number plus one, but the first, R_PRE.
    word = lambda n: 0x01020304 * (n + 1) & 0xffffffff
    for n in range(1, 9):
        u.ask('W %d %x' % (n, word(n)))
    u.ask('K 65535 255')
    code, d = u.send(b'GET /d')
    assert [bytes(d['leader']).hex(), d['drift'], d['delay']] == ['001dc1a1723c', -249999, 20833], d
    # 34 characters of a source are shown (fw/web_state.c), of 63 that there can be.
    assert d['from'] == ['01@AVIO-1', 'Left@' + 'x' * 29, 'c' * 31 + '@' + 'u' * 2, 'a?b?c@<b>???', '', "07@it's", '08@SD16-abcdef', '9@9',
                         '', '10@AVIO-1', '11@x', '12@last', '13@y', '', '', '16@z'][:OUTPUTS], d['from']
    assert d['pll'] == word(1) & 0x3ffff and d['control'] == [word(2) & 0xffff, word(2) >> 16] and d['crc'] == word(3) >> 16 & 255
    assert (d['phase'], d['phases']) == (word(4) & 3, word(4) >> 8 & 255) and d['cell'] == [word(5) & 255, word(5) >> 8 & 255] and d['adc'] == word(6) & 0xffff
    assert d['link'] == [word(7) & 1, word(7) >> 1 & 1] and d['speed'] == [word(7) >> 16 & 7, word(7) >> 19 & 7] and d['port'] == word(7) >> 2 & 1
    assert [d[k] for k in ('rx', 'tx', 'reserve', 'worst', 'lost')] == [0x1234, 0x5678, 255, 255, 65535], d
    assert u.send(b'GET /s')[1]['state'] == [i % 5 for i in range(OUTPUTS)]
    # The least reserve is kept over readings, until it is cleared; `reserve` is the least since the reading before.
    for late, spare, least in ((65535, 0x30, 0x30), (65535, 255, 0x30), (65535, 0x20, 0x20), (65535, 0x60, 0x20)):
        u.ask('K %d %d' % (late, spare))
        d = u.send(b'GET /d')[1]
        assert (d['reserve'], d['worst']) == (spare, least) and u.send(b'GET /d')[1]['reserve'] == 255, d
    u.set(damaged=65535, gaps=7 | 65534 << 16)              # above the gaps: packets that came too early
    d, s = u.send(b'GET /d')[1], u.send(b'GET /s')[1]
    assert (d['early'], s['gaps']) == (65534, 7), (d, s)
    assert u.send(b'PUT /clear')[0] == 200
    u.ask('K 1 20'), u.set(damaged=1, gaps=9 | 3 << 16)
    d, s = u.send(b'GET /d')[1], u.send(b'GET /s')[1]
    assert d['early'] == 5, d
    assert [d['reserve'], d['worst'], d['lost'], s['damaged'], s['gaps']] == [20, 20, 2, 2, 2], (d, s)
    u.close()


def test_flows():
    """GET /e: where our inputs go."""
    u = Unit()
    e = u.send(b'GET /e')[1]
    assert e == {'to': [0] * 32, 'slots': [0] * 8, 'size': [0] * 8, 'ways': [0] * 8}, e
    for i in range(8):
        u.ask('X %d %x %d %d' % (i, 0xfffefdfc - i, i and i, 16 if i & 1 else 8))
    e = u.send(b'GET /e')[1]
    assert e['ways'] == [0, 2, 3, 1, 2, 3, 1, 2]              # none for a flow that is not there
    assert e['slots'] == list(range(8)) and e['size'] == [8, 16] * 4 and e['to'][:8] == [0] * 4 + [0xfb, 0xfd, 0xfe, 0xff] and e['to'][28:] == [0xf5, 0xfd, 0xfe, 0xff]
    u.close()


def test_lengths():
    """The lengths that web_state.h promises to web.c, with the longest values."""
    u = Unit()
    u.ask('C 1 1 -2147483648 -2147483648 -8388608')
    for i in range(OUTPUTS):
        u.ask('O %d 4 %s %s' % (i, hexed('c' * 31), hexed('u' * 31)))
    for i in range(8):
        u.ask('X %d ffffffff 8 16' % i)
    for n in range(8):
        u.ask('W %d ffffffff' % n)
    # An input has 9 bytes of the state, an output 4, and 7 more if it is analogue or 4 if it is digital; a source of the details has 37.
    state = 502 - 9 * (16 - INPUTS) - 4 * (12 - OUTPUTS) + 7 * (ANALOGUE - 8) - (0 if OUTPUTS > ANALOGUE else 15) + (12 if NAME == 'S32' else 0) + len(BUILD) + len(V['LABEL'])
    details = 1041 - 37 * (12 - OUTPUTS) + len(V['LABEL']) + len(V['VERSION']) + len(STAMP[0]) + len(STAMP[1])
    assert details <= 9999, 'web.c says a length in four digits'
    for name in ('N' * 31, 'x'):                         # the length does not depend on the name of the unit
        u.ask('E 96000 1 ' + name)
        s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
        assert d['name'] == name and (s['rate'], s['preferred']) == (96000, 1)
    u.ask('E 48000 0 ' + 'N' * 31)
    for path, length in ((b'/s', state), (b'/d', details), (b'/e', 220)):
        u.port += 1
        code, h, body = answer(Client(u, u.port).run(b'GET ' + path + b' HTTP/1.1\r\n' + HOST_LINE + b'\r\n'))
        assert code == 200 and int(h['Content-Length']) == len(body) == length and json.loads(body), (path, len(body))
    d = json.loads(body) if path == b'/d' else u.send(b'GET /d')[1]
    assert (d['drift'], d['delay'], u.send(b'GET /s')[1]['offset']) == (-999999, -999999, -999999), 'what is too large is shown as the largest'
    u.close()


def as_word(s):
    """An address as it lies in a frame, for the bench."""
    return '%x' % int.from_bytes(bytes(int(x) for x in s.split('.')), 'little')


@contextmanager
def reached_at(own):
    """The browser of the bench talks to the unit at another address than that of its DHCP server."""
    def move(to):
        before = nb.IP_US
        nb.tcp.__defaults__ = tuple(to if x == before else x for x in nb.tcp.__defaults__)
        nb.IP_US = space['IP_US'] = to
    ours = nb.IP_US
    move(bytes(int(x) for x in own.split('.')))
    try:
        yield
    finally:
        move(ours)


def test_fixed_address():
    """An address fixed by a controller: taken at once and announced, no word to a DHCP server, given up with the cable and back with it; then
    by itself again; and the restart that a controller can ask for."""
    u = Unit()
    def fix(own, mask='255.255.0.0', router='0.0.0.0'):
        u.ask('G %s %s %s' % (as_word(own), as_word(mask), as_word(router)))
        return u.said
    def shown():
        s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
        return s['address'], d['ip'], d['mask'], d['router'], d['lease']
    assert shown()[0] == 1 and shown()[4] > 0
    assert fix('198.18.0.0') == 'no' and shown()[0] == 1
    fix('198.18.9.9', router='198.18.0.1')
    got = u.tick(1)
    assert [(f.type, f.op, f.spa, f.tpa) for f in got] == [(b'\x08\x06', 1, bytes((198, 18, 9, 9)), bytes((198, 18, 9, 9)))], 'announced, and nothing else'
    with reached_at('198.18.9.9'):
        assert shown() == (2, [198, 18, 9, 9], [255, 255, 0, 0], [198, 18, 0, 1], 0)
        assert not [f for _ in range(400) for f in u.tick(500)], 'nobody is asked for an address'
        u.tick(500, link=0)
        u.ask('A')
        assert u.said == 'ip 00000000', 'no address without a cable'
        assert [f.type for f in u.tick(500)] == [b'\x08\x06'] and shown()[0] == 2, 'back with the cable, announced'
        u.ask('L')
        for _ in range(5):
            u.tick(50)
        u.ask('A')
        assert u.said != 'ip 00000000', 'a moment for the last answers'
        gone = []
        for _ in range(60):
            u.tick(50)
            u.ask('A')
            gone.append(u.said == 'ip 00000000')
        assert 38 <= sum(gone) <= 42 and not gone[-1] and shown()[0] == 2, 'a restart: 2 s without a link'
    u.ask('G 0 0 0')
    first = [f for _ in range(6) for f in u.tick(500)]
    assert first and first[0].proto == 17 and first[0].src == bytes(4), 'a DHCP server is looked for again'
    u.close()


SWITCH_IP = '192.168.11.99'                               # of fw/address.c: a change there is a change of what the owner was told


def test_address_of_the_switch():
    """OUT switch on 17-24: the fixed address, once three questions a second apart have found nobody who has it, and no word to a DHCP server. If
    somebody has it, or claims it later, or wants it at the same moment: one that is found by itself, and the page says so. The cable out
    and in: tried again. What a controller says wins until it goes back to the defaults."""
    fixed, other = bytes(int(x) for x in SWITCH_IP.split('.')), bytes.fromhex('0a0000000077')
    held = (3, list(fixed), [255, 255, 255, 0], [0] * 4, 0)

    def start():
        b = Unit.__new__(Unit)                           # not yet with an address
        Bench.__init__(b, EXE)
        b.port = 1024
        b.set()
        b.ask('V 2')
        return b

    def shown(u):
        s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
        return s['address'], d['ip'], d['mask'], d['router'], d['lease']

    def frames(u, seconds, link=1):
        """(second, sender's address, address asked for) of each ARP frame, 'udp' for a datagram."""
        return [(s, bytes(f.spa), bytes(f.tpa)) if f.type == b'\x08\x06' else (s, 'udp') for s, f in u.seconds(seconds, link)]

    nobody, probes = bytes(4), [(s, bytes(4), fixed) for s in (1, 2, 3)]
    u = start()
    assert frames(u, 4) == probes and u.ip() == nobody, 'three questions, and not taken before an answer could come'
    assert frames(u, 60) == [(1, fixed, fixed)] and u.ip() == fixed, 'taken, announced once, and nothing else is ever sent'
    with reached_at(SWITCH_IP):
        assert shown(u) == held and u.send(b'GET /s')[1]['rate'] == 96000 and u.send(b'GET /d')[1]['switch'] == 2
        # Another unit that starts with the same wish is answered; frames that are cut or about others change nothing, nor does our own coming back.
        got = u.rx(arp(1, other, nobody, bytes(6), fixed))
        assert [(f.op, f.dst, f.spa) for f in got] == [(2, other, fixed)]
        claim = arp(1, other, fixed, bytes(6), fixed)
        for harmless in (claim[:41], arp(1, other, IP_HOST, bytes(6), fixed), arp(2, other, IP_HOST, US, fixed), arp(1, US, fixed, bytes(6), fixed), claim[:12] + b'\x08\0' + claim[14:]):
            u.rx(harmless)
        assert frames(u, 5) == [] and shown(u) == held
        # A restart asked for by a controller, and the cable: asked for again each time.
        u.tick(500, link=0)
        assert u.ip() == nobody and frames(u, 5) == probes + [(5, fixed, fixed)] and shown(u) == held
        # A controller fixes another one; "automatic" is its word too; the defaults are what the switch says.
        u.ask('G %s %s 0' % (as_word(SWITCH_IP[:-1] + '8'), as_word('255.255.255.0')))
        assert frames(u, 1) == [(1, bytes((192, 168, 11, 98)), bytes((192, 168, 11, 98)))]
        u.ask('B')
        assert frames(u, 5) == probes + [(5, fixed, fixed)] and shown(u) == held
        # Somebody claims it: given up.
        u.rx(claim)
        u.tick(1)
        assert u.ip() == nobody
    lease(u, lease=0xffffffff)
    assert shown(u)[:3] == (5, list(nb.IP_US), [0] * 4), 'by DHCP, because that of the switch is taken'
    assert not [f for f in frames(u, 60) if f[1] != 'udp'], 'left alone from now on'
    # The cable out and in: another network, or the other unit has gone.
    assert frames(u, 3, link=0) == [] and u.ip() == nobody
    assert frames(u, 5) == probes + [(5, fixed, fixed)]
    u.ask('G 0 0 0')
    lease(u, lease=0xffffffff)
    assert shown(u)[0] == 1, 'automatic by the word of a controller, whatever the switch says'
    u.close()

    # It is there already, and answers one of the questions; or another unit asks for it at the same moment.
    for at, frame in ((1, arp(2, other, fixed, US, nobody, mac=US)), (3, arp(2, other, fixed, US, nobody, mac=US)), (2, arp(1, other, nobody, bytes(6), fixed)),
                      (4, arp(1, other, fixed, bytes(6), fixed))):
        u = start()
        assert frames(u, at) == probes[:at]
        u.rx(frame)
        lease(u, lease=0xffffffff)
        assert shown(u)[0] == 5, at
        u.close()
    # No DHCP server either: one of our own choice.
    u = start()
    u.rx(arp(1, other, fixed, bytes(6), fixed))
    u.seconds(40)
    assert u.ip()[:2] == bytes((169, 254))
    with reached_at('.'.join(map(str, u.ip()))):
        assert shown(u)[0] == 4
    u.close()


def test_only_the_whole_request_switches_48v_on():
    """Every prefix, every single changed character, every method: 48 V comes on with exactly one line."""
    u = Unit()
    right = b'PUT /48v/3/on?confirm=yes'
    rng, tried = random.Random(1), 0
    lines = [right[:n] for n in range(len(right))] + [m + right[3:] for m in (b'GET', b'POST', b'PATCH', b'HEAD', b'OPTIONS', b'DELETE', b'put')]
    lines += [right[:i] + bytes([c]) + right[i + 1:] for i in range(len(right)) for c in b' /?=yY0\x7f' if right[i] != c]
    lines += [right[:i] + right[i + 1:] for i in range(len(right))] + [right + x for x in (b's', b'&', b'?', b'/', b' x', b'=yes')]
    lines += [b'PUT /48v/%d/on?confirm=yes' % ch for ch in (0, INPUTS + 1, 17, 99)]
    for line in lines:
        code = u.send(line)[0]
        v48 = u.does()[0]
        if v48:                                          # another channel is right too, and a space ends the line
            right_one = re.fullmatch(rb'PUT /48v/(\d\d?)/on\?confirm=yes( .*)?', line)
            assert right_one and 1 <= int(right_one[1]) <= INPUTS and v48 == 1 << int(right_one[1]) - 1 and code == 200, line
            u.send(b'PUT /48v/%d/off' % v48.bit_length())
        tried += 1
    for headers in (b'', b'Host: evil.example\r\n'):
        assert u.send(right, headers)[0] == 403 and u.does()[0] == 0
    assert tried > 200 and u.send(right)[0] == 200 and u.does()[0] == 4
    # off needs one step only, and nothing brings it back
    messages = u.does()[1]
    assert u.send(b'PUT /48v/3/off')[1]['p48'] == [0] * INPUTS and u.does()[:2] == (0, messages + 1)
    u.seconds(20)
    assert u.does()[:2] == (0, messages + 1)
    u.close()


def test_positions_of_the_switch():
    """What the page is told of each position at power-up: the default rate, how the address is found; gain and 48 V work in all of them."""
    for position, rate, given in (0, 48000, 1), (1, 96000, 1):
        u = Unit.__new__(Unit)
        Bench.__init__(u, EXE)
        u.port = 1024
        u.ask('V %d' % position)
        lease(u, lease=0xffffffff)
        u.set()
        s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
        assert (s['rate'], s['address'], s['locked'], d['switch'], d['latency']) == (rate, given, 0, position, 1), (s, d)
        assert s['p48'] == [0] * INPUTS and u.send(b'PUT /48v/5/on?confirm=yes')[1]['p48'][4] == 1 and u.send(b'PUT /gain/4/30')[1]['gain'][3] == 30
        u.close()


B_US = bytes([US[0], US[1], US[2] ^ 3]) + US[3:]


@contextmanager
def on_b(u, own):
    """The browser of the bench is in the network of port B, where the unit has another Ethernet address and `own` as its address."""
    ours, saved = nb.US, nb.ip.__defaults__
    u.ask('Y 1')
    nb.US = space['US'] = B_US
    try:
        with reached_at('.'.join(map(str, own))):
            yield
    finally:
        nb.US = space['US'] = ours
        nb.ip.__defaults__ = saved
        u.ask('Y 0')


def test_second_network():
    """Port B: an address of its own, 172.31.x.y without a server, and nothing else is answered before the network is known to be another one. Then the same page there, with
    the same rules; an answer never leaves through the other port. Both cables in one network: B is silent."""
    u = Unit()
    own = bytes((172, 31, US[4], US[5]))

    def state(links, own_frames=0):
        u.ask('S %d %d %d' % (u.ms, links, own_frames))
        return [int(x) for x in u.said.split()[1:]]
    assert state(1) == [2, 0]
    before = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
    assert before[0]['nets'] == [2, 0] and before[0]['ways'] == [0] * OUTPUTS and before[1]['ipb'] == [0] * 4 and before[1]['port'] == 0
    assert state(3) == [2, 1]
    with on_b(u, own):
        sent = u.seconds(40)
        asked = [(s, f) for s, f in sent if f.type == b'\x08\x06']
        assert all(f.proto == 17 and f.src == bytes(4) for _, f in sent if f.type != b'\x08\x06') and asked[0][1].spa == bytes(4) and asked[0][1].tpa == own
        assert u.ip() == own and asked[-1][1].spa == own, asked
        assert 9 <= [s for s, f in asked if f.spa == own][0] <= 13, 'some 11 s without a server, as on A'
        # The address is there, but the port is not used yet: it is defended, and that is all.
        arps = lambda: u.rx(arp(1, HOST, IP_HOST, bytes(6), own))
        echo = ip(1, b'\x08\0\x12\x34\0\1\0\2abcd', dst=own)
        assert [f.spa for f in arps()] == [own] and not u.rx(echo) and not u.rx(tcp(2000, 1, 0, SYN, dst=own))
        assert state(3) == [2, 2], 'a link for 3 s, an address, nothing of ours heard'
        assert [f.proto for f in u.rx(echo)] == [1]
        s, d = u.send(b'GET /s')[1], u.send(b'GET /d')[1]
        assert (s['nets'], d['ipb'], d['ip'], d['port'], s['address']) == ([2, 2], list(own), before[1]['ip'], 0, before[0]['address']), (s, d)
        assert u.send(b'PUT /48v/3/on')[0] == 428 and u.does()[0] == 0 and u.send(b'PUT /48v/3/on?confirm=yes')[0] == 200 and u.does()[0] == 4
        assert u.send(b'PUT /48v/3/off', b'Host: evil.example\r\n')[0] == 403 and u.send(b'PUT /48v/3/off')[0] == 200 and u.does()[0] == 0
    # A frame of ours at the other port: one network. Everything but ARP and DHCP ends within the same look, and begins again 10 s after the last one.
    u.seconds(20)
    assert state(3, 1) == [2, 4]
    with on_b(u, own):
        assert not u.rx(echo) and not u.rx(tcp(2001, 1, 0, SYN, dst=own)) and [f.spa for f in arps()] == [own]
        assert not [f for _, f in u.seconds(9) if f.type != b'\x08\x06' and f.proto != 17] and state(3, 1) == [2, 4]
        u.seconds(2)
        assert state(3, 1) == [2, 2] and [f.proto for f in u.rx(echo)] == [1]
    # The counter wraps. The cable out: forgotten at once, and looked at anew.
    assert state(3, 0) == [2, 4] and state(1, 0) == [2, 0]
    with on_b(u, own):
        assert not [f for _, f in u.seconds(2, link=0)] and u.ip() == bytes(4)
    assert state(3) == [2, 1]
    assert u.send(b'GET /s')[1]['nets'] == [2, 1] and u.send(b'GET /d')[1]['ip'] == before[1]['ip'], 'A has noticed nothing of all this'
    # What was counted before the link came, since power-up or by a processor that has started again, says nothing about the network of now.
    assert state(1, 0) == [2, 0] and state(3, 7) == [2, 1] and state(3, 7) == [2, 1] and state(3, 8) == [2, 4]
    u.close()


def test_not_released():
    """While the preamps are not released: no gain, no 48 V; off is always possible and nothing is shown as on."""
    for pre in (LOCKED, 1):
        u = Unit()
        u.send(b'PUT /48v/4/on?confirm=yes'), u.send(b'PUT /gain/4/20')
        u.set(pre)
        before = u.does()
        for line in (b'PUT /gain/4/30', b'PATCH /gain/4/up', b'PUT /48v/5/on?confirm=yes', b'PUT /48v/4/on?confirm=yes'):
            assert u.send(line)[0] == 423, line
        assert u.does() == before and u.send(b'GET /s')[1]['p48'] == [0] * INPUTS
        assert u.send(b'PUT /48v/4/off')[0] == 200 and u.does()[0] == 0
        u.close()


# What the files of the sd16 target take for granted, for a box with 8 or 32 inputs: the last one there is, the first that is not.
OTHERS = {'SD16': {}, 'S32': {
    'test_net.py': (("b'SD16'", "b'S32'"),),
    'test_web_api.py': (('/48v/17/on', '/48v/33/on'), ('/gain/17/0', '/gain/33/0'), ('[0] * 16', '[0] * 32'))},
    'SD8': {
    'test_net.py': (("b'SD16'", "b'SD8'"),),
    'test_web_api.py': (("/gain/16/-3', 'gain', 15,", "/gain/8/-3', 'gain', 7,"), ("/48v/16/on?confirm=yes', 'p48', 15,", "/48v/8/on?confirm=yes', 'p48', 7,"),
                        ("/48v/16/off', 'p48', 15,", "/48v/8/off', 'p48', 7,"), ('gains[15] == 0', 'gains[7] == 0'), ('/48v/17/on', '/48v/9/on'), ('/gain/17/0', '/gain/9/0'),
                        ('/gain/9/down', '/gain/8/down'), ('[0] * 16', '[0] * 8'))}}[NAME]


def reused(name, tests, changes=()):
    """Runs `tests` of a file of the sd16 target."""
    text = (SD16 / name).read_text()
    head, loop, _ = text.partition("\nfor name, test in list(globals().items()):")
    assert loop, name
    for old, new in (*changes, *OTHERS.get(name, ())):
        assert old in head, (name, old)
        head = head.replace(old, new)
    space = {'__name__': name}
    exec(compile(head, str(SD16 / name), 'exec'), space)
    for test in tests:
        space[test]()
        print('  %-48s OK' % (name[:-3] + '.' + test[5:]))


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-48s OK' % name)
reused('test_net.py', ('test_arp', 'test_ip_and_echo', 'test_dhcp', 'test_dhcp_renewed_refused_unplugged', 'test_dhcp_real_servers', 'test_linklocal'))
reused('test_web.py', ('test_request_in_pieces', 'test_address', 'test_address_from_a_server_that_must_be_asked', 'test_peaks_for_all', 'test_losses', 'test_repetitions_and_order', 'test_connections'))
# Here the preamps are locked only as long as they are not released; there is no safe mode.
reused('test_web_api.py', ('test_every_request', 'test_48v_needs_the_confirmation', 'test_locked', 'test_other_web_sites', 'test_malformed', 'test_once'),
       (("'ref', 'lv1gain', 'lv1p48'", "'ref'"), (" and s['safe'] == (state == SAFE)", "")))
b = Bench(EXE)
lease(b)
for seed in range(1, 4):
    b.ask('Z %d 100000' % seed)
print('web: OK')
