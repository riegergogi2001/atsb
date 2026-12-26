#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The unit under a flood of questions, on the bench of the whole system (tb_top.v with SYSTEM, as test_system.py uses it): a controller asks for
the list of receive flows (0x3200) without end while audio runs both ways at 96 kHz and the unit leads the clock.

usage: test_flood.py <folder of the bench>

Four floods: as Dante Controller did it with version 0.1.0 (the next question 0.17 ms after each answer, never two at a time), then 660, 2,000
and 10,000 questions a second whether they are answered or not. Meanwhile a follower asks for the time every few ms. What must hold:
no sample is lost or changed at the outputs or in our packets, every follower gets its answer with the right time, our Syncs keep their pace,
what cannot be answered is dropped and counted, nothing waits longer than a full queue takes, and afterwards everything is as before."""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import outputs_played as heard  # noqa: E402
from controller import MS, PATCH, ask, play, set_rate, subscription, wait  # noqa: E402
from cosim import AT_PINS, STEP, Browser, Sim, nb  # noqa: E402
from peers import HOST_PORT, STAGE, Peers  # noqa: E402
from system_checks import check_end, check_played, check_sent, mail  # noqa: E402
from test_control import word  # noqa: E402

RATE = 96000
FLOWS = 0x3200
FROM_THE_FIRST = bytes.fromhex('000100010000')
FLOODS = (('as the controller asks', 0, 40), ('660 a second', 660, 40), ('2,000 a second', 2000, 30), ('10,000 a second', 10000, 30))   # name, rate, ms
FOLLOWER = 5 * MS                                            # between two questions for the time; a real follower asks every few seconds
PAUSE = 170_000                                              # from an answer to the next question of the controller, ns


def question(number):
    return nb.udp(HOST_PORT, 4440, struct.pack('>5H', 0x2809, 16, number, FLOWS, 0) + FROM_THE_FIRST)


class Flood:
    """One flood: sends its questions while it runs, and notes when each question left and each answer came."""

    def __init__(self, sim, net, rate, first):
        self.sim, self.net, self.rate, self.next = sim, net, rate, first
        self.asked, self.answered, self.followers = {}, {}, {}
        self.on, self.due, self.time = True, sim.now, sim.now
        if not rate:
            self.ask(sim.now)
        sim.hear.append(self.hear)
        sim.each.append(self.feed)

    def ask(self, at):
        self.sim.send(question(self.next), at)
        self.asked[self.next] = at
        self.next += 1

    def hear(self, at, f):
        if f[34:38] == struct.pack('>HH', 4440, HOST_PORT) and f[48:50] == struct.pack('>H', FLOWS):
            self.answered[word(f, 46)] = at
            if self.on and not self.rate:
                self.ask(at + PAUSE)

    def feed(self):
        while self.on and self.rate and self.due < self.sim.now + 2 * STEP:
            self.ask(self.due)
            self.due += 10 ** 9 // self.rate
        if self.on and self.time <= self.sim.now:
            number = 1000 + self.next                        # of its own: next grows by less than that in a run
            self.followers[struct.pack('>H', number)] = self.net.delay_request(number)
            self.time += FOLLOWER

    def end(self):
        self.on = False
        self.sim.until(self.sim.now + 40 * MS)               # a full queue is empty after 16 to 24
        self.sim.hear.remove(self.hear)
        self.sim.each.remove(self.feed)


def flow_list(a):
    """The answer to 0x3200, taken apart: (number, rate, address, bits of the outputs for each slot, state). Every 32-bit value lies on a multiple
    of 4, which the controller seems to want (docs/protocol-notes.md)."""
    assert a[:2] == b'\x28\x01' and a[10] == 8, a.hex()
    found = []
    for k in range(a[11]):
        at = word(a, 12 + 2 * k)
        slots, words = word(a, at + 14), word(a, at + 16)
        target, state = word(a, at + 18), word(a, at + 20 + 2 * slots)
        assert not (at | target | state) & 3 and words == 1 and struct.unpack('>I', a[at + 8:at + 12])[0] == 24, a.hex()
        found.append((word(a, at), struct.unpack('>I', a[at + 4:at + 8])[0], a[target:target + 8], [word(a, word(a, at + 20 + 2 * s)) for s in range(slots)], a[state:state + 4]))
    return found


def run(folder):
    sim = Sim(folder)
    net, web = Peers(sim), Browser(sim)
    say = lambda what: print('  %5.1f ms  %s' % (sim.now / MS, what), flush=True)
    wait(sim, 'ask for an address and take it', lambda: net.leased, 15 * MS)
    wait(sim, 'lead the clock', lambda: len(net.clock) >= 2, 50 * MS)
    net.change_rate(RATE)
    set_rate(sim, net, RATE)
    begin = sim.now
    net.wants([1, 2, 16])
    assert ask(sim, net, 0x3010, subscription([(out, '%02d' % channel, STAGE) for out, channel in PATCH.items()]))[0] == 1
    tied = play(sim, net)
    sim.until(tied + 14 * MS)
    while any(at > sim.now - 15 * MS and f[36:38] == b'\x14\xe9' for at, f in sim.sent[-200:]):      # the announcements are over
        sim.step()

    counters = lambda port: json.loads(nb.get(web, b'/d', port)[2])['control']
    before = ask(sim, net, FLOWS, FROM_THE_FIRST)[1]
    flow = net.flow
    number, rate, target, bits, state = flow_list(before)[0]
    assert (number, rate, target, state) == (flow['port'] - 14335, RATE, b'\x08\x02' + struct.pack('>H', flow['port']) + nb.IP_US, bytes((0, 9, 0, 1))), before.hex()
    want = {c: sum(1 << out - 1 for out, channel in PATCH.items() if channel == c) for c in flow['channels']}
    assert bits == [want[c] if c else 0 for c in flow['channels']], (bits, flow)
    say('controller: 0x3200 lists flow %d, %d Hz, slots for the outputs %s' % (number, rate, bits))

    floods, port = [], 1040
    for name, rate, ms in FLOODS:
        good, lost = counters(port)
        f = Flood(sim, net, rate, 0x2000 + 0x1000 * len(floods))
        start = sim.now
        sim.until(start + ms * MS)
        stop = sim.now
        f.end()
        good, lost = ((b - a) & 0xffff for a, b in zip((good, lost), counters(port + 1)))
        port += 2
        floods.append(dict(flood=f, start=start, stop=stop, name=name, good=good, lost=lost))
        slowest = max(at - f.asked[n] for n, at in f.answered.items()) / MS
        say('flood %s: %d questions in %d ms, %d answered (%d a second), slowest after %.1f ms, %d frames dropped'
            % (name, len(f.asked), ms, len(f.answered), len([1 for at in f.answered.values() if at <= stop]) * 1000 // ms, slowest, lost))

    after = ask(sim, net, FLOWS, FROM_THE_FIRST)[1]
    assert after == before, 'the answer has changed'
    sim.end()
    return dict(sim=sim, net=net, begin=begin, fed=net.fed, flow=flow, floods=floods, say=say)


def check(folder, r):
    net, say = r['net'], r['say']
    for one in r['floods']:
        f, name = one['flood'], one['name']
        given = {number: said for number, said in net.delays if number in f.followers}
        # Every frame that was not dropped was answered, so the count of the unit is right.
        assert one['lost'] == len(f.asked) - len(f.answered) + len(f.followers) - len(given), (name, one['lost'])
        assert set(given) == set(f.followers), '%s: %d of %d followers got no answer' % (name, len(f.followers) - len(given), len(f.followers))
        off = max(abs(said - net.time_then(r['sim'].arrived[f.followers[number]] + AT_PINS)) for number, said in given.items())
        assert off <= 200, (name, off)
        syncs = [at for at, said in net.clock if one['start'] - 13 * MS < at < one['stop'] + 13 * MS]
        pace = max(b - a for a, b in zip(syncs, syncs[1:])) / MS
        assert pace < 16, '%s: %.1f ms between two Syncs' % (name, pace)
        assert max(at - f.asked[n] for n, at in f.answered.items()) < 40 * MS, name
        assert f.rate or not one['lost'], '%s: %d frames dropped, although it waits for each answer' % (name, one['lost'])
        say('flood %s: all %d questions of the follower answered, at most %d ns off; Syncs at most %.1f ms apart (12 asked for)' % (name, len(given), off, pace))

    end = r['sim'].now
    least, most, _ = check_sent(net, [p for p in net.audio if p[0] > r['begin']], RATE)
    digital, _ = heard.digital(folder)
    played = heard.analogue(folder) + digital
    phase = dict(rate=RATE, fed=r['fed'], flow=r['flow'], begin=r['begin'])
    waited, delay = check_played(net, played, phase, end, RATE // 1000, 'SD16-' + net.mac[3:].hex())
    say('audio at %d Hz through all of it: no sample lost either way in %.0f ms; packets leave %d to %d us after their last sample began'
        % (RATE, (end - r['begin']) / MS, least // 1000, most // 1000))
    assert not any(m[2] for m in mail(folder)), '48 V although nobody has asked for it'
    stack = check_end(folder)
    say('stack: %d of 1280 bytes' % stack)


def main():
    folder = Path(sys.argv[1])
    result = run(folder)
    check(folder, result)
    print('OK flood: %.0f ms of the simulated unit' % (result['sim'].now / MS))


if __name__ == '__main__':
    main()
