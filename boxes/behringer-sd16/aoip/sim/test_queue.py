#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What reaches the processor: every line of the filter table and its near misses, limits of the queue, time stamps, on both ports.
usage: test_queue.py prepare|check <scene> <folder>

  table, flood, long, orders    port A alone, no cable in B
  tables    the table on both ports at once, with what is different at B; our own frames, which nobody gets, and which count at the other port only
  same      frames that end on both ports from 4 cycles of 100 MHz apart to the same one and 4 the other way
  floods    both ports get questions without a pause: the clock messages of both are kept
  strange   port B alone is flooded, with broadcasts and questions: port A loses nothing
  limits    nobody reads: what fits into half a memory, at both ports
  link      the cable of B comes and goes in the middle of traffic at A; who has how much of the memory
  change    the memory changes hands every 40 us under two busy lines: port A loses nothing, and what is kept of B is whole"""
import random
import sys

from frames import MAC, MAC_B, OTHER, arp, group_mac, ipv4, play, sent_by, udp

PTP, MDNS, ALL, AUDIO = bytes([224, 0, 1, 129]), bytes([224, 0, 0, 251]), bytes([224, 0, 0, 1]), bytes([239, 255, 201, 92])
ROUTER_ALERT = bytes([0x94, 4, 0, 0])
QUERY = bytes([0x11, 100, 0, 0, 0, 0, 0, 0])


def table():
    """(frame, faults, wanted)"""
    text = bytes(range(80))
    yield from ((f, 0, 1) for f in (
        arp(), arp(MAC), udp(4440, text), udp(8700, text), udp(14335, text), udp(14344, text), udp(14592, text), udp(4321, text),
        ipv4(6, text), ipv4(1, text), ipv4(2, QUERY), ipv4(2, QUERY, options=ROUTER_ALERT),
        udp(68, text, dst=b'\xff' * 4, to=b'\xff' * 6), udp(68, text, to=b'\xff' * 6),
        udp(319, text, dst=PTP), udp(320, text, dst=PTP), udp(5353, text, dst=MDNS), udp(320, text, dst=PTP, cut=0x4000),
        ipv4(2, QUERY, dst=ALL, options=ROUTER_ALERT), ipv4(2, QUERY, dst=ALL), ipv4(2, QUERY, dst=PTP), ipv4(2, QUERY, dst=AUDIO, options=ROUTER_ALERT)))
    yield udp(4440, text), 2, 1                              # DV toggles over the last bytes
    yield from ((f, 0, 0) for f in (
        [udp(14336 + i, text) for i in range(8)] + [
            udp(4440, text, to=OTHER), udp(4440, text, to=MAC[:5] + b'\x57'), arp(OTHER), udp(4440, text, to=b'\x01' + MAC[1:]),
            udp(67, text, to=b'\xff' * 6), udp(5353, text, to=b'\xff' * 6), ipv4(1, text, to=b'\xff' * 6),
            udp(321, text, dst=PTP), udp(5353, text, dst=PTP), udp(319, text, dst=bytes([224, 0, 1, 130])), udp(319, text, dst=bytes([224, 0, 0, 129])),
            udp(319, text, dst=MDNS), udp(5353, text, dst=PTP), udp(5353, text, dst=ALL), udp(4321, text, dst=AUDIO), udp(319, text, dst=AUDIO),
            udp(8702, text, dst=bytes([224, 0, 0, 231])), udp(8708, text, dst=bytes([224, 0, 0, 233])), udp(9875, text, dst=bytes([239, 255, 255, 255])),
            ipv4(2, QUERY, dst=MDNS), ipv4(2, QUERY, dst=bytes([224, 0, 0, 22])), ipv4(2, QUERY, dst=bytes([239, 254, 1, 1]), to=b'\x01\x00\x5e\x7e\x01\x01'),
            udp(319, text, dst=PTP, options=ROUTER_ALERT), udp(319, text, dst=PTP, cut=0x2000), udp(4440, text, cut=0x0010), udp(4440, text, options=ROUTER_ALERT),
            ipv4(2, QUERY, cut=0x2000),
            MAC + OTHER + b'\x89\x08' + text, MAC + OTHER + b'\x86\xdd' + text, group_mac(PTP) + OTHER + b'\x88\xf7' + text,
            MAC + OTHER + b'\x81\x00\x00\x05\x08\x00' + udp(4440, text)[14:]]))      # another tag: VLAN
    yield udp(319, text, dst=PTP), 1, 0                      # wrong CRC
    yield udp(4440, text), 1, 0


def alone(name):
    """Port A without a cable in B: rows, and (kept, lost) where some must be lost."""
    r = random.Random(4)
    if name == 'table':
        rows = list(table()) * 2
        r.shuffle(rows)
        at, out = 100, []
        for f, fault, wanted in rows:                        # often without a pause between two frames
            at += r.choice((0, 0, r.randrange(20000)))
            out.append((at, f, fault, wanted))
            at += 8 * (len(f) + 24)
        return out, None
    if name == 'flood':
        # Nobody reads for 2 ms. 100 broadcasts, among them 10 clock messages: 8 of low priority are kept, and the clock always is.
        rows = [(0, udp(320, bytes(52), dst=PTP), 0, 1) if i % 10 == 9 else (0, arp() if i % 3 else udp(5353, bytes(60 + i), dst=MDNS), 0, 1)
                for i in range(100)]
        return rows, (8 + 8, 100 - 16)
    if name == 'orders':
        # Questions to our own address without a pause for 20 ms, and a reader that needs 1 ms for each: of 7 Syncs and 7 Follow_Ups among them
        # none may be lost, although 100 frames come for each that is read.
        clock = [udp(port, bytes(124), dst=PTP) for port in (319, 320)]
        rows = [(0, clock[i % 400 - 398] if i % 400 >= 398 else udp(4440, bytes([i & 255] * 16)), 0, 1) for i in range(2800)]
        return rows, None
    big, tiny = udp(4440, bytes(range(256)) * 6)[:1514], udp(4440, bytes(20))
    # The longest frame is kept (379 words of 1,024), one byte more is not. mDNS finds room, as less than half is then taken. A second long
    # frame does too; 1,032 bytes do not, but 62 do. An ARP question to all does not any more.
    rows = [(0, big, 0, 1), (0, big + b'x', 0, 1), (0, udp(5353, bytes(300), dst=MDNS), 0, 1), (0, big, 0, 1), (0, big[:1032], 0, 1),
            (0, tiny, 0, 1), (0, arp(), 0, 1)]
    return rows, (4, 3)


def at_b(frame):
    """The same for port B."""
    return MAC_B + frame[6:] if frame[:6] == MAC else frame


def table_b(mdns):
    for f, fault, wanted in table():
        if f[:6] == group_mac(MDNS) and f[36:38] == b'\x14\xe9' and wanted:
            wanted = mdns
        if f[:4] == b'\x01\x00\x5e\x7e':                     # IGMP of a group 239.254.x.x
            wanted = 1
        yield at_b(f), fault, wanted
    yield udp(4440, bytes(80)), 0, 0                         # to our address on port A


def own(rows):
    """What is wanted, had it another sender."""
    for f, fault, wanted in rows:
        if wanted and fault == 0:
            yield sent_by(MAC, f), 0, 0
            yield sent_by(MAC_B, f), 0, 0
            yield sent_by(MAC[:5] + b'\x57', f), 0, 1
            yield sent_by(b'\x03' + MAC_B[1:], f), 0, 1
    yield sent_by(MAC, udp(4440, bytes(60))), 1, 0           # damaged: it does not count as ours
    yield sent_by(MAC_B, udp(4440, bytes(60))), 1, 0


def spread(r, rows, at):
    """In any order, often without a pause between two."""
    rows, out = list(rows), []
    r.shuffle(rows)
    for f, fault, wanted in rows:
        at += r.choice((0, 0, r.randrange(20000)))
        out.append((at, f, fault, wanted))
        at += 8 * (len(f) + 24)
    return out


def numbered(i, size, port=4440):
    return udp(port, i.to_bytes(4, 'big') + bytes(size - 4))


def scene(name):
    """Rows of port A and of port B, and what port B has: (time, link, discovery). A row: (time in 10 ns, frame, faults, must be kept). None in place of
    the last: it may be lost."""
    r = random.Random(4)
    if name == 'tables':
        return spread(r, [*table(), *own(table()), (udp(4440, bytes(80), to=MAC_B), 0, 0)], 1000), \
            spread(r, [*table_b(1), *own(table_b(1))], 1000) + spread(r, table_b(0), 3_500_000), [(0, 1, 1), (3_400_000, 1, 0)]
    if name == 'same':
        a, b = [], []
        for i in range(90):                                  # a frame of 100 bytes takes 992 of these units
            size = r.choice((60, 100, 101, 300))
            a.append((2000 + 4000 * i, numbered(i, size), 0, 1))
            b.append((2000 + 4000 * i + 2 * (i % 5 - 2), at_b(numbered(1000 + i, size)), 0, 1))
        return a, b, [(0, 1, 1)]
    clock = [udp(port, bytes(124), dst=PTP) for port in (319, 320)]
    if name == 'floods':
        rows = [(1000, clock[i % 800 - 798] if i % 800 >= 798 else numbered(i, 16), 0, 1 if i % 800 >= 798 else None) for i in range(2800)]
        return rows, [(at, at_b(f), fault, must) for at, f, fault, must in rows], [(0, 1, 1)]
    if name == 'strange':
        b = [(1000, clock[i % 700 - 698] if i % 700 >= 698 else at_b(numbered(i, 16)) if i % 2 else arp(), 0, 1 if i % 700 >= 698 else None) for i in range(2800)]
        return [(1000 + 200_000 * i, numbered(i, r.choice((60, 300, 1400))) if i % 3 else clock[i % 2], 0, 1) for i in range(10)], b, [(0, 1, 1)]
    if name == 'limits':
        # At A the longest discovery packet, 379 words, fits an empty half; no broadcast after it. Questions up to 448 words, 16 each; then clock messages only, 42
        # each, up to 512. At B 8 places for broadcasts, 12 for questions, all 16 for clock messages.
        a = [(udp(5353, bytes(1472), dst=MDNS), 1), (arp(), 0)] + [(numbered(i, 20), int(i < 4)) for i in range(6)] + [(clock[0], 1), (clock[1], 0)]
        b = [(arp(), int(i < 8)) for i in range(10)] + [(at_b(numbered(i, 20)), int(i < 4)) for i in range(6)] + [(udp(319, bytes(40), dst=PTP), int(i < 4)) for i in range(6)]
        return [(1000, f, 0, must) for f, must in a], [(1000, f, 0, must) for f, must in b], [(0, 1, 1)]
    if name == 'change':
        # Two busy ports, while the cable of B comes and goes every 40 us and the memory with it (LINKW = 8, 16 us).
        rows = lambda must, sizes: spread(r, [(numbered(i, r.choice(sizes)), 0, must) for i in range(200)], 1000)
        return rows(1, (20, 40, 100, 600)), [(at, at_b(f), fault, must) for at, f, fault, must in rows(None, (20, 100, 300))], \
            [(1000 + 4000 * i + r.randrange(1000), 1 - i % 2, 1) for i in range(700)]
    # link: B speaks all the time. Its cable comes at 1 ms, goes for 0.3 ms (nothing changes), then for good at 4.5 ms; 1.02 ms later (LINKW = 14) A has
    # everything again. A burst of three of the longest shows what A has: the reader is at the first, and the third needs the second half.
    big = lambda i: numbered(i, 1472)
    a = [(at, numbered(at, r.choice((20, 100, 400))), 0, 1) for at in range(2000, 540_000, 50_000) if not 240_000 < at < 330_000]
    a += [(250_000, big(1), 0, 1), (250_000, big(2), 0, 1), (250_000, big(3), 0, 0)] + [(580_000, big(i), 0, 1) for i in (4, 5, 6)]
    b = [(at, at_b(numbered(at, r.choice((20, 100)))), 0, 0 if at < 100_000 else 1 if 160_000 < at < 450_000 else None)
         for at in range(3000, 560_000, 52_000) if not 240_000 < at < 330_000]
    return sorted(a, key=lambda row: row[0]), b, [(100_000, 1, 1), (200_000, 0, 1), (230_000, 1, 1), (450_000, 0, 1)]


def stamps(rows, got, sfd, may_miss):
    """The frames kept are those that were wanted, in order. Returns how late the time stamp of each is, ns."""
    late, k = [], 0
    for g in got:                                            # in order, each one a frame that was wanted
        frame = bytes.fromhex(g[3])
        assert len(frame) == int(g[2])
        while rows[k][1] != frame or rows[k][2] == 1 or rows[k][3] == 0:
            assert may_miss or not rows[k][3], f'frame {k} should have been kept: {rows[k][1].hex()}'
            k += 1
        late.append((int(g[0]) - sfd[k][0]) * 62500 / 3 + int(g[1]) * 62.5 - sfd[k][1])
        k += 1
    assert may_miss or not any(r[3] for r in rows[k:]), 'a wanted frame at the end is missing'
    assert max(late) - min(late) <= 135, late                # one cycle of 16 MHz, and one because the 48 kHz have steps of a cycle
    return late


def read(d, port):
    """Frames, instants of the start delimiters, counters {kept, damaged, lost, from our other port}."""
    got = [l.split() for l in open(f'{d}/queue{port}.txt')]
    return got, [tuple(map(int, l.split())) for l in open(f'{d}/sfd{port}.txt')], list(map(int, got.pop()[1:]))


def check_alone(name, d, rows, count):
    got, sfd, (*end, twins) = read(d, '')
    assert len(sfd) == len(rows) and not twins
    if name == 'orders':
        kept = [bytes.fromhex(g[3])[36:38] for g in got]
        clock, others = sum(p in (b'\x01\x3f', b'\x01\x40') for p in kept), sum(p == b'\x11\x58' for p in kept)
        assert clock == 14 and 12 <= others <= 40 and end == [len(got), 0, len(rows) - len(got)], (clock, others, end)
        print(f'OK orders: all {clock} clock messages kept, {others} of {len(rows) - clock} questions')
        return
    late = stamps(rows, got, sfd, count)
    if count:
        assert (end[0], end[2]) == count, end
        assert len(got) == count[0]
        if name == 'flood':
            assert sum(bytes.fromhex(g[3])[36:38] == b'\x01\x40' for g in got) == 8, 'clock messages'
            assert sum(bytes.fromhex(g[3])[36:38] != b'\x01\x40' for g in got) == 8, 'low priority'
    else:
        assert end == [sum(r[3] for r in rows), sum(r[2] & 1 for r in rows), 0], end
    print(f'OK {name}: {len(got)} of {len(rows)} frames kept, time stamp {min(late):.0f} to {max(late):.0f} ns after the delimiter')


def check_both(name, d, both):
    said = []
    for port, rows, other in ('', both[0], MAC_B), ('_b', both[1], MAC):
        got, sfd, (good, bad, lost, twins) = read(d, port)
        assert len(sfd) == len(rows) and good == len(got) and bad == sum(r[2] & 1 for r in rows), (good, bad)
        late = stamps(rows, got, sfd, False)
        assert twins == sum(r[1][6:12] == other and r[2] == 0 for r in rows), twins
        maybe = sum(r[3] is None for r in rows)
        kept = len(got) - sum(r[3] == 1 for r in rows)       # of those that may be lost
        if name not in ('link', 'change'):                   # there B loses what comes while it has no memory
            assert lost == maybe - kept + (sum(r[3] == 0 for r in rows) if name == 'limits' else 0), (lost, maybe, kept)
        assert not maybe or kept >= 12 or name == 'link', kept
        said.append(f'port {port[1:].upper() or "A"} {len(got)} of {len(rows)} frames kept, {twins} of our other port, time stamp {min(late):.0f} to {max(late):.0f} ns after the delimiter')
    changes = int(open(d + '/vvp.log').read().split('changes of the memory: ')[1].split()[0])
    assert changes == {'link': 2}.get(name, changes) and (name != 'change' or changes > 100), changes
    print(f'OK {name}: ' + '; '.join(said) + f'; the memory changed hands {changes} times')


def main():
    what, name, d = sys.argv[1:]
    one = name in ('table', 'flood', 'long', 'orders')
    if one:
        rows, count = alone(name)
        both, links = (rows, []), []
    else:
        *both, links = scene(name)
    if what == 'prepare':
        play(d + '/frames.hex', [r[:3] for r in both[0]])
        play(d + '/frames_b.hex', [r[:3] for r in both[1]])
        open(d + '/links.txt', 'w').writelines('%d %d %d\n' % l for l in links)
    elif one:
        check_alone(name, d, rows, count)
    else:
        check_both(name, d, both)


if __name__ == '__main__':
    main()
