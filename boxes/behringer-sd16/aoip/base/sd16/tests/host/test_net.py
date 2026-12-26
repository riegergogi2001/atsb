#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Addresses of the SD16: ARP, IPv4, echo, DHCP and the address of its own choice (fw/net.c, net_arp.c, net_dhcp.c,
net_linklocal.c). usage: test_net.py <nettest>"""
import struct
import sys
from net_bench import *

EXE = sys.argv[1]
ZERO = bytes(4)


def test_arp():
    b = Bench(EXE)
    ask = arp(1, HOST, IP_HOST, bytes(6), IP_US)
    assert not b.rx(ask), 'answers without an address'
    lease(b)
    r, = b.rx(ask)
    assert (r.dst, r.op, r.spa, r.tha, r.tpa) == (HOST, 2, IP_US, HOST, IP_HOST)
    assert not b.rx(arp(1, HOST, IP_HOST, bytes(6), IP_HOST)) and not b.rx(arp(2, HOST, IP_HOST, US, IP_US))
    assert not b.rx(arp(1, US, IP_HOST, bytes(6), IP_US)), 'answers itself'
    assert not b.rx(arp(1, b'\x01' + HOST[1:], IP_HOST, bytes(6), IP_US)), 'answers a group'
    assert not b.rx(arp(1, HOST, IP_HOST, bytes(6), IP_US, head=b'\0\x01\x08\0\x06\x05'))
    for n in range(42):
        assert not b.rx(ask[:n]), 'cut at %d' % n
    b.close()


def test_ip_and_echo():
    b = Bench(EXE)
    lease(b)

    def ping(n, **k):
        body = struct.pack('>HHI', 0x0800, 0, 0x12340001) + bytes(range(256)) * 3
        body = body[:8 + n]
        return ip(1, body[:2] + struct.pack('>H', csum(body)) + body[4:], **k)
    for n in (0, 1, 2, 3, 17, 56, 300, 548):
        r, = b.rx(ping(n))
        assert (r.dst, r.src, r.to, r.proto) == (HOST, IP_US, IP_HOST, 1)
        assert r.body[:2] == b'\0\0' and csum(r.body) == 0 and r.body[4:] == ping(n)[38:42 + n], n
    for what, f in {'too long': ping(549), 'broadcast': ping(9, mac=BCAST), 'another address': ping(9, dst=IP_HOST), 'fragment': ping(9, frag=0x2000),
                    'later fragment': ping(9, frag=5), 'options': ping(9, vihl=0x46), 'version': ping(9, vihl=0x65), 'checksum': ping(9, bad=1),
                    'total too long': ping(60, total=89), 'total too short': ping(60, total=19), 'no ICMP header': ping(9, total=27),
                    'multicast source': ping(9, src=b'\xe0\0\0\1'), 'loopback': ping(9, src=b'\x7f\0\0\1'), 'no source': ping(9, src=ZERO),
                    'group as source': ping(9, from_mac=b'\x01' + HOST[1:]), 'everybody as source': ping(9, from_mac=BCAST),
                    'our own source': ping(9, from_mac=US), 'other protocol': ip(2, bytes(40)), 'other type': ip(1, b'\x0d' + bytes(30))}.items():
        assert not b.rx(f), what
    f = ping(56)
    for n in range(len(f)):
        assert not b.rx(f[:n]), 'cut at %d' % n
    b.close()


def dhcp_frames(sent):
    return [(s, dhcp_read(f), f) for s, f in sent if f.type == b'\x08\0']


def test_dhcp():
    b = Bench(EXE)
    (s, (kind, xid, ci, o), f), = dhcp_frames(b.seconds(1))
    assert kind == DISCOVER and ci == ZERO and f.dst == BCAST and f.src == ZERO and f.to == b'\xff' * 4 and o[12] == b'SD16'
    offer = dict(kind=OFFER, xid=xid)
    refused = {'xid': dhcp_msg(OFFER, bytes(4)), 'another client': dhcp_msg(**offer, chaddr=HOST), 'request': dhcp_msg(**offer, op=1),
               'magic': dhcp_msg(**offer, magic='63825364'), 'no server': dhcp_msg(**offer, server=None), 'no address': dhcp_msg(**offer, yiaddr=ZERO),
               'multicast': dhcp_msg(**offer, yiaddr=b'\xe0\0\0\1'), 'ACK that nobody asked for': dhcp_msg(DACK, xid), 'NAK too': dhcp_msg(NAK, xid),
               'option too long': dhcp_msg(**offer, extra=b'\x0c\xff', end=b''), 'option without length': dhcp_msg(**offer, extra=b'\x0c', end=b'')}
    for what, m in refused.items():
        b.rx(udp(67, 68, m))
        got = dhcp_frames(b.seconds(1))
        assert all(k[0] == DISCOVER for _, k, _ in got), what
        b = Bench(EXE)
        b.seconds(1)
    good = dhcp_msg(**offer)
    for f in (udp(67, 69, good), udp(66, 68, good), udp(67, 68, good, length=len(good) + 9), udp(67, 68, good, length=7), udp(67, 68, good, bad=1)):
        assert not b.rx(f)
    for n in range(0, 34 + 8 + 240 + 3):
        b.rx(udp(67, 68, good)[:n])
        b.rx(udp(67, 68, good[:max(0, n - 42)]))
    assert all(k[0] == DISCOVER for _, k, _ in dhcp_frames(b.seconds(2)))
    assert b.ip() == ZERO
    # The normal way, with padding between the options and no UDP checksum. Our address is announced.
    b = Bench(EXE)
    b.seconds(1)
    assert not b.rx(udp(67, 68, dhcp_msg(**offer, extra=bytes(9)), checksum=False))
    (_, (kind, x, ci, o), f), = dhcp_frames(b.seconds(1))
    assert (kind, x, ci, o[50], o[54]) == (REQUEST, xid, ZERO, IP_US, IP_HOST) and f.dst == BCAST and f.src == ZERO
    assert not b.rx(udp(67, 68, dhcp_msg(DACK, xid, server=b'\x0a\1\2\7'))) and b.ip() == ZERO, 'ACK of another server'
    assert not b.rx(udp(67, 68, dhcp_msg(DACK, xid, lease=None))) and b.ip() == ZERO, 'ACK without a lease'
    a, = b.rx(udp(67, 68, dhcp_msg(DACK, xid, lease=600)))
    assert (a.op, a.spa, a.tpa) == (1, IP_US, IP_US) and b.ip() == IP_US
    # The lease begins between two calls, so what is due after n seconds comes with call n + 1.
    # Renewal: asked of the server alone at half the time, of everybody from 7/8 on; given up at the end.
    got = dhcp_frames(b.seconds(599))
    assert got[0][0] == 301 and all(k[0] == REQUEST and k[2] == IP_US and 50 not in k[3] and 54 not in k[3] for _, k, _ in got)
    assert all((f.dst, f.to) == ((HOST, IP_HOST) if s <= 525 else (BCAST, b'\xff' * 4)) and f.src == IP_US for s, _, f in got), got
    assert any(s > 525 for s, _, _ in got) and all(y[0] - x[0] >= 1 for x, y in zip(got, got[1:])) and len(got) <= 5
    assert b.ip() == IP_US
    got = dhcp_frames(b.seconds(3))
    assert b.ip() == ZERO and got[0][1][0] == DISCOVER and got[0][1][1] != xid
    b.close()


def test_dhcp_renewed_refused_unplugged():
    b = Bench(EXE)
    xid = lease(b, lease=600, t1=100, t2=200)
    assert not b.rx(udp(67, 68, dhcp_msg(NAK, xid))) and b.ip() == IP_US, 'NAK that nobody asked for'
    assert dhcp_frames(b.seconds(101))[0][0] == 101
    b.rx(udp(67, 68, dhcp_msg(DACK, xid, lease=600, t1=100, t2=200)))
    assert dhcp_frames(b.seconds(100)) == [] and len(dhcp_frames(b.seconds(1))) == 1, 'the lease starts again'
    b.rx(udp(67, 68, dhcp_msg(NAK, xid)))
    assert b.ip() == ZERO
    assert dhcp_frames(b.seconds(1))[0][1][0] == DISCOVER
    # A request without an answer is repeated, then the search begins again.
    b = Bench(EXE)
    xid = dhcp_frames(b.seconds(1))[0][1][1]
    b.rx(udp(67, 68, dhcp_msg(OFFER, xid)))
    kinds = [k[0] for _, k, _ in dhcp_frames(b.seconds(20))]
    assert kinds[:4] == [REQUEST] * 3 + [DISCOVER], kinds
    # Without a link: no address, nothing sent; then everything from the start.
    b = Bench(EXE)
    xid = lease(b, lease=0xffffffff)
    assert dhcp_frames(b.seconds(2000)) == [] and b.ip() == IP_US
    assert b.seconds(3, link=0) == [] and b.ip() == ZERO
    assert not b.rx(udp(67, 68, dhcp_msg(DACK, xid))) and b.ip() == ZERO
    assert dhcp_frames(b.seconds(1))[0][1][0] == DISCOVER
    # Calls that were missing count: the renewal is due at once, and a lease that ran out meanwhile is over.
    for gap, kind, ip in ((297, None, IP_US), (301, REQUEST, IP_US), (601, DISCOVER, ZERO)):
        b = Bench(EXE)
        lease(b, lease=600)
        got = dhcp_frames([(0, f) for f in b.tick(1000 * gap)] + b.seconds(2))
        assert [k[0] for _, k, _ in got][:1] == ([kind] if kind else []) and b.ip() == ip, (gap, got)
    # The lease counts seconds: the end of the milliseconds does not touch it.
    b = Bench(EXE)
    b.tick(0x7fff0000), b.tick(0x7fff0000), b.tick(link=0), b.tick(500, link=0)       # 2 minutes before the end
    lease(b, lease=600)
    assert [s for s, _, _ in dhcp_frames(b.seconds(310))] in ([300], [301])
    b.close()


def test_change_over():
    """The other port is used from now on: one announcement, at once, so that every switch learns it. Nothing else changes."""
    b = Bench(EXE)
    assert not [f for f in b.tick(1, port=1) if f.type == b'\x08\x06'], 'no address yet: nothing to announce'
    b = Bench(EXE)
    lease(b, lease=0xffffffff)
    for port in (1, 0):
        f, = b.tick(1, port=port)
        assert f.type == b'\x08\x06' and (f.dst, f.op, f.spa, f.tpa) == (BCAST, 1, IP_US, IP_US)
        assert not [f for _ in range(100) for f in b.tick(100, port=port)] and b.ip() == IP_US
    b.close()


def own(b):
    """The address that the SD16 has chosen, with the seconds of its frames."""
    got = [(s, f) for s, f in b.seconds(20) if f.type == b'\x08\x06']
    return b.ip(), got


def test_dhcp_real_servers():
    """Replies as routers and servers send them, to a unit that has gone on with an address of its own: to its Ethernet address and
    the address offered, or to everybody; 300 bytes as from an old server up to the 576 that a client must take; the usual options
    in any order, service type and identification set, UDP checksum or none."""
    usual = {'router': b'\3\4' + IP_HOST, 'mask': b'\1\4\xff\xff\xff\0', 'names': b'\6\x08' + IP_HOST + b'\x08\x08\x08\x08', 'domain': b'\x0f\x0bexample.net',
             'time': b'\x2a\4' + IP_HOST, 'broadcast': b'\x1c\4\x0a\1\2\xff', 'mtu': b'\x1a\2\5\xdc', 'vendor': b'\x2b\6\1\4\2\0\0\0', 'static routes': b'\x79\x09\0' + IP_HOST + b'\x08\x0a' + bytes(2)}
    for size in (300, 342, 548):
        for broadcast in (False, True):
            for checksum in (False, True):
                for turn in range(0, len(usual), 3):
                    b = Bench(EXE)
                    before = own(b)[0]
                    xid = dhcp_frames(b.seconds(40))[-1][1][1]
                    opts = list(usual.values())
                    opts = b''.join((opts[turn:] + opts[:turn])[:4 if size == 300 else 9])
                    for kind in (OFFER, DACK):
                        m = dhcp_msg(kind, xid, lease=86400, t1=43200, t2=75600, extra=opts)
                        f = bytearray(udp(67, 68, m.ljust(size, b'\0'), checksum=checksum, **(dict(dst=b'\xff' * 4, mac=BCAST) if broadcast else {})))
                        f[15], f[18:20] = 0x10, b'\x12\x34'      # service type and identification, then the checksum of the header again
                        f[24:26] = bytes(2)
                        c = sum(struct.unpack('>10H', f[14:34]))
                        f[24:26] = struct.pack('>H', ~((c & 0xffff) + (c >> 16)) & 0xffff)
                        b.rx(bytes(f))
                        if kind == OFFER:
                            assert b.ip() == before
                            assert [k[0] for _, k, _ in dhcp_frames(b.seconds(1))] == [REQUEST], (size, broadcast, checksum, turn)
                    assert b.ip() == IP_US, (size, broadcast, checksum, turn)
                    b.close()


def test_linklocal():
    b = Bench(EXE)
    addr, got = own(b)
    assert addr == bytes([169, 254, 2, 3]), addr          # from our Ethernet address ..:02:03
    tries = [s for s, f in got if f.spa == ZERO]
    says = [s for s, f in got if f.spa == addr]
    assert len(tries) == 3 and len(says) == 2 and says[0] - tries[-1] == 2 and says[1] - says[0] == 2 and all(f.op == 1 and f.tpa == addr for _, f in got)
    assert b.rx(arp(1, HOST, IP_HOST, bytes(6), addr))[0].op == 2
    # The search for a server goes on, from the address 0.0.0.0, and its address wins.
    got = dhcp_frames(b.seconds(100))
    assert 3 <= len(got) <= 4 and all(k[0] == DISCOVER and f.src == ZERO for _, k, f in got) and b.ip() == addr
    xid = got[-1][1][1]
    b.rx(udp(67, 68, dhcp_msg(OFFER, xid), dst=b'\xff' * 4, mac=BCAST))
    assert dhcp_frames(b.seconds(1))[0][1][0] == REQUEST and b.ip() == addr
    b.rx(udp(67, 68, dhcp_msg(NAK, xid)))
    assert b.ip() == addr, 'NAK for the offer, not for our own address'
    xid = dhcp_frames(b.seconds(1))[0][1][1]
    b.rx(udp(67, 68, dhcp_msg(OFFER, xid)))
    b.seconds(1)
    b.rx(udp(67, 68, dhcp_msg(DACK, xid)))
    assert b.ip() == IP_US and not [f for _, f in b.seconds(30) if f.type == b'\x08\x06']
    # From the acknowledgement on, a conflict about the old address is not ours: the new one stays.
    b = Bench(EXE)
    own(b)
    xid = dhcp_frames(b.seconds(40))[-1][1][1]
    b.rx(udp(67, 68, dhcp_msg(OFFER, xid)))
    b.seconds(1)
    b.rx(udp(67, 68, dhcp_msg(DACK, xid)))
    for _ in range(3):
        assert not b.rx(arp(2, HOST, addr, US, IP_HOST)) and b.ip() == IP_US
    # Somebody has it, or tries it at the same time: another one.
    for f in (arp(2, HOST, addr, US, ZERO), arp(1, HOST, addr, bytes(6), IP_HOST), arp(1, HOST, ZERO, bytes(6), addr)):
        b = Bench(EXE)
        b.seconds(8)
        assert not b.rx(f)
        a2, got = own(b)
        assert a2[:2] == b'\xa9\xfe' and 1 <= a2[2] <= 254 and a2 != addr, a2
    # Taken: defended once, given up when it happens again within 10 s.
    b = Bench(EXE)
    own(b)
    r, = b.rx(arp(2, HOST, addr, US, IP_HOST))
    assert (r.op, r.spa, r.tpa) == (1, addr, addr)
    b.seconds(11)
    assert len(b.rx(arp(2, HOST, addr, US, IP_HOST))) == 1 and b.ip() == addr
    assert not b.rx(arp(2, HOST, addr, US, IP_HOST)) and b.ip() == ZERO
    assert own(b)[0] not in (ZERO, addr)
    # A hostile neighbour who has them all: one try a minute after the tenth.
    b = Bench(EXE)
    b.seconds(6)
    n = 0
    for _ in range(300):
        for _, f in b.seconds(1):
            if f.type == b'\x08\x06':
                n += 1
                b.rx(arp(2, HOST, f.tpa, US, IP_HOST))
    assert 12 <= n <= 20 and b.ip() == ZERO, n
    b.close()


def test_random():
    b = Bench(EXE)
    lease(b, lease=0xffffffff)
    for seed in range(1, 5):
        b.ask('Z %d 200000' % seed)
    b.close()


for name, test in list(globals().items()):
    if name.startswith('test_'):
        test()
        print('  %-40s OK' % name)
