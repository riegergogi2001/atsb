#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What we tell others when there are two networks (docs/redundancy.md, section 7): not a byte more as long as B was never used; then two of everything where that is known, and a
cable of B that is pulled takes nothing back. Every answer goes out where the question came in.

usage: test_two_networks.py <control_server>. The layouts are worked out here from docs/protocol-notes.md; netaudio reads them in `make test-netaudio`."""
import struct
import sys

from box import INPUTS
from test_control import NAME, Unit, delays_said, dns_records, heartbeat_records, question, word

A, B = "169.254.7.9", "172.31." + "7.9"
CHANNEL = f"07@{NAME}._netaudio-chan._udp.local"


def ip(s):
    return bytes(int(x) for x in s.split("."))


class Two(Unit):
    """Says too through which port each datagram has left."""

    def line(self, text):
        self.process.stdin.write(text + "\n")
        self.process.stdin.flush()
        sent = []
        while (answer := self.process.stdout.readline().strip()) != ".":
            assert len(answer.split()) == 5, answer
            to, port, source, data, side = answer.split()
            sent.append((to, int(port), int(source), bytes.fromhex(data), int(side)))
        return sent

    def quiet(self, ms):
        """Time goes by: everything sent."""
        sent = []
        for _ in range(ms // 50):
            self.ms += 50
            sent += self.datagram(5353, b"")
        return sent

    def said(self, ms=4000):
        """What each network hears: {side: {what: content without its number}}."""
        heard = {0: {}, 1: {}}
        for to, port, source, d, side in self.quiet(ms):
            if port == 8702:
                heard[side][word(d, 26)] = d[:4] + d[6:]
            elif port == 8708:
                heard[side]["beat"] = d[:4]
                heard[side]["traffic"] = heartbeat_records(d)[0x8000][2][4:]
            elif port == 5353:
                heard[side].setdefault("dns", set()).add(d)
        return heard


def texts(packets):
    return [t for d in packets for r in dns_records(d) if r[2] == 16 for t in [r[5]]]


def test_nothing_before(unit):
    """B has a cable and is not used yet, or never had one: no `nred`, one interface, one port of the clock."""
    unit.quiet(4000)
    heard = unit.said()
    assert not heard[1] and len(heard[0][0x11]) == 96 - 2 and len(heard[0][0x20]) == 180 - 2
    sent = unit.datagram(5353, struct.pack(">6H", 0, 0, 1, 0, 0, 0) + question(CHANNEL, 16), source=5353)
    entries, = texts([d for _, port, _, d, _ in sent if port == 5353])
    assert "nred=1" not in entries
    return heard[0], entries


def test_records(unit, before, entries):
    unit.line("cable 1 1")
    unit.line("clock 1 1")
    heard = unit.said()
    for kind in (0x60, 0xC0, 0x80, 0x82, 0x84, 0x1009):
        assert heard[0][kind] == before[kind], kind
    # The records are the same on both networks: they are about the unit, not about the network.
    assert {k: v for k, v in heard[0].items() if k != "dns"} == {k: v for k, v in heard[1].items() if k != "dns"}
    # The traffic of each port: 16 bytes for each, the second one only since B was used.
    assert before["traffic"] == bytes.fromhex("0010000000010010") + struct.pack(">4I", 0, 801000, 0, 0)
    assert heard[0]["traffic"] == bytes.fromhex("0010000000020010") + struct.pack(">8I", 0, 801000, 0, 0, 0, 801001, 0, 0)
    d = b"\0\0" + heard[0][0x11]                             # without the number of the packet: two bytes less before 32
    assert len(d) == 148 and struct.unpack(">H", d[32:34])[0] == 2 and struct.unpack(">I", d[36:40])[0] == 100
    assert d[40:68] == b"\0\1" + bytes.fromhex("02533da00bff") + ip(A) + ip("255.255.255.0") + bytes(4) + ip("198.51.100.1") + struct.pack(">I", 100), "the speed of B, before what it has"
    assert d[68:96] == b"\0\0" + bytes.fromhex("02533ea00bff") + ip(B) + ip("255.255.0.0") + bytes(8) + struct.pack(">HH", 24, 76)
    assert d[96:98] == b"\0\3" and not any(d[98:])
    c = heard[0][0x20][22:]                                  # from byte 24 of the packet on, where its offsets count from
    assert len(c) == 180 and struct.unpack(">4H", c[0x2C:0x34]) == (2, 0x38, 9, 0) and word(c, 0x34) == 9
    vector = struct.unpack(">4H", c[0x64:0x6C])
    assert (word(c, 0x38 + 32), vector) == (0x64, (2, 0, 0x6C, 0x1000))
    ports = [c[0x6C + 16 * k:0x7C + 16 * k] for k in range(2)]
    assert [(word(p, 0), word(p, 2), p[4], word(p, 12)) for p in ports] == [(0, 1, 1, 9), (0, 2, 1, 9)]
    assert (word(c, 0x38 + 40), word(c, 0x38 + 42)) == (0x8C, 32) and struct.unpack(">4H", c[0x8C:0x94]) == (2, 7, 0xAC, 4)
    assert [word(c, 0xAC + 2 + 4 * k) for k in range(2)] == [2, 3]
    # B pulled: nothing changes but what the clock does there, and the speed of the link.
    unit.line("cable 1 0")
    after = unit.said()
    assert not after[1]
    for kind in heard[0]:
        if kind == 0x11:
            assert after[0][kind] == heard[0][kind][:62] + bytes(4) + heard[0][kind][66:]
        elif kind not in ("dns", 0x20):
            assert after[0][kind] == heard[0][kind], kind
    p = after[0][0x20][22:][0x7C:0x8C]
    assert (word(p, 0), word(p, 12)) == (2, 3), "no link, disabled"


def test_discovery(unit, entries):
    """A second network makes no second unit: the same names on both, the address that we have there, and `nred`."""
    unit.line("cable 1 1")
    unit.quiet(4000)
    for side, own in ((0, A), (1, B)):
        unit.line(f"over {side}")
        unit.ms += 100
        sent = [x for x in unit.datagram(5353, struct.pack(">6H", 0, 0, 1, 0, 0, 0) + question(CHANNEL, 16), source=5353) if x[1] == 5353]
        assert len(sent) == 1 and sent[0][4] == side, "answered where it was asked, and only there"
        found = {r[2]: r[5] for r in dns_records(sent[0][3])}
        assert found[1] == ip(own) and found[16] == entries[:entries.index("at2")] + ["nred=1", "at2"]
        # A request, and one for a record: the same.
        request = struct.pack(">5H", 0x1200, 20, 1, 0x1001, 0) + bytes(10)
        answer, = [x for x in unit.datagram(8800, request) if x[1] == 50000]
        assert answer[4] == side and answer[3][24:28] == ip(own)
        unit.ms += 5
        sent = [x for x in unit.datagram(8700, bytes.fromhex("ffff002000010000" + "00" * 8) + b"Audinate" + bytes.fromhex("073e00c100000064")) if x[1] == 8702 and word(x[3], 26) == 0xC0]
        assert [x[4] for x in sent][:1] == [side]
    unit.line("over 0")
    # A new name: taken back and said on both.
    name = b"Stage\0"
    unit.ms += 100
    sent = unit.datagram(4440, struct.pack(">5H", 0x2809, 10 + len(name), 1, 0x1001, 0) + name) + unit.quiet(3000)
    for side in (0, 1):
        packets = [dns_records(x[3]) for x in sent if x[1] == 5353 and x[4] == side]
        gone = {r[1] for p in packets for r in p if r[4] == 0}
        assert len([n for n in gone if NAME in n]) >= INPUTS + 3 and not [n for n in gone if "Stage" in n]
        assert {r[1] for p in packets for r in p if r[4] and r[2] == 16} == {n.replace(NAME, "Stage") for n in gone if "@" in n or "arc" in n or "cmc" in n if not n.startswith("_") and not n.endswith(NAME + ".local")}
    unit.ms += 100
    unit.datagram(4440, struct.pack(">5H", 0x2809, 11, 1, 0x1001, 0) + b"\0")
    unit.quiet(3000)


def test_not_understood(unit):
    """A request for a flow that names two networks and cannot be read: served over A, and from then on we are a unit with one network, with all that says so."""
    channels = [1, 2]
    d = struct.pack(">HIIHHH", 52, 48000, 24, 2, 2, 60) + struct.pack(">2H", *channels) + struct.pack(">HHHHH", 32, 0x0A00, 2, 16, 56) + bytes(12) + b"amp\0a1\0\0" + struct.pack(">HH", 0x0802, 14337) + ip("169.254.1.2")
    result = [x for x in unit.datagram(4455, struct.pack(">5H", 0x1102, 10 + len(d), 1, 0x0100, 0) + d) if x[1] == 50000][0][3]
    assert word(result, 8) == 1 and len(result) == 24
    heard = unit.said()
    assert len(heard[0][0x11]) == 94 and len(heard[0][0x20]) == 178
    unit.ms += 100
    sent = unit.datagram(5353, struct.pack(">6H", 0, 0, 1, 0, 0, 0) + question(CHANNEL, 16), source=5353)
    assert "nred=1" not in texts([d for _, port, _, d, _ in sent if port == 5353])[0]


def test_delays(unit):
    """The delays are read once for the heartbeats of both networks: neither takes a value from the other, whatever lies between the two."""
    for away in (0, 300, 550, 950):
        unit.line("cable 1 0")
        unit.quiet(2000 + away)                              # the heartbeat of B begins anew when it is back
        unit.line("cable 1 1")
        unit.quiet(2000)
        heard, start = {0: [], 1: []}, unit.ms
        while unit.ms < start + 10000:
            unit.line("packets 3 50 1")                      # one too late every 50 ms
            for _, port, _, d, side in unit.quiet(50):
                if port == 8708:
                    heard[side].append((unit.ms, delays_said(d)))
        for side, beats in heard.items():
            assert len(beats) == 10
            for (_, before), (_, b) in zip(beats[1:], beats[2:]):    # the first ones: from the time without packets
                assert b[3][0] == 50 and 18 <= b[3][1] - before[3][1] <= 22 and b[:3] + b[4:] == [(0, 0)] * 7, (away, side, b)


def main():
    unit = Two(sys.argv[1])
    before, entries = test_nothing_before(unit)
    print("two networks: nothing said before B is used")
    test_records(unit, before, entries)
    print("two networks: records with two, kept when B is pulled")
    test_discovery(unit, entries)
    print("two networks: discovery and answers on the network that asks")
    test_not_understood(unit)
    print("two networks: a request that cannot be read ends it")
    test_delays(unit)
    print("two networks: delay and late packets of the flows the same in both heartbeats")
    unit.process.stdin.close()
    return unit.process.wait()


if __name__ == "__main__":
    sys.exit(main())
