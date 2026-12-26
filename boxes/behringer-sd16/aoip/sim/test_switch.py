#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The OUT switch at power-up, on the simulated unit with its firmware (tb_top.v with SYSTEM, as test_system.py uses it).

usage: test_switch.py <scene> <folder of the bench>

first    1-8: an address by DHCP, 48 kHz
second   9-16: an address by DHCP, 96 kHz; outputs patched by a controller play with the 1 ms that is the default
fixed    17-24, nobody has the fixed address: three questions, then it is taken and announced, the page answers there, no word to a DHCP
         server; 96 kHz
taken    17-24, another unit answers for that address: it is not taken, a DHCP server gives another one, and the page says why; 96 kHz

In each: the rate is right before the audio opens for the first time, and discovery and the records say it from the first packet on. No multicast
flow exists by itself; a controller makes two of 8 inputs, all of their samples leave, and it ends them. Gain and 48 V work, 48 V only after the
confirmed request. Meanwhile somebody turns the switch to another position: nothing changes."""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import outputs_played as heard  # noqa: E402
from controller import MS, PATCH, ask, look_for, play, put, record, subscription, wait  # noqa: E402
from cosim import Browser, Sim, moved, nb  # noqa: E402
from peers import STAGE, Peers  # noqa: E402
from system_checks import check_end, check_group, check_played, mail, writes  # noqa: E402
from test_control import dns_records, make_flow  # noqa: E402

FIXED, OTHER = bytes([192, 168, 11, 99]), bytes.fromhex('0a0000000077')
NOBODY = bytes(4)
# Scene: position at power-up, the one that it is turned to, rate, how the address is found (fw/web_state.h).
SCENES = {'first': (0, 2, 48000, 1), 'second': (1, 0, 96000, 1), 'fixed': (2, 0, 96000, 3), 'taken': (2, 1, 96000, 5)}
TURNED = 80                                                  # ms: the page has been read, everything else comes after it
FLOWS = {8: range(1, 9), 7: range(9, 17)}                    # number of each multicast flow: its inputs


def find_address(sim, net, scene):
    """The way to the address, frame by frame."""
    asked = []

    def hear(at, f):
        """Notes the ARP frames of the unit: (time, its own address in it, the address asked for); in `taken` the other unit answers."""
        if f[12:14] != b'\x08\x06' or f[20:22] != b'\0\1':
            return
        nb.US = net.mac = f[6:12]
        asked.append((at, f[28:32], f[38:42]))
        if scene == 'taken' and f[38:42] == FIXED:
            sim.send(nb.arp(2, OTHER, FIXED, f[6:12], NOBODY, mac=f[6:12]))

    sim.hear.append(hear)
    if scene == 'fixed':
        wait(sim, 'take the fixed address', lambda: any(own == FIXED for at, own, to in asked), 25 * MS)
        assert [a[1:] for a in asked] == [(NOBODY, FIXED)] * 3 + [(FIXED, FIXED)], asked
        assert asked[3][0] - asked[2][0] > 3 * MS, 'taken before the answer to the last question could come'
        moved(FIXED)
    else:
        wait(sim, 'take the address of the DHCP server', lambda: net.leased, 25 * MS)
        assert [a[2] for a in asked if a[0] < net.leased] == ([FIXED] if scene == 'taken' else []) and not any(own == FIXED for at, own, to in asked), asked


def records(net):
    """What the unit has said in discovery so far."""
    return [x for d in net.mdns if d[2] & 0x80 for x in dns_records(d)]


def check_rate(folder, net, rate):
    """No audio before the rate is the right one, and no word of another one."""
    events = [line.split() for line in open(folder / 'events.txt')]
    assert {int(e[2]) for e in events if int(e[3])} == {rate}, 'the audio was open at another rate'
    assert events[-1][4].lower() == ('c1' if rate > 48000 else 'c0'), 'speed of the DAC'
    aes, opened = writes(folder, 28), next(t for t, v in writes(folder, 0) if v)
    assert [v for t, v in aes] == ([1, 3] if rate > 48000 else [1]) and aes[-1][0] < opened, 'what the digital outputs say'
    said = [t for x in records(net) if x[2] == 16 for t in x[5] if t.startswith('rate=')]
    assert len(said) >= 16 and set(said) == {'rate=%d' % rate}, said
    told = [d[36:44] for port, d in net.records if port == 8702 and d[26:28] == b'\0\x80']
    assert told and set(told) == {struct.pack('>II', rate, rate)}, told


def main():
    scene, folder = sys.argv[1], Path(sys.argv[2])
    position, turned, rate, given = SCENES[scene]
    sim = Sim(folder, switch=position, turned=(turned, TURNED))
    net = Peers(sim)
    net.rate = net.says = rate                               # STAGE-A works at that rate already
    find_address(sim, net, scene)
    web = Browser(sim)
    state = lambda port: tuple(json.loads(nb.get(web, path, port + k)[2]) for k, path in enumerate((b'/s', b'/d')))
    want = given, 0, rate, position, 1
    shown = lambda s, d: (s['address'], s['locked'], s['rate'], d['switch'], d['latency'])
    s, d = state(1025)
    assert shown(s, d) == want and bytes(d['ip']) == nb.IP_US and s['p48'] == [0] * 16, (s, d)
    assert sim.now < TURNED * MS, 'the page was read too late to tell'
    order = sim.now
    code, s = put(web, b'PUT /48v/1/on?confirm=yes', 1027)
    assert code == 200 and s['p48'] == [1] + [0] * 15, (code, s)

    if scene == 'second':
        assert ask(sim, net, 0x3010, subscription([(out, '%02d' % channel, STAGE) for out, channel in PATCH.items()]))[0] == 1
        sim.until(play(sim, net) + 14 * MS)
        played = sim.now
    wait(sim, 'announce all its inputs', lambda: len({x[1] for x in records(net) if x[2] == 33 and '-chan.' in x[1]}) == 16 and net.clock, 200 * MS)

    record(sim, net, 0x81, bytes(8))                         # the record of the rate, asked for without an order

    # ---- two multicast flows, which only a controller makes
    bundles = lambda: {x[1]: x[5] for x in records(net) if x[2] == 16 and '-bund.' in x[1] and x[4]}
    assert not net.bundle and not bundles() and not any(v & 15 for t, v in writes(folder, 8)), 'a flow that nobody has asked for'
    e = json.loads(nb.get(web, b'/e', 1028)[2])
    assert e['slots'] == [0] * 8, e
    for number, inputs in FLOWS.items():
        result, a = ask(sim, net, 0x2201, make_flow(number, inputs))
        assert (result, a[10:]) == (1, struct.pack('>HHH', 1, 0, number)), a.hex()
    look_for(sim, *('%d@SD16-%s._netaudio-bund._udp.local' % (number, net.mac[3:].hex()) for number in FLOWS))
    wait(sim, 'say its multicast flows in discovery', lambda: len(bundles()) == 2, 100 * MS)
    both = sim.now
    wait(sim, 'send both multicast flows', lambda: len([1 for p in net.bundle if p[0] > both]) >= 80, 40 * MS)
    for number in FLOWS:
        assert ask(sim, net, 0x2202, struct.pack('>HHH', 1, 0, number))[0] == 1
    ended = sim.now
    wait(sim, 'take the records back', lambda: len({x[1] for x in records(net) if x[2] == 33 and '-bund.' in x[1] and not x[4]}) == 2, 100 * MS)

    s, d = state(1030)
    assert sim.now > (TURNED + 1) * MS and shown(s, d) == want and bytes(d['ip']) == nb.IP_US and s['p48'] == [1] + [0] * 15, (s, d)
    sim.end()

    # ---- what came of it
    check_rate(folder, net, rate)
    for name, texts in bundles().items():
        number = int(name[0])
        group = bytes(int(x) for x in next(t for t in texts if t.startswith('a.0='))[4:].split('.'))
        packets = [p for p in net.bundle if p[2][30:34] == group]
        assert len(packets) >= 40 and group[:2] == b'\xef\xff', (name, len(packets))
        check_group(packets, rate, FLOWS[number], net.clock[0])
    assert max(p[0] for p in net.bundle) < ended + MS, 'a multicast flow is sent after its end'
    if scene == 'second':
        digital, _ = heard.digital(folder)
        phase = dict(rate=rate, fed=net.fed, flow=net.flow, begin=0)
        waited, delay = check_played(net, heard.analogue(folder) + digital, phase, played, rate // 1000, 'SD16-' + net.mac[3:].hex())
        print('  outputs %s: every sample, %.1f after its date' % (', '.join(map(str, PATCH)), delay))
    messages = mail(folder)
    assert messages[0][2] == [] and messages[-1][2] == [1] and all(m[0] > order for m in messages if m[2]), messages
    check_end(folder)
    assert scene != 'fixed' or net.xid is None, 'a word to the DHCP server'
    print('OK OUT switch, %s: address %s, %d Hz from the start, two multicast flows of 8 inputs made, used (%d packets) and ended; preamps free; turned at %d ms: nothing changes'
          % (scene, '.'.join(map(str, d['ip'])), rate, len(net.bundle), TURNED))


if __name__ == '__main__':
    main()
