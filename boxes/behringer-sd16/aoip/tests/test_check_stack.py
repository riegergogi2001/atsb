#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""fw/check_stack.py on small programs whose depth is known, and on those that it must refuse.

usage: test_check_stack.py <prefix of the RISC-V tools> <folder for the files>
"""
import subprocess
import sys
from pathlib import Path

cross, folder = sys.argv[1], Path(sys.argv[2])
folder.mkdir(parents=True, exist_ok=True)
CHECK = Path(__file__).resolve().parent.parent / 'fw/check_stack.py'
# The start sets sp as that of the unit does. The constant behind the code reads as "addi sp, sp, -64".
START = '.text\n.globl _start\n_start:\n la sp, _start + 0x10000\n call main\n1: j 1b\n'
CONSTANT = '\n.section .rodata\n .word 0x7139\n'
SCRIPT = 'SECTIONS { .text 0 : { *(.text) code_end = .; *(.rodata) } }\n'


def run(body, room=100):
    """Exit code and text of the check for a program with `body` behind the start, which calls `main`."""
    source, elf, script = folder / 'prog.S', folder / 'prog.elf', folder / 'link.ld'
    source.write_text(START + body + CONSTANT)
    script.write_text(SCRIPT)
    subprocess.run([cross + 'gcc', '-march=rv32ic_zcb_zcmp', '-mabi=ilp32', '-nostdlib', '-static', '-Wl,--no-warn-rwx-segments', f'-Wl,-T,{script}',
                    '-o', elf, source], check=True)
    out = subprocess.run([sys.executable, CHECK, cross, elf, 'code_end', str(room)], capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


LEAF = 'leaf: addi sp, sp, -48\n addi sp, sp, 48\n ret\n'
MAIN = 'main: cm.push {ra, s0}, -16\n'
END = ' cm.popret {ra, s0}, 16\n'

code, said = run(MAIN + ' beqz a0, 1f\n call leaf\n1:' + END + LEAF)
assert code == 0 and 'stack: 64 of 100' in said and 'main 16 > leaf 48' in said, said
code, said = run(MAIN + ' call leaf\n' + END + LEAF, 63)
assert code != 0 and 'does not fit' in said, said
# A function that ends with a jump to another one: its own stack is free again by then.
code, said = run(MAIN + ' cm.pop {ra, s0}, 16\n j leaf\n' + LEAF)
assert code == 0 and 'stack: 48 of 100' in said, said
# More room in one arm of a branch only.
code, said = run(MAIN + ' bnez a0, 1f\n addi sp, sp, -80\n addi sp, sp, 80\n1:' + END)
assert code == 0 and 'stack: 96 of 100' in said, said
for body, why in ((MAIN + ' call main\n' + END, 'recursion'), (MAIN + ' jalr a0\n' + END, 'pointer'), ('main: mv sp, a0\n ret', 'sp is set'),
                  ('main: sub sp, sp, a0\n ret', 'sp is set'), (MAIN + ' call leaf\n' + END + 'leaf: j leaf\n', 'to itself'), ('main: addi sp, sp, -16\n ret', 'returns with 16')):
    code, said = run(body)
    assert code != 0 and why in said, (body, said)
print('OK stack: known depths found; too little room, recursion, calls through pointers, an unknown sp and a function that never ends refused')
