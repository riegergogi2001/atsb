#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Puts everything that ../base/sd16/ise/build.sh needs into one flat folder: our gateware and the files of the sd16 target that it uses, the
program, the constraints, the checks. The build itself needs ISE 14.7 on a Linux computer: bash <folder>/build.sh <folder>

usage: stage.py <folder of the program: fw.hex to fw5.hex> <folder>

The box is the one that the program was built for (built_with.txt of its folder), so the two can never be mixed. For an SD8 the preamp chain has 72 bits, and
the digital outputs are left out: first line of top.v, which check_reports.sh looks for, and their four lines of the constraints. Without a constraint a ball is an
input with a pull-down (build.sh). Nothing in the finished image says which box it is for but the program inside. build.sh calls every one top.bit, so the name that it has to
get is in image_name.txt.

What of the sd16 target does not hold here is left out on the way:
  - the area group that keeps the block RAMs of its program in one column (19 of them do not fit there), and the check that they are there.
The pins, the clocks and the pads stay the same, those of both Ethernet ports and, of an SD16, of the digital outputs 9 to 12."""
import re
import shutil
import sys
from pathlib import Path

OURS = Path(__file__).resolve().parent.parent
SD16 = OURS / 'base/sd16'
CRYSTAL = 'TIMESPEC "TS_fpgaclk" = PERIOD "fpgaclk" 62.5 ns'


def without(path, pattern, count):
    """The text of a file without the `count` places that match; stops if the sd16 target has changed there."""
    text, n = re.subn(pattern, '', path.read_text(), flags=re.S | re.M)
    if n != count:
        sys.exit(f'{path} has changed: {n} matches of {pattern}')
    return text


def for_sd8(out):
    """Makes the gateware in `out`, that of the SD16, one for an SD8."""
    top, ucf = out / 'top.v', out / 'top.ucf'
    text, n = re.subn(r'(parameter CHAIN = )144,', r'\g<1>72,', top.read_text())
    lines = ucf.read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.startswith('NET "aes_')]
    if n != 1 or len(lines) - len(kept) != 4:
        sys.exit('top.v or sd16.ucf has changed: the length of the chain or the digital outputs are not where they were')
    top.write_text('`define AES_PINS_OFF\n' + text)
    ucf.write_text(''.join(kept))


def main():
    program, out = Path(sys.argv[1]), Path(sys.argv[2])
    box = (program / 'built_with.txt').read_text().split()[0]
    if box not in ('sd16', 'sd8'):
        sys.exit(f'{program}: a program for {box}?')
    out.mkdir(parents=True, exist_ok=True)
    for name in re.findall(r'"(.*)"', (OURS / 'ise/top.prj').read_text()):
        found = list((OURS / 'rtl').rglob(name)) or list((SD16 / 'rtl').rglob(name))
        if len(found) != 1:
            sys.exit(f'{name}: found {len(found)} times')
        shutil.copy(found[0], out)
    for path in [OURS / 'rtl/eth/crc2b_function.v', OURS / 'ise/top.prj'] + [SD16 / 'ise' / n for n in ('top.xst', 'build.sh', 'pads.txt')] + \
                [program / f'fw{n or ""}.hex' for n in range(6)]:
        shutil.copy(path, out)
    # The crystal has 62.5 ns. Said to have 60, the tools must be 4 % faster than needed: six layouts of 0.2.0 then had 0.48 to 0.57 ns to spare at
    # 100 MHz, against 0.09 with the true value. The reports therefore show the slack to 9.6 ns; add 0.4 for that to 10.
    ucf = without(SD16 / 'constraints/sd16.ucf', r'^[^\n#]*AREA_GROUP[^\n]*\n', 2)
    if ucf.count(CRYSTAL) != 1:
        sys.exit('sd16.ucf has changed: the period of the crystal is not where it was')
    (out / 'top.ucf').write_text(ucf.replace(CRYSTAL, CRYSTAL.replace('62.5', '60')))
    (out / 'check_reports.sh').write_text(without(SD16 / 'ise/check_reports.sh', r'^    least=14;.*?top_map\.mrp \|\| exit 1\n', 1))
    if box == 'sd8':
        for_sd8(out)
    version = '.'.join(re.findall(r'#define FW_(?:MAJOR|MINOR|PATCH)\s+(\d+)', (OURS / 'fw/version.h').read_text()))
    image = f'behringer-{box}-aoip-{version}.bit'
    (out / 'image_name.txt').write_text(image + '\n')
    print(f'for ISE: {out}, box {box}. The image that comes out as top.bit has to be called {image}')


if __name__ == '__main__':
    main()
