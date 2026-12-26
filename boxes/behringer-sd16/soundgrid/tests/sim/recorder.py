# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""Scenario `recorder` of test_top.py: at 88.2 and 96 kHz a computer records beside the LV1 server, which gets all 16 inputs.

In each step the line is as full as the program lets it get (LINE_BYTES in fw/sg_config.c) with one packet size, and all 4 streams are in
use. The recorder is listed first, and must be sent last. rates.py checks every sample of both, that no packet is missing and that the outputs go on, and
test_top.py that the processor still answers and when each packet leaves."""
from rates import A, B, REC, SERV

LV1 = [(SERV, 1, 1, A), (SERV, 2, 2, B)]


def beside(channels):
    """The server, `channels` of the first inputs to the recorder, and the clock stream that it needs."""
    return [(REC, 0, 4, list(range(channels)))] + LV1 + [(REC, 3, 6, [])]


# As rates.STEPS. The last one is 48 kHz: test_top.py looks at the PLL at the end.
STEPS = [(44100, 0x55550005, 16, 80, beside(10), [0] * 4),
         (96000, 0x11110001, 8, 160, beside(5), [0] * 4),            # 3,888 of 4,000 bytes
         (88200, 0x22220002, 16, 160, beside(10), [0] * 4),          # 3,928
         (96000, 0x33330003, 32, 160, beside(11), [0] * 4),          # 3,756; a packet takes no 12th channel
         (48000, 0x44440004, 16, 80, beside(10), [0] * 4)]
