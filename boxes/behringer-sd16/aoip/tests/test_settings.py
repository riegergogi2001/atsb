#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Everything that a controller can set: names, latency, sample rate, address, preferred leader, restart, back to the defaults. For each: the
question changes nothing, a right order does and is answered as the notes say, one that is damaged, short or out of range does not.

usage: test_settings.py <control_server>. The orders are built here after docs/protocol-notes.md; the ones of netaudio, which works with real
units, are used by `make test-netaudio`."""
import struct
import sys

from box import INPUTS, OUTPUTS
from test_control import NAME, Unit, dns_records, query, question, text, word

LETTERS = "abcdefghijklmnopqrstuvwxyz012345"[:INPUTS]        # a long name for each input is one of them, 31 times
EVERYTHING = bytes((0, 1, 0, 1, 0, 0))
HOME = "169.254.7.9"
DONE, MORE, WRONG = 1, 0x8112, 0x22


def ip(s):
    return bytes(int(x) for x in s.split("."))


def tell(unit, kind, body=b"", ms=100):
    """A request of type `kind` on port 8700. Returns everything that the unit sends then: (address, port, datagram)."""
    d = struct.pack(">HHHH", 0xffff, 32 + len(body), 1, 0) + bytes(8) + b"Audinate" + struct.pack(">HHI", 0x073e, kind, 0x64) + body
    unit.ms += ms
    return [(ip_, port, d) for ip_, port, source, d in unit.datagram(8700, d)]


def records(sent, kind):
    return [d for _, port, d in sent if port == 8702 and word(d, 26) == kind]


def record(unit, ask, kind=None, body=b""):
    """The one record that answers the request `ask`."""
    unit.ms += 5
    got = records(tell(unit, ask, body, 0), kind or ask & ~1)
    assert got, hex(ask)
    return got[0]


def sent_after(unit, code, content=b""):
    """A request on port 4440: (result, answer, the datagrams besides the answer)."""
    unit.ms += 100
    request = struct.pack(">5H", 0x2809, 10 + len(content), 0x1234, code, 0) + content
    sent = [(ip_, port, source, d) for ip_, port, source, d in unit.datagram(4440, request)]
    answers = [d for _, port, source, d in sent if port == 50000]
    assert len(answers) == 1
    return word(answers[0], 8), answers[0], [(ip_, port, d) for ip_, port, _, d in sent if port != 50000]


def inputs(unit):
    """The names of all inputs, page after page as a controller asks for them: of 16 there is one page only, whatever their names."""
    names, result = [], MORE
    while result == MORE:
        result, a = unit.ask(0x2010, bytes((0, 1)) + struct.pack(">HH", len(names) + 1, 0))
        assert a[10] == a[11] > 0 and [word(a, 12 + 6 * k) for k in range(a[11])] == list(range(len(names) + 1, len(names) + a[11] + 1)), (result, a)
        names += [text(a, word(a, 12 + 6 * k + 4)) for k in range(a[11])]
        assert result == DONE or INPUTS > 16
    return names


def unit_name(unit):
    return unit.ask(0x1002)[1][10:].rstrip(b"\0").decode()


def spoken(sent):
    """The DNS records in what was sent, those that are taken back first: ([names], [names])."""
    found = [r for _, port, d in sent if port == 5353 for r in dns_records(d)]
    return {(r[1], r[2]) for r in found if r[4] == 0}, {(r[1], r[2]) for r in found if r[4]}


def chan(label, unit=NAME):
    return f"{label}@{unit}._netaudio-chan._udp.local"


def labels(size, *pairs):
    """The content of an order for names, as controllers send it: places for two items, then the texts."""
    places = max(2, len(pairs))
    items, texts, at = b"", b"", 12 + size * places
    for channel, name in pairs:
        offset = 0 if name is None else at + len(texts)
        items += (b"\0\0" if size == 6 else b"") + struct.pack(">HH", channel, offset)
        texts += b"" if name is None else name.encode("latin1") + b"\0"
    return bytes((places, len(pairs))) + items.ljust(size * places, b"\0") + texts


def test_input_names(unit):
    before = inputs(unit)
    assert before == [f"{c:02}" for c in range(1, INPUTS + 1)]
    result, a, sent = sent_after(unit, 0x2013, labels(6, (3, "Vox 1")))
    assert (result, a[10:]) == (DONE, b"\0\0") and inputs(unit)[2] == "Vox 1" and len(records(sent, 0x103)) == 1
    gone, said = spoken(sent)
    assert not gone and (chan("Vox 1"), 33) in said, "the default name is not taken back: it is still answered"
    # Both names are found, each answered as it was asked.
    for label in ("Vox 1", "03", "vOX 1"):
        packets = query(unit, question(chan(label), 33))
        want = "Vox 1" if label != "03" else "03"
        assert len(packets) == 1 and [r[1] for r in packets[0] if r[2] == 33] == [chan(want)], label
        assert "id=3" in next(r[5] for r in packets[0] if r[2] == 16)
    assert not query(unit, question(chan("Vox"), 33)) and not query(unit, question(chan("xVox 1"), 33))
    assert text(unit.ask(0x2000, EVERYTHING)[1], word(unit.ask(0x2000, EVERYTHING)[1], 12 + 8 * 2 + 6)) == "03", "the list of the fixed names"
    # Another name: the old one is taken back, with everything of it.
    result, _, sent = sent_after(unit, 0x2013, labels(6, (3, "Vox 2")))
    gone, said = spoken(sent)
    assert result == DONE and gone == {("_netaudio-chan._udp.local", 12), (chan("Vox 1"), 33), (chan("Vox 1"), 16)} and (chan("Vox 2"), 33) in said
    assert not query(unit, question(chan("Vox 1"), 33))
    # Wrong ones change nothing, not even what stands before the fault in the same order.
    now = inputs(unit)
    for wrong in ("a=b", "a.b", "a@b", "tab\t", "\xe9", "x" * 32, "04", "VOX 2"):
        assert sent_after(unit, 0x2013, labels(6, (5, "right"), (6, wrong)))[0] == WRONG and inputs(unit) == now, wrong
    for channel in (0, INPUTS + 1, max(INPUTS + 1, 17), 65535):
        assert sent_after(unit, 0x2013, labels(6, (channel, "x")))[0] == WRONG and inputs(unit) == now
    good = labels(6, (5, "right"), (6, "also"))
    for cut in range(len(good)):
        if cut == 20:                           # it ends where the second text would begin: a controller takes a name back like this
            continue
        assert sent_after(unit, 0x2013, good[:cut])[0] == WRONG and inputs(unit) == now, cut
    assert sent_after(unit, 0x2013, labels(6, (5, "same"), (6, "same")))[0] == WRONG and inputs(unit) == now
    # Two change places in one order; the longest names; what the list then holds.
    assert sent_after(unit, 0x2013, labels(6, (5, "A"), (6, "B")))[0] == DONE and sent_after(unit, 0x2013, labels(6, (5, "B"), (6, "A")))[0] == DONE
    assert inputs(unit)[4:6] == ["B", "A"]
    long = [k * 31 for k in LETTERS]
    assert sent_after(unit, 0x2013, labels(6, *((k + 1, n) for k, n in enumerate(long))))[0] == DONE and inputs(unit) == long
    # Back to the default: an offset of 0, an empty text, or an offset behind the end of the order.
    for k, body in enumerate((labels(6, (1, None)), labels(6, (2, "")), bytes((2, 1, 0, 0, 0, 3, 0, 24)) + bytes(6))):
        assert sent_after(unit, 0x2013, body)[0] == DONE and inputs(unit)[k] == f"{k + 1:02}"
    assert sent_after(unit, 0x2013, labels(6, *((k + 1, "") for k in range(INPUTS))))[0] == DONE and inputs(unit) == before


def test_unit_name(unit):
    sent_after(unit, 0x2013, labels(6, (1, "a" * 31), (2, "b" * 31)))
    long = "Stage-" + "x" * 25
    result, a, sent = sent_after(unit, 0x1001, long.encode() + b"\0")
    assert (result, len(a)) == (DONE, 10) and unit_name(unit) == long and len(records(sent, 0x120)) == 1
    gone, said = spoken(sent)
    assert {n for n, k in gone if k == 33} == {chan(c) for c in ["a" * 31, "b" * 31] + [f"{c:02}" for c in range(3, INPUTS + 1)]} | \
        {f"{NAME}._netaudio-{s}._udp.local" for s in ("arc", "cmc")} and (f"{NAME}.local", 1) in gone
    assert (f"{long}._netaudio-arc._udp.local", 33) in said and (f"{long}.local", 1) in said and (chan("a" * 31, long), 33) in said
    # The list of 16 channels needs two packets now, that of 8 one, that of 32 four: whole records, every channel once, each packet below what we send at most.
    unit.ms += 5000
    unit.datagram(5353, b""), unit.datagram(5353, b"")
    for c, name in enumerate(LETTERS[2:], 3):
        sent_after(unit, 0x2013, labels(6, (c, name * 31)))
    packets = query(unit, question("_netaudio-chan._udp.local", 12))
    listed = [r[5] for p in packets for r in p if r[2] == 12]
    assert len(packets) == INPUTS // 8 and listed == [chan(c * 31, long) for c in LETTERS], (len(packets), listed)
    a = unit.ask(0x1003)[1]
    assert text(a, word(a, 30)) == text(a, word(a, 32)) == long
    assert not query(unit, question(f"{NAME}._netaudio-arc._udp.local", 33)) and len(query(unit, question(f"{long}.local", 1))) == 1
    for wrong in (b"-a\0", b"a-\0", b"a b\0", b"a.b\0", b"a_b\0", b"\xe9\0", b"x" * 32 + b"\0", b"no-end"):
        assert sent_after(unit, 0x1001, wrong)[0] == WRONG and unit_name(unit) == long, wrong
    for back in (b"", b"\0"):
        sent_after(unit, 0x1001, b"x-1\0")
        assert unit_name(unit) == "x-1" and sent_after(unit, 0x1001, back)[0] == DONE and unit_name(unit) == NAME
    assert not spoken(sent_after(unit, 0x1001, NAME.encode() + b"\0")[2])[0], "the same name again takes nothing back"
    sent_after(unit, 0x2013, labels(6, *((k + 1, "") for k in range(INPUTS))))


def test_output_names(unit):
    """The list 0x3000 with these names, and its pages: test_rx_arc.c."""
    result, a, sent = sent_after(unit, 0x3001, labels(4, (1, "Left"), (OUTPUTS, "AES 4")))
    assert (result, len(a)) == (DONE, 10) and len(records(sent, 0x102)) == 1
    assert records(sent, 0x102)[0][28:].hex() == "00000000" "0002" + {16: "ffff", 12: "ff0f", 8: "ff00"}[OUTPUTS], "a bit for each output"
    one = bytes(6) + struct.pack(">6H", 0x0600, 0x0101, 2, 3, 0x1a, 0)[:10] + b"Right\0"
    assert sent_after(unit, 0x3401, one)[0] == DONE
    for wrong in (labels(4, (OUTPUTS + 1, "x")), labels(4, (0, "x")), labels(4, (3, "left")), labels(4, (4, "05")), labels(4, (4, "right")), b"", b"\1\0", b"\1\1\0\1"):
        assert sent_after(unit, 0x3001, wrong)[0] == WRONG, wrong
    for cut in range(len(one)):
        assert sent_after(unit, 0x3401, one[:cut])[0] == (DONE if cut == 16 else WRONG), cut     # 16: no text, the default
    assert sent_after(unit, 0x3001, labels(4, (4, "Right")))[0] == DONE, "output 2 has given the name back"
    sent_after(unit, 0x3001, labels(4, *((k + 1, None) for k in range(OUTPUTS))))


def property_of(unit, key):
    a = unit.ask(0x1100)[1]
    value = next(word(a, 14 + 4 * i) for i in range(a[11]) if word(a, 12 + 4 * i) == key)
    return struct.unpack(">I", a[value:value + 4])[0]


def latency(ms, keys=(0x8205, 0x0211, 0x8301, 0x0310)):
    at = 12 + 4 * 5
    values = {0x8205: at, 0x8301: at + 4, 0x0211: 16, 0x0310: 16}
    return bytes((5, len(keys))) + b"".join(struct.pack(">HH", k, values[k]) for k in keys).ljust(20, b"\0") + struct.pack(">II", *[int(ms * 1e6)] * 2)


def test_latency(unit):
    for ms, right in ((5, 1), (4, 1), (1, 1), (2, 1), (3, 0), (10, 0), (0, 0), (0.25, 0)):
        before = property_of(unit, 0x8301)
        result, a, sent = sent_after(unit, 0x1101, latency(ms))
        assert result == (DONE if right else WRONG) and a[10:] == (latency(ms) if right else b"")
        assert property_of(unit, 0x8301) == property_of(unit, 0x8205) == (ms * 10 ** 6 if right else before)
        assert len(records(sent, 0x106)) == right
    good = latency(5)
    for cut in range(len(good)):
        assert sent_after(unit, 0x1101, good[:cut])[0] == WRONG and property_of(unit, 0x8301) == 2000000, cut
    assert sent_after(unit, 0x1101, latency(5, (0x0211, 0x0310)))[0] == WRONG, "nothing of ours in it"
    assert sent_after(unit, 0x1101, latency(4, (0x8205,)))[0] == DONE and property_of(unit, 0x8301) == 4000000


def rate_record(unit):
    d = record(unit, 0x81, body=bytes(8))
    first, count, now, wanted, mode = struct.unpack(">HHIIH", d[32:46])
    assert first == 24 and len(d) == 24 + first + 4 * count and wanted == now
    return now, mode, list(struct.unpack(f">{count}I", d[48:]))


def test_rate(unit):
    rates = [44100, 48000, 88200, 96000]
    assert rate_record(unit) == (48000, 2, rates)
    for hz, order in ((48000, (0, 96000)), (48000, (1, 47999)), (48000, (1, 0)), (48000, (1, 192000)), (48000, (2, 96000)), (96000, (1, 96000)),
                      (88200, (1, 88200)), (44100, (1, 44100)), (96000, (1, 96000))):
        got = records(tell(unit, 0x81, struct.pack(">II", *order)), 0x80)
        assert got and rate_record(unit)[0] == hz, order
    for cut in range(8):
        tell(unit, 0x81, struct.pack(">II", 1, 48000)[:cut])
        assert rate_record(unit)[0] == 96000
    # Everything says the new rate, and the latency that is too long for it is the longest that there is.
    assert property_of(unit, 0x8301) == 2000000 and property_of(unit, 0x8302) == 2000000 and property_of(unit, 0x8020) == 96000
    assert [sent_after(unit, 0x1101, latency(ms))[0] for ms in (1, 2, 4, 5)] == [DONE, DONE, WRONG, WRONG]
    a = unit.ask(0x2000, EVERYTHING)[1]
    assert struct.unpack(">I", a[word(a, 16):word(a, 16) + 4])[0] == 96000
    assert "rate=96000" in next(r[5] for p in query(unit, question(chan("01"), 16)) for r in p if r[2] == 16)
    tell(unit, 0x81, struct.pack(">II", 1, 48000))
    assert rate_record(unit)[0] == 48000 and property_of(unit, 0x8302) == 5000000


def address_record(unit):
    """How the address was found, address, mask, router; nothing may wait for a restart."""
    d = record(unit, 0x13, 0x11, bytes(8))
    assert not any(d[68 + 4:]) and d[56:60] == bytes(4)
    return word(d, 40), d[48:52], d[52:56], d[60:64]


def address(mode, own="0.0.0.0", mask="0.0.0.0", router="0.0.0.0", port=0):
    return bytes.fromhex("011c0f1000000000") + struct.pack(">HH", port, mode) + ip(own) + ip(mask) + ip("9.9.9.9") + ip(router) + bytes((0, 2)) + bytes(6)


def test_address(unit):
    home = (1, ip(HOME), ip("255.255.255.0"), ip("198.51.100.1"))         # as the stand-in of DHCP says it (others.c)
    assert address_record(unit) == home
    sent = tell(unit, 0x13, address(2, "198.18.2.3", "255.255.0.0", "198.18.0.1"))
    fixed = (3, ip("198.18.2.3"), ip("255.255.0.0"), ip("198.18.0.1"))
    assert records(sent, 0x11)[0][40:42] == b"\0\3" and records(sent, 0x11)[0][48:52] == fixed[1] and address_record(unit) == fixed, "in force at once"
    for own, mask, router in (("0.1.2.3", "255.0.0.0", "0.0.0.0"), ("127.0.0.1", "255.0.0.0", "0.0.0.0"), ("224.0.0.1", "255.0.0.0", "0.0.0.0"),
                              ("255.255.255.255", "255.0.0.0", "0.0.0.0"), ("198.18.2.3", "255.0.255.0", "0.0.0.0"), ("198.18.2.3", "0.0.0.0", "0.0.0.0"),
                              ("198.18.2.3", "254.0.0.0", "0.0.0.0"), ("198.18.2.3", "255.255.255.254", "0.0.0.0"), ("198.18.2.3", "255.255.255.255", "0.0.0.0"),
                              ("198.18.0.0", "255.255.0.0", "0.0.0.0"), ("198.18.255.255", "255.255.0.0", "0.0.0.0"), ("198.18.2.3", "255.255.0.0", "198.19.0.1")):
        sent = tell(unit, 0x13, address(2, own, mask, router))
        assert records(sent, 0x11)[0][48:52] == fixed[1] and address_record(unit) == fixed, (own, mask, router)
    good = address(2, "198.18.2.9", "255.255.0.0")
    for cut in range(28):                       # up to the end of the router; what stands behind it says nothing about the address
        tell(unit, 0x13, good[:cut])
        assert address_record(unit) == fixed, cut
    tell(unit, 0x13, address(2, "198.18.2.9", "255.255.0.0", port=1)), tell(unit, 0x13, address(1, "198.18.2.9", "255.255.0.0"))
    assert address_record(unit) == fixed
    for own, mask in (("223.255.255.253", "255.255.255.252"), ("1.0.0.1", "255.0.0.0"), ("198.51.100.10", "255.255.255.0")):
        tell(unit, 0x13, address(2, own, mask))
        assert address_record(unit) == (3, ip(own), ip(mask), bytes(4))
    tell(unit, 0x13, address(0))
    assert address_record(unit) == home


def test_defaults_of_the_switch(unit):
    """OUT switch on 9-16 and 17-24 at the start: 96 kHz in every record, and clear and factory settings go back to it, not to 48 kHz. On 17-24 the
    controller is told a fixed address, can choose another one or "automatic", and clear goes back to the switch. How the address is asked for first, and what happens if somebody has it: test_web.py."""
    def later(ms=6000):
        for _ in range(ms // 50):
            unit.ms += 50
            unit.datagram(5353, b"")
    held, theirs = (3, ip("192.168.11.99"), ip("255.255.255.0"), bytes(4)), (3, ip("198.18.2.3"), ip("255.255.0.0"), bytes(4))
    ours = struct.pack(">II", 1, 44100)
    for order, body in (0x90, struct.pack(">HH", 1, 1)), (0x77, struct.pack(">I", 1)):
        unit.line("switch 1")
        later(1000)
        assert rate_record(unit)[0] == property_of(unit, 0x8020) == 96000 and address_record(unit)[:2] == (1, ip(HOME)) and property_of(unit, 0x8301) == 1000000
        assert "rate=96000" in next(r[5] for p in query(unit, question(chan("01"), 16)) for r in p if r[2] == 16)
        tell(unit, 0x81, ours)
        assert rate_record(unit)[0] == 44100, "the controller wins"
        tell(unit, order, body)
        later(10000)
        assert rate_record(unit)[0] == 96000 and address_record(unit)[:2] == (1, ip(HOME))
    unit.line("switch 2")
    later()
    assert address_record(unit) == held and rate_record(unit)[0] == 96000
    tell(unit, 0x13, address(2, "198.18.2.3", "255.255.0.0"))
    assert address_record(unit) == theirs
    for order, body, want in ((0x90, struct.pack(">HH", 1, 0), theirs), (0x77, struct.pack(">I", 2), theirs), (0x77, struct.pack(">I", 1), held)):
        tell(unit, order, body)
        later(10000)
        assert address_record(unit) == want, body
    tell(unit, 0x13, address(0))
    later()
    assert address_record(unit) == (1, ip(HOME), ip("255.255.255.0"), ip("198.51.100.1")), "automatic is the word of the controller too"
    tell(unit, 0x90, struct.pack(">HH", 1, 1))
    later(10000)
    assert address_record(unit) == held and rate_record(unit)[0] == 96000, "factory settings"


def silent(unit, ms):
    """Nothing is sent and nothing answered for `ms`."""
    end = unit.ms + ms
    while unit.ms < end:
        unit.ms += 50
        assert not unit.datagram(4440, struct.pack(">5H", 0x2809, 10, 1, 0x1002, 0)), "the network part is away"


def restarted(unit):
    unit.ms += 350
    unit.datagram(5353, b"")
    silent(unit, 1500)
    unit.ms += 600
    unit.datagram(5353, b""), unit.datagram(5353, b"")
    assert unit_name(unit)


def clock_byte(unit):
    d = record(unit, 0x21)
    assert word(d, 76) == 0x0214, "a controller offers the choice"
    return d[38]


def test_preferred(unit):
    unit.line("clock 1 1")
    assert clock_byte(unit) == 0
    for body, want in ((struct.pack(">HHB3x", 2, 0, 1), 1), (struct.pack(">HHB3x", 0, 0, 0), 1), (struct.pack(">HHB3x", 1, 0, 0), 1),
                       (struct.pack(">HHB3x", 2, 0, 9), 1), (struct.pack(">HHB3x", 2, 0, 0)[:7], 1), (struct.pack(">HHB3x", 0xa, 0, 0), 0)):
        sent = tell(unit, 0x21, body)
        assert records(sent, 0x20) and clock_byte(unit) == want, body


def everything_set(unit):
    """Sets one of each and returns what to compare."""
    sent_after(unit, 0x1001, b"mine\0"), sent_after(unit, 0x2013, labels(6, (1, "Kick"))), sent_after(unit, 0x1101, latency(1))
    tell(unit, 0x81, struct.pack(">II", 1, 96000)), tell(unit, 0x21, struct.pack(">HHB3x", 2, 0, 1)), tell(unit, 0x13, address(2, "198.18.2.3", "255.0.0.0"))
    now = settings(unit)
    assert now == ("mine", "Kick", 1000000, 96000, 1, 3)
    return now


def settings(unit):
    return unit_name(unit), inputs(unit)[0], property_of(unit, 0x8301), rate_record(unit)[0], clock_byte(unit), address_record(unit)[0]


def test_restart_and_defaults(unit):
    defaults = (NAME, "01", 1000000, 48000, 0, 1)
    before = everything_set(unit)
    for body in (b"", struct.pack(">HH", 0, 0), struct.pack(">HH", 0, 1), struct.pack(">HH", 1, 2), struct.pack(">HH", 1, 0)[:3]):
        tell(unit, 0x90, body)
        assert settings(unit) == before, body
    tell(unit, 0x90, struct.pack(">HH", 1, 0))
    restarted(unit)
    assert settings(unit) == before, "a restart changes no setting"
    tell(unit, 0x90, struct.pack(">HH", 1, 1))
    restarted(unit)
    assert settings(unit) == defaults
    # Clear: the question, then with and without the address. The answer comes before the restart.
    before = everything_set(unit)
    asked = record(unit, 0x77, 0x78, struct.pack(">I", 0))
    assert len(asked) == 40 and asked[28:].hex() == "00000000" "00000003" "00000000" and settings(unit) == before
    for mode in (3, 0x10001, 0xffffffff):
        assert record(unit, 0x77, 0x78, struct.pack(">I", mode))[36:] == bytes(4) and settings(unit) == before
    assert record(unit, 0x77, 0x78, struct.pack(">I", 2))[36:].hex() == "00000002"
    restarted(unit)
    assert settings(unit) == defaults[:5] + (3,)
    everything_set(unit)
    assert record(unit, 0x77, 0x78, struct.pack(">I", 1))[36:].hex() == "00000001"
    restarted(unit)
    assert settings(unit) == defaults


def main():
    unit = Unit(sys.argv[1])
    unit.ms = 10
    unit.datagram(5353, b"")
    for test in (test_input_names, test_unit_name, test_output_names, test_latency, test_rate, test_address, test_preferred, test_restart_and_defaults, test_defaults_of_the_switch):
        test(unit)
        print(f"settings: {test.__name__[5:].replace('_', ' ')} right")
    unit.process.stdin.close()
    return unit.process.wait()


if __name__ == "__main__":
    sys.exit(main())
