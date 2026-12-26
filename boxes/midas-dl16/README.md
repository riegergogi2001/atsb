# Midas DL16

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**Not supported yet.** There is no firmware here, and ATSB Flasher does not write this box. It exists in two revisions with different FPGAs, and an image for the one must never go into the other.

| | Old revision | New revision | How known |
|---|---|---|---|
| FPGA | Xilinx XC3S1400A, as in the SD8 and SD16 of revision A | Lattice LFE5U-25F, as in the S32 with the Lattice FPGA | [official update](../../docs/original-updates.md) |
| USB in update mode | `26a0:0005` | `26a0:000c` | numbers from the update; which is which is Inferred |
| Pins, preamp chain, 48 V, outputs at power-on | Unknown | Unknown | |
| Way back to the original firmware | the official update of Midas, not tried here | the same | |

The Behringer S16 is related to it. Planned: SoundGrid and AoIP. Order, rules and steps: [plan for the DL boxes](../../docs/midas-dl-plan.md).
