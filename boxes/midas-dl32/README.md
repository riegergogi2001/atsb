# Midas DL32

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

**Not supported yet.** There is no firmware here, and ATSB Flasher does not write this box. It exists in two revisions with different FPGAs, and an
image for the one must never go into the other.

| | Old revision | New revision |
|---|---|---|
| FPGA | Xilinx XC3S1400A, as in the SD8 and SD16 of revision A | Lattice LFE5U-25F, as in the S32 |
| USB identifiers | bootloader `26a0:0006` | not told apart by them yet: the official updater knows `26a0:0006` and `26a0:000d` |
| What is known | Julian Ruppel has a SoundGrid port of his own running on one: 32 inputs, 16 outputs, gain and 48 V from LV1. [His notes](docs/preamps-of-the-old-revision.md) | the official update gives it the FPGA image of the S32, but its [controller has another program](../../docs/original-updates.md) |
| Gain and 48 V | the original controller switches them, on a message from the FPGA, as in the SD16 | not known. The S32 firmware here replaces the program of the controller, and must not be written to a DL32 |

Planned: SoundGrid, AoIP, and both in one box, as for the [S32](../behringer-s32/s32flex-plus/README.md). Order, rules and steps: [plan for the DL boxes](../../docs/midas-dl-plan.md).
