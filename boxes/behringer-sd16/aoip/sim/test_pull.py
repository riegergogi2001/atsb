#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The whole system with two networks, simulated: gateware and firmware, and around them the hosts of peers_two.py. Audio runs both ways on both networks and 48 V is on
while a cable is pulled, always with frames on the line. The waits of the firmware are shortened, all by the same factor (sim/system.mk.txt).

usage: test_pull.py <scene><sample rate> <folder of the bench>

  lead     nobody else leads: the unit does, on both networks. A out and back, B out and back. Then A out once more, and the page on B switches the 48 V off
  follow   STAGE-A leads on both networks, with a crystal of its own. The same two pulls, each long enough that the clock goes over to the other network
  other    STAGE-A leads on A. While everything plays a better clock with another time comes on B. Then A out for less time than the unit waits before it takes another
           time, and back, then B out and back

At the end of the first two the cable of B goes into the switch of A. What must hold in all of them, from the opening of the outputs to the end:
  - every sample that STAGE-A sends is played, in time, at the outputs 1, 8, 9 and 12; output 3, whose sender is on A alone, is silent while A is out and plays the right
    samples before and after
  - every sample of the inputs reaches STAGE-A, which listens to both networks, and each receiver with one network while that is there
  - the time does not step: the number of a sample of the converters and its date in the packets belong together all the time, the times in our Syncs run as the wire does,
    on both networks
  - the audio is opened once and never closed; the messages to the preamps do not change by a cable, only by the page"""
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
from cosim import STEP, Browser, Sim, nb  # noqa: E402
import outputs_played as heard  # noqa: E402
from controller import MS, PATCH, put, subscription, wait  # noqa: E402
from peers import HOST_PORT, STAGE, STAGE_IP, STAGE_MAC, sample  # noqa: E402
from peers_two import PLAIN, PLAIN_CHANNEL, STRANGER_MAC, SYNC, UNIT_B, TwoNetworks  # noqa: E402
from system_checks import check_end, check_played, check_sent, mail, writes  # noqa: E402

PLAIN_OUT = 3                                                # the output that plays PLAIN-A
OUT = dict(lead=12, follow=60, other=60)                     # ms that a cable is out: with another leader longer than three Syncs, less than SILENCE_MS


def cable_out(sim, net, side, ms):
    """The cable of a port out for `ms`, back, and what goes there runs again. Returns when it was out."""
    start = sim.now
    sim.cables(side, 1 - side)                               # as soon as a frame of the unit is on that line: the bench stops only between them, so while one of ours comes
    sim.until(start + ms * MS)
    sim.cables(1, 1)
    back = sim.now
    for what, packets in (('STAGE-A', (net.audio, net.audio_b)[side]), ('the unit with one port', net.plain[side])):
        wait(sim, 'send to %s again' % what, lambda: packets[-1][0] > back + 2 * MS, 100 * MS)
    sim.until(sim.now + 15 * MS)
    return start, back


def run(kind, rate, folder):
    sim = Sim(folder, switch=int(rate == 96000))
    net, web = TwoNetworks(sim, rate), Browser(sim, longest=60 * MS)     # the unit may just be announcing itself

    def say(text):
        print('  %5.1f ms  %s' % (sim.now / MS, text), flush=True)

    def nets(port):
        return put(web, b'GET /s', port)[1]['nets']

    # ---- both cables from the start
    sim.cables(1, 1)
    if kind != 'lead':
        net.lead_from(STAGE_MAC, 100, 5000 * 10 ** 9, (0, 1))
    wait(sim, 'have an address on both networks', lambda: net.leased and net.leased_b, 40 * MS)
    say('addresses %s and %s' % tuple('.'.join(map(str, x)) for x in (nb.IP_US, UNIT_B)))
    wait(sim, 'use port B', lambda: any(kind not in ('arp', 67) for at, kind in net.said_b), 100 * MS)
    if kind == 'lead':
        wait(sim, 'lead the clock on both networks', lambda: len(net.clock) >= 2 and len(net.clock_b) >= 2, 200 * MS)
        say('leads the clock on both networks')
    announced = lambda: [at for at, f in sim.sent + sim.sent_b if f[34:38] == b'\x14\xe9' * 2 and f[44] & 0x80]
    wait(sim, 'announce its services on both networks', lambda: len(announced()) >= 36 and max(announced()) < sim.now - 15 * MS, 400 * MS)
    say('announced')
    code, s = put(web, b'PUT /48v/1/on?confirm=yes', 1033)
    assert code == 200 and s['p48'][0] == 1 and s['nets'] == [2, 2] and s['rate'] == rate, (code, s)
    net.all_want()
    order = subscription([(out, '%02d' % channel, STAGE) for out, channel in PATCH.items()] + [(PLAIN_OUT, '01', PLAIN)])
    sim.send(nb.udp(HOST_PORT, 4440, struct.pack('>5H', 0x2809, 10 + len(order), 0x77, 0x3010, 0) + order))
    wait(sim, 'lock the clock and ask both senders for a flow', lambda: net.fed and net.plain_fed, 900 * MS)
    say('asked STAGE-A for a flow on both networks, PLAIN-A for one on its own')
    wait(sim, 'send to everybody', lambda: all(len(x) > 20 for x in (net.audio, net.audio_b, *net.plain)), 60 * MS)
    calm = sim.now + 30 * MS                                 # the outputs have opened, input 1 is back after the switch of its 48 V
    sim.until(calm)
    say('audio both ways on both networks, 48 V on')

    if kind == 'other':
        net.leaders[0].sides = (0,)
        net.lead_from(STRANGER_MAC, 90, 77 * 10 ** 9 + 123_456_789, (1,), ours=False)
        sim.until(sim.now + 40 * MS)
        assert nets(1035) == [2, 3], 'the page does not say that B has another time'
        say('a better clock with another time leads B: seen, not followed')

    # ---- one cable after the other
    outs = []
    for side in (0, 1):
        outs.append((side, *cable_out(sim, net, side, OUT[kind])))
        say('%s out for %d ms and back' % ('AB'[side], OUT[kind]))
        if kind == 'lead' and not side:                      # it listens there for a while first, whether somebody else has taken over
            wait(sim, 'lead on A again', lambda: net.clock[-1][0] > outs[-1][2], 200 * MS)
            say('leads on A again')
        if kind == 'follow':
            asked = [s for at, s in net.asks if at > outs[-1][2] - 10 * MS]
            assert asked and set(asked) == {1 - side}, 'the clock has not gone over to the other network, or has come back without a reason: %s' % asked
    if kind == 'other':
        assert nets(1037) == [2, 3]
    switched = 0
    if kind == 'lead':                                       # the preamps can still be made safe when only B is there
        start = sim.now
        sim.cables(0, 1)
        sim.until(start + 5 * MS)
        switched = sim.now
        code, s = put(Browser(sim, (nb.IP_HOST, UNIT_B, net.mac_b), longest=60 * MS), b'PUT /48v/1/off', 1039)
        assert code == 200 and not any(s['p48']) and s['nets'] == [0, 2], (code, s)
        sim.until(sim.now + 5 * MS)
        sim.cables(1, 1)
        outs.append((0, start, sim.now))
        wait(sim, 'send on A again', lambda: net.audio[-1][0] > outs[-1][2] + 2 * MS, 60 * MS)
        # The cable of B goes next. A is there again only with its address: before that both networks would be away, and everything starts again (docs/redundancy.md, section 4).
        wait(sim, 'have its address on A again', lambda: net.leased > outs[-1][2], 60 * MS)
        sim.until(sim.now + 10 * MS)
        say('A out once more: 48 V switched off over B')

    # ---- both cables in one switch
    apart = sim.now
    if kind != 'other':
        sim.cables(1, 0)
        sim.until(sim.now + 6 * MS)
        net.join_networks()
        sim.cables(1, 1)
        joined = sim.now
        sim.until(joined + 60 * MS)
        said = {what for at, what in net.said_b if at > joined}
        assert said and said <= {'arp', 67}, 'B speaks although both cables end in one network: %s' % said
        assert nets(1041) == [2, 4], 'the page does not say that both cables end in one network'
        say('both cables in one network: nothing on B but %s' % ', '.join(map(str, said)))
    end = sim.now
    sim.until(end + 2 * MS)
    sim.end()
    return dict(sim=sim, net=net, kind=kind, rate=rate, calm=calm, outs=outs, switched=switched, apart=apart, end=end, say=say)


def date_of(p, rate):
    return int.from_bytes(p[1:5], 'big') * rate + int.from_bytes(p[5:9], 'big')


def apart(p, rate):
    """How far the date of a packet of ours and the converters' own count of its first sample are apart: always the same unless the time steps. Taken from the
    second channel: the first one may be muted."""
    return date_of(p, rate) - int.from_bytes(p[12:15], 'big') & 0xfffff


def check_plain(packets, rate, inputs, outs, end):
    """Audio of ours to a receiver with one network: whole while its cable of ours is there, nothing while it is not."""
    before = None
    for at, p in packets:
        date = date_of(p, rate)
        v = [int.from_bytes(p[k:k + 3], 'big') for k in range(9, len(p), 3)]
        n = v[0] & 0xfffff
        assert p[0] == 2 and v == [ch - 1 << 20 | n + k & 0xfffff for k in range(16) for ch in inputs], 'not the samples of inputs %s' % (inputs,)
        gone = before is not None and any(start <= at and before[0] <= back + STEP for start, back in outs)
        assert before is None or date == before[1] + 16 or gone, 'a packet to a receiver with one network is missing although its cable is in'
        assert not any(start + STEP < at < back for start, back in outs), 'a packet through a port without a cable'
        before = at, date
    assert before[0] > end - MS, 'the audio to a receiver with one network has stopped'


def check(folder, r):
    net, say, rate, outs, end = r['net'], r['say'], r['rate'], r['outs'], r['end']
    # ---- the switch of the audio: opened once, and from then on only the bit for B moves
    controls = [v for t, v in writes(folder, 0)]
    first = next(i for i, v in enumerate(controls) if v)
    assert not any(controls[:first]) and all(v & 3 == 3 for v in controls[first:]), controls
    # ---- our inputs
    copies = [{p[1][1:9]: p for p in packets} for packets in (net.audio, net.audio_b)]
    a, b = copies
    assert all(a[d][1] == b[d][1] for d in a.keys() & b.keys()), 'the copies differ'
    for side, start, back in outs:
        assert not [p for p in (net.audio, net.audio_b)[side] if start + STEP < p[0] < back], 'a packet through a port without a cable'
    both = sorted(((p[0], p[1], STAGE_MAC + STAGE_IP) for p in (a.get(d) or b[d] for d in a.keys() | b.keys())), key=lambda p: p[1][1:9])
    first_mute = [p for p in both if p[0] <= r['calm']]      # input 1 is silent around each switch of its 48 V
    calm = [p for p in both if p[0] > r['calm'] and not (r['switched'] and p[0] > r['switched'])]
    check_sent(net, first_mute, rate, silent_after=1)
    least, most, _ = check_sent(net, calm, rate)
    check_sent(net, both, rate, silent_after=1)              # all of it: no date missing between the parts
    say('to STAGE-A: %d packets on A, %d on B, together every sample, %d to %d us after its last sample began' % (len(a), len(b), least // 1000, most // 1000))
    for side, inputs in ((0, (3, 4)), (1, (5, 6))):
        there = [(start, back) for s, start, back in outs if s == side] + ([(r['apart'], end + 10 * MS)] if side and r['kind'] != 'other' else [])
        packets = [p for p in net.plain[side] if not (side and r['kind'] != 'other' and p[0] > r['apart'])]
        check_plain(packets, rate, inputs, there, r['apart'] if side else end)
    say('to PLAIN-A and PLAIN-B: whole while their network was there')
    # ---- the time
    numbers = {apart(p[1], rate) for packets in (both, *net.plain) for p in packets}
    assert len(numbers) == 1, 'the time of our packets has stepped: %s' % numbers
    windows = {}                                             # the least time from the last sample of a packet to its start, over 10 ms: that of the first packet of a round, whoever gets it
    for at, p, *_ in (x for packets in (both, *net.plain) for x in packets if r['calm'] <= x[0] < end // (10 * MS) * 10 * MS):
        left = net.time_then(at) - (date_of(p, rate) + 15) * 10 ** 9 // rate
        windows[at // (10 * MS)] = min(left, windows.get(at // (10 * MS), left))
    drift = max(windows.values()) - min(windows.values())
    if r['kind'] == 'lead':
        said = [s - left for left, s in net.clock + net.clock_b]
        assert max(said) - min(said) <= 150, 'a step in our Syncs'
        for side, start, back in outs[:2]:
            left = [t for t, s in (net.clock_b, net.clock)[side] if start - 2 * SYNC < t < back]
            assert len(left) > 1 and max(y - x for x, y in zip(left, left[1:])) < 3 * SYNC, 'no Sync of ours on the other network while a cable was out'
        assert drift <= 500, 'our packets leave at another time after a cable: %d ns' % drift
        say('clock: %d Syncs on A and %d on B, all within %d ns of one time' % (len(net.clock), len(net.clock_b), max(said) - min(said)))
    else:
        assert not net.clock and not net.clock_b, 'the unit leads a network that has a leader'
        assert drift <= 1000, 'our time moves against that of the leader: %d ns' % drift
        say('clock: followed through both pulls, our time against that of the leader moved by %d ns' % drift)
    # ---- the outputs
    digital, _ = heard.digital(folder)
    played = heard.analogue(folder) + digital
    waited, delay = check_played(net, played, dict(rate=rate, fed=net.fed, flow=net.flow, begin=0), end, rate // 1000, 'SD16-' + net.mac[3:].hex())
    say('outputs %s: silent for %.1f ms, then every sample to the end, %.1f samples after its date' % (', '.join(map(str, PATCH)), waited, delay))
    begin = 0
    for start, back in [(start, back) for side, start, back in outs if not side] + [(end, end)]:
        heard.check(played[PLAIN_OUT - 1], begin, start, lambda d: sample(d, PLAIN_CHANNEL))
        assert back == end or heard.silent(played[PLAIN_OUT - 1], back - 2 * MS, back), 'output %d plays without its sender' % PLAIN_OUT
        begin = back
    assert all(heard.silent(played[out - 1], 0, end) for out in range(1, 13) if out not in PATCH and out != PLAIN_OUT), 'an output that nobody patched plays'
    say('output %d, from A alone: whole before and after' % PLAIN_OUT)
    # ---- preamps
    messages = mail(folder)
    after = [m for m in messages if m[0] > r['calm']]
    assert not messages[0][2] and all(m[1] == messages[0][1] for m in messages), 'the gain has moved'
    assert all(m[2] == ([] if r['switched'] and m[0] > r['switched'] else [1]) for m in after) and (after[-1:] or messages[-1:])[0][2] == ([] if r['switched'] else [1]), messages
    turns = max(int(line.split()[1]) for line in open(folder / 'turns.txt'))
    say('preamps: gain unmoved, 48 V of input 1 on through every pull%s; longest turn %d us, stack %d' % (', off when B was asked' if r['switched'] else '', turns // 1000, check_end(folder)))


def main():
    kind, rate = re.fullmatch(r'([a-z]+)(\d+)', sys.argv[1]).groups()
    folder = Path(sys.argv[2])
    result = run(kind, int(rate), folder)
    check(folder, result)
    print('OK two networks, %s: %.0f ms of the unit, either cable out without a sample lost' % (sys.argv[1], result['sim'].now / MS))


if __name__ == '__main__':
    main()
