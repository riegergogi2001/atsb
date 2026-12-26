#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The folder for ISE is the one of this box: length of the preamp chain, balls, and the program inside. usage: test_stage.py <folder made by ise/stage.py>

The balls are compared with the pinout that is documented for the board (boxes/behringer-sd8/docs/fpga-pinout.md), and the gate of the build that looks at the digital
outputs is run on a report as ISE writes it, right and wrong."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from box import CHAIN, NAME, OUTPUTS

STAGE = Path(sys.argv[1])
DIGITAL = {'T13': 'aes_a_p', 'R13': 'aes_a_n', 'P12': 'aes_b_p', 'P13': 'aes_b_n'}
PINOUT = Path(__file__).resolve().parents[3] / 'behringer-sd8/docs/fpga-pinout.md'


def gate(top, rows):
    """What check_reports.sh says of a pad report with these (ball, signal) on the four balls."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / 'top.v').write_text(top)
        lines = ['|Pin Number|Signal Name|Pin Usage|Direction|IO Standard|Drive (mA)|Slew Rate|']
        lines += [f'|{ball}|{net}|IOB|OUTPUT|LVCMOS33|6|SLOW|' if net else f'|{ball}||IOB|UNUSED||||' for ball, net in rows.items()]
        (Path(d) / 'top_pad.txt').write_text('\n'.join(lines) + '\n')
        return subprocess.run(['sh', str(STAGE / 'check_reports.sh'), 'aes', d], capture_output=True).returncode == 0


top, ucf = (STAGE / 'top.v').read_text(), (STAGE / 'top.ucf').read_text()
assert re.findall(r'parameter CHAIN = (\d+)', top) == [str(CHAIN)], 'length of the preamp chain'
assert (top.splitlines()[0] == '`define AES_PINS_OFF') == (OUTPUTS == 8)
balls = {ball: net for net, ball in re.findall(r'^NET "([^"]+)"\s+LOC = (\w+)', ucf, re.M)}
documented = {ball: net for ball, net in re.findall(r'^\| (\w+) \| `([^`]+)` \|', PINOUT.read_text().split('## Connected but not declared')[0], re.M)}
documented['B6'] = 'adc_d1'                                  # the second converter of an SD16, an input on both
assert len(documented) == 44 + 1 and balls == {**documented, **(DIGITAL if OUTPUTS > 8 else {})}, set(balls.items()) ^ set(documented.items())
assert re.search(r'^NET "ada_soen_n"\s+LOC = L2 ', ucf, re.M), 'the ball that keeps 48 V off'
none = dict.fromkeys(DIGITAL, '')
assert (gate(top, DIGITAL), gate(top, none)) == ((True, False) if OUTPUTS > 8 else (False, True)), 'gate of the digital outputs'
program = b''.join(int(line[1:], 16).to_bytes(4, 'little') for n in range(6) for line in (STAGE / f'fw{n or ""}.hex').read_text().split())
other = {'SD16': b'SD8-', 'SD8': b'SD16-'}[NAME]             # as names on the network begin: three letters alone turn up by chance in 38 KB
assert NAME.encode() + b'-' in program and other not in program, 'the program of another box'
# What ISE sees of the digital outputs, once `ifdef is worked out.
seen = subprocess.run(['iverilog', '-E', '-o', '-', str(STAGE / 'top.v')], capture_output=True, text=True, check=True).stdout
seen = re.sub(r'//.*', '', seen)
assert ('aes3_tx' in seen, len(re.findall(r'\boutput aes_', seen))) == ((True, 4) if OUTPUTS > 8 else (False, 0)), 'digital outputs in top.v'
image = (STAGE / 'image_name.txt').read_text()
assert re.fullmatch(r'behringer-%s-aoip-\d+\.\d+\.\d+\.bit\n' % NAME.lower(), image), image
# No folder is made for a program of a box that nobody knows.
with tempfile.TemporaryDirectory() as d:
    (Path(d) / 'built_with.txt').write_text('sd9 \n')
    refused = subprocess.run([sys.executable, str(Path(__file__).parent.parent / 'ise/stage.py'), d, d + '/out'], capture_output=True, text=True)
    assert refused.returncode and 'a program for sd9?' in refused.stderr and not (Path(d) / 'out').exists(), refused
print(f'stage: {NAME}, chain of {CHAIN} bits, {len(balls)} balls, the digital outputs {"driven" if OUTPUTS > 8 else "left alone"}')
