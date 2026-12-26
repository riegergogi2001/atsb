# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What happens to the unit while compare.py watches two programs: each scene is a function of the units and of a seed. Those in RANDOM are run with
several seeds."""
import struct

from world import AUD, CHECK, CONTROL, CONTROLLER, MDNS, PEAK, PTP, STAGE_IP, STAGE_MAC, World, group_mac, name, nb, unzipped

ONE = struct.pack('>3H', 1, 1, 0)
CODES = (0x1000, 0x1001, 0x1002, 0x1003, 0x1100, 0x1101, 0x1102, 0x2000, 0x2010, 0x2013, 0x2032, 0x2200, 0x2201, 0x2202, 0x2204, 0x2320, 0x3000, 0x3001, 0x3010,
         0x3014, 0x3200, 0x3300, 0x3401, 0x4100, 0x0100, 0x0101, 0x0102, 0x3fff, 0)
KINDS = (0x61, 0xc1, 0x13, 0x21, 0x81, 0x83, 0x85, 0x1008, 0x63, 0x77, 0x90, 0x99)
FORM = ['id=1', 'nchan=4', 'fpp=16,16', 'enc=24', 'rate=48000', 'latency_ns=1000000', 'at2']


def started(units, seed=0, **k):
    """The unit has its address and leads the clock."""
    w = World(units, seed=seed, **k)
    w.run(5000, 5)
    return w


def page(units):
    """The page as a browser unpacks it, with the head of its answer."""
    return unzipped(started(units).web(b'GET /', 40000))[1]


def lists(w):
    """Everything that a controller reads."""
    for code in CODES[:1] + CODES[2:5] + CODES[6:9] + (0x2032, 0x2200, 0x2204, 0x2320, 0x3000, 0x3200, 0x3300, 0x4100):
        for content in (ONE, b'', struct.pack('>3H', 1, 9, 0), struct.pack('>3H', 1, 40, 0), struct.pack('>3H', 1, 0, 0)):
            w.ask(code, content)
    for kind in (0x61, 0xc1, 0x13, 0x21, 0x81, 0x83, 0x85, 0x1008, 0x63):
        w.tell(kind)
        w.run(20)


def start(units, seed):
    """Addresses taken, renewed, lost and defended; links; a phase of the reception that is wrong."""
    w = World(units)
    w.run(20000, 10)                                         # a lease is taken, half of it goes by
    w.run(700_000, 50)
    w.dhcp = False                                           # the server is gone: the lease ends, then an address of our own
    w.run(900_000, 50)
    ours = w.sent[-1][26:30]
    for asks, sender in ((1, ours), (1, bytes(4)), (2, ours), (2, ours)):       # others want it
        for _ in range(3):
            w.give(nb.arp(asks, STAGE_MAC, sender, bytes(6), ours))
            w.run(4000, 10)
    w.run(120_000, 50)
    w.dhcp = 100
    w.run(300_000, 50)
    w.link = 0
    w.run(3000, 5)
    w.link = 1                                               # A alone: what a cable in B does is no longer nothing: ../test_two_ports.py
    w.run(5000, 5)
    w.units.set(CHECK, 0x01000000)                           # no frame arrives right: the receive phase is changed
    for k in range(12):
        w.units.set(CHECK, k << 24 | k << 16)
        w.run(1000, 10)


def positions(units, seed):
    """The OUT switch on 9-16 or 17-24, and an address there that somebody else has."""
    w = World(units, seed + 1, dhcp=seed == 0)
    w.run(9000, 5)
    lists(w)
    if seed == 1:
        fixed = bytes([192, 168, 11, 99])
        w.give(nb.arp(1, STAGE_MAC, fixed, bytes(6), fixed))
        w.run(20000, 5)
        w.dhcp = True
        w.run(30000, 5)
        w.link = 0
        w.run(1000, 5)
        w.link = 1
        w.run(1500, 5)
        w.give(nb.arp(1, STAGE_MAC, bytes(4), bytes(6), fixed))
        w.run(9000, 5)


def asleep(units, seed):
    """No original controller, or no number of the device: nothing on the network."""
    w = World(units)
    w.units.set(0x5c, 0) if seed == 0 else w.units.set(0x68, 0)
    w.units.set(0x38, 0x4000)
    w.run(20000, 10)
    w.give(nb.arp(1, STAGE_MAC, STAGE_IP, bytes(6), STAGE_IP))


def questions(units, seed):
    """Discovery, answers, records; names given and taken back; settings."""
    w = started(units)
    lists(w)
    n = 'SD16-' + w.mac[3:].hex()
    chan = '._netaudio-chan._udp.local'
    asked = [('_services._dns-sd._udp.local', 12), ('_netaudio-arc._udp.local', 12), ('_netaudio-cmc._udp.local', 12), ('_netaudio-chan._udp.local', 12), ('_netaudio-bund._udp.local', 12),
             (n + '.local', 1), (n + '._netaudio-arc._udp.local', 33), (n.upper() + '._netaudio-cmc._udp.local', 255), ('07@' + n + chan, 16), ('1@' + n + '._netaudio-bund._udp.local', 16),
             ('07@' + n + 'x' + chan, 16), ('x07@' + n + chan, 16), ('17@' + n + chan, 16), ('other.local', 1)]
    for q in asked:
        w.look(q)
        w.run(30)
    w.look(*asked)
    w.run(200)
    long = 'x' * 31
    for pairs in (((3, 'Vox 1'), (4, 'Kick')), ((3, 'Vox 2'),), ((3, 'KICK'),), ((3, 'a=b'),), ((5, long), (6, 'y' * 32)), ((17, 'z'),), ((3, ''),), ((4, '01'),),
                  tuple((c, '%02d' % c + 'n' * 29) for c in range(1, 17))):
        w.labels(0x2013, 6, *pairs)
        w.run(300)
        w.labels(0x3001, 4, *(p for p in pairs if p[0] < 13))
        w.look(('Vox 1@' + n + chan, 16), ('03@' + n + chan, 16), ('vox 2@' + n + chan, 33))
        w.run(700)
        lists(w)
    w.labels(0x2013, 6, (16, ''), (15, ''))
    w.ask(0x3401, bytes([0, 0, 0, 0, 0, 0, 6, 0, 1, 1, 0, 3, 0, 3, 0, 26]) + b'Left\0')
    for text in (b'Stage-1\0', b'-x\0', b'x-\0', b'a b\0', b'Stage-1\0', b'', b'\0', b'q' * 32 + b'\0', b'q' * 31 + b'\0'):
        w.ask(0x1001, text)
        w.run(2500, 2)
        w.look(('Stage-1.local', 1), (n + '.local', 1), ('01@Stage-1' + chan, 16))
        w.run(300)
    for ns in (1000000, 2000000, 4000000, 5000000, 3000000):
        w.ask(0x1101, struct.pack('>BBHHHHHHHH', 5, 4, 0x8205, 32, 0x0211, 16, 0x8301, 36, 0x0310, 16) + bytes(2) + struct.pack('>II', ns, ns))
        w.run(20)
        w.ask(0x1100, ONE)
    w.ask(0x1001, port=8800)
    w.ask(0x3010, port=8800)
    for body in (struct.pack('>II', 0x20000, 0x01000000), struct.pack('>II', 0x20000, 0), struct.pack('>II', 0x20000, 0x02000000)):
        w.tell(0x21, body)
        w.run(1200, 2)
    for body in (bytes(4), struct.pack('>I', 2), struct.pack('>I', 1), struct.pack('>I', 3)):
        w.tell(0x77, body)
        w.run(3000, 2)
    fixed = lambda mode, *ips: struct.pack('>IIHH', 0, 0, 0, mode) + b''.join(bytes(i) for i in ips) + bytes(8)
    for body in (fixed(2, (10, 1, 2, 50), (255, 255, 255, 0), (0, 0, 0, 0), (10, 1, 2, 1)), fixed(2, (10, 1, 2, 255), (255, 255, 255, 0), (0, 0, 0, 0), (0, 0, 0, 0)),
                 fixed(2, (127, 1, 2, 5), (255, 255, 255, 0), (0, 0, 0, 0), (0, 0, 0, 0)), fixed(2, (10, 1, 2, 3), (255, 0, 255, 0), (0, 0, 0, 0), (0, 0, 0, 0)),
                 fixed(1), fixed(0)):
        w.tell(0x13, body)
        w.run(2500, 2)
        w.tell(0x13)
        w.run(100)
        lists(w)
    for body in (struct.pack('>I', 0x10000), struct.pack('>I', 0x10001), struct.pack('>I', 0)):
        w.tell(0x90, body)
        w.run(6000, 2)


def browser(units, seed):
    """Every request of the page, right and wrong; connections that do not end as they should."""
    w = started(units)
    for ch in range(28):
        w.units.set(PEAK + ch, 1 << ch if ch < 24 else 0x7fffff)
    lines = [b'GET /', b'GET /s', b'GET /d', b'GET /e', b'GET /x', b'GET /ss', b'POST /', b'PUT /gain/1/10', b'PUT /gain/16/-3', b'PUT /gain/16/60', b'PUT /gain/1/61', b'PUT /gain/17/0',
             b'PUT /gain/x/0', b'PUT /gain/2/-4', b'PUT /48v/2/on', b'PUT /48v/2/on?confirm=yes', b'PUT /48v/2/off', b'PUT /48v/2/of', b'PUT /48v/0/off', b'PUT /out/1/18', b'PUT /out/1/24',
             b'PUT /out/9/18', b'PUT /out/1/20', b'PATCH /gain/1/up', b'PATCH /gain/1/down', b'PATCH /gain/1/x', b'PATCH /48v/1/on', b'PUT /identify', b'PUT /clear', b'PUT /clean', b'PUT /gain/1/5',
             b'PUT /gain/1/100']
    for k, line in enumerate(lines):
        if k == 0:
            continue                                         # the page is compared unpacked
        w.web(line, 41000 + k)
        w.run(200, 2)
    w.units.set(PEAK + 3, 0x7fffff), w.units.set(AUD + 4, 77), w.units.set(AUD + 8, 70000), w.units.set(AUD + 12, 13 << 16 | 9)
    w.run(1500, 5)
    for k, line in enumerate((b'GET /s', b'GET /d', b'GET /e')):
        w.web(line, 42000 + k)
    hosts = (b'Host: example.net', b'host:\t192.0.2.3:80', b'HOST: 192.0.2.3 x', b'X: y', b'Host 192.0.2.3')
    for k, host in enumerate(hosts):
        c = nb.Client(w, 43000 + k, isn=k * 1000)
        c.run(b'PUT /gain/3/7 HTTP/1.1\r\n' + host + b'\r\n\r\n')
    for k, junk in enumerate((b'\0', b'\r\n\r\n', b'GET /s HTTP/1.1\nHost: 1.1.1.1\n\n', b'a' * 700 + b'\n\n')):
        nb.Client(w, 44000 + k, isn=k * 1000).run(junk)
    c = nb.Client(w, 45000, isn=1)                           # nobody acknowledges the answer
    w.give(c.frame(nb.ACK | nb.PSH, b'GET /s HTTP/1.1\r\nHost: 192.0.2.3\r\n\r\n'))
    late = c.frame(nb.ACK | nb.PSH, b'GET /s HTTP/1.1\r\nHost: 192.0.2.3\r\n\r\n')
    w.run(9000, 5)
    w.give(late)
    c = nb.Client(w, 45001, isn=1)                           # half a request, then too late; pieces out of order; ends and resets
    first = c.frame(nb.ACK | nb.PSH, b'GET /s')
    w.give(first, first)
    w.give(nb.tcp(45001, c.seq + 50, c.ack, nb.ACK, b'late'), nb.tcp(45002, 5, 6, nb.ACK, b'other'), nb.tcp(45003, 5, 6, nb.ACK | nb.FIN, b'other'))
    w.run(4000, 5)
    for flags in (nb.FIN | nb.ACK, nb.RST, nb.SYN | nb.FIN, 0):
        c = nb.Client(w, 45010 + flags, isn=9)
        w.give(c.frame(nb.ACK | nb.PSH, b'GET'))
        c.seq += 3
        w.give(c.frame(flags))
        w.run(3500, 5)
    c = nb.Client(w, 45100, isn=9)
    w.run(20000, 10)
    w.give(c.frame(nb.ACK | nb.PSH, b'GET /s HTTP/1.1\r\n\r\n'))
    for size in (0, 1, 7, 56, 548):
        w.give(nb.ip(1, b'\x08\0\x12\x34\0\1\0\2' + (bytes(range(256)) * 3)[:size]))
    w.give(nb.arp(1, STAGE_MAC, STAGE_IP, bytes(6), nb.IP_US), nb.arp(1, STAGE_MAC, STAGE_IP, bytes(6), STAGE_IP), nb.arp(2, STAGE_MAC, STAGE_IP, w.mac, nb.IP_US))
    w.web(b'GET /d', 46000)


def receives(units, seed):
    """Outputs patched to a sender that is there, away, refuses, changes, falls silent; multicast bundles."""
    w = started(units, seed)
    form = [t if not t.startswith('rate') else 'rate=48000' for t in FORM]
    for c in range(1, 9):
        w.channels['%02d' % c] = ['id=%d' % c] + form[1:]
    w.channels['mc'] = ['id=9', 'b.3=2'] + form[1:]
    w.channels['mx'] = ['id=9', 'b.toolong=2'] + form[1:]
    w.channels['bad'] = ['id=7', 'rate=44100'] + form[1:4]
    w.channels['big'] = ['id=11', 'nchan=8', 'fpp=64,64', 'enc=16 24', 'rate=48000', 'latency_ns=10000000']
    w.channels['3'] = ['id=3', 'nchan=4', 'fpp=16', 'enc=24', 'rate=48000', 'latency_ns=2000000', 'a.0=239.255.7.8', 'p.0=4321']
    w.patch((1, '01', 'STAGE'), (2, '02', 'STAGE'), (3, '05', 'STAGE'))
    w.run(5000)
    for k, line in enumerate((b'GET /s', b'GET /d', b'GET /e')):
        w.web(line, 42000 + k)
    lists(w)
    w.patch((4, '03', 'STAGE'), (5, '04', 'STAGE'), (6, '06', 'STAGE'), (1, '01', 'STAGE'), (13, '01', 'STAGE'), (0, '01', 'STAGE'))
    w.run(4000)
    lists(w)
    w.patch((7, 'mc', 'STAGE'), (8, 'bad', 'STAGE'), (9, 'big', 'STAGE'), (10, 'away', 'STAGE'), (11, 'mx', 'STAGE'), (12, 'n' * 31, 'm' * 31))
    for n in range(8):
        w.flows.setdefault(n, 16)
    w.run(6000)
    lists(w)
    w.web(b'GET /d', 42100)
    w.patch((1, '', ''), (2, 'x', ''))
    w.ask(0x3014, bytes([1, 1, 0, 0, 0, 1]))
    w.ask(0x3014, bytes([0, 2, 0, 0, 0, 2, 0, 0, 0, 3]))
    w.run(3000)
    w.flows.clear()                                          # everything falls silent
    w.run(6000, 2)
    lists(w)
    for answer in (0x0315, 0x0301, 0x8001, None, 1):
        w.answers = answer
        w.patch((1, '01', 'STAGE'), (2, '02', 'STAGE'))
        w.run(9000, 2)
        w.patch((2, '06', 'STAGE'))
        w.run(5000, 2)
        lists(w)
        w.patch((1, '', ''), (2, '', ''))
        w.run(1500, 2)
    for hz in (96000, 44100):
        w.channels = {k: ['rate=%d' % hz if t.startswith('rate') else t for t in v] for k, v in w.channels.items()}
        w.patch((1, '01', 'STAGE'), (2, '02', 'STAGE'), (3, 'mc', 'STAGE'))
        w.tell(0x81, struct.pack('>II', 1, hz))
        w.run(9000, 2)
        lists(w)
        w.web(b'GET /s', 42200 + hz // 1000)
    w.link = 0
    w.run(1000)
    w.link = 1
    w.run(6000, 2)
    w.tell(0x77, struct.pack('>I', 1))
    w.run(6000, 2)


def redundant_sender(units, seed):
    """Outputs patched to a sender whose records say that it has two networks, over the one that we have: a channel of its own, one in a multicast bundle whose audio pauses and
    ends, and one that never comes."""
    w = started(units, seed)
    form = FORM[1:-1] + ['nred=1', 'at2']
    w.channels['01'] = ['id=1'] + form
    w.channels['mc'] = ['id=9', 'b.3=2'] + form
    w.channels['3'] = ['id=3', 'nchan=4', 'fpp=16', 'enc=24', 'rate=48000', 'latency_ns=2000000', 'a.0=239.255.7.8', 'a.1=239.254.7.8', 'p.0=4321']
    w.patch((1, '01', 'STAGE'), (2, 'mc', 'STAGE'))
    w.run(3000)
    w.flows.setdefault(0, 16), w.flows.setdefault(1, 16)
    w.run(6000)
    lists(w)
    for n in (0, 1, 1):
        del w.flows[n]
        w.run(600)
        w.flows[n] = 16
        w.run(3000)
    lists(w)
    w.web(b'GET /s', 42000)
    w.flows.clear()
    w.run(12000, 2)
    lists(w)
    w.patch((3, 'mc', 'STAGE'))
    w.run(20000, 2)
    lists(w)


def sends(units, seed):
    """Flows of our inputs to receivers and to groups, at every rate."""
    w = started(units, seed)
    for k, hz in enumerate((48000, 96000, 44100, 88200)):
        w.tell(0x81, struct.pack('>II', 1, hz))
        w.run(4000, 2)
        for n, samples in ((4, 16), (4, 16), (2, 8), (8, 16), (1, 64), (9, 16), (0, 16), (8, 7)):
            w.wants(list(range(1, n + 1)), 14337 + n, samples)
            w.run(10)
        w.wants([1, 17], 15000), w.wants([0, 0], 15001), w.wants([1, 0, 3], 15002), w.wants([5], 15003, rate=12345), w.wants([5], 0), w.wants([5], 15004, ip=STAGE_IP)
        lists(w)
        for f in range(1, 9):
            handle = next((d[52:58] for d in reversed(w.sent) if d[34:36] == b'\x11\x67' and d[48:50] == b'\1\0' and d[52:54] == struct.pack('>H', f)), bytes(6))
            w.ask(0x102, handle + struct.pack('>5H', 4, 5, 6, 7, 8), 4455, 0x1102)
            w.ask(0x102, handle + struct.pack('>5H', 4, 5, 6, 7, 18), 4455, 0x1102)
            if f % 2:
                w.ask(0x101, handle, 4455, 0x1102)
            w.give(nb.udp(14337, 14848 + f - 1, b'KEEPALIVE\0'))
        w.ask(0x101, bytes(6), 4455, 0x1102), w.ask(0x103, bytes(6), 4455, 0x1102), w.ask(0x101, b'\0\2\0\0\0\0', 4455, 0x1102)
        w.group(8, [1, 2, 3, 4]), w.run(500)
        w.group(7, [5, 6, 7, 8, 9, 10, 11, 12]), w.group(7, [1]), w.group(9, [1]), w.group(6, [0]), w.group(6, [13])
        w.run(1500)
        lists(w)
        n = 'SD16-' + w.mac[3:].hex()
        w.look(('8@' + n + '._netaudio-bund._udp.local', 16), ('01@' + n + '._netaudio-chan._udp.local', 16), ('_netaudio-bund._udp.local', 12), ('_services._dns-sd._udp.local', 12))
        w.run(200)
        w.web(b'GET /e', 42000 + k)
        w.run(6000, 2)
        w.ask(0x2202, struct.pack('>4H', 2, 0, 7, 0)), w.run(500)
        w.ask(0x1001, b'Unit%d\0' % k)
        w.run(500)
    w.run(130_000, 20)
    lists(w)
    w.ask(0x2202, struct.pack('>3H', 1, 0, 8))
    w.run(3000)


def clocks(units, seed):
    """Leading and following: leaders that come, go, jump, are better or worse; questions of followers; membership."""
    w = started(units, seed)
    for k in range(20):
        w.give(w.message(1, 100 + k, preferred=0, stratum=255))
        w.run(50)
    w.give(nb.ip(2, bytes([0x11, 100, 0xee, 0x9b, 0, 0, 0, 0]), dst=bytes([224, 0, 0, 1]), mac=group_mac(bytes([224, 0, 0, 1]))))
    w.run(1000)
    q = bytes([0x11, 100, 0, 0]) + PTP
    w.give(nb.ip(2, q[:2] + struct.pack('>H', nb.csum(q)) + PTP, dst=PTP, mac=group_mac(PTP)))
    w.run(1000)
    w.leader = STAGE_MAC, 0, 100
    w.jitter = -20
    w.run(45_000)
    lists(w)
    w.web(b'GET /d', 42000)
    w.position += 7 * w.rate                                 # its time jumps, a little, then far
    w.run(12_000)
    w.position += 500
    w.run(12_000)
    w.give(w.message(1, 7), w.message(0, 9, sender=b'\0\1\2\3\4\5'), w.message(2, 9, sender=b'\0\1\2\3\4\5', long=False))
    w.tell(0x21, struct.pack('>II', 0x20000, 0x01000000))    # we want to lead: a worse one is driven out
    w.leader = STAGE_MAC, 0, 100
    w.run(4000)
    w.leader = None
    w.run(4000)
    w.leader = STAGE_MAC, 1, 1                               # one that is preferred too, and better
    w.run(6000)
    w.tell(0x81, struct.pack('>II', 1, 96000))
    w.run(30_000)
    w.link = 0
    w.run(2000)
    w.link = 1
    w.run(9000)
    w.leader = None
    w.run(8000)
    w.link = 0
    w.run(700_000, 100)
    w.link = 1
    w.run(9000)
    lists(w)


def damaged(units, seed):
    """Requests of every kind, right, damaged, short, on every port, while the hardware says anything."""
    w = started(units, seed)
    r = w.random
    w.channels['01'] = FORM
    w.channels['02'] = ['id=2'] + FORM[1:]
    w.patch((1, '01', 'STAGE'), (2, '02', 'STAGE'))
    kept, give = [], w.give

    def keep(*frames):
        kept.extend(frames)
        return give(*frames)
    w.give = keep
    n = 'SD16-' + w.mac[3:].hex()
    lists(w)
    w.wants([1, 2, 3, 4]), w.group(8, [1, 2]), w.labels(0x2013, 6, (1, 'Vox'), (2, 'Kick')), w.labels(0x3001, 4, (1, 'Left')), w.ask(0x1001, b'Stage\0'), w.ask(0x2202, struct.pack('>3H', 1, 0, 8))
    w.ask(0x1101, struct.pack('>BBHHHH', 2, 2, 0x8205, 20, 0x8301, 20) + struct.pack('>I', 2000000))
    w.look(('01@' + n + '._netaudio-chan._udp.local', 16), ('_netaudio-chan._udp.local', 12), (n + '.local', 1)), w.tell(0x81, struct.pack('>II', 1, 96000)), w.tell(0x81, struct.pack('>II', 1, 48000))
    w.tell(0x21, struct.pack('>II', 0x20000, 0)), w.tell(0x77, struct.pack('>I', 2)), w.tell(0x90, struct.pack('>I', 0x10000))
    w.tell(0x13, struct.pack('>IIHH', 0, 0, 0, 0) + bytes(24))
    keep(w.message(1, 5), w.message(0, 6), nb.ip(2, bytes([0x11, 100, 0xee, 0x9b, 0, 0, 0, 0]), dst=PTP, mac=group_mac(PTP)), nb.udp(14337, 14848, b'KEEPALIVE\0'),
         nb.udp(4455, 14592, struct.pack('>5H', 0x1102, 16, 1, 0x100, 1) + bytes(6)), nb.arp(1, STAGE_MAC, STAGE_IP, bytes(6), nb.IP_US), nb.ip(1, b'\x08\0\x12\x34\0\1\0\2'),
         nb.tcp(40000, 1, 0, nb.SYN), nb.tcp(40001, 1, 5, nb.ACK, b'GET /s HTTP/1.1\r\n\r\n'))
    text = b''.join(bytes([len(t)]) + t.encode() for t in FORM + ['b.3=1', 'a.0=239.255.1.2', 'p.0=4321'])
    full = name('01@' + 'STAGE._netaudio-chan._udp.local')
    keep(w.stage(5353, 5353, struct.pack('>6H', 0, 0x8400, 0, 1, 0, 0) + full + struct.pack('>HHIH', 16, 0x8001, 120, len(text)) + text, MDNS))
    w.give = give
    for k in range(6000):
        f = bytearray(r.choice(kept))
        udp = f[12:14] == b'\x08\0' and f[23] == 17
        body = 42 if udp else 14
        for _ in range(r.choice((0, 1, 1, 2, 4))):
            at = r.randrange(body, len(f)) if len(f) > body and r.random() < 0.9 else r.randrange(len(f))
            f[at] = r.choice((0, 1, 2, 3, 12, 16, 255, r.randrange(256), r.randrange(256)))
        if udp and r.random() < 0.3 and len(f) > 52:
            f[48:50] = struct.pack('>H', r.choice(CODES))
        if udp and r.random() < 0.15:
            f = f[:r.randrange(42, len(f) + 1)]
        if udp:
            if r.random() < 0.9:                             # its lengths and sums fit again, so that it gets further
                f[16:18], f[38:40], f[40:42] = struct.pack('>H', len(f) - 14), struct.pack('>H', len(f) - 34), b'\0\0'
                f[24:26] = b'\0\0'
                f[24:26] = struct.pack('>H', nb.csum(bytes(f[14:34])))
            if struct.unpack('>H', f[36:38])[0] in (4440, 4455, 8800) and r.random() < 0.8 and len(f) > 46:
                f[44:46] = struct.pack('>H', len(f) - 42)
        give(bytes(f))
        if r.random() < 0.05:
            w.busy = r.randrange(4)
        if r.random() < 0.3:
            w.run(r.choice((1, 3, 10, 40)))
        if r.random() < 0.02:
            w.units.set(r.choice((CONTROL, CHECK, 0x48, 0x54, 0x7c, AUD + 4, AUD + 8, AUD + 12, PEAK + r.randrange(28))), r.getrandbits(32))
            w.run(r.choice((300, 1000, 3000)), 5)
        if r.random() < 0.003:
            w.link ^= 1
            w.run(500, 2)
            w.link = 1
            w.run(3000, 5)
        if r.random() < 0.01:
            w.wants([r.randrange(17) for _ in range(r.randrange(1, 9))], 14337 + r.randrange(6), r.choice((8, 16)))
        if r.random() < 0.01:
            w.patch((r.randrange(1, 13), r.choice(('01', '02', '')), r.choice(('STAGE', 'STAGE', ''))))
        if r.random() < 0.01:
            w.leader = r.choice((None, (STAGE_MAC, 0, 100), (STAGE_MAC, 1, 1)))


SCENES = {f.__name__: f for f in (start, positions, asleep, questions, browser, receives, redundant_sender, sends, clocks, damaged)}
RANDOM = {'damaged', 'positions', 'asleep'}
# Registers whose writes compare.py leaves out with --page, in this scene alone: the program with a second network prepares port B for a group too (AUD_RX_FLOW_B), and looks at that (AUD_LOOK
# chooses what is read). One without cannot do the same; every frame and every other register still must be.
MAY_DIFFER = {'redundant_sender': (AUD + 4 * 11, AUD + 4 * 5)}
