#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
# Copyright (c) 2026 S32 AoIP port contributors
"""Records what the S32 says about itself during a test, and gives a verdict where the numbers allow one. It only reads: GET /s and GET /d, two requests a second at most.

    s32_record.py --test 4.2 --a <address on network A> [--b <address on network B>] --seconds 600 [--out 4.2.jsonl] [rules]

Rules, each one a line of the verdict:
    --gaps N         gaps heard in the outputs may grow by N at most (0 if not said)
    --damaged N      damaged packets likewise (not judged if not said: a cable that is pulled damages one)
    --plays 1-16     these outputs play at the end; with --both over both networks
    --pulls A=10     so many times that network was away and came back
    --rate 96000     the sample rate all the time
    --leads / --follows   the clock at the end
    --nets 2,2       state of networks A and B at the end: 0 no cable, 1 looks for an address, 2 in use, 3 another clock, 4 the same network as A
Always judged: 48 V is off on every input all the time, the preamps stay released, the box answers. Two questions in a row without an answer are wrong, four with both
networks, as one of them may be out: the box may have started again. Only with --pulls and the address of one network they are what has been asked for.

The file has a line for each answer, and the verdict as the last one. Its name is <test>-<time>.jsonl, so that a repeated test keeps the one before. Addresses, the Ethernet address, names of units and channels are left out of it. Ctrl-C ends a test early, with its verdict.
Exit status: 0 right, 1 wrong, 2 nothing could be read."""
import argparse
import http.client
import json
import sys
import time
import urllib.request

PRIVATE = {'name', 'mac', 'ip', 'mask', 'router', 'leader', 'ipb', 'from'}
PACE = 0.5                                                   # seconds between two requests: twice a second, over both networks together
NEEDED = {'/s': {'firmware', 'locked', 'clock', 'rate', 'gaps', 'damaged', 'state', 'nets', 'ways', 'p48'}, '/d': {'lost', 'crc'}}
COUNTERS = 'gaps', 'damaged', 'lost', 'lostb', 'early', 'crc', 'crcb'


def ask(address, path):
    """The answer of the box, or None. Nothing but GET leaves this program."""
    try:
        with urllib.request.urlopen(f'http://{address}{path}', timeout=2) as answer:
            found = json.load(answer)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return found if isinstance(found, dict) and NEEDED[path] <= found.keys() else None                # a part of an answer is none


def outputs(text):
    """'1-4,9' as [0, 1, 2, 3, 8]."""
    found = []
    for part in text.split(','):
        first, _, last = part.partition('-')
        found += range(int(first) - 1, int(last or first))
    return found


class Record:
    """What has been seen since the start."""

    def __init__(self):
        self.first, self.last, self.grown = {}, {}, dict.fromkeys(COUNTERS, 0)
        self.asked = self.answered = self.missed = self.silent = 0          # questions; those without an answer in a row now, and at most
        self.nets, self.back, self.p48, self.rates, self.locked = None, [0, 0], set(), set(), False
        self.away = [False, False]
        self.ways = {}                                       # output: {ways: answers}

    def take(self, what, answer):
        self.asked += 1
        self.missed = self.missed + 1 if answer is None else 0
        self.silent = max(self.silent, self.missed)
        if answer is None:
            return
        self.answered += 1
        for key in COUNTERS:                                 # they wrap at 65,536, crc and crcb at 256
            if key in answer:
                if key in self.last:
                    self.grown[key] += (answer[key] - self.last[key]) % (256 if key.startswith('crc') else 65536)
                self.last[key] = answer[key]
                self.first.setdefault(key, answer[key])
        if what != '/s':
            self.details = answer
            return
        self.state = answer
        self.rates.add(answer['rate'])
        self.p48.add(tuple(answer['p48']))
        self.locked |= bool(answer['locked'])
        for side, state in enumerate(answer['nets']):
            there = state in (2, 3)
            self.back[side] += there and self.away[side]
            self.away[side] = not there
        for out, state in enumerate(answer['state']):
            if state:
                seen = self.ways.setdefault(out + 1, {})
                way = answer['ways'][out] if state == 3 else 0
                seen[way] = seen.get(way, 0) + 1

    def verdict(self, rules):
        """[(right, what)], in words."""
        if not self.answered:
            return []
        said = [(self.answered >= 0.5 * self.asked, f'{self.answered} of {self.asked} questions answered')]
        if not (rules.pulls and bool(rules.a) != bool(rules.b)):
            said.append((self.silent < (4 if rules.a and rules.b else 2), f'{self.silent} questions in a row without an answer' + (': has the box started again? See `ms` on the console' if self.silent > 1 + 2 * bool(rules.a and rules.b) else '')))
        on = sorted({i + 1 for p48 in self.p48 for i, v in enumerate(p48) if v})
        said.append((not on, f'48 V WAS ON at inputs {on}' if on else '48 V off everywhere'))
        said.append((not self.locked, 'preamps released'))
        said.append((self.grown['gaps'] <= rules.gaps, f"gaps grew by {self.grown['gaps']}, {rules.gaps} allowed"))
        if rules.damaged is not None:
            said.append((self.grown['damaged'] <= rules.damaged, f"damaged packets grew by {self.grown['damaged']}, {rules.damaged} allowed"))
        s = self.state
        for out in outputs(rules.plays) if rules.plays else ():
            right = s['state'][out] == 3 and (not rules.both or s['ways'][out] == 3)
            said.append((right, f"output {out + 1}: {['free', 'not found', 'asking', 'plays', 'refused'][s['state'][out]]}, {['no audio', 'A only', 'B only', 'A and B'][s['ways'][out]]}"))
        for rule in rules.pulls:
            side, times = rule.split('=')
            n = self.back['AB'.index(side)]
            said.append((n == int(times), f'network {side} was away and came back {n} times, {times} wanted'))
        if rules.rate:
            said.append((self.rates == {rules.rate}, f'sample rate {sorted(self.rates)}, {rules.rate} wanted'))
        if rules.leads or rules.follows:
            said.append((s['clock'] == (3 if rules.leads else 1), f"clock: {['nobody leads', 'follows and is locked', 'follows, not locked', 'leads'][s['clock']]}"))
        if rules.nets:
            said.append((s['nets'] == [int(n) for n in rules.nets.split(',')], f"networks {s['nets']}, [{rules.nets}] wanted"))
        return said


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--test', required=True), p.add_argument('--a', help='address of the box on network A'), p.add_argument('--b', help='on network B')
    p.add_argument('--seconds', type=float, default=60), p.add_argument('--out')
    p.add_argument('--gaps', type=int, default=0), p.add_argument('--damaged', type=int), p.add_argument('--plays'), p.add_argument('--both', action='store_true')
    p.add_argument('--pulls', action='append', default=[]), p.add_argument('--rate', type=int), p.add_argument('--nets')
    p.add_argument('--leads', action='store_true'), p.add_argument('--follows', action='store_true')
    rules = p.parse_args()
    places = [(side, address) for side, address in (('A', rules.a), ('B', rules.b)) if address]
    if not places:
        p.error('--a or --b')
    record, begin, k, n = Record(), time.time(), 0, 0        # k: the beat, n: questions asked. A slow answer leaves beats out, and the networks take turns all the same
    with open(rules.out or time.strftime(f'{rules.test}-%Y%m%d-%H%M%S.jsonl'), 'w', encoding='utf-8') as f:
        def write(**line):
            f.write(json.dumps(line) + '\n')
            f.flush()
        write(test=rules.test, begin=time.strftime('%Y-%m-%dT%H:%M:%S'), rules={k: v for k, v in vars(rules).items() if v and k not in ('a', 'b', 'out')})
        try:
            while time.time() - begin < rules.seconds:
                due = begin + k * PACE
                time.sleep(max(0, due - time.time()))
                side, address = places[n % len(places)]
                what = '/d' if n // len(places) % 5 == 4 else '/s'       # the details every fifth time: a reading begins the least reserve anew
                answer = ask(address, what)
                record.take(what, answer)
                write(t=round(time.time() - begin, 2), over=side, ask=what, answer=answer and {k: v for k, v in answer.items() if k not in PRIVATE})
                n += 1
                k = max(k + 1, int((time.time() - begin) / PACE))        # after a question without an answer none is caught up
        except KeyboardInterrupt:
            print()
        said = record.verdict(rules)
        right = bool(said) and all(ok for ok, _ in said)
        write(test=rules.test, seconds=round(time.time() - begin), right=right, verdict=[{'right': ok, 'what': what} for ok, what in said], grown=record.grown,
              firmware=getattr(record, 'state', {}).get('firmware'), ways=record.ways)
    for ok, what in said:
        print('  right ' if ok else '  WRONG ', what)
    print(f"{rules.test}: {'RIGHT' if right else 'WRONG' if said else 'NO ANSWER from the box'}  (counters grew: {', '.join(f'{k} {v}' for k, v in record.grown.items())})")
    return 0 if right else 1 if said else 2


if __name__ == '__main__':
    sys.exit(main())
