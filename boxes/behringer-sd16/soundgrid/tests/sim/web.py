# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenarios web and web-far of test_top.py, for the program and the gateware with the web page. web: the web page is fetched
and changes are asked for (fw/web_api.h) while the SD16 is clock master and sends audio, through the two switches of configuration of the
scenario `config-switch`, whose checks all apply: no packet of audio may be missing or late for it. web-far: a master puts the start of a configuration hours away.

What the SD16 must answer comes from the same program compiled for the host (tests/host/nettest.c), which is also asked
for the numbers that the browser has to acknowledge. The bench (sim/tb_top.v) counts the cycles spent on each frame: cycles.txt.
"""
import json
import os
import re
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'host'))
import net_bench as nb

EXE = os.path.join(ROOT, 'build', 'net', 'nettest')
# The program prepares a switch SW_PREP = 8 ms before its date and needs up to 4.8 ms of that (fw/audio.c).
LIMIT_US = 2000
LOG = b'Content-Length: 196\r\n'
# Changes that alter no digital level but that of output 8: the gains are those of a relay step alone.
CHANGES = (b'PUT /gain/3/5', b'PUT /gain/9/10', b'PUT /48v/16/on?confirm=yes', b'PUT /48v/16/off', b'PUT /48v/2/on', b'PUT /out/8/18', b'PATCH /gain/20/up')
CODES = [200, 200, 200, 200, 428, 200, 400]
# Then a host claims the unit: gain and 48 V on are its own from there on (web_locked() of fw/web_state.h).
HOSTED = (b'PUT /gain/3/6', b'PATCH /gain/3/up', b'PUT /48v/2/on?confirm=yes', b'PUT /48v/2/off')
HOSTED_CODES = [423, 423, 423, 200]
LATE = 1100                              # first port of the connections asked for while a switch waits


def conversation(mac, dna):
    """Frames before the audio starts, while it runs, and while a switch waits for its date: lists of (name, frame); then the
    frames that the SD16 must send for the first two."""
    nb.US = mac
    xid = struct.pack('<I', zlib.crc32(mac) + 1 & 0xffffffff)
    b = nb.Bench(EXE, dna & 0xffffffff)
    want, log, rx = [], [], b.rx

    def note(frame):
        out = rx(frame)
        log.append(('HTTP', frame))
        want.extend(f.raw for f in out)
        return out
    nb.lease(b, lease=0xffffffff)
    lease = [('DHCP offer', nb.udp(67, 68, nb.dhcp_msg(nb.OFFER, xid, lease=0xffffffff))),
             ('DHCP acknowledge', nb.udp(67, 68, nb.dhcp_msg(nb.DACK, xid, lease=0xffffffff)))]
    b.rx = note
    # The first number of a connection holds the time, in steps of 4,096 ms (fw/net_tcp.c). The whole simulation lies in the first step, so
    # the clock of the program on the host stands still from here on.
    assert b.ms < 4096
    tick = b.tick
    b.tick = lambda ms=0, **k: tick(0, **k)
    b.ask('D 0 1 1 3 0 0 0 48000 2')         # as the unit is by then: master, preamps released, normal mode. Else it refuses gain and 48 V
    nb.get(b, b'/', 1025)
    for i in range(3):
        nb.get(b, b'/s', 1026 + i)
    nb.get(b, b'/e', 1030)
    nb.get(b, b'/d', 1029)
    for i, line in enumerate(CHANGES + HOSTED):
        if i == len(CHANGES):
            claim = mac + nb.HOST + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, 0, 0x64, 5, 2, 0, 1)
            log.append(('claim', claim))
            b.ask('X %d %s' % (b.ms, claim.hex()))
        c = nb.Client(b, 1060 + i)
        c.run(line + b' HTTP/1.1\r\nHost: 192.0.2.3\r\nUser-Agent: ' + b'x' * 80 + b'\r\n\r\n')
        c.close()
    # The most work that a frame can make: the longest of each kind.
    note(nb.arp(1, nb.HOST, nb.IP_HOST, bytes(6), nb.IP_US))
    ping = b'\x08\0' + bytes(554)
    note(nb.ip(1, ping[:2] + struct.pack('>H', nb.csum(ping)) + ping[4:]))
    note(nb.udp(67, 68, nb.dhcp_msg(nb.OFFER, xid, extra=bytes(548 - 260))))
    c = nb.Client(b, 1040)
    c.run(b'GET /s HTTP/1.1\nHost:1\nX: ' + b'x' * (nb.MSS - 29) + b'\n\n')
    c.close()
    # Requests made to cost time: no line feed, only what the parser has a branch for, more than the window, control bytes.
    for i, data in enumerate((b'\nhost:' + b'1' * 250, b'\n' + b'host:1\n' * 36, b'\n' + b'hx\n' * 85, b'\n' + b'hosthost\n' * 28, b'x' * nb.MSS, b'\t' * nb.MSS, b'\r' * nb.MSS, b'x\n' * (nb.MSS // 2), b'x' * 536, b'\x01' * 534 + b'\n\n',
                              b'\x01' * nb.MSS)):
        c = nb.Client(b, 1041 + i)
        note(c.frame(nb.ACK | nb.PSH, data))
        c.seq += len(data)
        note(c.frame(nb.RST))
    b.rx = rx
    b.close()
    return lease, log, [('SYN while a switch waits', nb.tcp(LATE + i, 1, 0, nb.SYN)) for i in range(16)], want


def frames(mac, dna, switch_frames, pause, grid):
    """The frames of the scenario: those of `config-switch`, with the browser in between."""
    f = switch_frames(mac)
    lease, web, late, _ = conversation(mac, dna)
    lease = [(n, x, True) for n, x in lease]
    web = [(n, x, True) for n, x in web]
    late = [x for n, y in late for x in ((n, y, True), ('pause', pause, 5))]
    gap = ('pause', pause, 60)
    web = [x for y in web for x in (y, ('pause', pause, 25))]    # as a browser that waits for each answer
    at = [i for i, x in enumerate(f) if x[0] == 'set_config B, A running'][0]
    # Connections are asked for all through the wait for the date of B. The page is asked for once more after the switch.
    return f[:1] + [gap, lease[0], gap, lease[1], gap] + f[1:at] + web + f[at:at + 1] + [('as far as can be from the next date', grid, 16)] + f[at + 1:at + 2] + late + f[at + 2:] + web[:16]


def far(mac, before, beacon):
    """Scenario web-far: `before` and `beacon` of the master, then a connection asked for. No DHCP server: to the address that
    the SD16 has chosen meanwhile."""
    nb.US = mac
    own = bytes([169, 254, min(max(mac[4], 1), 254), mac[5]])
    return before + [beacon, ('SYN with a date far away', nb.tcp(LATE, 1, 0, nb.SYN, dst=own), False)]


FIXED = bytes([192, 168, 10, 100])        # SETUP_IP of fw/main.c


def check_address(sc, others):
    """The IP address follows the OUT switch: on 9-16 a fixed one, tried before it is used, and no question for a server; else DHCP. `others`: the
    frames of the SD16 that are not SoundGrid, in their order."""
    if sc not in ('ionic', 'ionic-9-16', 'late-1-8', 'late-9-16', 'switch-safe'):
        return []
    def kind(f):
        if f[12:14] == b'\x08\0' and f[23] == 17:
            return 'd'                       # a question for a DHCP server
        if f[12:14] == b'\x08\x06' and f[28:32] in (bytes(4), f[38:42]):
            tried = f[28:32] == bytes(4)     # an address tried, or announced because it is used
            return ('t' if tried else 'u') if f[38:42] == FIXED else 'l' if f[38:40] == b'\xa9\xfe' else '?'
        return '?'
    kinds = ''.join(kind(f) for f in others)
    # Until the position is in force, and without a server, it goes as on 1-8: d, and l for a link-local address.
    want = {'ionic': 'd[dl]*', 'late-1-8': 'd[dl]*', 'ionic-9-16': 't{3}u+', 'late-9-16': 'd+t{1,3}u*', 'switch-safe': 'd+t{1,3}u*'}[sc]
    ok = bool(re.fullmatch(want, kinds))
    print('  %-14s address asked for as the switch says: %s: %s' % (sc, kinds, 'right' if ok else 'WRONG, %s expected' % want))
    return [] if ok else ['address: %s' % kinds]


CHOSEN = bytes([203, 0, 113, 77])
# Asked for at the fixed address while a host has the unit; then, at the address that was chosen, with the host and after it has gone.
SETUP = ((FIXED, b'GET /s'), (FIXED, b'PUT /gain/3/5'), (FIXED, b'PUT /gain/3/0'), (FIXED, b'PUT /48v/16/off'), (FIXED, b'PUT /48v/16/on'), (FIXED, b'PUT /48v/16/on?confirm=yes'),
         (FIXED, b'PUT /ip/203.0.113.0/24'), (FIXED, b'PUT /ip/203.0.113.77/24'), (CHOSEN, b'GET /d'), (CHOSEN, b'GET /s'))
SETUP_CODES = [200, 200, 200, 200, 428, 200, 400, 200, 200, 200]


def setup(mac, dna, ionic, pause):
    """Scenario setup, OUT on 9-16: `ionic` are the frames of that scenario. The host claims the unit and sets a gain and 48 V; the web does the same
    next to it, at the fixed address, then gives the unit another address; the host goes and comes back."""
    named = {n: (n, x, r) for n, x, r in ionic}
    release = ('release', mac + nb.HOST + b'\x89\x08' + struct.pack('<HHBBHHBBHQ', 0x0501, 3, 1, 1, 0, 0x64, 10, 2, 0, 40), True)
    nb.US = mac
    b = nb.Bench(EXE, dna & 0xffffffff)
    b.ask('D 0 1 1 3 0 0 0 48000 2')
    b.ask('B %x' % int.from_bytes(FIXED, 'little'))
    b.seconds(8)
    out, rx = [], b.rx

    def note(frame):
        out.append(('HTTP', frame, False))
        out.append(('pause', pause, 25))
        return rx(frame)
    for i, (to, line) in enumerate(SETUP):
        if to == CHOSEN and SETUP[i - 1][0] == FIXED:
            b.ms = 20000                     # the clock of the host goes on for the change of the address, see below
            b.seconds(8)
            out.append(('pause', pause, 150))
        if i == len(SETUP) - 1:
            out.append(release)
        b.ms = 100                           # the first number of a connection holds the time (conversation()); the unit is in its first seconds
        b.rx = note
        c = nb.Client(b, 1200 + i, to=to)
        c.run(line + b' HTTP/1.1\r\nHost: 192.0.2.3\r\n\r\n')
        b.rx = rx
    b.close()
    first = ('presence (broadcast)', 'claim', 'presence after the claim', 'gain channel 11', '48 V channel 16')
    rest = [x for x in ionic if x[0] not in first]
    return [named[n] for n in first] + [('pause', pause, 150)] + out + [('claim again', named['claim'][1], True)] + rest


def check_setup(others):
    """`others`: the frames of the SD16 that are not SoundGrid."""
    parts = {}
    for f in others:
        if f[12:14] == b'\x08\0' and f[23] == 6 and struct.unpack('>H', f[16:18])[0] > 44:
            parts.setdefault(struct.unpack('>H', f[36:38])[0], []).append((f[26:30], f[54:14 + struct.unpack('>H', f[16:18])[0]]))
    answers = [(parts.get(1200 + i, [(b'', b'')])[0][0], b''.join(x for _, x in parts.get(1200 + i, []))) for i in range(len(SETUP))]
    codes = [int(x.split()[1]) if x else 0 for _, x in answers]
    # The change of the address cuts the answer to it short here, where a second lasts 2 ms: of that one the code is all.
    body = [{} if b'/ip/' in line else json.loads(x.partition(b'\r\n\r\n')[2] or b'{}') for (_, line), (_, x) in zip(SETUP, answers)]
    res = [('requests next to a host: %s' % codes, codes == SETUP_CODES),
           ('each answered from the address of that moment', [a for a, _ in answers] == [to for to, _ in SETUP])]
    if codes == SETUP_CODES:
        s, d, last = body[0], body[8], body[9]
        res += [('the host is there and nothing is locked, its gain and 48 V are shown', (s['lv1'], s['locked'], s['gain'][10], s['p48'][15]) == (1, 0, 43, 1)),
                ('gain and 48 V changed next to it', (body[1]['gain'][2], body[2]['gain'][2], body[3]['p48'][15], body[5]['p48'][15]) == (5, 0, 0, 1)),
                ('the chosen address is in use', (d['ip'], d['mask'], d['ipset'], d['switch']) == (list(CHOSEN), [255, 255, 255, 0], 2, 1)),
                ('the host has gone, gain and 48 V stay', (last['lv1'], last['locked'], last['gain'][10], last['p48'][15]) == (0, 0, 43, 1))]
    for name, ok in res:
        print('  %-14s %s: %s' % ('setup', name, 'right' if ok else 'WRONG'))
    return ['setup: ' + name for name, ok in res if not ok]


def check_far(others):
    """`others`: the frames of the SD16 that are not SoundGrid."""
    ok = any(f[12:14] == b'\x08\0' and f[23] == 6 and f[36:38] == struct.pack('>H', LATE) and f[47] == nb.SYN | nb.ACK for f in others)
    print('  web-far        connection answered although a configuration waits: %s' % ('right' if ok else 'WRONG'))
    return [] if ok else ['web-far: no answer while a configuration waits for a date far away']


def check(d, mac, dna, others, stamps, date, lead):
    """`others`: the frames of the SD16 that are not SoundGrid, `stamps`: when they left, `date`: that of the second switch,
    `lead`: samples from its announcement to it."""
    _, web, _, want = conversation(mac, dna)
    res = []

    def same(got, expected):
        """Equal but for the numbers of a state, which are looked at below, and the checksum."""
        expected = expected + bytes(max(0, 60 - len(expected)))
        if LOG in expected:                  # events: looked at below
            return len(got) == len(expected) and got[:50] + got[52:-196] == expected[:50] + expected[52:-196]
        if expected[54:56] == b',"' or b'json' in expected:
            return got[:50] == expected[:50] and re.sub(rb'[-0-9 ]', b'0', got[52:]) == re.sub(rb'[-0-9 ]', b'0', expected[52:]) and (
                expected[54:58] != b'HTTP' or got[54:69] == expected[54:69])       # the code of the answer
        return got == expected
    got = [f for f in others if not (f[12:14] == b'\x08\0' and f[23] == 17) and not (f[12:14] == b'\x08\x06' and f[21] == 1)]
    head = got[:len(want)]
    bad = [i for i, (g, w) in enumerate(zip(head, want)) if not same(g, w)]
    res.append(('page, states, ARP and echo while the audio runs: %d frames as from the program on the host' % len(want),
                len(head) == len(want) and not bad, (len(head), len(want), bad and (head[bad[0]].hex(), want[bad[0]].hex()))))
    left = [(date - t & 0xffffffff, struct.unpack('>H', f[36:38])[0] if f[12:14] == b'\x08\0' and f[23] == 6 else 0) for f, t in zip(others, stamps)]
    left = [(t, port) for t, port in left if t < 4800]
    early = [t for t, port in left if port >= LATE]
    # The page answers up to 480 samples before the date, and the date is 1,008 samples away when it is given (frames(), `grid`).
    res.append(('while a switch waits, %d samples: %d connections answered, the last frame %d samples before the date' % (
        lead, len(early), min(left)[0] if left else 0), 930 <= lead <= 1008 and len(early) >= 5 and min(left)[0] >= 384, (lead, left)))
    answers = {}
    for f in head:
        if f[12:14] == b'\x08\0' and f[23] == 6 and struct.unpack('>H', f[16:18])[0] > 44:
            answers.setdefault(struct.unpack('>H', f[36:38])[0], []).append(f[54:14 + struct.unpack('>H', f[16:18])[0]])
    answers = {port: b''.join(x) for port, x in answers.items()}
    codes = [int(answers.get(1060 + i, b'- 0').split()[1]) for i in range(len(CHANGES))]
    hosted = [int(answers.get(1060 + len(CHANGES) + i, b'- 0').split()[1]) for i in range(len(HOSTED))]
    last = json.loads(answers.get(1060 + len(CHANGES) + 3, b'').partition(b'\r\n\r\n')[2] or b'{}')
    res.append(('claimed by a host: gain and 48 V on refused, 48 V off done: %s' % hosted, hosted == HOSTED_CODES and
                (last.get('lv1'), last['locked'], last['gain'][2], last['p48'][1]) == (1, 2, 5, 0), last))
    states = [json.loads(answers[port].partition(b'\r\n\r\n')[2]) for port in [1026, 1027, 1028] + [1060 + i for i, c in enumerate(codes) if c == 200] if port in answers]
    res.append(('changes answered with %s' % codes, codes == CODES, ''))
    now = [(s['gain'][2], s['gain'][8], s['p48'][15], s['ref'][7]) for s in states]
    res.append(('states: master, 48 kHz, preamps on, each change in the answer to it',
                all((s['clock'], s['rate'], s['locked'], s['safe']) == (3, 48000, 0, 0) for s in states) and
                now == [(0, 0, 0, 24)] * 3 + [(5, 0, 0, 24), (5, 10, 0, 24), (5, 10, 1, 24), (5, 10, 0, 24), (5, 10, 0, 18)], now))
    more = json.loads(answers.get(1029, b'').partition(b'\r\n\r\n')[2] or b'{}')
    res.append(('details: our address, link, speed as the PHY model gives it, preamps driven', more.get('ip') == list(nb.IP_US) and bytes(more['mac']) == mac and
                (more['link'], more['speed'], more['port'], more['preamps'], more['switch']) == ([1, 1], [7, 7], 0, 3, 0), more))
    log = [f[-196:] for f in head if LOG in f]
    events = [struct.unpack_from('<IBB', e, i)[1:] for e in log for i in range(4, 196, 8) if e[i + 4]]
    res.append(('event log: start in normal mode, links up, 48 kHz, master, nothing wrong', events == [(1, 2), (2, 1), (2, 3), (4, 48), (3, 3)], events))
    rows = [[int(x) for x in l.split()] for l in open(os.path.join(d, 'cycles.txt'))]
    kinds = {}
    for kind, length, cycles in rows:
        kinds.setdefault(kind, []).append((cycles, length))
    names = {0: 'turn of the main loop without them', 1: 'received frame, ICMP', 6: 'received frame, TCP', 17: 'received frame, UDP',
             255: 'received frame, ARP', 256: 'frame sent by the timers'}
    worst = 0
    for k, v in sorted(kinds.items()):
        c, n = max(v)
        print('    %-36s %4d times, worst %6d cycles = %4d us%s' % (names[k], len(v), c, c // 16, ' (%d bytes)' % n if k else ''))
        worst = max(worst, c if k else 0)
    parts = {}                               # each part of an answer has a length of its own
    for cycles, length in kinds.get(256, []):
        parts[length] = max(parts.get(length, 0), cycles)
    print('    sent, bytes: us  ' + ', '.join('%d: %d' % (n, c // 16) for n, c in sorted(parts.items())))
    res.append(('time for one frame: %d us at most, %d allowed' % (worst // 16, LIMIT_US), {1, 6, 17, 255, 256} <= set(kinds) and worst // 16 <= LIMIT_US, ''))
    depth = int(open(os.path.join(d, 'stack.txt')).read())
    res.append(('stack: %d bytes used at the deepest, 2048 kept free' % depth, 0 < depth < 1600, ''))
    errors = []
    for n, ok, detail in res:
        print('  %-14s %s: %s' % ('web', n, 'right' if ok else 'WRONG %s' % (detail,)))
        if not ok:
            errors.append('web : ' + n)
    return errors
