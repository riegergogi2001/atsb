#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Which instructions the processor has (base/sd16/rtl/cpu/rv32i.v), and whether a program keeps to them.

usage: check_instructions.py march <soc.v>                              the -march of the compiler for that processor
       check_instructions.py check <soc.v> <prefix of the tools> <program.elf> [<symbol at the end of the code>]

The processor does what it does not know in the wrong way or stops on it: an instruction of an extension that is switched off, or
of one that it never had (division, atomic, CSR), must not get into a program. The parameters of the processor are read where
they are set, in rtl/soc.v (`rv32i #(.ZCB(1), ...) cpu`), so the compiler and this check cannot disagree with the gateware.
The code is read up to the symbol: behind it lie constants, which the disassembler would take for instructions.
"""
import re
import subprocess
import sys

BASE = """lui auipc jal jalr beq bne blt bge bltu bgeu lb lh lw lbu lhu sb sh sw addi slti sltiu xori ori andi slli srli srai
          add sub sll slt sltu xor srl sra or and fence
          c.addi4spn c.lw c.sw c.nop c.addi c.jal c.li c.addi16sp c.lui c.srli c.srai c.andi c.sub c.xor c.or c.and c.j c.beqz c.bnez
          c.slli c.lwsp c.jr c.mv c.jalr c.add c.swsp""".split()
# What each parameter of rv32i.v adds. A name with two parameters needs both.
ADDED = {
    ('zcb',): 'c.lbu c.lhu c.lh c.sb c.sh c.zext.b c.not'.split(),
    ('zcmp',): 'cm.push cm.pop cm.popret cm.popretz cm.mva01s cm.mvsa01'.split(),
    ('zmmul',): 'mul mulh mulhsu mulhu'.split(),
    ('zmmul', 'zcb'): ['c.mul'],
}


def extensions(soc):
    """The extensions that the processor in `soc` (a soc.v) is built with, in the order of the compiler's -march."""
    found = re.search(r'\brv32i\s*(?:#\(([^;]*?)\))?\s*cpu\s*\(', open(soc).read())
    if not found:
        sys.exit(f'{soc}: no processor found')
    on = {name.lower() for name, value in re.findall(r'\.(\w+)\((\d+)\)', found.group(1) or '') if int(value)}
    return [e for e in ('zcb', 'zcmp', 'zmmul') if e in on]


def allowed(ext):
    return set(BASE).union(*(names for need, names in ADDED.items() if set(need) <= set(ext)))


def main():
    if sys.argv[1] == 'march':
        print('rv32ic' + ''.join('_' + e for e in extensions(sys.argv[2])))
        return
    soc, cross, elf = sys.argv[2:5]
    ext = extensions(soc)
    stop = []
    if len(sys.argv) > 5:
        symbols = subprocess.run([cross + 'nm', elf], capture_output=True, text=True, check=True).stdout
        stop = ['--stop-address=0x' + re.search(r'^(\w+) \w ' + re.escape(sys.argv[5]) + '$', symbols, re.M).group(1)]
    text = subprocess.run([cross + 'objdump', '-d', '-M', 'no-aliases'] + stop + [elf], capture_output=True, text=True, check=True).stdout
    ok, wrong = allowed(ext), {}
    for line in text.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\t[0-9a-f ]+\t(\S+)', line)
        if m and m.group(2) not in ok:
            wrong.setdefault(m.group(2), []).append(m.group(1))
    for name, places in sorted(wrong.items()):
        print(f'{elf}: {name}, which this processor ({" ".join(ext) or "RV32IC alone"}) does not have, {len(places)} times, first at {places[0]}')
    sys.exit(1 if wrong else 0)


if __name__ == '__main__':
    main()
