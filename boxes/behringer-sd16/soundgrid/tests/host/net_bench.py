# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""For test_net.py, test_web.py and ../sim/web.py: runs the bench nettest.c, builds the frames of other hosts, reads those of the SD16. Every
frame that comes out is checked here for lengths and checksums, so no test has to."""
import struct
import subprocess

US = bytes.fromhex('02533a010203')
HOST = bytes.fromhex('0a0000000001')
BCAST = b'\xff' * 6
IP_US, IP_HOST = bytes([10, 1, 2, 3]), bytes([10, 1, 2, 9])
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16
MSS = 256                                # NET_MSS of fw/net.h


def csum(data):
    data += bytes(len(data) % 2)
    s = sum(struct.unpack('>%dH' % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xffff) + (s >> 16)
    return s ^ 0xffff


def ip(proto, body, src=IP_HOST, dst=IP_US, mac=None, from_mac=HOST, frag=0x4000, vihl=0x45, total=None, bad=0):
    h = struct.pack('>BBHHHBBH', vihl, 0, 20 + len(body) if total is None else total, 7, frag, 64, proto, 0) + src + dst
    h = h[:10] + struct.pack('>H', csum(h) ^ bad) + h[12:]
    f = (mac or US) + from_mac + b'\x08\x00' + h + body
    return f + bytes(max(0, 60 - len(f)))


def pseudo(src, dst, proto, n):
    return src + dst + struct.pack('>BBH', 0, proto, n)


def udp(sport, dport, data, src=IP_HOST, dst=IP_US, length=None, checksum=True, bad=0, **k):
    u = struct.pack('>HHHH', sport, dport, 8 + len(data) if length is None else length, 0) + data
    if checksum:
        c = csum(pseudo(src, dst, 17, len(u)) + u) or 0xffff
        u = u[:6] + struct.pack('>H', c ^ bad) + u[8:]
    return ip(17, u, src, dst, **k)


def tcp(sport, seq, ack, flags, data=b'', src=IP_HOST, dst=IP_US, dport=80, options=b'', off=None, bad=0, **k):
    off = 5 + len(options) // 4 if off is None else off
    t = struct.pack('>HHIIBBHHH', sport, dport, seq & 0xffffffff, ack & 0xffffffff, off << 4, flags, 65535, 0, 0) + options + data
    c = csum(pseudo(src, dst, 6, len(t)) + t)
    return ip(6, t[:16] + struct.pack('>H', c ^ bad) + t[18:], src, dst, **k)


def arp(op, sha, spa, tha, tpa, mac=BCAST, head=b'\0\x01\x08\0\x06\x04'):
    f = mac + sha + b'\x08\x06' + head + struct.pack('>H', op) + sha + spa + tha + tpa
    return f + bytes(60 - len(f))


class Sent:
    """A frame of the SD16, checked."""
    def __init__(self, f):
        self.raw, self.dst, self.type = f, f[:6], f[12:14]
        assert f[6:12] == US
        if self.type == b'\x08\x06':
            assert len(f) == 42 and f[14:20] == b'\0\x01\x08\0\x06\x04' and f[22:28] == US
            self.op, self.spa, self.tha, self.tpa = f[21], f[28:32], f[32:38], f[38:42]
            return
        assert self.type == b'\x08\0' and f[14] == 0x45 and csum(f[14:34]) == 0 and struct.unpack('>H', f[16:18])[0] == len(f) - 14
        self.proto, self.src, self.to, body = f[23], f[26:30], f[30:34], f[34:]
        self.body = body
        if self.proto == 17:
            assert struct.unpack('>HHHH', body[:8]) == (68, 67, len(body), 0)
            self.data = body[8:]
        if self.proto == 6:
            assert csum(pseudo(self.src, self.to, 6, len(body)) + body) == 0
            self.sport, self.port, self.seq, self.ack, off, self.flags, self.window = struct.unpack('>HHIIBBH', body[:16])
            self.options, self.data = body[20:off >> 2], body[off >> 2:]


class Bench:
    def __init__(self, exe, secret=0x1234abcd):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.ms = 1000
        self.ask('I %s %x' % (US.hex(), secret))

    def ask(self, line):
        self.p.stdin.write(line + '\n')
        self.p.stdin.flush()
        out = []
        while (r := self.p.stdout.readline().strip()).startswith('F '):
            out.append(Sent(bytes.fromhex(r[2:])))
        assert r, 'the bench stopped at: ' + line[:200]
        self.said = r
        return out

    def rx(self, frame):
        return self.ask('R %d %s' % (self.ms, frame.hex()))

    def tick(self, ms=0, link=1, port=0):
        self.ms = self.ms + ms & 0xffffffff
        return self.ask('T %d %d %d' % (self.ms, link, port))

    def seconds(self, n, link=1):
        """`n` seconds of periodic calls: (second, frame) of everything sent."""
        return [(s, f) for s in range(1, n + 1) for _ in range(10) for f in self.tick(100, link)]

    def ip(self):
        self.ask('A')
        return bytes.fromhex(self.said.split()[1])[::-1]

    def close(self):
        self.p.stdin.close()
        assert self.p.wait() == 0


# ---------------------------------------------------------------- a DHCP server
DISCOVER, OFFER, REQUEST, DECLINE, DACK, NAK = 1, 2, 3, 4, 5, 6


def dhcp_read(f):
    """Message of the client: (type, xid, ciaddr, options)."""
    d = f.data
    assert len(d) == 300 and d[:4] == b'\1\1\6\0' and d[28:34] == US and d[236:240] == bytes.fromhex('63825363')
    o, i = {}, 240
    while d[i] != 255:
        o[d[i]] = d[i + 2:i + 2 + d[i + 1]]
        i += 2 + d[i + 1]
    return o[53][0], d[4:8], d[12:16], o


def dhcp_msg(kind, xid, yiaddr=IP_US, server=IP_HOST, lease=600, t1=None, t2=None, extra=b'', chaddr=None, op=2, magic='63825363', end=b'\xff'):
    m = bytes([op, 1, 6, 0]) + xid + bytes(8) + yiaddr + bytes(8) + (chaddr or US) + bytes(10 + 192) + bytes.fromhex(magic) + bytes([53, 1, kind])
    for code, v in ((54, server), (51, lease), (58, t1), (59, t2)):
        if v is not None:
            m += bytes([code, 4]) + (v if isinstance(v, bytes) else struct.pack('>I', v))
    return m + extra + end


def lease(b, **k):
    """Lets the client get its address."""
    f = [f for _, f in b.seconds(1) if f.type == b'\x08\0'][0]
    _, xid, _, _ = dhcp_read(f)
    b.rx(udp(67, 68, dhcp_msg(OFFER, xid, **k)))
    f = [f for _, f in b.seconds(1) if f.type == b'\x08\0'][0]
    assert dhcp_read(f)[0] == REQUEST
    b.rx(udp(67, 68, dhcp_msg(DACK, xid, **k)))
    assert b.ip() == IP_US
    return xid


# ---------------------------------------------------------------- a browser
GET = b'GET %s HTTP/1.1\r\nHost: 192.0.2.3\r\nUser-Agent: test\r\nAccept: */*\r\n\r\n'


class Client:
    """A browser: one connection. Its frames are handed to `via`, which may lose or repeat them."""
    def __init__(self, b, port=40000, isn=0xfffffff0, src=IP_HOST, to=IP_US):
        self.b, self.port, self.src, self.to, self.got, self.ended = b, port, src, to, b'', False
        self.seq, self.ack = isn, 0
        r, = b.rx(tcp(port, isn, 0, SYN, options=b'\x02\x04\x05\xb4', src=src, dst=to))
        assert r.flags == SYN | ACK and r.ack == isn + 1 & 0xffffffff and r.options == b'\x02\x04\x01\x00' and r.window == 256 and not r.data
        self.first = r.seq
        self.seq, self.ack = r.ack, r.seq + 1 & 0xffffffff

    def frame(self, flags=ACK, data=b''):
        return tcp(self.port, self.seq, self.ack, flags, data, src=self.src, dst=self.to)

    def take(self, frames):
        """Reads segments in order; returns the acknowledgement to send, or None."""
        out = None
        for r in frames:
            if r.type == b'\x08\x06':       # an address is being tried meanwhile
                continue
            assert r.port == self.port, 'another connection'
            assert not r.flags & RST, 'given up'
            if r.data or r.flags & FIN:
                if r.seq == self.ack:
                    assert not self.ended
                    self.got += r.data
                    self.ended = bool(r.flags & FIN)
                    self.ack = self.ack + len(r.data) + self.ended & 0xffffffff
                out = self.frame()
        return out

    def run(self, data, piece=256, loss=lambda: False, limit=20000):
        """Sends the request and reads to the end; `loss()` tells for each frame whether it is lost."""
        todo, end = [data[i:i + piece] for i in range(0, len(data), piece)], self.b.ms + limit

        def heard(frames):
            """What the frames that arrive lead to, until nobody has anything more to say."""
            while frames := [x for x in frames if not loss()]:
                if todo and any(x.ack == self.seq + len(todo[0]) & 0xffffffff for x in frames):
                    self.seq = self.seq + len(todo.pop(0)) & 0xffffffff
                reply = self.take(frames)
                frames = self.b.rx(reply) if reply and not loss() else []
        while not self.ended and self.b.ms < end:
            before = len(todo)
            if todo and not loss():                      # one piece on its way, repeated every 300 ms
                heard(self.b.rx(self.frame(ACK | PSH, todo[0])))
            if len(todo) == before or not todo:
                for _ in range(3):
                    heard(self.b.tick(100))
        assert self.ended, 'no whole answer'
        return self.got

    def close(self):
        """Our end, acknowledged although the SD16 has forgotten the connection."""
        r, = self.b.rx(self.frame(FIN | ACK))
        assert r.flags == ACK and r.ack == self.seq + 1 & 0xffffffff and r.seq == self.ack


def answer(raw):
    head, _, body = raw.partition(b'\r\n\r\n')
    lines = head.decode().split('\r\n')
    h = dict(l.split(': ', 1) for l in lines[1:])
    assert int(h['Content-Length']) == len(body) and h['Connection'] == 'close', (h, len(body))
    return int(lines[0].split()[1]), h, body


def get(b, path, port, **k):
    c = Client(b, port, isn=port * 77777 & 0xffffffff)
    r = answer(c.run(GET % path, **k))
    c.close()
    return r
