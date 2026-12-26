#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""check_instructions.py on small programs: what the processor has passes, one instruction that it lacks is refused and
named, and constants behind the end of the code are not taken for instructions.

usage: test_check_instructions.py <rtl/soc.v> <prefix of the RISC-V tools> <folder for the files>
"""
import subprocess
import sys
from pathlib import Path

FW = Path(__file__).resolve().parent.parent / 'fw'
sys.path.insert(0, str(FW))
import check_instructions  # noqa: E402

soc, cross, folder = sys.argv[1], sys.argv[2], Path(sys.argv[3])
folder.mkdir(parents=True, exist_ok=True)
ext = check_instructions.extensions(soc)
march = subprocess.run([sys.executable, FW / 'check_instructions.py', 'march', soc], capture_output=True, text=True, check=True).stdout.strip()
assert march == 'rv32ic' + ''.join('_' + e for e in ext), march

# One line for each extension, each instruction of it once; `never` is what no parameter of the processor gives.
LINES = {
    'zcb': 'c.lbu a0, 1(a1)\n c.lhu a0, 2(a1)\n c.lh a0, 0(a1)\n c.sb a0, 3(a1)\n c.sh a0, 0(a1)\n c.zext.b a0\n c.not a0',
    'zcmp': 'cm.push {ra, s0-s1}, -16\n cm.pop {ra}, 16\n cm.popretz {ra, s0-s11}, 64\n cm.mva01s s0, s1\n cm.mvsa01 s0, s1\n cm.popret {ra}, 16',
    'zbb': 'andn a0, a1, a2\n orn a0, a1, a2\n xnor a0, a1, a2\n min a0, a1, a2\n minu a0, a1, a2\n max a0, a1, a2\n maxu a0, a1, a2\n'
           ' sext.b a0, a1\n sext.h a0, a1\n zext.h a0, a1\n rol a0, a1, a2\n ror a0, a1, a2\n rori a0, a1, 3\n rev8 a0, a1',
    'zmmul': 'mul a0, a1, a2\n mulh a0, a1, a2\n mulhsu a0, a1, a2\n mulhu a0, a1, a2',
}
NEVER = {'m': 'div a0, a1, a2', 'm ': 'remu a0, a1, a2', 'a': 'lr.w a0, (a1)', 'a ': 'amoadd.w a0, a1, (a2)', 'zicsr': 'csrr a0, mstatus',
         'zbb': 'clz a0, a1', 'zbb ': 'cpop a0, a1', 'zbb  ': 'orc.b a0, a1', 'zbs': 'bseti a0, a1, 3', 'zba': 'sh1add a0, a1, a2',
         'c': 'c.ebreak', '': 'ecall'}
BASE = 'add a0, a1, a2\n lw a0, 4(sp)\n beq a0, a1, _start\n jal _start\n c.mv a0, a1\n c.addi16sp sp, 16\n fence'


def refused(name, lines, arch, end='code_end'):
    """Assembles `lines` for `arch` and gives the names of the instructions that the check refuses."""
    source, elf, script = folder / (name + '.S'), folder / (name + '.elf'), folder / 'link.ld'
    # Constants behind the code, in its section as the programs have them: they read as a div and a fence.i.
    source.write_text(f'.text\n.globl _start\n_start:\n {lines}\n.section .rodata\n .word 0x02c5c533, 0x0000100f\n')
    script.write_text('SECTIONS { .text 0 : { *(.text) code_end = .; *(.rodata) } }\n')
    subprocess.run([cross + 'gcc', '-march=' + arch, '-mabi=ilp32', '-nostdlib', '-static', '-Wl,--no-warn-rwx-segments', f'-Wl,-T,{script}',
                    '-o', elf, source], check=True)
    out = subprocess.run([sys.executable, FW / 'check_instructions.py', 'check', soc, cross, elf] + ([end] if end else []),
                         capture_output=True, text=True)
    names = [line.split(': ')[1].split(',')[0] for line in out.stdout.splitlines()]
    assert (out.returncode != 0) == bool(names), out
    return names


everything = 'rv32imac_zicsr_zifencei_zba_zbb_zbs_zcb_zcmp'
assert refused('own', '\n '.join([BASE] + [LINES[e] for e in ext]), everything) == [], 'an instruction of the processor is refused'
assert 'div' in refused('constants', BASE, everything, end=None), 'without the end of the code the constants are read too'
for e, lines in LINES.items():
    names = refused('ext_' + e, lines, everything)
    assert (names == []) == (e in ext), (e, names)
for e, line in NEVER.items():
    assert len(refused('never', line, everything)) == 1, line
print(f'OK instructions: those of {march} pass, each of {len(NEVER)} others and of the extensions that are off is refused')
