#!/usr/bin/env python3
# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Reads the log of the Statime follower: it must have taken our leader and stayed with it, and its own clock must keep our time.
usage: check.py <log>. The limits are wide: both ends take their time stamps in software, on a busy machine."""
import re
import sys

text = re.sub(r'\x1b\[[0-9;]*m', '', open(sys.argv[1], encoding='utf-8', errors='replace').read())
states = re.findall(r'new state for port 1: (\w+) -> (\w+)', text)
offsets = [float(x) / 1000 for x in re.findall(r' offset: Some\(Duration \{ inner: (-?[\d.]+)', text)]
delays = [float(x) / 1000 for x in re.findall(r' delay: Some\(Duration \{ inner: (-?[\d.]+)', text)]
late = sorted(offsets[len(offsets) // 2:])
print('statime: %s; %d Syncs used, %d answers' % (', '.join('%s to %s' % s for s in states), len(offsets), len(delays)))
assert states and states[-1][1] == 'Slave' and sum(s[1] == 'Slave' for s in states) == 1, 'it did not stay with our leader'
assert len(offsets) > 150 and len(delays) > 20, 'too few messages used'
middle = late[len(late) // 2]
print('statime: second half: offset %.1f us in the middle, 90 %% between %.1f and %.1f; path %.1f us' %
      (middle, late[len(late) // 20], late[-len(late) // 20 - 1], sorted(delays)[len(delays) // 2]))
assert abs(middle) < 200, 'its clock does not have our time'
