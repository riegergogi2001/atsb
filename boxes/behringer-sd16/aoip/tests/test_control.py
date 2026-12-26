#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Discovery, answers and repeated records of the firmware against those of real units (captures/).

Runs the program control_server (argument) and reads what it sends with parsers of its own. What differs from a real unit on purpose is
listed here; anything else that differs fails."""
import re
import struct
import subprocess
import sys
from pathlib import Path

import version
from box import INPUTS, NAME as MODEL, OUTPUTS

CAPTURES = Path(__file__).parent / "captures"
NAME = MODEL + "-a00bff"
MODEL_BYTES = MODEL.encode().ljust(8, b"\0")
LAST = f"{INPUTS:02}"                       # the last input
PACKETS = INPUTS + 4 + (INPUTS > 16)                      # of an announcement: inputs, two services, the lists of channels, two packets for 32, and services
CONTROLLER = "169.254.1.2"


class Unit:
    """The firmware behind a pipe. `ms` is its time."""

    def __init__(self, program):
        self.process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.ms = 0

    def line(self, text):
        self.process.stdin.write(text + "\n")
        self.process.stdin.flush()
        sent = []
        while (answer := self.process.stdout.readline().strip()) != ".":
            assert answer, "the program has ended"
            ip, port, source, data = (answer.split() + [""])[:4]
            sent.append((ip, int(port), int(source), bytes.fromhex(data)))
        return sent

    def datagram(self, port, data, ip=CONTROLLER, source=50000):
        return self.line(f"{self.ms} {port} {ip} {source} {data.hex() or '-'}")

    def ask(self, code, content=b"", port=4440, version=0x2809):
        """Sends a request; returns result and content of its answer."""
        request = struct.pack(">5H", version, 10 + len(content), 0x1234, code, 0) + content
        answers = [d for ip, p, source, d in self.datagram(port, request) if (ip, p, source) == (CONTROLLER, 50000, port)]
        assert len(answers) == 1, f"{code:#x}: {len(answers)} answers"
        head = struct.unpack(">5H", answers[0][:10])
        # Genuine units answer the lists of flows with the version before.
        assert head[:4] == (0x2801 if code in (0x2200, 0x3200) and version == 0x2809 else version, len(answers[0]), 0x1234, code), hex(code)
        return head[4], answers[0]


# ---- DNS
def dns_name(m, at):
    labels, end = [], 0
    while m[at]:
        if m[at] >= 0xC0:
            end = end or at + 2
            to = (m[at] & 63) << 8 | m[at + 1]
            assert to < at, "a name goes on later in the packet"
            at = to
        else:
            labels.append(m[at + 1:at + 1 + m[at]].decode())
            at += 1 + m[at]
    return ".".join(labels), end or at + 1


def dns_records(m):
    """[(section, name, type, class, ttl, data)], data decoded by type."""
    number, flags, questions, *counts = struct.unpack(">6H", m[:12])
    assert (number, flags, questions, counts[1]) == (0, 0x8400, 0, 0)
    at, found = 12, []
    for section, count in (("answer", counts[0]), ("more", counts[2])):
        for _ in range(count):
            name, at = dns_name(m, at)
            kind, cls, ttl, length = struct.unpack(">HHIH", m[at:at + 10])
            at += 10
            data = m[at:at + length]
            if kind == 12:
                data, end = dns_name(m, at)
                assert end == at + length
            elif kind == 33:
                target, end = dns_name(m, at + 6)
                assert end == at + length
                data = (struct.unpack(">3H", data[:6])[2], target)
            elif kind == 16:
                texts, k = [], 0
                while k < length:
                    texts.append(data[k + 1:k + 1 + data[k]].decode())
                    k += 1 + data[k]
                assert k == length
                data = texts
            at += length
            found.append((section, name, kind, cls, ttl, data))
    assert at == len(m), "something is left behind the last record"
    return found


def question(name, kind, more=b""):
    labels = b"".join(bytes([len(p)]) + p.encode() for p in name.split("."))
    return labels + b"\0" + struct.pack(">HH", kind, 1) + more


def query(unit, *questions):
    """The records that come for these questions, packet by packet."""
    sent = unit.datagram(5353, struct.pack(">6H", 0, 0, len(questions), 0, 0, 0) + b"".join(questions), source=5353)
    return [dns_records(d) for ip, port, source, d in sent if (ip, port, source) == ("224.0.0.251", 5353, 5353)]


def captured(file, unit):
    """TXT entries of the first record of `unit` in a list of real records."""
    for line in (CAPTURES / file).read_text().splitlines():
        if unit in line:
            return dict((t.split("=", 1) + [None])[:2] for t in re.findall(r'"([^"]*)"', line))
    raise AssertionError(unit)


def test_discovery(unit):
    unit.ms = 10
    first = unit.datagram(5353, b"")            # the announcement after the start
    assert len([d for d in first if d[1] == 5353]) == PACKETS
    everything = [r for ip, port, source, d in first if port == 5353 for r in dns_records(d)]
    assert {r[1] for r in everything if r[2] == 33} == \
        {f"{NAME}._netaudio-{s}._udp.local" for s in ("arc", "cmc")} | {f"{c:02}@{NAME}._netaudio-chan._udp.local" for c in range(1, INPUTS + 1)}
    unit.ms = 2500
    for _ in range(3):
        unit.datagram(5353, b"")
        unit.ms += 1100

    own = {  # name: what is ours in it; None: must not be there
        "arc": {"mf": "ATSB", "model": "_" + MODEL_BYTES.hex(), "router_info": MODEL, "router_debug": None, "router_vers": "4.4.0", "arcp_vers": "2.8.9"},
        "cmc": {"mf": "ATSB", "model": "_" + MODEL_BYTES.hex(), "id": "02533dfffea00bff", "channels": "0x6000004d"},
        "chan": {"fpp": "8,8", "nchan": "8", "latency_ns": "1000000", "id": "7", "b.32": None},
    }
    for service, port, file, real in (("arc", 4440, "netaudio_arc.txt", "RedNetA16R"), ("cmc", 8800, "netaudio_cmc.txt", "RedNetA16R"),
                                      ("chan", 4455, "netaudio_chan_A16R.txt", "07\\064RedNetA16R")):
        full = f"_netaudio-{service}._udp.local"
        name = f"07@{NAME}.{full}" if service == "chan" else f"{NAME}.{full}"
        for asked in (question(name, 33), question(name.upper(), 16), question(name, 255)):
            packets = query(unit, asked)
            assert len(packets) == 1, (service, packets)
            by = {kind: (section, n, cls, ttl, data) for section, n, kind, cls, ttl, data in packets[0]}
            assert by[33] == ("answer", name, 0x8001, 120, (port, f"{NAME}.local"))
            assert by[1] == ("more", f"{NAME}.local", 0x8001, 120, bytes((169, 254, 7, 9)))
            assert by[16][1:4] == (name, 0x8001, 120), "a text says which multicast flow a channel is in: not to be believed for long"
            assert (12 in by) == (service != "chan")
            expected = {**captured(file, real), **own[service]}
            assert dict((t.split("=", 1) + [None])[:2] for t in by[16][4]) == {k: v for k, v in expected.items() if v is not None or k == "at2"}

    packets = query(unit, question("_netaudio-chan._udp.local", 12))
    assert [r[5] for p in packets for r in p if r[2] == 12] == [f"{c:02}@{NAME}._netaudio-chan._udp.local" for c in range(1, INPUTS + 1)]
    assert len(packets) == PACKETS - INPUTS - 3 and all(r[3] == 1 and r[4] == 4500 for p in packets for r in p if r[2] == 12)
    packets = query(unit, question("_services._dns-sd._udp.local", 12))
    assert [r[5] for r in packets[0] if r[2] == 12] == [f"_netaudio-{s}._udp.local" for s in ("arc", "cmc", "chan")]
    packets = query(unit, question(f"{NAME}.local", 1))
    assert [r[:3] for r in packets[0]] == [("answer", f"{NAME}.local", 1)]
    # Several questions, the later ones with their names compressed into the first: one packet for each thing, once.
    first = question(f"01@{NAME}._netaudio-chan._udp.local", 33)
    service = struct.pack(">H", 0xC000 | 12 + 1 + 3 + len(NAME))
    label = f"{LAST}@{NAME}".encode()
    packets = query(unit, first, bytes([len(label)]) + label + service + b"\0\x10\0\1", b"\xc0\x0c\0\x10\0\1", service + b"\0\x0c\0\1")
    asked = [p[0][1] for p in packets]
    assert sorted(set(asked) if INPUTS > 16 else asked) == \
        [f"01@{NAME}._netaudio-chan._udp.local", f"{LAST}@{NAME}._netaudio-chan._udp.local", "_netaudio-chan._udp.local"]
    for other in (f"{INPUTS + 1:02}@{NAME}._netaudio-chan._udp.local", f"01@{NAME}x._netaudio-chan._udp.local", f"01@{NAME}._netaudio-bund._udp.local",
                  "_netaudio-bund._udp.local", f"01.{NAME}._netaudio-arc._udp.local", "RedNetA16R._netaudio-arc._udp.local", "local",
                  f"{NAME}._netaudio-chan._udp.local", f"00@{NAME}._netaudio-chan._udp.local", f"101@{NAME}._netaudio-chan._udp.local",
                  f"1@{NAME}._netaudio-chan._udp.local", f"@{NAME}._netaudio-chan._udp.local", f"01@{NAME}.local",
                  f"01@{NAME}._netaudio-arc._udp.local", f"x{NAME}.local", f"x{NAME}._netaudio-cmc._udp.local"):
        assert not query(unit, question(other, 255)), other
    # What most questions on a network are: 32 in one packet for the channels of other units, one of them with a name as long as ours.
    others = [f"{c % 16 + 1:02}@{'RedNetA16R' if c < 16 else NAME[:-1] + 'x'}".encode() for c in range(32)]
    first = question(others[0].decode() + "._netaudio-chan._udp.local", 16)
    service = struct.pack(">H", 0xC000 | 12 + 1 + len(others[0]))
    assert not query(unit, first, *(bytes([len(o)]) + o + service + b"\0\x10\0\1" for o in others[1:]))


# ---- requests of a controller
def text(answer, at):
    assert 10 < at < len(answer)
    return answer[at:answer.index(0, at)].decode()


def word(d, at):
    return struct.unpack(">H", d[at:at + 2])[0]


def test_requests(unit):
    everything = bytes((0, 1, 0, 1, 0, 0))
    result, a = unit.ask(0x1000)
    assert a[10:12] == b"\0\x30", "what can be done with us: names of the inputs, multicast flows"
    assert result == 1 and [word(a, k) for k in (12, 14, 18, 20, 22, 24, 30)] == [INPUTS, OUTPUTS, 8, 8, 8, 8, 1]
    assert unit.ask(0x1002) == (1, struct.pack(">5H", 0x2809, 11 + len(NAME), 0x1234, 0x1002, 1) + NAME.encode() + b"\0")
    result, a = unit.ask(0x1003)
    assert result == 1 and len(a) == 128 + len(MODEL) and [text(a, word(a, 10 + k)) for k in (6, 8, 20, 22, 24)] == [MODEL, ":1", NAME, NAME, NAME]
    assert (word(a, 44), word(a, 48)) == (0x0404, 0x2809)       # the versions of the arc record

    result, a = unit.ask(0x2000, everything)
    assert result == 1 and a[10] == a[11] == INPUTS
    for k in range(INPUTS):
        number, _, form, name = struct.unpack(">4H", a[12 + 8 * k:20 + 8 * k])
        assert number == k + 1 and text(a, name) == f"{k + 1:02}" and struct.unpack(">I", a[form:form + 4])[0] == 48000 and word(a, form + 6) == 24
    assert unit.ask(0x2000, bytes((0, 1, 0, INPUTS - 1, 0, 0)))[1][11] == 2 and unit.ask(0x2000, bytes((0, 1, 0, INPUTS + 1, 0, 0)))[1][11] == 0
    result, a = unit.ask(0x2010, everything)
    assert result == 1 and [text(a, word(a, 12 + 6 * k + 4)) for k in range(INPUTS)] == [f"{k + 1:02}" for k in range(INPUTS)]

    assert unit.ask(0x3300)[1][10:].hex() == "380038fd38fe38ff"
    assert unit.ask(0x3000, everything)[1][10:].hex() == "30000010"      # goes to the receive part
    assert [unit.ask(code)[0] for code in (0x2204, 0x2032, 0x2320, 0x4100, 0x2201, 0x9999)] == [1, 1, 0x30, 0x30, 0x22, 0x22]
    result, a = unit.ask(0x1001, bytes(10), 8800, 0x1200)
    assert result == 1 and a[10:].hex() == "0000" "02533dfffea00bff" "00010000" "a9fe0709" "21fc0000"
    assert not [d for d in unit.datagram(8800, struct.pack(">5H", 0x1200, 10, 1, 0x3010, 0)) if d[2] == 8800]

    # Properties: both lists have the same numbers, and the longer values lie behind the list one after another.
    result, a = unit.ask(0x1100)
    _, b = unit.ask(0x1102)
    keys = [word(a, 12 + 4 * k) for k in range(a[11])]
    assert a[10] == a[11] and word(a, 14) == 12 + 4 * a[10]
    assert keys == [word(b, 12 + 4 * k) for k in range(b[11])] and len(set(keys)) == len(keys)
    values = {k: word(a, 14 + 4 * i) for i, k in enumerate(keys)}
    long = lambda k: struct.unpack(">I", a[values[k]:values[k] + 4])[0]
    assert (long(0x8020), long(0x8205), long(0x8301), long(0x8306), long(0x8302)) == (48000, 1000000, 1000000, 1000000, 5000000)
    assert not any(a[values[0x8021]:values[0x8021] + 16]) and max(values[k] for k in keys if k & 0x8000) + 4 == len(a)

    # The latency, in the message of Dante Controller; only what the outputs can do.
    for ms, right in ((5, 1), (4, 1), (1, 1), (3, 0x22), (10, 0x22), (0, 0x22)):
        ns = struct.pack(">I", ms * 1000000)
        content = bytes.fromhex("0504820500200211001083010024031000100000" "0000") + ns + ns
        result, answer = unit.ask(0x1101, content)
        assert result == right and answer[10:] == (content if right == 1 else b"")
        a = unit.ask(0x1100)[1]
        assert long(0x8301) == long(0x8205) == (ms if right == 1 else 1) * 1000000


def flow_request(channels, samples, ip, port):
    n = len(channels)
    more = 28 + 2 * n
    d = struct.pack(">HIIHHH", more + 20, 48000, 24, 1, n, more + 28) + struct.pack(f">{n}H", *channels)
    d += struct.pack(">HHHHH", more, 0x0A00, 2, samples, more + 24) + bytes(12) + b"amp\0a1\0\0"
    return d + struct.pack(">HH", 0x0802, port) + bytes(int(x) for x in ip.split("."))


def test_flow_list(unit):
    """A flow asked for is shown to the controller."""
    assert unit.ask(0x2200, bytes((0, 1, 0, 1, 0, 0)))[1][10:12] == b"\x08\x00"
    result, a = unit.ask(0x0100, flow_request([3, 4, 0], 60, CONTROLLER, 14337), 4455, 0x1102)
    assert result == 1 and word(a, 10) == 1
    result, a = unit.ask(0x2200, bytes((0, 1, 0, 1, 0, 0)))
    assert result == 1 and a[10] == 8 and a[11] == 1
    at = word(a, 12)
    assert struct.unpack(">HHIHHHH", a[at:at + 16]) == (1, 0x11, 48000, 0, 24, 1, 3)
    target, one, two, three, more = struct.unpack(">5H", a[at + 16:at + 26])
    assert (one, two, three) == (3, 4, 0) and a[target:target + 8] == struct.pack(">HH", 0x0802, 14337) + bytes((169, 254, 1, 2))
    assert a[more] == 10 and word(a, more + 8) == 16 and text(a, word(a, more + 10)) == "01"


def make_flow(number, channels):
    """The order for a multicast flow (0x2201), as netaudio builds it."""
    n = len(channels)
    return struct.pack(">BBHH", 1, 1, 16, 0) + struct.pack(">HHIIHH", number, 2, 0, 0, 0, n) + struct.pack(f">{n}H", *channels) + \
        struct.pack(">H", 34 + 2 * n) + bytes.fromhex("0a00") + bytes(14) + b"\0\1\0\0"


# The inputs of the multicast flow: 8 that are not all of those that the receiver of test_flow_list() gets, whose flow would end.
BUNDLE = {32: range(9, 17), 16: range(9, 17), 8: [1, 2, 5, 6, 7, 8, 1, 2]}[INPUTS]


def test_multicast_flow(unit):
    """A controller makes a multicast flow, and discovery says it as a real unit does (netaudio_bund.txt); then it ends it."""
    bund = "_netaudio-bund._udp.local"
    assert not query(unit, question(f"8@{NAME}.{bund}", 16))
    result, a = unit.ask(0x2201, make_flow(8, BUNDLE))
    assert (result, a[10:].hex()) == (1, "000100000008")
    for asked in (question(f"8@{NAME}.{bund}", 33), question(f"8@{NAME}.{bund}".upper(), 16), question(bund, 12)):
        packets = query(unit, asked)
        assert len(packets) == 1, packets
        by = {kind: (section, n, cls, ttl, data) for section, n, kind, cls, ttl, data in packets[0]}
        assert by[33] == ("answer", f"8@{NAME}.{bund}", 0x8001, 120, (4321, f"{NAME}.local")) and by[12][1:] == (bund, 1, 4500, f"8@{NAME}.{bund}")
        ours, real = (dict((t.split("=", 1) + [None])[:2] for t in x) for x in (by[16][4], re.findall(r'"([^"]*)"', (CAPTURES / "netaudio_bund.txt").read_text())))
        group = ours.pop("a.0")
        assert real.pop("a.0") and {**real, "id": "8"} == ours and re.fullmatch(r"239\.255\.\d+\.\d+", group), ours
    packets = query(unit, question("_services._dns-sd._udp.local", 12))
    assert [r[5] for r in packets[0] if r[2] == 12] == [f"_netaudio-{s}._udp.local" for s in ("arc", "cmc", "chan", "bund")]
    entry = lambda c: [t for p in query(unit, question(f"{c:02}@{NAME}._netaudio-chan._udp.local", 16)) for r in p if r[2] == 16 for t in r[5] if t.startswith("b.")]
    assert entry(BUNDLE[2]) == ["b.8=3"] and not entry(3)
    for other in (f"7@{NAME}.{bund}", f"08@{NAME}.{bund}", f"9@{NAME}.{bund}", f"8@{NAME}x.{bund}", f"8@{NAME}._netaudio-chan._udp.local"):
        assert not query(unit, question(other, 255)), other
    # One input more than there are is refused, and nothing of the order is done.
    assert unit.ask(0x2201, make_flow(7, [1, INPUTS + 1]))[0] == 0x0301 and unit.ask(0x0100, flow_request([1, INPUTS + 1], 60, CONTROLLER, 14338), 4455, 0x1102)[0] == 0x0301
    # The list of flows shows it beside the one of the receiver.
    a = unit.ask(0x2200, bytes((0, 1, 0, 1, 0, 0)))[1]
    assert a[11] == 2 and struct.unpack(">HH", a[word(a, 14):word(a, 14) + 4]) == (8, 2)
    assert unit.ask(0x2202, bytes.fromhex("000100000008"))[0] == 1 and unit.ask(0x2202, bytes.fromhex("000100000008"))[0] == 1
    assert not query(unit, question(f"8@{NAME}.{bund}", 16)) and not entry(BUNDLE[2]) and unit.ask(0x2200, bytes((0, 1, 0, 1, 0, 0)))[1][11] == 1


# ---- repeated records
def heartbeats_captured():
    d, at, found = (CAPTURES / "dante_control.pcap").read_bytes(), 24, []
    while at < len(d):
        length = struct.unpack("<I", d[at + 8:at + 12])[0]
        found.append(d[at + 16 + 42:at + 16 + length])
        at += 16 + length
    return found


def heartbeat_records(d):
    at, found = 32, {}
    while at < len(d):
        length, kind, four, content = struct.unpack(">4H", d[at:at + 8])
        assert length % 4 == 0 and at + length <= len(d)
        found[kind] = (four, length - content, d[at + 8:at + length])
        at += length
    return found


def delays_in(d):
    """The rate, and [(largest delay, late packets)] of the 8 receive flows in a heartbeat, with everything around them checked."""
    records = heartbeat_records(d)
    delay, late = records[0x8003][2][4:], records[0x8004][2][4:]
    assert delay[:12].hex() == "0008000000180000" + delay[8:12].hex() and late[:8].hex() == "0008000000140000" and (len(delay), len(late)) == (12 + 32, 8 + 32)
    return struct.unpack(">I", delay[8:12])[0], list(zip(struct.unpack(">8I", delay[12:]), struct.unpack(">8I", late[8:])))


def delays_said(d):
    rate, flows = delays_in(d)
    assert rate == 48000
    return flows


def next_heartbeat(unit):
    while True:
        unit.ms += 50
        for _, port, _, d in unit.datagram(5353, b""):
            if port == 8708:
                return d


def test_delays(unit):
    """The Latency tab, each flow for itself: the largest delay since the heartbeat before, the late packets since the start."""
    next_heartbeat(unit)
    for line in ("0 45 0", "0 52 0", "0 47 0", "1 97 0", "6 255 300", "7 130 1"):      # flow 1 slower than 0; 6 and 7 with late ones; nothing on the others
        unit.line("packets " + line)
    beats = [next_heartbeat(unit)]
    assert delays_said(beats[0]) == [(52, 0), (97, 0)] + [(0, 0)] * 4 + [(255, 300), (130, 1)]
    unit.line("packets 1 96 0")
    beats.append(next_heartbeat(unit))
    assert delays_said(beats[1]) == [(0, 0), (96, 0)] + [(0, 0)] * 4 + [(0, 300), (0, 1)]
    unit.line("packets 6 1 65535")
    beats.append(next_heartbeat(unit))
    assert delays_said(beats[2]) == [(0, 0)] * 6 + [(1, 65835), (0, 1)] and len({len(d) for d in beats}) == 1


def test_records(unit):
    real = heartbeats_captured()
    assert len(real) == 27
    unit.line("clock 1 1")
    beats, others, start = [], [], unit.ms
    while unit.ms < start + 10000:
        unit.ms += 50
        for ip, port, source, d in unit.datagram(5353, b""):
            if port in (8702, 8708):
                assert (ip, source) == ({8702: "224.0.0.231", 8708: "224.0.0.233"}[port], 8700) and word(d, 2) == len(d)
                assert d[6:8] == b"\0\0" and d[8:16].hex() == "02533dfffea00bff" and d[16:24] == real[0][16:24]
                (beats if port == 8708 else others).append(d)
    for packets in (beats, others, real):        # each kind is counted by itself
        assert [word(d, 4) - word(packets[0], 4) for d in packets] == list(range(len(packets)))
    assert len(beats) == 10 and 38 <= len(others) <= 41

    ours, theirs = heartbeat_records(beats[-1]), heartbeat_records(real[0])
    assert beats[-1][:2] == real[0][:2] and beats[-1][24:32] == real[0][24:32] and list(ours) == list(theirs)
    for kind in ours:                            # the frame of each record as in the real ones; its own length by our channels and flows
        assert ours[kind][:2] == theirs[kind][:2], hex(kind)
        assert ours[kind][2][:4] == ours[0x8001][2][:4] and theirs[kind][2][:4] == theirs[0x8001][2][:4], hex(kind)
    assert struct.unpack(">i", ours[0x8001][2][4:])[0] == -999 and ours[0x8000][2][4:12] == theirs[0x8000][2][4:12] == bytes.fromhex("0010000000010010")
    # Bytes a second out and in, errors out and in. The flow of test_flow_list() is still there: 3 channels, 16 samples, and 75 bytes of headers and gap.
    out, come, *errors = struct.unpack(">4I", ours[0x8000][2][12:])
    assert (out, come, errors) == ((75 + 3 * 3 * 16) * 3000, 801000, [0, 0]), (out, come, errors)
    peaks = ours[0x8002][2]
    assert peaks[4:16] == bytes((0, INPUTS, 0, 0, 0, OUTPUTS, 0, 0, 0, 24, 0, 0)) and len(peaks) == 16 + INPUTS + OUTPUTS
    assert peaks[16 + 2] == 0 and 34 <= peaks[16 + 5] <= 38 and 10 <= peaks[16 + INPUTS] <= 14, "inputs 3 and 6, output 1"
    assert all(p == 253 for k, p in enumerate(peaks[16:]) if k not in (2, 5, INPUTS))

    kinds = {}
    for d in others:
        assert d[:2] == b"\xff\xff" and d[24:26] == b"\x07\x2a" and d[28:32] == bytes(4)
        kinds.setdefault(word(d, 26), []).append(d[32:])
    assert {k: (len(v[0]), len(v) in (4, 5, 6)) for k, v in kinds.items()} == \
        {k: (n, True) for k, n in ((0x60, 200), (0xC0, 336), (0x11, 64), (0x20, 148), (0x80, 32), (0x82, 20), (0x84, 60), (0x1009, 16))}
    board, product, network, clock = (kinds[k][-1] for k in (0x60, 0xC0, 0x11, 0x20))
    assert board[12:20] == MODEL_BYTES and board[0x14:0x18].hex() == "0000504b" and board[0x38:0x40] == MODEL_BYTES and board[0xBB] == 0x1F
    assert product[:16] == b"ATSB\0\0\0\0" + MODEL_BYTES and product[0x2C:0x31] == b"ATSB\0" and product[0xAC:0xB4] == MODEL_BYTES
    assert product[0x12C:0x130] == struct.pack(">BBH", *(int(version.version()[part]) for part in ("MAJOR", "MINOR", "PATCH")))
    assert network[6:32].hex() == "0064" "0001" "02533da00bff" "a9fe0709" "ffffff00" "00000000" "c6336401"
    us, lead = "02533da00bff0000", "001dc1a1723c0000"
    assert clock[:12].hex() == "00030003" "000000ff" "fffffc19" and clock[12:36].hex() == us + lead * 2 and word(clock, 40) == 9 and word(clock, 72) == 0
    assert clock[120:144].hex() == "02533dfffea00bff" + "001dc1fffea1723c" * 2

    for role, locked, expected in ((2, 1, (0x30003, 6, 0, None, us)), (0, 0, (0x20001, 4, 1, 0xFF, "00" * 8)), (1, 0, (0x20002, 9, 1, 0xFF, lead))):
        unit.line(f"clock {role} {locked}")
        sent = unit.datagram(8700, bytes.fromhex("ffff002000010000" + "00" * 8) + b"Audinate" + bytes.fromhex("073e002100000064"))
        got = [d[32:] for ip, port, source, d in sent if port == 8702 and word(d, 26) == 0x20]
        assert len(got) >= 1
        c = got[0]
        stratum = c[7] if role != 2 else None    # the one that we lead with is chosen in ptp1.h
        assert (struct.unpack(">I", c[:4])[0], word(c, 40), word(c, 72), stratum, c[20:28].hex()) == expected and (role != 2 or c[7] < 0xFF)


def main():
    unit = Unit(sys.argv[1])
    for test in (test_discovery, test_requests, test_flow_list, test_multicast_flow, test_records, test_delays):
        test(unit)
        print(f"control: {test.__name__[5:].replace('_', ' ')} right")
    unit.process.stdin.close()
    return unit.process.wait()


if __name__ == "__main__":
    sys.exit(main())
