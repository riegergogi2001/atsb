#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The whole program on loopback, with a leader and a receiver played by this file. Ports are moved by 20000 (--test-ports), so nothing here meets Dante Virtual Soundcard.

Argument: the program. Loopback is both networks at once: what needs two is tested in the library."""
import socket
import struct
import subprocess
import sys
import threading
import time

LO = socket.if_nametoindex("lo0")
MOVE = 20000


def sender(group=True):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if group:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, struct.pack("4s4sI", bytes(4), bytes(4), LO))
    s.bind(("127.0.0.1", 0))
    s.settimeout(2)
    return s


def listener(group, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind((group, port))
    s.setsockopt(socket.IPPROTO_IP, 80, struct.pack("IBBH4s120x", LO, 16, socket.AF_INET, 0, socket.inet_aton(group)))
    s.settimeout(5)
    return s


class Leader(threading.Thread):
    """Syncs four times a second; its time is 1000 s ahead of this Mac's."""

    def __init__(self):
        super().__init__(daemon=True)
        self.on = True

    def message(self, sync, seq, ns):
        d = bytearray(124 if sync else 52)
        d[0:10] = b"\0\1\0\1_DFLT\0"
        d[22:28] = b"\x00\x1d\xc1\x01\x02\x03"
        d[30:32] = struct.pack(">H", seq)
        d[32], d[35] = (0 if sync else 2), 0x0C
        at = 40 if sync else 44
        if sync:
            d[54:60] = d[22:28]
        else:
            d[42:44] = struct.pack(">H", seq)
        d[at:at + 8] = struct.pack(">II", ns // 10**9, ns % 10**9)
        return bytes(d)

    def run(self):
        s, seq = sender(), 0
        while True:
            if self.on:
                ns = time.clock_gettime_ns(time.CLOCK_UPTIME_RAW) + 1000 * 10**9
                s.sendto(self.message(True, seq, 0), ("224.0.1.129", 319 + MOVE))
                s.sendto(self.message(False, seq, ns), ("224.0.1.129", 320 + MOVE))
                seq += 1
            time.sleep(0.25)


def dns_name(n):
    return b"".join(bytes([len(p)]) + p.encode() for p in n.split(".")) + b"\0"


def start(port, rate, channels):
    n = len(channels)
    d = struct.pack(">HIIHHH", 0, rate, 24, 1, n, 28 + 2 * n + 6) + struct.pack(f">{n}HH", *channels, 28 + 2 * n) + struct.pack(">IH", 0, 16)
    d += struct.pack(">HH4s", 0x0802, port, socket.inet_aton("127.0.0.1"))
    return struct.pack(">5H", 0x1102, 10 + len(d), 5, 0x0100, 0) + d


def ask(s, d, port):
    s.sendto(d, ("127.0.0.1", port))
    return s.recv(2000)


def packets(s, seconds):
    found, end = [], time.time() + seconds
    while time.time() < end:
        try:
            found.append(s.recv(2000))
        except TimeoutError:
            break
    return found


def loud(d):
    return any(d[9:])


def until(what, check, seconds=15):
    end = time.time() + seconds
    while not check():
        assert time.time() < end, what
        time.sleep(0.1)


def main():
    leader = Leader()
    leader.start()
    mdns, info, beat = listener("224.0.0.251", 5353 + MOVE), listener("224.0.0.231", 8702 + MOVE), listener("224.0.0.233", 8708 + MOVE)
    p = subprocess.Popen([sys.argv[1], "--interfaces", "lo0", "lo0", "--test-ports", str(MOVE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    said = []
    threading.Thread(target=lambda: said.extend(iter(p.stdout.readline, "")), daemon=True).start()
    say = lambda t: (p.stdin.write(t + "\n"), p.stdin.flush())
    try:
        # It announces itself, and answers a question.
        assert b"ATSB-MAC" in mdns.recv(2000)
        s = sender()
        time.sleep(3)
        mdns.settimeout(0.2)
        packets(mdns, 0.5)
        s.sendto(bytes(4) + b"\0\1" + bytes(6) + dns_name("atsb-mac.local") + b"\0\1\0\1", ("224.0.0.251", 5353 + MOVE))
        assert any(b"ATSB-MAC" in d and socket.inet_aton("127.0.0.1") in d for d in packets(mdns, 0.5) if d[2] & 0x80), "an answer to the question"
        # A controller finds it and asks for its name.
        assert b"ATSB-MAC\0" in ask(s, struct.pack(">5H", 0x2809, 10, 1, 0x1002, 0), 24440 + MOVE)
        assert struct.pack(">H", 24700 + MOVE) in ask(s, struct.pack(">5H", 0x2809, 10, 1, 0x1001, 0), 24800 + MOVE)
        kinds = {d[26:28].hex() for d in packets(info, 2.5)}
        assert kinds == {"0060", "00c0", "0011", "0020", "0080", "0082", "0084", "1009"}, kinds
        assert beat.recv(2000)[:2] == b"\xff\xfe"
        # Audio, silent until the tone is asked for.
        until("the clock", lambda: any("clock locked" in t for t in said))
        r = sender(False)
        port = r.getsockname()[1]
        assert ask(s, start(port, 48000, [1]), 24456 + MOVE)[8:10] == b"\x03\x01", "another rate is refused"
        assert ask(s, start(port, 96000, [1, 2]), 24456 + MOVE)[8:10] == b"\0\1"
        got = packets(r, 1)
        assert 5500 < len(got) < 6500 and not any(map(loud, got)), len(got)
        now = time.clock_gettime(time.CLOCK_UPTIME_RAW) + 1000
        assert abs(struct.unpack(">I", got[-1][1:5])[0] - now) < 2
        say("tone 1 on")
        time.sleep(0.1)
        packets(r, 0.1)
        tone = packets(r, 0.2)
        assert all(map(loud, tone))
        assert not any(any(d[9 + 6 * k + 3:9 + 6 * k + 6]) for d in tone for k in range(16)), "output 2 is silent"
        # A controller patches output 1 to input 3: the program hears itself.
        names = b"01\0ATSB-MAC\0"
        order = lambda channel: struct.pack(">5H2B3H", 0x2809, 18 + len(names), 1, 0x3010, 0, 1, 1, 3, channel, 21) + names
        assert ask(s, order(18), 24440 + MOVE)[8:10] == b"\0\1"
        state = lambda: struct.unpack(">2H", ask(s, struct.pack(">5H", 0x2809, 10, 1, 0x3000, 0), 24440 + MOVE)[12 + 40 + 12:][:4])
        until("the input plays", lambda: state()[1] == 9, 5)
        said.clear()
        until("two status lines", lambda: len(said) > 1)
        assert "in 3 from 01@ATSB-MAC A only, -40 dB" in said[1] and "gaps 0, late 0, damaged 0" in said[1], said[1]
        # A controller makes a multicast flow of outputs 2 and 1: the input takes that when it is patched again.
        flow = struct.pack(">HHIIHH2HH", 16, 2, 0, 0, 0, 2, 2, 1, 0) + bytes(20)
        assert ask(s, struct.pack(">5H2BH", 0x2809, 14 + len(flow), 1, 0x2201, 0, 1, 1, 14) + flow, 24440 + MOVE)[8:16] == struct.pack(">4H", 1, 1, 0, 16)
        ask(s, struct.pack(">5H2B3H", 0x2809, 18, 1, 0x3010, 0, 1, 1, 3, 0, 0), 24440 + MOVE)
        time.sleep(0.3)
        ask(s, order(18), 24440 + MOVE)
        until("the input plays from the group", lambda: state()[1] == 10, 8)
        said.clear()
        until("two status lines", lambda: len(said) > 1)
        assert "in 3 from 01@ATSB-MAC" in said[1] and "-40 dB" in said[1] and "gaps 0, late 0, damaged 0" in said[1], said[1]
        # A controller changes the rate: the flow ends, and the tone comes at the new rate when it is asked for again.
        s.sendto(struct.pack(">HH20xI4xII", 0xFFFF, 40, 0x072A0081, 1, 48000), ("127.0.0.1", 24700 + MOVE))
        time.sleep(0.2)
        r.settimeout(0.3)
        packets(r, 0.2)
        assert len(packets(r, 0.3)) == 0, "no flow goes on at another rate"
        assert ask(s, start(port, 48000, [1]), 24456 + MOVE)[8:10] == b"\0\1"
        assert 1300 < len(packets(r, 0.5)) < 1700
        until("the input plays from the group at the new rate", lambda: state()[1] == 10)
        # 64 out and 16 in: the new ones are there, and one of them can be asked for.
        packets(r, 0.1)
        say("channels 64 16")
        time.sleep(0.3)
        assert ask(s, struct.pack(">5H", 0x2809, 10, 1, 0x1000, 0), 24440 + MOVE)[12:16] == struct.pack(">2H", 64, 16)
        say("tone 64 on")
        assert ask(s, start(port, 48000, [64]), 24456 + MOVE)[8:10] == b"\0\1"
        time.sleep(0.3)
        packets(r, 0.1)
        assert all(map(loud, packets(r, 0.2)))
        # The leader dies: the program leads in its place with the same time, and nobody hears it. It comes back: the program follows again.
        say("lead auto")
        clock = listener("224.0.1.129", 319 + MOVE)
        clock.settimeout(1)
        ours = lambda seconds: sum(d[22:28] != b"\x00\x1d\xc1\x01\x02\x03" for d in packets(clock, seconds))
        assert ours(0.6) == 0
        leader.on = False
        packets(r, 0.1)
        got = packets(r, 6.5)
        dates = [struct.unpack(">II", d[1:9]) for d in got]
        steps = {(b[0] - a[0]) * 48000 + b[1] - a[1] for a, b in zip(dates, dates[1:])}
        assert steps == {16} and all(map(loud, got)), steps
        packets(clock, 0.1)
        assert 6 <= ours(1) <= 10, "four Syncs a second on each network, and loopback is both"
        leader.on = True
        time.sleep(0.6)
        packets(clock, 0.1)
        assert ours(0.6) == 0, "it gives way"
        # A new name, and the end.
        assert ask(s, struct.pack(">5H", 0x2809, 18, 1, 0x1001, 0) + b"Stage-7\0", 24440 + MOVE)[8:10] == b"\0\1"
        time.sleep(0.2)
        assert b"Stage-7\0" in ask(s, struct.pack(">5H", 0x2809, 10, 1, 0x1002, 0), 24440 + MOVE)
        packets(mdns, 0.5)
        say("quit")
        assert p.wait(3) == 0
        gone = packets(mdns, 0.5)
        assert any(b"Stage-7" in d for d in gone), "it says goodbye"
        packets(r, 0.1)
        assert not packets(r, 0.2)
    except BaseException:
        print("".join(said), file=sys.stderr)
        raise
    finally:
        p.kill()
    print("ok  the whole program on loopback:", said[-2].strip() if len(said) > 1 else "")


main()
