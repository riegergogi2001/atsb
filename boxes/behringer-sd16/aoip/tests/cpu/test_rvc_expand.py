# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Checks base/sd16/rtl/cpu/rvc_expand.v on all 49,152 compressed codes, with the disassembler of the toolchain as the reference: the
code and the 32-bit instruction made of it must read the same, and a code that is not RV32C must give no instruction.

usage: test_rvc_expand.py <expanded.txt, written by sim/tb_rvc_expand.v> <prefix of the RISC-V tools> [<architecture>]

<architecture>: what the expander was built for, rv32ic if it is not given; rv32ic_zcb for the one with ZCB = 1.
"""
import collections
import re
import struct
import subprocess
import sys
from pathlib import Path

table = Path(sys.argv[1])
cross = sys.argv[2]
arch = sys.argv[3] if len(sys.argv) > 3 else "rv32ic"
NONE = "none"
ADDI16SP_0 = "6101"                  # reserved, but the disassembler shows it as an instruction


def disassemble(name, data):
    """Text of the instruction at each multiple of 4 of `data`, which is code for an RV32IC processor."""
    raw, obj = table.with_name(name + ".bin"), table.with_name(name + ".o")
    raw.write_bytes(data)
    subprocess.run([cross + "gcc", "-march=" + arch, "-mabi=ilp32", "-c", "-x", "assembler", "-", "-o", obj],
                   input=f'.text\n.incbin "{raw}"\n', text=True, check=True)
    out = subprocess.run([cross + "objdump", "-D", "-z", "-m", "riscv:rv32", "-M", "arch=" + arch, "-j", ".text", obj], capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\t[0-9a-f ]+\t(.*)", line)
        if m and int(m[1], 16) % 4 == 0:
            found[int(m[1], 16) // 4] = normal(m[2])
    return found


def normal(text):
    """One spelling for what the disassembler writes differently for the two lengths of an instruction."""
    text = " ".join(re.sub(r"[#<].*", "", text).split())
    # Shifts by 32 and more are reserved in RV32C, the disassembler shows them all the same.
    if re.match(r"unimp|\.|c\.unimp|(c\.)?s(ll|rl|ra)i .*,0x[23]\w$", text):
        return NONE
    # Hints, which change no register: the short form keeps its prefix, and sometimes leaves out the source.
    text = re.sub(r"^c\.", "", text)
    text = re.sub(r"^(slli|srli|srai) (\w+),(0x\w+)$", r"\1 \2,\2,\3", text)
    text = re.sub(r"^nop (-?\d+)$", r"li zero,\1", text)
    text = re.sub(r"^add (\w+),(\w+)$", r"add \1,\1,\2", text)
    text = re.sub(r"^addi (\w+),(\w+),0$", r"mv \1,\2", text)
    text = re.sub(r"^add (\w+),zero,(\w+)$", r"mv \1,\2", text)       # C.MV is an ADD, not the ADDI of the long `mv`
    return "nop" if text == "li zero,0" else text


rows = [line.split() for line in table.read_text().splitlines()]
assert len(rows) == 3 * 2 ** 14, f"{len(rows)} codes"
short = disassemble("short", b"".join(struct.pack("<HH", int(c, 16), 1) for c, _ in rows))
long = disassemble("long", b"".join(struct.pack("<I", int(i, 16)) for _, i in rows))
kinds, wrong = collections.Counter(), 0
for k, (code, instruction) in enumerate(rows):
    if code == ADDI16SP_0:
        short[k] = NONE
    kinds[short[k].split()[0]] += 1
    if short[k] != long[k] or (short[k] == NONE) != (instruction == "00000000"):
        wrong += 1
        if wrong <= 20:
            print(f"{code}: {short[k]}; expanded to {instruction}: {long[k]}")
print(", ".join(f"{n} {k}" for k, n in kinds.most_common()))
print(f"ERROR: {wrong} codes" if wrong else f"OK {len(rows)} compressed codes")
sys.exit(wrong > 0)
