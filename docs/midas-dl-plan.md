# Plan for the Midas DL8, DL16 and DL32

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**Status: planned. Nothing has been built, and ATSB Flasher writes none of these boxes.** They cost more than an SD8 or SD16, and a wrong image can damage what is connected to them. So this page
comes before the first line of firmware: what is known, in which order, and where to stop.

## Which box first

| Order | Box | Why |
|---|---|---|
| 1 | [DL32](../boxes/midas-dl32/README.md), old revision (Xilinx) | the FPGA is the one of the SD16, and Julian Ruppel has a SoundGrid port of his own running on a real one |
| 2 | [DL16](../boxes/midas-dl16/README.md), old revision (Xilinx) | the same FPGA. Pins and preamp chain are not known |
| 3 | The new revisions of both (Lattice) | the FPGA of the S32 with the Lattice FPGA. First that firmware has to run well on a real S32 |
| 4 | [DL8](../boxes/midas-dl8/README.md) | exists with the Lattice FPGA only. Related to the SD8 revision B but with other pins, and there is no firmware for that one either |

The Behringer S16 is related to the DL16 and follows it.

The large boxes for the PRO, XL8 and Heritage-D consoles are another matter: [touring boxes](midas-touring-plan.md).

## Rules

1. **An image is for one model and one revision.** Boxes with the same FPGA have the same IDCODE, so nothing stops a wrong image but the person who writes it.
2. **The bootloader and the program of the original controller are not touched** in a first version. Only the FPGA image is replaced, as on the SD8 and SD16.
3. **The way back comes first.** Before an image of ours is written to a model for the first time, its official update has been written to that same unit and the unit has worked afterwards.
4. **The first unit is one that its owner can afford to lose**: used or already defective, never one that is needed for work.
5. **Its owner says yes to every single write.** No test and no program writes by itself.
6. **48 V stays off until it has been measured**, input by input. Which bit belongs to which input is never guessed.
7. **Nobody needs to open a box to help.** There is mains voltage inside: only qualified persons measure in an opened one.

## Steps

Each step ends with a result that is written down. Without it the next one does not begin.

| Step | Do | Go on only if |
|---|---|---|
| 1. Know the unit | model, revision, controller version, USB identifiers in update mode | they fit [the table](original-updates.md) |
| 2. Way back | write the official update with the program of the manufacturer | the box works as before, all inputs and outputs |
| 3. Facts | clocks, network, converters, preamp chain, mute and relays: measured, or from a named project | nothing that touches 48 V or the outputs is Inferred or Unknown |
| 4. Simulation | gateware and program together, faults and pulled cables included | every test passes |
| 5. First image | network and web page only. Outputs muted, no gain, no 48 V, nothing connected | it starts, and 0 V is measured on all inputs |
| 6. Way back again | the official update over our image | the box works as before |
| 7. Inputs | sound and gain, then 48 V on one input at a time with a meter on all of them | the right input each time, and no other |
| 8. Outputs | one at a time into a meter, never into a loudspeaker. Start, stop, change of the rate, pulled cable | no jump in level, no bang |
| 9. Long run | hours at each sample rate, then other owners with the same revision | no error. Only then its level can be **Proven** |

**Stop, and do not try again with a changed guess,** if the box does not start, does not come back in update mode, shows a voltage where none should be, or becomes hot. Power off and write down what happened.

## How to help now

- **You own one:** [tell us](https://github.com/riegergogi2001/atsb/issues/new/choose) the model, the firmware version it shows and, if you can, its USB identifiers in update mode. Cover the serial number. Do not write anything to it.
- **You have a defective one** that you could give or lend: that is what step 5 needs.
- **You know the hardware:** measurements and descriptions in your own words. No service manuals and no files of the manufacturer: [what may come in](../CONTRIBUTING.md#refused).
