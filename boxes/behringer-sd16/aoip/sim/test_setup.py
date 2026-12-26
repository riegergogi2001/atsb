#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""A controller sets the simulated unit up while it is patched, on the bench of the whole system (tb_top.v with SYSTEM, as test_system.py uses
it): name of the unit, labels, latency, preferred leader, a fixed address, 96 kHz and back to 48.

usage: test_setup.py <folder of the bench> <capture of a real leader>

Each setting is read back from the unit and seen where it takes effect: the names in discovery and in what a sender is told, the latency in
the time from a sample to the outputs, the address in every frame, "preferred" in the Syncs and against a real leader that comes while
audio plays. After each of the three rates the audio is judged sample by sample both ways, and in between all 12 outputs are silent. Nobody
asks for 48 V, so no message for the preamps may have it."""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import outputs_played as heard  # noqa: E402
from controller import MS, PATCH, ask, play, record, set_rate, subscription, wait  # noqa: E402
from cosim import Browser, Sim, moved, nb  # noqa: E402
from peers import MASK, RATE, STAGE, Peers  # noqa: E402
from system_checks import check_change, check_end, check_played, check_sent, mail, writes  # noqa: E402
from test_control import dns_records, text, word  # noqa: E402
from test_settings import EVERYTHING, address, labels, latency  # noqa: E402

FAST = 96000
NAME, ADDRESS, ROUTER = 'Stage-Left', bytes([198, 18, 2, 77]), bytes([198, 18, 2, 1])
PREFERRED = 42 + 77                                          # byte of a frame with a Sync


def dotted(ip):
    return '.'.join(map(str, ip))


def run(folder, capture):
    sim = Sim(folder)
    net, web = Peers(sim), Browser(sim)
    syncs, sources = [], []

    def hear(at, f):
        """Notes who the unit says it is: (time, byte "preferred") of each Sync, (time, address) of each IPv4 frame."""
        if f[12:14] == b'\x08\0':
            sources.append((at, f[26:30]))
            if f[36:38] == struct.pack('>H', 319) and f[42 + 32] == 0:
                syncs.append((at, f[PREFERRED]))

    sim.hear.append(hear)
    say = lambda what: print('  %5.1f ms  %s' % (sim.now / MS, what), flush=True)
    wait(sim, 'ask for an address and take it', lambda: net.leased, 15 * MS)
    wait(sim, 'lead the clock', lambda: len(net.clock) >= 2, 50 * MS)
    default = 'SD16-' + net.mac[3:].hex()
    order = subscription([(out, '%02d' % channel, STAGE) for out, channel in PATCH.items()])
    assert ask(sim, net, 0x3010, order)[0] == 1

    # ---- names, latency, preferred: the answer, then what the unit says when it is asked again
    for code, content in ((0x1001, NAME.encode() + b'\0'), (0x2013, labels(6, (1, 'Kick'), (16, 'Talk'))), (0x3001, labels(4, (12, 'AES 4'))), (0x1101, latency(4))):
        assert ask(sim, net, code, content)[0] == 1, hex(code)
    assert ask(sim, net, 0x1002)[1][10:].rstrip(b'\0').decode() == NAME
    a = ask(sim, net, 0x2010, EVERYTHING)[1]
    assert [text(a, word(a, 12 + 6 * k + 4)) for k in range(16)] == ['Kick'] + ['%02d' % c for c in range(2, 16)] + ['Talk']
    a = ask(sim, net, 0x3000, EVERYTHING)[1]
    assert text(a, word(a, 12 + 20 * 11 + 10)) == 'AES 4', a.hex()
    assert record(sim, net, 0x21, struct.pack('>HHB3x', 2, 0, 1))[6] == 1
    say('controller: name %s, labels Kick, Talk and AES 4, latency 4 ms, preferred leader; all read back' % NAME)

    # ---- a fixed address: the unit is there at once, and nowhere else any more
    given = record(sim, net, 0x13, address(2, dotted(ADDRESS), dotted(MASK), dotted(ROUTER)), answer=0x11)
    assert (word(given, 8), given[16:20], given[20:24], given[28:32]) == (3, ADDRESS, MASK, ROUTER), given.hex()
    fixed = sim.now
    moved(ADDRESS)
    net.flow, net.fed = None, []                             # STAGE-A is asked again, from the new address
    net.wants([1, 2, 16])
    kick = 'Kick@%s._netaudio-chan._udp.local' % NAME
    records = lambda: [x for d in net.mdns if d[2] & 0x80 for x in dns_records(d)]
    wait(sim, 'announce its new name at the new address', lambda: {(kick, 33), (NAME + '.local', 1)} <= {(x[1], x[2]) for x in records() if x[4]} and
         any(x[2] == 1 and x[4] and x[5] == ADDRESS for x in records()), 250 * MS)
    assert any(x[1] == '%s._netaudio-arc._udp.local' % default and not x[4] for x in records()), 'the old name is not taken back'
    tied = play(sim, net)
    d = json.loads(nb.get(web, b'/d', 1031)[2])
    assert (d['name'], bytes(d['ip']), bytes(d['mask']), bytes(d['router']), d['latency']) == (NAME, ADDRESS, MASK, ROUTER, 4), d
    say('controller: fixed address %s, announced as %s; outputs %s play from there' % (dotted(ADDRESS), NAME, ', '.join(map(str, PATCH))))
    wait(sim, 'go on', lambda: sim.now > tied + 14 * MS, 20 * MS)

    # ---- a real leader comes while audio plays: ours is preferred, so nothing changes
    came = sim.now
    net.real_leader(capture)
    sim.until(came + 16 * MS)
    net.leader_leaves()
    net.ours = None                                          # we have led all the time: STAGE-A goes on with our Syncs
    led = [at for at, said in net.clock if at > came - 13 * MS]
    assert max(b - a for a, b in zip(led, led[1:])) < 20 * MS and len(led) >= 2, 'the unit gives way although it is preferred'
    say('a real leader for 16 ms: the preferred unit goes on leading')
    sim.until(sim.now + 25 * MS)                             # its frames came 125 times as fast as real ones and fill the queue: no room for an order
    phases = [dict(rate=RATE, fed=net.fed, flow=net.flow, begin=net.fed[0][1], latency=4)]

    # ---- 96 kHz and back. 4 ms are too long for 96 kHz: 2 are left, also afterwards
    changes = []
    for hz in FAST, RATE:
        net.change_rate(hz)
        changes.append(set_rate(sim, net, hz))
        begin = sim.now
        net.wants([1, 2, 16])
        tied = play(sim, net)
        sim.until(tied + 14 * MS)
        phases.append(dict(rate=hz, fed=net.fed, flow=net.flow, begin=begin, latency=2))
        say('controller: %d Hz, the outputs play again' % hz)
    s = json.loads(nb.get(web, b'/s', 1032)[2])
    assert (s['rate'], s['address'], s['preferred'], s['clock'], s['p48']) == (RATE, 2, 1, 3, [0] * 16), s
    sim.end()
    return dict(sim=sim, net=net, fixed=fixed, syncs=syncs, sources=sources, phases=phases, changes=changes, say=say)


def check(folder, r):
    net, say, phases = r['net'], r['say'], r['phases']
    assert [v for t, v in writes(folder, 28)] == [1, 3, 1], 'what the digital outputs say about the rate'
    steps = [check_change(folder, asked, phase['rate']) for asked, phase in zip(r['changes'], phases)]
    digital, said = heard.digital(folder)
    played = heard.analogue(folder) + digital
    ends = [down for down, closed, changed in steps] + [r['sim'].now]
    limits = [changed for down, closed, changed in steps] + [r['sim'].now]
    begin = r['fixed'] + MS
    for phase, end, until in zip(phases, ends, limits):
        least, most, _ = check_sent(net, [p for p in net.audio if begin <= p[0] < until], phase['rate'])
        waited, delay = check_played(net, played, phase, end, phase['latency'] * phase['rate'] // 1000, NAME)
        say('%d Hz, latency %d ms: no sample lost either way; packets leave %d to %d us after their last sample began, a sample is out %.1f samples after its date'
            % (phase['rate'], phase['latency'], least // 1000, most // 1000, delay))
        begin = until
    for changed, phase in zip(limits, phases[1:]):
        for out in range(12):
            assert heard.silent(played[out], changed, phase['fed'][0][1]), 'output %d is not silent while the rate changes' % (out + 1)
    assert all(heard.silent(played[out - 1], 0, r['sim'].now) for out in range(1, 13) if out not in PATCH), 'an output that nobody patched plays'
    for blocks in said:
        rates = [rate for t, rate in blocks if not any(changed - 5 * MS < t < changed + 10 * MS for changed in limits[:2])]
        assert [rate for k, rate in enumerate(rates) if not k or rate != rates[k - 1]] == [RATE, FAST, RATE], rates
    say('all 12 outputs silent from each change of the rate to the first new packet; the digital ones say 48, 96 and 48 kHz')

    last = [preferred for at, preferred in r['syncs'] if at > r['fixed']]
    assert r['syncs'][0][1] == 0 and last and set(last) == {1}, 'the Syncs do not say "preferred"'
    assert {ip for at, ip in r['sources'] if at > r['fixed'] + 2 * MS} == {ADDRESS}, 'a frame from the old address'
    messages = mail(folder)
    assert messages and not any(m[2] for m in messages), '48 V although nobody has asked for it'
    stack = check_end(folder)
    say('every frame from the new address, every Sync "preferred"; 48 V off in all %d messages; stack %d of 1280 bytes' % (len(messages), stack))


def main():
    folder = Path(sys.argv[1])
    result = run(folder, sys.argv[2])
    check(folder, result)
    print('OK setup by a controller: %.0f ms of the simulated unit' % (result['sim'].now / MS))


if __name__ == '__main__':
    main()
