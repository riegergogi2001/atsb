#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The folder for ISE is the one of this board: every pad has its ball and no other, nothing drives a ball that the way back to the original firmware needs, and the
program is that of the box. usage: test_on_board.py <board> aoip|soundgrid <folder made by ise/stage.py or on_board.py>

BALLS is the list of the balls written a second time, on purpose: it comes from the reading of the original image and not from the constraint file."""
import re
import subprocess
import sys
from pathlib import Path

BOX, KIND, STAGE = sys.argv[1], sys.argv[2], Path(sys.argv[3])
COMMON_OUT = 'C16 F16 F15 F14 K14 N16 N14 P16 C11 E14 E16 T14 P8 P9 T7 T10'           # Ethernet, MDC and MDIO, MISO, PLL: as on the SD16
COMMON_IN = 'T8 D16 C15 D14 D15 L14 L16 M15 M16 R14 P10 R5 T4 R9'
BALLS = {'dl16': (COMMON_OUT + ' C4 A5 C5 C7 K3 K1 L3 M3 N3 C6 L2 T12', COMMON_IN + ' A6 B6 E4 P11 L1 A7'),
         'dl32': (COMMON_OUT + ' C4 A5 C5 C7 M1 N1 N2 R1 P1 P2 F1 G1 G2 H1 H3 J1 J2 K1 K3 L1 L2', COMMON_IN + ' C1 D1 E1 E4 P11 T12')}
# Balls with a part in the configuration of the FPGA, and of its flash. Those that a board must drive because the original does, with the reason:
CONFIGURATION = {'A2': 'PROG_B', 'T15': 'DONE', 'T12': 'INIT_B', 'P4': 'M0', 'N4': 'M1', 'R2': 'M2', 'P5': 'VS0', 'N6': 'VS1', 'T3': 'VS2', 'R14': 'CCLK', 'P10': 'MOSI', 'T14': 'DIN',
                 'T2': 'CSO_B', 'D5': 'PUDC_B', 'A15': 'TCK', 'B1': 'TDI', 'B16': 'TDO', 'B2': 'TMS'}
PULLS = {'dl16': {'A6': 'PULLDOWN', 'B6': 'PULLDOWN', 'A7': 'PULLUP', 'L1': 'PULLUP', 'E4': 'PULLUP'},         # of the original image; none on any other ball in use, a pull-down on the rest
         'dl32': {'C1': 'PULLDOWN', 'D1': 'PULLDOWN', 'E1': 'PULLDOWN', 'E4': 'PULLDOWN', 'T12': 'PULLUP'}}
# INIT_B rests high: the original drives it so for good, a pull-up holds the same level and never fights the configuration. No other ball of the configuration may have a pull resistor.
HELD_HIGH = {'dl16': set(), 'dl32': {'T12'}}
ALLOWED = {'dl16': {'T14': 'MISO of the bus of the controller, only while it selects the FPGA (sim/dl16_tb.v)',
                          'T12': 'the answers of the two boards to the controller, the same function of the same two inputs as in the original'},
           'dl32': {'T14': 'MISO of the bus of the controller, only while it selects the FPGA'}}
# What stands in the board file whatever else changes: the line of the preamps that passes through; on a DL32 the FPGA has none.
BOARD_SAYS = {'dl16': (r'assign serial_card_a = serial_in, serial_card_b = serial_in;',), 'dl32': (r'\.ada_soen_n\(\)', r'\.u1rx\(init_b\)')}

out, inputs = (set(s.split()) for s in BALLS[BOX])
ucf, top, board = ((STAGE / n).read_text() for n in ('top.ucf', 'top.v', 'board.v'))
placed = {n: b for n, b in re.findall(r'^NET "([^"]+)"\s+LOC = (\w+)', ucf, re.M)}
assert len(set(placed.values())) == len(placed), 'a ball twice'
driven = {b for n, b, rest in re.findall(r'^NET "([^"]+)"\s+LOC = (\w+)(.*)$', ucf, re.M) if 'DRIVE' in rest}
assert (driven, set(placed.values()) - driven) == (out, inputs), (driven ^ out, (set(placed.values()) - driven) ^ inputs)
assert driven & set(CONFIGURATION) == set(ALLOWED[BOX]), 'a ball of the configuration is driven'
pulls = {b: rest for b, rest in re.findall(r'LOC = (\w+)[^;]*\| (PULLUP|PULLDOWN|KEEPER);', ucf)}
assert pulls == PULLS[BOX] and set(pulls) & set(CONFIGURATION) == HELD_HIGH[BOX], pulls

# The ports of the module, as ISE sees it, and their directions.
seen = subprocess.run(['iverilog', '-E', '-o', '-', str(STAGE / 'board.v')], capture_output=True, text=True, check=True).stdout
ports = {}
for way, width, name in re.findall(r'\b(input|output|inout)\s+(?:\[(\d):0\]\s*)?(\w+)', re.sub(r'//.*', '', seen).split(');', 1)[0]):
    for one in ([f'{name}<{n}>' for n in range(int(width) + 1)] if width else [name]):
        ports[one] = way
assert set(ports) == set(placed), set(ports) ^ set(placed)
assert {placed[n] for n, way in ports.items() if way != 'input'} == driven, 'a pad has another direction than its line in the constraints'
assert all(re.search(p, seen) for p in BOARD_SAYS[BOX]), 'serial line'

# No way to the configuration logic but the test port, and none to the flash.
whole = ''.join((STAGE / n).read_text() for n in re.findall(r'"(.*)"', (STAGE / 'top.prj').read_text()))
assert not re.search(r'\b(ICAP|STARTUP|CAPTURE|SPI_ACCESS|MULTIBOOT)(_SPARTAN\w*)?\s+(#|\w+\s*\()', re.sub(r'//.*', '', whole)), 'something can reload the FPGA or reach its flash'
bitgen = next(line for line in (STAGE / 'build.sh').read_text().splitlines() if line.startswith('step bitgen'))
assert re.findall(r'-g (\S+)', bitgen) == ['ConfigRate:25', 'DriveDone:Yes', 'Compress', 'UnusedPin:Pulldown'], 'these give the settings that the original image has'

inner = subprocess.run(['iverilog', '-E', '-o', '-', str(STAGE / 'top.v')], capture_output=True, text=True, check=True).stdout
assert top.splitlines()[0] == '`define AES_PINS_OFF' and '.mb_wd(mb_wd)' in inner, 'the digital outputs, or a lock of the messages'
assert '-top board\n' in (STAGE / 'top.xst').read_text()
names = {n for k, n in re.findall(r'^(NET|INST) "([^"]+)"', ucf, re.M)} - set(placed)
JTAG = () if '`define NO_JTAG' in top else ('drck2', 'upd')
assert names == {f'unit/{n}' for n in ('pll_clk', 'clk16', 'clk', *JTAG) + (('cpu/rom/r?/Mrom*',) if KIND == 'soundgrid' else ())}, names
assert (ucf.count('TIMESPEC'), ucf.count('60 ns')) == (7 if JTAG else 6, 1), 'the limits'
print(f'stage: board of the {BOX}, {KIND}, {len(placed)} balls, {len(driven)} of them driven')
