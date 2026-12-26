#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The whole system, simulated: the gateware with the firmware itself on its processor (tb_top.v with SYSTEM), and around it a
network that answers while the simulation runs: a DHCP server, a controller with a browser, the unit STAGE-A, at the end a real clock
leader. The waits of the firmware are shortened (sim/system.mk.txt); nothing else is other than in the unit.

usage: test_system.py <folder of the bench> <capture of a real leader>

What it shows, in this order: 48 V off at the start; an address; the unit leads the clock; it is found and says what fw/version.h
says; a flow of its inputs is asked for and its audio leaves with the right dates; a subscription is made, the unit finds the
sender, asks it, and the samples reach the DAC and the digital outputs, in time; gain and 48 V through the web requests, the input silent
around the 48 V; the controller asks for 96 kHz while outputs play and the 48 V is on: silence through the change, no packet of the old
rate behind it, then audio both ways at the new one, and the message for the preamps as it was; the controller makes a multicast flow, which discovery
says and which leaves beside the other one; with a better leader on the network the unit gives way, and without a lock nothing is sent and the outputs
are silent; the leader goes, the unit leads again and the multicast flow goes on in the new time, until the controller ends it. Also: how long the
turns of the main loop are, and how much stack is used."""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import version  # noqa: E402
from box import INPUTS, NAME, OUTPUTS  # noqa: E402
from cosim import AT_PINS, Browser, Sim, nb  # noqa: E402
import outputs_played as heard  # noqa: E402
from controller import MS, PATCH, ask, look_for, play, put, record, set_rate, subscription, wait  # noqa: E402
from peers import HOST_PORT, MASK, MDNS_GROUP, RATE, STAGE, WAITS, Peers, dns_name, group_mac  # noqa: E402
from system_checks import check_change, check_end, check_group, check_played, check_sent, mail, writes  # noqa: E402
from test_control import delays_in, dns_records, make_flow  # noqa: E402

FAST = 96000                                                 # the rate that the controller asks for
BUNDLE = 8                                                   # number of the multicast flow, chosen by the controller
BUNDLED = {16: [*range(9, 17)], 8: [1, 3, 4, 5, 6, 7, 8, 8]}[INPUTS]        # its inputs. Not all of those that STAGE-A gets, or that flow would end for it
ALL = INPUTS + 4                                             # packets of an announcement


def run(folder, capture):
    V, build = version.version(), version.build_text(folder / 'build.h')
    sim = Sim(folder)
    net, web = Peers(sim), Browser(sim)
    said = []

    def say(text):
        said.append(text)
        print('  %5.1f ms  %s' % (sim.now / MS, text), flush=True)

    # ---- start, address, clock
    wait(sim, 'ask for an address and take it', lambda: net.leased, 15 * MS)
    name = NAME + '-' + net.mac[3:].hex()
    assert net.mac[:3] == bytes.fromhex('02533d'), 'the address of this firmware'
    say('address %s, with mask and router, taken by %s' % ('.'.join(map(str, nb.IP_US)), net.mac.hex(':')))
    assert not net.clock and not net.audio, 'a Sync or audio before the unit has listened'
    led = wait(sim, 'lead the clock', lambda: len(net.clock) >= 2, 50 * MS)
    assert 10 ** 9 <= net.clock[0][1] < 10 ** 9 + 50 * MS, 'our own time begins at second 1'
    say('leads the clock: Sync and Follow_Up every %.1f ms' % ((net.clock[1][0] - net.clock[0][0]) / MS))

    # ---- whoever needs no browser asks at once: a receiver, a controller that patches, a follower, a controller that looks
    net.wants([1, 2, INPUTS])
    order = subscription([(out, '%02d' % channel, STAGE) for out, channel in PATCH.items()])
    sim.send(nb.udp(HOST_PORT, 4440, struct.pack('>5H', 0x2809, 10 + len(order), 0x77, 0x3010, 0) + order))
    delay = net.delay_request(7)

    # ---- the browser: gain, with the state that comes back, then 48 V. That nothing but the whole confirmed request switches it on:
    # make test-web. Every frame costs the processor a millisecond or two, so each request is a long time here.
    code, s = put(web, b'PUT /gain/3/5', 1031)
    assert code == 200 and (s['firmware'], s['label']) == (build, V['LABEL']), (code, s)
    assert s['p48'] == [0] * INPUTS and s['gain'] == [0, 0, 5] + [0] * (INPUTS - 3) and (s['clock'], s['locked'], s['rate']) == (3, 0, RATE), s
    asked_48 = sim.now
    code, s = put(web, b'PUT /48v/1/on?confirm=yes', 1033)
    assert code == 200 and s['p48'] == [1] + [0] * (INPUTS - 1), (code, s)
    switched = sim.now
    say('web: state "%s" %s, 48 V off; gain of input 3 set, then 48 V of input 1 switched on' % (V['LABEL'], build))
    d = json.loads(nb.get(web, b'/d', 1034)[2])
    assert (d['label'], d['version'], d['built'], d['commit']) == (V['LABEL'], V['VERSION']) + version.stamp(folder / 'build.h'), d
    assert (d['name'], bytes(d['mac']), bytes(d['ip']), bytes(d['mask']), bytes(d['router']), bytes(d['leader'])) == (name, net.mac, nb.IP_US, MASK, nb.IP_HOST, net.mac), d
    assert all(d['from'][out - 1] == '%02d@%s' % (channel, STAGE) for out, channel in PATCH.items()) and d['latency'] == 1, d

    # ---- the controller looks at the unit
    result, a = ask(sim, net, 0x1003)
    text = lambda at: a[at:a.index(0, at)].decode()
    assert result == 1 and [text(struct.unpack('>H', a[10 + k:12 + k])[0]) for k in (6, 20, 22)] == [V['MODEL'], name, name]
    product = record(sim, net, 0xc1)
    assert product[:16] == V['MAKER'].encode().ljust(8, b'\0') + V['MODEL'].encode().ljust(8, b'\0') and product[16:24] == net.mac[:3] + b'\xff\xfe' + net.mac[3:]
    assert product[0x12c:0x130] == struct.pack('>BBH', int(V['MAJOR']), int(V['MINOR']), int(V['PATCH'])) and product[0x130:].rstrip(b'\0').decode() == build
    say('controller: name %s, product %s %s, version %s' % (name, V['MAKER'], V['MODEL'], build))

    # ---- the announcement after the start costs the processor 60 ms, and everything else waits its turn meanwhile
    told = lambda: len([d for d in net.mdns if d[2] & 0x80])
    wait(sim, 'announce all its services', lambda: told() >= ALL, 150 * MS)
    chan = '01@%s._netaudio-chan._udp.local' % name
    sim.send(nb.udp(5353, 5353, struct.pack('>6H', 0, 0, 1, 0, 0, 0) + dns_name(chan) + struct.pack('>HH', 33, 1), dst=MDNS_GROUP, mac=group_mac(MDNS_GROUP)))
    wait(sim, 'answer a question for one of its channels', lambda: told() >= ALL + 1, 30 * MS)

    # ---- until the controller sees the outputs play, they have opened and the 48 V is switched
    tied = play(sim, net)
    say('controller: outputs %s play from a unicast flow' % ', '.join(map(str, PATCH)))
    wait(sim, 'go on', lambda: sim.now > max(switched + 16 * MS, tied + 14 * MS), 40 * MS)
    slow = dict(rate=RATE, fed=net.fed, flow=net.flow, begin=0)

    # ---- 96 kHz, while they play and with the 48 V on. STAGE-A goes over too, and wants its channels again
    net.change_rate(FAST)
    announced = told()                                       # before the order: the announcement may begin before the record that answers it
    asked = set_rate(sim, net, FAST)
    answered = sim.now
    net.wants([1, 2, INPUTS])
    tied = play(sim, net)
    code, s = put(web, b'PUT /identify', 1041)
    assert code == 200 and (s['rate'], s['p48'], s['preferred'], s['address'], s['clock']) == (FAST, [1] + [0] * (INPUTS - 1), 0, 1, 3), s
    say('controller: %d Hz after %.1f ms, the outputs play again; web: %d Hz, 48 V still on' % (FAST, (answered - asked) / MS, s['rate']))
    wait(sim, 'go on', lambda: sim.now > tied + 14 * MS, 20 * MS)
    fast = dict(rate=FAST, fed=net.fed, flow=net.flow, begin=answered)

    wait(sim, 'announce everything again', lambda: told() >= announced + ALL, 200 * MS)

    # ---- the controller makes a multicast flow beside the one to STAGE-A
    made = sim.now
    result, a = ask(sim, net, 0x2201, make_flow(BUNDLE, BUNDLED))
    assert (result, a[10:]) == (1, struct.pack('>HHH', 1, 0, BUNDLE)), a.hex()
    wait(sim, 'send the multicast flow', lambda: len(net.bundle) >= 40, 20 * MS)
    seen = len(net.mdns)
    names = '%d@%s._netaudio-bund._udp.local' % (BUNDLE, name), '%02d@%s._netaudio-chan._udp.local' % (BUNDLED[0], name)
    look_for(sim, *names)
    texts = lambda: {x[1]: x[5] for d in net.mdns[seen:] if d[2] & 0x80 for x in dns_records(d) if x[2] == 16 and x[4]}
    wait(sim, 'answer the questions about its multicast flow', lambda: set(names) <= set(texts()), 60 * MS)
    bundle = dict(made=made, record=texts()[names[0]], channel=texts()[names[1]], name=names[0])
    say('controller: multicast flow %d made, discovery says %s' % (BUNDLE, next(t for t in bundle['record'] if t.startswith('a.0='))))

    # ---- a real leader comes
    quiet_at = sim.now
    leader = net.real_leader(capture)
    wait(sim, 'go on', lambda: sim.now > quiet_at + 15 * MS, 16 * MS)

    # ---- and leaves again: the unit leads, and the multicast flow goes on without a word of anybody. Then its end
    quiet_end = sim.now
    net.leader_leaves()
    wait(sim, 'send the multicast flow again', lambda: len([1 for p in net.bundle if p[0] > quiet_end]) >= 40 and net.clock[-1][0] > quiet_end, 60 * MS)
    assert ask(sim, net, 0x2202, struct.pack('>HHH', 1, 0, BUNDLE))[0] == 1
    ended = sim.now
    wait(sim, 'take the record of the multicast flow back',
         lambda: any(x[1] == names[0] and x[2] == 33 and not x[4] for d in net.mdns if d[2] & 0x80 for x in dns_records(d)), 60 * MS)
    bundle.update(ended=ended)
    sim.end()
    return dict(sim=sim, net=net, name=name, led=led, delay_at=sim.arrived[delay], chan=chan, asked_48=asked_48, quiet_at=quiet_at, quiet_end=quiet_end, leader=leader, bundle=bundle, say=say,
                asked=asked, slow=slow, fast=fast)


def check_bundle(r):
    """The multicast flow: to the group that discovery says, its inputs without a hole and in time, no packet while the clock is not
    locked, then again in the time of the new Syncs, and none after its end."""
    net, b, rate = r['net'], r['bundle'], FAST
    group = bytes(int(x) for x in next(t for t in b['record'] if t.startswith('a.0='))[4:].split('.'))
    assert group[:2] == b'\xef\xff' and {'p.0=4321', 'id=%d' % BUNDLE, 'nchan=8', 'fpp=16', 'rate=%d' % rate} <= set(b['record']), b['record']
    assert 'b.%d=1' % BUNDLE in b['channel'], b['channel']
    assert {(h[:6], h[22], h[30:34]) for at, p, h in net.bundle} == {(group_mac(group), 32, group)}
    parts = [p for p in net.bundle if p[0] < r['quiet_end']], [p for p in net.bundle if p[0] >= r['quiet_end']]
    assert parts[0][-1][0] < r['quiet_at'] + 6 * MS, 'the multicast flow is sent without a locked clock'
    assert parts[1][-1][0] < b['ended'] + MS, 'the multicast flow is sent after its end'
    check_group(parts[0], rate, BUNDLED)
    check_group(parts[1], rate, BUNDLED, next(c for c in net.clock if c[0] > r['quiet_end']))
    r['say']('multicast: %d packets of 8 channels to %s, none without a locked clock, %d after the unit leads again, in its new time, none after the end'
             % (len(parts[0]), '.'.join(map(str, group)), len(parts[1])))


def check(folder, r):
    sim, net, say = r['sim'], r['net'], r['say']
    V = version.version()

    # ---- clock: the times in the Follow_Ups run as the wire does; a Delay_Req is stamped when it came
    ours = [c for c in net.clock if c[0] < r['quiet_at']]
    # Two stamps, each within the 75 ns that make test-top allows one. At the change of the rate the time moves by half a sample at most.
    drift = []
    for part in ([c for c in ours if c[0] < r['asked']], [c for c in ours if c[0] > r['asked'] + 10 * MS]):
        drift += [abs((said - part[0][1]) - (left - part[0][0])) for left, said in part]
    moved = (ours[-1][1] - ours[0][1]) - (ours[-1][0] - ours[0][0])
    assert len(ours) >= 8 and max(drift) <= 150 and abs(moved) <= 10 ** 9 // FAST // 2 + 150, (drift, moved)
    assert not [left for left, said in net.clock if r['quiet_at'] + 8 * MS < left < r['quiet_end']], 'a Sync of ours although a better clock leads'
    late = [said - net.time_then(r['delay_at'] + AT_PINS) for number, said in net.delays if number == b'\0\x07']
    assert len(late) == 1 and abs(late[0]) <= 200, late
    say('clock: %d Syncs, their times within %d ns of the wire, %+d ns by the change of the rate; a Delay_Req stamped %+d ns off' % (len(ours), max(drift), moved, late[0]))

    # ---- discovery
    found = [x for d in net.mdns if d[2] & 0x80 for x in dns_records(d)]
    services = {x[1]: x[5] for x in found if x[2] == 33}
    want = {'%s._netaudio-%s._udp.local' % (r['name'], s) for s in ('arc', 'cmc')} | {'%02d@%s._netaudio-chan._udp.local' % (c, r['name']) for c in range(1, INPUTS + 1)} | {r['bundle']['name']}
    assert set(services) == want and services[r['chan']] == (4455, r['name'] + '.local'), sorted(services)
    assert {x[5] for x in found if x[2] == 1} == {nb.IP_US}, 'the address in discovery'
    arc = dict(t.split('=', 1) for x in found if x[2] == 16 and '-arc.' in x[1] for t in x[5])
    assert (arc['mf'], arc['router_info']) == (V['MAKER'], V['MODEL']), arc
    assert len([d for d in net.mdns if d[2] & 0x80]) >= ALL + 1, 'the announcement and the answer to the question'
    assert (0x16, bytes([224, 0, 1, 129])) in net.groups, 'no report for the group of the clock'
    assert any(port == 8708 for port, d in net.records), 'no heartbeat'
    say('discovery: arc, cmc and %d channels announced, a question answered; heartbeat and the group of the clock reported' % INPUTS)

    # ---- our inputs to STAGE-A: the samples of the converters without a hole, dated by the clock that we lead, before and after the change
    assert [v for t, v in writes(folder, 28)] == [1, 3], 'what the digital outputs say about the rate'
    down, closes, changes = check_change(folder, r['asked'], RATE)
    ends = next(t for t, v in writes(folder, 0) if not v and t > r['quiet_at'])
    assert [struct.unpack('>H', d[8:10])[0] for s, d in net.answers if s == 4455] == [1, 1], 'a flow was refused'
    silent = 0
    for rate, packets in ((RATE, [p for p in net.audio if p[0] < changes]), (FAST, [p for p in net.audio if changes <= p[0] < r['quiet_end']])):
        least, most, dumb = check_sent(net, packets, rate, r['asked_48'] if rate == RATE else None)
        silent += dumb
        say('transmit at %d Hz: %d packets of 3 channels to STAGE-A, no sample lost, each %d to %d us after its last sample began by our own clock'
            % (rate, len(packets), least // 1000, most // 1000))
    closed = max(p[0] for p in net.audio if p[0] < r['quiet_end'])
    assert closed < r['quiet_at'] + 6 * MS, 'audio is sent without a locked clock'
    assert not [at for at, p, target in net.audio if closes + MS < at < changes], 'audio is sent while the rate changes'

    check_bundle(r)

    # ---- STAGE-A to our outputs, analogue and digital
    digital, said = heard.digital(folder)
    played = heard.analogue(folder) + digital
    assert all(heard.silent(played[out - 1], 0, sim.now) for out in range(1, OUTPUTS + 1) if out not in PATCH), 'an output that nobody patched plays'
    assert net.alive >= 1, 'no sign of life to the sender'
    assert net.stopped >= 1, 'the flow of the old rate was not ended'
    for phase, end in ((r['slow'], down), (r['fast'], ends)):
        rate, flow, latency = phase['rate'], phase['flow'], phase['rate'] // 1000          # 1 ms
        waited, delay = check_played(net, played, phase, end, latency, r['name'])
        say('receive at %d Hz: channels 1 and 2 in one flow of %d samples a packet, %d packets came; outputs %s silent for %.1f ms, then every sample, %.1f after its date, %d of '
            'them the latency' % (rate, flow['samples'], len(phase['fed']), ', '.join(map(str, PATCH)), waited, delay, latency))
        # What the heartbeat says of that flow: the packet has come that long after its first sample, by the clock of STAGE-A, which follows us.
        n = flow['samples']
        least, most = n + WAITS[0] * rate // 10 ** 9, n + 2 + (WAITS[1] + 80 * (75 + 3 * n * len(flow['channels'])) + 1000) * rate // 10 ** 9
        beats = [flows for hz, flows in (delays_in(d) for port, d in net.records if port == 8708) if hz == rate]
        # Late ones are counted since the start, and the change of the rate brings some: none more than in the heartbeat before.
        good = [flows for last, flows in zip(beats, beats[1:]) if [late for _, late in flows] == [late for _, late in last] and [least <= delay <= most for delay, _ in flows if delay] == [True]]
        assert good, (rate, least, most, beats)
        say('heartbeat at %d Hz: delay of the flow %s samples, of %d to %d that are right, no late one, the other flows 0' % (rate, ', '.join(str(max(flows)[0]) for flows in good), least, most))
    # From the change on nothing but silence until the first packet of the new rate, and again without a clock, although the sender goes on.
    for out in range(OUTPUTS):
        assert heard.silent(played[out], changes, r['fast']['fed'][0][1]), 'output %d is not silent while the rate changes' % (out + 1)
        assert heard.silent(played[out], ends + 6 * MS, r['quiet_end']), 'output %d is not silent without a clock' % (out + 1)
    assert net.fed[-1][1] > r['quiet_at'] + 12 * MS, 'the sender has stopped'
    for blocks in said:
        assert {rate for t, rate in blocks if t < changes - 5 * MS} == {RATE} and {rate for t, rate in blocks if t > changes + 10 * MS} == {FAST}, blocks
    say('all outputs silent from the change of the rate to the first new packet, and without a clock' +
        ('; the digital ones never malformed, and say 48 kHz, then 96' if said else ''))

    # ---- preamps
    messages = mail(folder)
    assert messages and messages[0][2] == [] and messages[0][0] < r['led'], 'the first message, with 48 V off, comes before anything else'
    with_48 = [m for m in messages if m[2]]
    assert with_48 and all(m[2] == [1] for m in with_48) and with_48[0][0] > r['asked_48'], messages
    assert any(m[1][2] > m[1][0] for m in messages), 'no gain step for input 3'
    last = [m for m in messages if m[0] < r['asked']][-1]
    assert last[2] == [1] and all(m[1:] == last[1:] for m in messages if m[0] > r['asked']), 'the change of the rate has touched the preamps'
    assert silent >= 6, 'input 1 is not silent around the switch of its 48 V: %d packets' % silent
    stack = check_end(folder)
    say('preamps: 48 V off in the first message, %d messages, 48 V of input 1 only after the confirmed request and through the change of the rate; %d packets with that input silent' % (len(messages), silent))
    turns = sorted(int(line.split()[1]) // 1000 for line in open(folder / 'turns.txt'))
    # The longest is the list of our 16 channels for discovery, 10 ms. The rule says 1 ms (docs/interfaces.md) and is not kept; this
    # only keeps it from getting worse unseen.
    assert turns and turns[-1] < 15000, 'a turn of the main loop of %d us' % turns[-1]
    say('main loop: longest turn %d us, %d of them over 1 ms; stack: %d of 1280 bytes used at the deepest' % (turns[-1], len([t for t in turns if t > 1000]), stack))


def main():
    folder = Path(sys.argv[1])
    result = run(folder, sys.argv[2])
    check(folder, result)
    print('OK whole system: the firmware on the simulated unit, %.0f ms of it' % (result['sim'].now / MS))


if __name__ == '__main__':
    main()
