#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The deepest that the stack of a program can get, on any way through it, from its machine code.

usage: check_stack.py <prefix of the tools> <program.elf> <symbol at the end of the code> <bytes that there are>

A simulation only shows the ways that it took. Here every branch and every call is followed, whether its condition can be true or not, so the
result is never too small. That works because the program has no interrupts, no recursion and no call through a pointer, and because
each function moves sp by constants; whatever breaks one of these is an error here. There is nothing in the unit that would notice an overflow:
the stack would grow into the variables below it, so the build must. A function that only jumps to itself is refused too: that is no matter of the stack,
but here every jump is looked at anyway.
"""
import re
import subprocess
import sys

cross, elf, end, room = sys.argv[1:5]
symbols = subprocess.run([cross + 'nm', elf], capture_output=True, text=True, check=True).stdout
stop = re.search(r'^(\w+) \w ' + re.escape(end) + '$', symbols, re.M).group(1)
text = subprocess.run([cross + 'objdump', '-d', '-M', 'no-aliases,numeric', '--stop-address=0x' + stop, elf], capture_output=True, text=True, check=True).stdout

code, following, name = {}, {}, {}       # address: (instruction, operands); address of the next one; function that it lies in
last = function = None
for line in text.splitlines():
    if m := re.match(r'([0-9a-f]+) <(.+)>:', line):
        function = m[2]
    elif m := re.match(r'\s*([0-9a-f]+):\t[0-9a-f ]+\t(\S+)\s*([^<#]*)', line):
        at = int(m[1], 16)
        code[at], name[at] = (m[2], m[3].strip().replace(' ', '')), function
        if last is not None:
            following[last] = at
        last = at

JUMPS = {'jal', 'c.jal', 'c.j'}
BRANCHES = {'beq', 'bne', 'blt', 'bge', 'bltu', 'bgeu', 'c.beqz', 'c.bnez'}
known, busy = {}, set()


def fail(at, why):
    sys.exit(f'{elf}: stack: {at:x} in {name[at]}: {code[at][0]} {code[at][1]}: {why}')


def deepest(entry):
    """Bytes below the sp of the caller that the function at `entry` can reach, and the functions on the way there."""
    if entry in known:
        return known[entry]
    if entry in busy:
        fail(entry, 'recursion')
    busy.add(entry)
    worst, way, depth, todo = 0, [], {}, [(entry, 0)]
    while todo:
        at, sp = todo.pop()
        if at in depth:
            if depth[at] != sp:
                fail(at, f'reached with {depth[at]} and with {sp} bytes in use')
            continue
        depth[at] = sp
        op, args = code[at]
        operands = args.split(',')
        target = int(operands[-1], 16) if op in JUMPS or op in BRANCHES else None
        next_ = [following.get(at)]
        if name[at] == '_start':
            pass                         # sets sp to the top of the RAM: nothing is in use yet
        elif op in ('cm.push', 'cm.pop', 'cm.popret', 'cm.popretz', 'c.addi16sp') or (op in ('addi', 'c.addi') and operands[:-1] in (['x2', 'x2'], ['x2'])):
            sp -= int(operands[-1])
        elif operands[0] == 'x2' and op not in BRANCHES and op not in ('sb', 'sh', 'sw'):
            fail(at, 'sp is set')
        if sp > worst:
            worst, way = sp, []
        if op in ('jal', 'c.jal') and not (op == 'jal' and operands[0] == 'x0'):
            below, there = deepest(target)
            if sp + below > worst:
                worst, way = sp + below, there
        elif op in ('c.j', 'jal'):
            if target == at and name[at] not in ('_start', 'main'):
                fail(at, 'a jump to itself: the compiler has taken a loop of a library function for a call of that function')
            next_ = [target]
        elif op in BRANCHES:
            next_.append(target)
        elif op in ('cm.popret', 'cm.popretz') or (op, args) in (('c.jr', 'x1'), ('c.jr', 'x5')):     # x5: routines of the compiler's library
            if sp:
                fail(at, f'returns with {sp} bytes in use')
            next_ = []
        elif op in ('c.jr', 'c.jalr', 'jalr'):
            fail(at, 'a call through a pointer')
        elif op == 'c.ebreak':
            next_ = []
        todo += [(n, sp) for n in next_ if n is not None]
    busy.discard(entry)
    known[entry] = worst, [f'{name[entry]} {max(depth.values())}'] + way
    return known[entry]


most, path = deepest(min(code))
print(f'stack: {most} of {room} bytes at most, by {" > ".join(path)}')
if most > int(room):
    sys.exit(f'{elf}: the stack does not fit')
