#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Puts the functions of the program in an order in which most calls are short.

usage: order_functions.py <prefix of the tools> <program.elf> <symbol at the end of the code> <order.ld>

A call has 2 bytes when it goes less than 2 KB forwards or back, else 4, and half of what the program does is calling small functions. The compiler
puts them in no particular order, so <program.elf> is linked once as it comes, this script looks who calls whom from where, and writes the lines of the
linker script that name the functions one after the other. The second link gives the same functions in that order (link.ld, Makefile).

Each function in turn is taken out and put where most calls to it and out of it are short, again and again; now and then one goes anywhere, so that
it does not end in the first arrangement that no single move improves. Nothing depends on the clock or on chance: the same program gives the same order."""
import bisect
import random
import re
import subprocess
import sys

REACH = 2000                             # bytes: 2,046 less a little, because the sizes are those before the calls got short
ROUNDS = 1000


def read(cross, elf, end):
    """The functions in the order of the program, [(name, size)], and the calls: [(caller, place in it, called)], functions by number."""
    symbols = subprocess.run([cross + 'nm', '-S', elf], capture_output=True, text=True, check=True).stdout
    stop = re.search(r'^(\w+) \w ' + re.escape(end) + '$', symbols, re.M)[1]
    found = {}
    for at, size, name in re.findall(r'^(\w+) (\w+) [tT] (\S+)$', symbols, re.M):
        found.setdefault(int(at, 16), (name, int(size, 16)))         # equal functions have one place and several names
    starts = sorted(found)
    text = subprocess.run([cross + 'objdump', '-d', '-M', 'no-aliases,numeric', '--stop-address=0x' + stop, elf], capture_output=True, text=True, check=True).stdout
    calls = []
    for at, to in re.findall(r'^\s*([0-9a-f]+):\t[0-9a-f ]+\t(?:c\.)?(?:jal|j)\s+(?:x\d+,)?([0-9a-f]+) <', text, re.M):
        a, b = (bisect.bisect_right(starts, int(x, 16)) - 1 for x in (at, to))
        if a >= 0 and int(to, 16) == starts[b] and a != b:
            calls.append((a, int(at, 16) - starts[a], b))
    return [found[s] for s in starts], calls


def arrange(functions, calls):
    """The numbers of the functions in a good order."""
    size = [s for _, s in functions]
    into, out = [[] for _ in size], [[] for _ in size]
    for a, place, b in calls:
        out[a].append((place, b))
        into[b].append((place, a))
    chance = random.Random(1)
    order = list(range(len(size)))
    best, most = order, -1
    for turn in range(ROUNDS):
        for f in chance.sample(range(len(size)), len(size)):
            order.remove(f)
            start, at = {}, 0
            for g in order:
                start[g], at = at, at + size[g]
            # Places at which a call to it, or out of it, is short: the count goes up at the first and down behind the last.
            steps = [(start[a] + place - REACH, 1) for place, a in into[f]] + [(start[b] - place - REACH, 1) for place, b in out[f]]
            steps += [(x + 2 * REACH, -1) for x, _ in steps]
            steps.sort()
            if not steps:
                order.append(f)
                continue
            count = k = 0
            places, top = [], -1
            for i, x in enumerate([start[g] for g in order] + [at]):
                while k < len(steps) and steps[k][0] <= x:
                    count += steps[k][1]
                    k += 1
                if count > top:
                    places, top = [], count
                if count == top:
                    places.append(i)
            order.insert(chance.choice(places) if chance.random() > 0.08 * (1 - turn / ROUNDS) ** 2 else chance.randrange(len(order) + 1), f)
        start, at = {}, 0
        for g in order:
            start[g], at = at, at + size[g]
        short = sum(abs(start[a] + place - start[b]) < REACH for a, place, b in calls)
        if short > most:
            best, most = order[:], short
    return best, most


def main():
    cross, elf, end, result = sys.argv[1:]
    functions, calls = read(cross, elf, end)
    order, short = arrange(functions, calls)
    with open(result, 'w') as f:
        f.write('/* Made by order_functions.py. Do not edit. */\n' + ''.join('*(.text.%s)\n' % functions[k][0] for k in order))
    print('order of the functions: %d of %d calls are short' % (short, len(calls)))


if __name__ == '__main__':
    main()
