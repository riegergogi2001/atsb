#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The same requests to the SD16 firmware, which a controller has accepted on hardware, and to us. No network.

Arguments: the program control_server of the firmware (`make test-mac-aoip` builds it) and our example `answers`. Every byte that may differ is named here, with the reason."""
import struct
import subprocess
import sys

CONTROLLER = "169.254.1.2"


class Program:
    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def say(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def line(self):
        got = self.p.stdout.readline().strip()
        assert got, "the program has ended"
        return got


class Firmware(Program):
    ms = 100000

    def datagrams(self, line):
        self.say(line)
        found = []
        while (got := self.line()) != ".":
            ip, port, source, data = got.split()[:4]
            found.append((ip, int(port), bytes.fromhex(data)))
        return found

    def ask(self, port, data):
        found = [d for ip, p, d in self.datagrams(f"{self.ms} {port} {CONTROLLER} 50000 {data.hex()}") if (ip, p) == (CONTROLLER, 50000)]
        assert len(found) == 1
        return found[0]

    def record(self, asks, kind):
        """The record `kind`, as it goes over A."""
        self.ms += 1
        ask = struct.pack(">HH20xI4x", 0xFFFF, 32, 0x072A0000 | asks)
        return next(d for ip, _, d in self.datagrams(f"{self.ms} 8700 {CONTROLLER} 50000 {ask.hex()}") if ip == "224.0.0.231" and d[26:28] == struct.pack(">H", kind))

    def heartbeat(self):
        self.ms += 5000
        return next(d for ip, _, d in self.datagrams(f"{self.ms} 8700 {CONTROLLER} 50000 -") if ip == "224.0.0.233")


class Ours(Program):
    def do(self, line):
        self.say(line)
        got = self.line()
        return None if got == "-" else bytes.fromhex(got)


def request(code, content=b""):
    return struct.pack(">5H", 0x2809, 10 + len(content), 0x1234, code, 0) + content


def same(what, ours, theirs, *differ):
    """`differ`: (place, length, reason), the reason for whoever reads this."""
    a, b = bytearray(ours), bytearray(theirs)
    for at, n, _ in differ:
        a[at:at + n] = b[at:at + n] = bytes(n)
    if a != b:
        at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        sys.exit(f"{what}: byte {at} differs, lengths {len(a)} and {len(b)}\n  ours   {a[max(0, at - 8):at + 24].hex(' ')}\n  theirs {b[max(0, at - 8):at + 24].hex(' ')}")


def text(d, at):
    return d[at:d.index(0, at)].decode()


def controls(us, fw, rate):
    both = lambda code, content=b"": (us.do("arc " + request(code, content).hex()), fw.ask(4440, request(code, content)))
    same("0x1000", *both(0x1000), (10, 2, "abilities: no names for channels"), (12, 4, "channels"), (22, 6, "flows from us and to us; all channels"))
    same("0x1002", *both(0x1002))
    a, b = both(0x1003)
    same("0x1003", a[:124], b[:124], (2, 2, "length: the model"), (18, 2, "behind the model"))
    assert [text(a, struct.unpack(">H", a[i:i + 2])[0]) for i in (16, 18)] == ["ATSB-MAC", ":1"]
    assert text(b, struct.unpack(">H", b[18:20])[0]) == ":1"
    same("0x1100", *both(0x1100), (148, 4, "greatest latency: we have more room"))
    for code in (0x1102, 0x2032, 0x2204, 0x2320, 0x3300, 0x4100, 0x7777):
        same(hex(code), *both(code))
    a, b = both(0x2000)
    for d, n in ((a, 4), (b, 16)):
        assert d[8:12] == bytes([0, 1, n, n])
        at = 12 + 8 * n
        for i in range(n):
            number, seven, form, name = struct.unpack(">4H", d[12 + 8 * i:20 + 8 * i])
            assert (number, seven, form, text(d, name)) == (i + 1, 7, at, f"{i + 1:02d}")
    same("format in 0x2000", a[44:60], b[140:156])
    a, _ = both(0x2010)
    assert [(*struct.unpack(">2H", a[12 + 6 * i:16 + 6 * i]), text(a, struct.unpack(">H", a[16 + 6 * i:18 + 6 * i])[0])) for i in range(4)] == [(i, i, f"{i:02d}") for i in range(1, 5)]
    same("who we are", us.do("cmc " + request(0x1001).hex()), fw.ask(8800, request(0x1001)), (28, 2, "port for records"))


def flows(us, fw, rate):
    """A receiver asks for channels 1, 2, none and 4; then a controller reads the list of flows."""
    target = struct.pack(">HH4s", 0x0802, 14336, bytes([169, 254, 1, 2]))
    d = struct.pack(">HIIHH", 0, rate, 24, 1, 4) + struct.pack(">6H", 36, 1, 2, 0, 4, 44) + target + struct.pack(">4H", 0, 0, 16, 0)
    assert fw.ask(4455, struct.pack(">5H", 0x1102, 10 + len(d), 7, 0x0100, 0) + d)[8:10] == b"\0\1", "the firmware takes the request"
    us.do("flow 0 16 14336 1 2 0 4")
    same("0x2200", us.do("arc " + request(0x2200).hex()), fw.ask(4440, request(0x2200)), (80, 4, "our latency"))


def multicast(us, fw, rate):
    """A controller makes a multicast flow of channels 1 and 3, asks for one that cannot be, and ends it."""
    both = lambda code, content: (us.do("arc " + request(code, content).hex()), fw.ask(4440, request(code, content)))
    record = lambda number, *channels: struct.pack(f">HHIIHH{len(channels)}HH", number, 2, rate, 24, 0, len(channels), *channels, 0) + bytes(20)
    same("0x2201", *both(0x2201, struct.pack(">BBH", 1, 1, 14) + record(7, 1, 3)))
    same("0x2201 with a channel that is not there", *both(0x2201, struct.pack(">BBH", 1, 1, 14) + record(6, 1, 99)))
    same("0x2202", *both(0x2202, struct.pack(">3H", 1, 0, 7)))
    same("0x2202 again", *both(0x2202, struct.pack(">3H", 1, 0, 7)))


PASSIVE = "port B: passive (7) while A is followed, as clock.c has it; the program of the test leaves clock.c out"


def records(us, fw, two):
    asks = {0x60: 0x61, 0xC0: 0xC1, 0x11: 0x13, 0x20: 0x21, 0x80: 0x81, 0x82: 0x83, 0x84: 0x85, 0x1009: 0x1008}
    differ = {
        0x60: [(44, 8, "model"), (52, 4, "abilities"), (88, 8, "model")],
        0xC0: [(32, 16, "maker and model"), (56, 8, "versions"), (76, 8, "maker"), (204, 8, "model"), (332, 36, "version and its text")],
        0x11: ([(66, 2, "speed of B, which 0.3.0 does not say"), (69, 7, "how B got its address; our own Ethernet address"), (80, 4, "mask of the test"), (88, 4, "router of the test")] if two else []),
        0x20: [(77, 1, PASSIVE), (161, 1, PASSIVE)] if two else [],
        0x80: [(35, 1, "number of rates")],
    }
    for kind, ask in asks.items():
        a, b = us.do(f"record {kind}"), fw.record(ask, kind)
        if kind == 0x80:
            assert (a[35], b[35]) == (2, 4)
            assert a[48:] == struct.pack(">2I", 48000, 96000)
            a, b = a[:48], b[:48]
        same(f"record {kind:#x}", a, b, (2, 4, "length, number"), *differ.get(kind, []))
    if two:
        return          # 0.3.0 says the traffic of A alone in its heartbeat; ours of both: src/records.rs tests it
    a, b = us.do("heartbeat"), fw.heartbeat()
    same("heartbeat", a[:84], b[:84], (2, 4, "length, number"), (40, 2, "number"), (56, 2, "number"), (68, 8, "traffic, for which 0.3.0 has offset and delay"))
    # Peaks of 4 and 4 channels; then the same two records about the flows to us as there, for 32 of them.
    assert a[84:116] == bytes([0, 32, 0x80, 2, 0, 4, 0, 20, 0, 0, 0, 0, 0, 4, 0, 0, 0, 4, 0, 0, 0, 24, 0, 0] + [253] * 8)
    theirs = b[84 + 24 + 28:]
    for ours, them, at in ((a[116:268], theirs[:56], 24), (a[268:], theirs[56:], 20)):
        same("flows to us", ours[:at], them[:at], (0, 2, "length"), (6, 2, "length"), (8, 2, "number"), (13, 1, "how many"))
        assert ours[at:] == bytes(128) and set(them[at:]) == {0}


def main():
    server, answers = sys.argv[1:]
    for position, rate in ((0, 48000), (1, 96000)):
        us, fw = Ours(answers), Firmware(server)
        fw.datagrams(f"switch {position}")
        fw.datagrams("1000 8700 169.254.1.2 50000 -")
        us.do(f"rate {rate}")
        controls(us, fw, rate)
        multicast(us, fw, rate)
        flows(us, fw, rate)
        for two in (False, True):
            if two:
                fw.datagrams("cable 1 1")
                us.do("two 1")
            else:
                us.do("up 1 0")
            for clock, role in ((0, "0 0"), (1, "1 0"), (2, "1 1"), (3, "2 1")):
                fw.datagrams("clock " + role)
                us.do(f"clock {clock}")
                if two:
                    us.do("up 1 1")
                records(us, fw, two)
    print("ok  our answers and records are those of the firmware, but for what is named")


main()
