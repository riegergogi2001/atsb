#!/usr/bin/env python3
# Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
# SD16 port: Rieger Gergő
"""Test of the clock control loop (fw/servo.c): convergence for several crystal errors and several network jitters, at
48 and 96 kHz. Usage: test_servo.py <servotest executable>"""
import re
import subprocess
import sys

# (crystal error in ppm, delay jitter in us, RMS frequency error accepted in ppm)
CASES = [(40, 0, 2), (40, 20, 3), (-100, 20, 3), (200, 20, 3), (0, 5, 2), (-30, 50, 6)]


def main():
    ok = True
    for rate, ppm, jitter, tol in [(r, *c) for r in (48000, 96000) for c in CASES]:
        out = subprocess.run([sys.argv[1], str(ppm), str(jitter), str(rate)], capture_output=True, text=True, check=True).stdout
        final, rms = (float(x) for x in re.search(r'final setting (\S+) ppm.*rms (\S+) ppm', out).groups())
        good = abs(final + ppm) < 3 * tol and rms < tol
        ok &= good
        print('%d kHz, crystal %+4d ppm, jitter %3d us: setting %+8.2f ppm, rest %.2f ppm rms  %s'
              % (rate // 1000, ppm, jitter, final, rms, 'right' if good else 'WRONG'))
    sys.exit(0 if ok else 1)


main()
