# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""The box that is tested: BOX=sd16 (without it), sd8 or s32, as the Makefile exports it. Its numbers are written here a second time on purpose and not read from
fw/box.h: a wrong number there must fail."""
import os

BOX = os.environ.get('BOX') or 'sd16'
NAME, INPUTS, OUTPUTS, ANALOGUE = {'sd16': ('SD16', 16, 12, 8), 'sd8': ('SD8', 8, 8, 8), 's32': ('S32', 32, 16, 16)}[BOX]      # ANALOGUE: outputs with an XLR; those above are digital
GATE_INPUTS = max(INPUTS, 16)                                # the gateware counts its channels so: the first output comes behind them
GATE_OUTPUTS = max(OUTPUTS, 12)
# How the gateware goes through a sample (audio.v, and audio_s32.v of the S32), in cycles of 16 MHz: when the outputs are read, and when it rests. The SD8 has the gateware of the SD16.
READS, RESTS = (64, 112) if BOX == 's32' else (128, 152)
CHAIN = 9 * INPUTS                                           # bits of the preamp chain


def tx_slot(channel):
    """What AUD_TX_SLOT says of input `channel`, 0: silence. With 32 inputs bit 11 says that there is one, else bit 4."""
    return ((1 << 11 if GATE_INPUTS > 16 else 16) | channel - 1) if channel else 0


def ours(channel):
    """The input that stands for input `channel` of an SD16: itself if the box has it, else the one 8 below. 0 stays silence."""
    return (channel - 1) % INPUTS + 1 if channel else 0
