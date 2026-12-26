# Later: the touring boxes of Midas

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**An idea for later. Nothing has been built, and ATSB Flasher does not know these boxes.** They are the large ones for the PRO, XL8 and Heritage-D consoles. One of them costs many times an SD16, so nothing is written to one
before the open questions below have answers.

| Box | What it is | How known |
|---|---|---|
| DL251 | 48 inputs, 16 outputs, 3 AES50 ports, Ethernet for control | External: Midas |
| DL231 | 24 inputs with two preamps each, 24 outputs, 4 AES50 ports, Ethernet for control, 48 and 96 kHz | External: Midas |
| DL151, DL152, DL153, DL154, DL155 | smaller boxes of the same family | External: named by dealers as usable with the Heritage-D |
| DL431 | splitter: 24 inputs with three preamps each, AES50 | External: Midas |
| DL351, DL451 | frames for cards: up to 64 x 64 and 24 x 24 | External: Midas |
| FPGA, processor, how they are updated, way back to the original firmware | **Unknown** | an updater of Midas for the DL231 and DL251 exists |

## Two ways

| | A. A bridge beside the box | B. A firmware in the box |
|---|---|---|
| Idea | the box keeps its original firmware and speaks AES50, as with a console. A small, cheap box with a firmware of ours, such as an SD16, turns AES50 into SoundGrid or into a Dante-compatible network | the firmware of the box itself is replaced |
| If it goes wrong | the small box is lost at worst | the expensive one |
| Works with | perhaps every box with AES50, also of other makers | one model and revision each |
| Unknown | AES50 on the SD16: there is no gateware for it here. How gain and 48 V are set over it. How many channels fit | nearly everything |

**A comes first.** B is only worth thinking about if A cannot do it.

## Before anything is tried

1. Audio over AES50 between an SD16 and another cheap box, for example an S16, with gain and 48 V switched from there. No touring box is needed for that.
2. Then a touring box with its original firmware, and only audio to begin with: 48 V off, no loudspeaker.
3. For B, on top of that: the same [rules and steps](midas-dl-plan.md#rules) as for the small DL boxes, a proven way back, and a unit that its owner can afford to lose.

**You have one, or know how they work inside?** [Tell us](https://github.com/riegergogi2001/atsb/issues/new/choose). Do not open it and do not write anything to it.
