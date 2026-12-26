#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""A random program for the comparison of the processor with a model (test_model.py), in assembly, on the standard output.

usage: random_program.py <seed> [<extension> ...]      extensions: zcb zcmp zmmul, as the parameters of base/sd16/rtl/cpu/rv32i.v

The program gives every register a value, runs ITEMS random instructions and small groups of them, then sends all registers, a data
area and the stack around sp as bytes to the output port and ends. It never traps and needs no interrupt. What keeps it comparable:
  - every load and store goes to an address that was put into its base register just before, aligned as its size asks;
  - branches and jumps go forward, a few instructions at most;
  - sp moves only in groups that put it back; one register of each program (`keep`) is never written, the last part needs it.
The assembler takes the compressed form of whatever has one: half of the registers are picked among x8 to x15 and many numbers are
small, so that most forms of RV32C and Zcb come up without being named here.
"""
import random
import sys

ITEMS = 300
DATA = 1024                              # bytes of the data area
STACK = 1024                             # bytes sent from each side of sp
SAVED = [8, 9] + list(range(18, 28))     # s0 to s11
KEEPABLE = [5, 6, 7, 12, 13, 14, 15, 16, 17, 28, 29, 30, 31]     # what no group of Zcmp writes

RR = ['add', 'sub', 'sll', 'slt', 'sltu', 'xor', 'srl', 'sra', 'or', 'and']
RI = ['addi', 'slti', 'sltiu', 'xori', 'ori', 'andi']
SHIFT = ['slli', 'srli', 'srai']
LOAD = {'lb': 1, 'lbu': 1, 'lh': 2, 'lhu': 2, 'lw': 4}
STORE = {'sb': 1, 'sh': 2, 'sw': 4}
BRANCH = ['beq', 'bne', 'blt', 'bge', 'bltu', 'bgeu']
ZCMP = ['cm.push', 'cm.pop', 'cm.popret', 'cm.popretz', 'cm.mva01s', 'cm.mvsa01']
ZMMUL = ['mul', 'mulh', 'mulhsu', 'mulhu']


def mnemonics(extensions):
    """Every instruction that a program for these extensions can hold, compressed forms apart: test_model.py holds it against what the
    build lets through."""
    return set(RR + RI + SHIFT + list(LOAD) + list(STORE) + BRANCH + ['lui', 'auipc', 'jal', 'jalr'] + (ZCMP if 'zcmp' in extensions else []) +
               (ZMMUL if 'zmmul' in extensions else []))


class Program:
    def __init__(self, seed, extensions):
        self.r = random.Random(seed)
        self.ext = set(extensions)
        self.keep = self.r.choice(KEEPABLE)
        self.local = 0
        self.rr = RR + (ZMMUL if 'zmmul' in self.ext else [])
        kinds = [(self.two, 6), (self.imm, 5), (self.shift, 2), (self.const, 3), (self.upper, 1), (self.load, 4), (self.store, 4),
                 (self.branch, 3), (self.jump, 1), (self.on_stack, 2)]
        if 'zcb' in self.ext:
            kinds += [(self.narrow, 1)]
        if 'zcmp' in self.ext:
            kinds += [(self.push, 1), (self.pop, 1), (self.push_ret, 1), (self.move, 1)]
        self.kinds, self.weights = zip(*kinds)

    # ---- operands
    def reg(self):
        """A register to read."""
        return 'x%d' % (self.r.randint(8, 15) if self.r.random() < 0.5 else self.r.randint(0, 31))

    def dst(self):
        """A register to write: not sp, not the kept one."""
        while True:
            n = self.r.randint(8, 15) if self.r.random() < 0.5 else self.r.randint(0, 31)
            if n not in (2, self.keep):
                return 'x%d' % n

    def word(self):
        r = self.r
        return r.choice([0, 1, 0xffffffff, 0x80000000, 0x7fffffff, 0xff, 0xffff, 0x8000, 0x80, r.getrandbits(32), r.getrandbits(32),
                         r.getrandbits(5), (1 << r.randint(0, 31)) - r.randint(0, 1)])

    def imm12(self):
        r = self.r
        return r.choice([0, 1, -1, 2047, -2048, 255, r.randint(-2048, 2047), r.randint(-32, 31), r.randint(-32, 31)])

    def label(self):
        self.local += 1
        return 'M%d' % self.local

    # ---- items: each returns its lines; `at` is its number, the item n has the label Ln
    def two(self, at):
        return ['%s %s, %s, %s' % (self.r.choice(self.rr), self.dst(), self.reg(), self.reg())]

    def imm(self, at):
        d = self.dst()
        return ['%s %s, %s, %d' % (self.r.choice(RI), d, d if self.r.random() < 0.5 else self.reg(), self.imm12())]

    def shift(self, at):
        d = self.dst()
        return ['%s %s, %s, %d' % (self.r.choice(SHIFT), d, d if self.r.random() < 0.5 else self.reg(), self.r.randint(0, 31))]

    def narrow(self, at):
        """The codes of Zcb for one register of x8 to x15, named: the assembler does not always choose them itself."""
        d = 'x%d' % self.r.choice([n for n in range(8, 16) if n != self.keep])
        if 'zmmul' in self.ext and self.r.random() < 0.3:
            return ['c.mul %s, x%d' % (d, self.r.randint(8, 15))]
        return ['%s %s' % (self.r.choice(['c.not', 'c.zext.b']), d)]

    def const(self, at):
        return ['li %s, %d' % (self.dst(), self.word())]

    def upper(self, at):
        return ['%s %s, %d' % (self.r.choice(['lui', 'auipc']), self.dst(), self.r.getrandbits(20))]

    def place(self, size):
        """A base register set to a place in the data area, and an offset from it that suits an access of `size` bytes."""
        base = self.dst()
        while base == 'x0':
            base = self.dst()
        off = self.r.choice([0, 0, self.r.randrange(0, 16, size), self.r.randrange(-64, 64, size)])
        return base, off, 'la %s, data + %d' % (base, self.r.randrange(64, DATA - 64, 4))

    def load(self, at):
        op = self.r.choice(list(LOAD))
        base, off, la = self.place(LOAD[op])
        return [la, '%s %s, %d(%s)' % (op, self.dst(), off, base)]

    def store(self, at):
        op = self.r.choice(list(STORE))
        base, off, la = self.place(STORE[op])
        return [la, '%s %s, %d(%s)' % (op, self.reg(), off, base)]

    def branch(self, at):
        return ['%s %s, %s, L%d' % (self.r.choice(BRANCH), self.reg(), self.reg(), min(ITEMS, at + 1 + self.r.randint(0, 4)))]

    def jump(self, at):
        to = 'L%d' % min(ITEMS, at + 1 + self.r.randint(0, 4))
        # With x0 or ra for the return address there are compressed forms, which the assembler takes only when they are named.
        short = self.r.choice(['', '', 'x0', 'x1'])
        if self.r.random() < 0.5:
            return ['%s %s' % ('c.jal' if short == 'x1' else 'c.j', to) if short else 'jal %s, %s' % (self.dst(), to)]
        base, off = self.dst(), self.r.choice([0, 0, self.r.randint(-64, 63) * 2])
        while base == 'x0':
            base = self.dst()
        if short:
            return ['la %s, %s' % (base, to), '%s %s' % ('c.jalr' if short == 'x1' else 'c.jr', base)]
        return ['la %s, %s' % (base, to), 'addi %s, %s, %d' % (base, base, -off), 'jalr %s, %d(%s)' % (self.dst(), off, base)]

    def on_stack(self, at):
        k = 4 * self.r.randint(0, 15)
        return [self.r.choice(['addi sp, sp, %d\naddi sp, sp, %d' % (-4 * k - 16, 4 * k + 16),'lw %s, %d(sp)' % (self.dst(), k), 'sw %s, %d(sp)' % (self.reg(), k), 'addi %s, sp, %d' % (self.dst(), k + 4)])]

    # ---- Zcmp
    def frame(self):
        """The registers of a push or pop as the assembler wants them, and a size of the frame that goes with them."""
        n = self.r.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12])         # of s0 to s11; s0 to s10 is no form
        names = '{ra}' if n == 0 else '{ra, s0}' if n == 1 else '{ra, s0-s%d}' % (n - 1)
        return names, 16 * ((n + 4) // 4) + 16 * self.r.randint(0, 3)

    def push(self, at):
        names, size = self.frame()
        return ['cm.push %s, %d' % (names, -size), 'addi sp, sp, %d' % size]

    def pop(self, at):
        names, size = self.frame()
        return ['addi sp, sp, %d' % -size, 'cm.pop %s, %d' % (names, size)]

    def push_ret(self, at):
        """A push, something that may change the registers, and the return to the address that the push has put on the stack."""
        names, size = self.frame()
        back = self.label()
        middle = [line for _ in range(self.r.randint(0, 2)) for line in self.r.choice([self.two, self.imm, self.const])(at)]
        return ['la ra, ' + back, 'cm.push %s, %d' % (names, -size)] + middle + \
               ['%s %s, %d' % (self.r.choice(['cm.popret', 'cm.popretz']), names, size), '.2byte 0', back + ':']

    def move(self, at):
        a, b = self.r.sample(range(8), 2)
        if self.r.random() < 0.5:
            return ['cm.mvsa01 s%d, s%d' % (a, b)]
        return ['cm.mva01s s%d, s%d' % (a, self.r.choice([a, b]))]

    # ---- the whole
    def words(self, n):
        return ['.word ' + ', '.join('0x%08x' % self.r.getrandbits(32) for _ in range(8)) for _ in range(n // 32)]

    def text(self):
        out = ['.text', '.globl _start', '_start:']
        out += ['li x%d, %d' % (n, self.word()) for n in range(1, 32) if n != 2] + ['la sp, stack']
        for at in range(ITEMS):
            out += ['L%d:' % at] + self.r.choices(self.kinds, self.weights)[0](at)
        keep = 'x%d' % self.keep
        used = [n for n in (5, 6, 7, 28) if n != self.keep]             # free after the registers are stored
        a, b, c = ('x%d' % n for n in used[:3])
        out += ['L%d:' % ITEMS, 'la %s, save' % keep] + ['sw x%d, %d(%s)' % (n, 4 * n, keep) for n in range(1, 32) if n != self.keep]
        out += ['la %s, save' % a, 'la %s, end' % b, 'li %s, 0x10000000' % c,
                'send: lbu %s, 0(%s)' % (keep, a), 'sb %s, 0(%s)' % (keep, c), 'addi %s, %s, 1' % (a, a), 'bne %s, %s, send' % (a, b),
                'li %s, 0x100000' % a, 'li %s, 0x5555' % b, 'sw %s, 0(%s)' % (b, a), 'stop: j stop']
        out += ['.data', '.balign 4', 'save: .space 128', 'data:'] + self.words(DATA) + self.words(STACK) + ['stack:'] + self.words(STACK) + ['end:']
        return '\n'.join(out) + '\n'


if __name__ == '__main__':
    sys.stdout.write(Program(int(sys.argv[1]), sys.argv[2:]).text())
