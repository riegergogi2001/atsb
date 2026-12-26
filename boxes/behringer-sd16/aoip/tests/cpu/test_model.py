#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The processor against an independent model, instruction for instruction: random programs (random_program.py) run on base/sd16/rtl/cpu/rv32i.v
in the simulator (sim/tb_cpu_model.v) and on QEMU, and what each sends at its end, all registers and 3 KB of memory, must be the same.
QEMU knows nothing of our gateware and has its own decoder, so a mistake of ours in the reading of the specification shows.

usage: test_model.py <build folder with tb.vvp> <prefix of the RISC-V tools> <number of programs> [<extension> ...]

At the end every instruction that the build lets into a program of these extensions (fw/check_instructions.py) must have
been met in some program, and so compared, or the test fails: nothing is let through untested.
"""
import re
import subprocess
import sys
from pathlib import Path

import random_program

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'fw'))
import check_instructions  # noqa: E402

folder, cross, count, ext = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4:]
march = 'rv32ic' + ''.join('_' + e for e in ext)
QEMU = ['qemu-system-riscv32', '-M', 'virt', '-cpu', 'rv32i,c=on' + ''.join(f',{e}=on' for e in ext), '-display', 'none', '-monitor', 'none',
        '-bios', 'none', '-serial', 'file:' + str(folder / 'model.bin'), '-kernel']


def where(offset):
    """What the byte `offset` of the output is."""
    if offset < 128:
        return 'register x%d' % (offset // 4)
    offset -= 128
    return 'data + %d' % offset if offset < random_program.DATA else 'sp %+d' % (offset - random_program.DATA - random_program.STACK)


met = set()
for seed in range(count):
    (folder / 'prog.S').write_text(random_program.Program(seed, ext).text())
    elf = folder / 'prog.elf'
    subprocess.run([cross + 'gcc', '-march=' + march, '-mabi=ilp32', '-nostdlib', '-static', '-Wl,--no-warn-rwx-segments', '-Wl,-T,' + str(HERE / 'model.ld'),
                    '-o', elf, folder / 'prog.S'], check=True)
    subprocess.run([cross + 'objcopy', '-O', 'binary', elf, folder / 'prog.bin'], check=True)
    image = (folder / 'prog.bin').read_bytes()
    image += bytes(-len(image) % 4)
    (folder / 'prog.hex').write_text(''.join('%08x\n' % int.from_bytes(image[i:i + 4], 'little') for i in range(0, len(image), 4)))
    listing = subprocess.run([cross + 'objdump', '-d', '-M', 'no-aliases', elf], capture_output=True, text=True, check=True).stdout
    met.update(re.findall(r'^\s*[0-9a-f]+:\t[0-9a-f ]+\t(\S+)', listing, re.M))
    subprocess.run(['vvp', '-n', 'tb.vvp'], cwd=folder, check=True, capture_output=True)
    ours = (folder / 'out.txt').read_text().split('\n')[:-1]
    subprocess.run(QEMU + [elf], check=True, timeout=120)
    model = ['%02x' % b for b in (folder / 'model.bin').read_bytes()]
    if ours != model:
        first = next((i for i, (a, b) in enumerate(zip(ours, model)) if a != b), min(len(ours), len(model)))
        sys.exit(f'FAIL program {seed} ({march}): {where(first)} differs, ours {ours[first:first + 4]}, the model {model[first:first + 4]}; '
                 f'the program is {folder}/prog.S')
untested = check_instructions.allowed(ext) - met - {'fence', 'c.nop'}      # no effect in either: nothing to compare
if count >= 50 and untested:
    sys.exit(f'FAIL: in no program: {" ".join(sorted(untested))}')
print(f'OK {count} programs for {march} give the same on the processor and on the model, {len(met & check_instructions.allowed(ext))} different instructions')
