# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""What the outputs of the simulated unit played, for test_system.py: the analogue ones as the DAC got them (dac.txt), the digital ones
as a receiver finds them on the wires (aes.txt, read by aes3.py of the sd16 target). Both become one list for each output:
(time in ns, sample), a sample signed."""
import sys

from box import OUTPUTS
from cosim import SD16

sys.path.insert(0, str(SD16 / 'tests' / 'sim'))
import aes3  # noqa: E402

RAMP = 130                                                   # samples until the level is up after an opening: 128 of level.v, and two


def signed(v):
    return v - (1 << 24) if v >> 23 else v


def analogue(folder):
    """Outputs 1 to 8."""
    lines = [[int(x) for x in line.split()] for line in open(folder / 'dac.txt')]
    return [[(line[-1], line[1 + out]) for line in lines] for out in range(8)]


def digital(folder):
    """Outputs 9 to 12, and for each pair the rates that its channel status says, one for each block with its time. The pulses are measured in
    cycles of the PLL: so a fault of the stream is seen also while the rate changes, and the time of a frame is looked up. None where the box
    does not offer them."""
    if OUTPUTS == 8:
        return [], []
    cycles, mirrored = aes3.wires(folder / 'aes.txt', 5)
    assert mirrored, 'the two wires of a digital output are not opposite'
    times, outputs, rates = aes3.wires(folder / 'aes.txt')[0], [], []
    for count, time in zip(cycles, times):
        when = dict(zip(count, time))
        frames = aes3.frames(count)
        assert all(s.valid and not s.user for f in frames for s in f[2:]), 'a digital sample is not valid'
        for side in (2, 3):
            outputs.append([(when[f[0]] / 1000, signed(f[side].pcm)) for f in frames])       # aes.txt has ps
        rates.append([(when[frames[k][0]] / 1000, aes3.says(status)) for k, status in aes3.blocks(frames)])
    return outputs, rates


def check(played, begin, end, wanted):
    """One output between `begin` and `end`: it opens, its level goes up, then every sample is the next one of the sender without a hole.
    `wanted(date)` is the sample of the sender for the low 20 bits of a date. Returns when it opened, and the time and the date of the first
    sample at full level."""
    part = [(t, v) for t, v in played if begin <= t < end]
    first = next(i for i, (t, v) in enumerate(part) if v)
    whole = first + RAMP
    date = part[whole][1] & 0xfffff
    for i in range(first, len(part)):
        s = wanted(date + i - whole)
        assert (part[i][1] == s) if i >= whole else (0 <= part[i][1] <= s), (i, part[i], s)
    assert len(part) - whole >= 48, 'too short to judge: %d samples' % (len(part) - whole)
    return part[first][0], part[whole][0], date


def silent(played, begin, end):
    part = [v for t, v in played if begin <= t < end]
    return len(part) > 20 and not any(part)
