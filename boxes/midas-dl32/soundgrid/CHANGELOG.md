# Changelog of ATSB for SoundGrid, the firmware for the Midas DL32

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

Its sources are those of the SD16: [their changelog](../../behringer-sd16/soundgrid/CHANGELOG.md). This page lists what concerns the images of the DL32, and those of the Behringer S32 with the
Xilinx FPGA, which has the same gateware. Which of them have an image: [table](../../README.md).

## 1.7.2, revision B only, test release, 2026-12-31

**Simulated only, never written to a real one.** The clock of the converters is set up by the FPGA now: 64 x Fs to the clock chip and the ratio 8, as on the S32 with our AoIP, and nothing from the controller. A real DL32 with AoIP 0.3.5
showed "no converter clock, no sound" ([issue 8](https://github.com/riegergogi2001/atsb/issues/8), reported by magoostus, who found this way out for their own build first). There the chip got 1 x Fs and the settings of the
controller. SoundGrid 1.7.1 did the same, so the same is expected of it. Why these give no clock is not proven. Revision A runs with them and stays at 1.7.0.

## 1.7.1, revision B only, test release, 2026-12-29

**Simulated only, never written to a real one.** The network chips are looked for at every start, whichever type and address they have; the clock of the network has the numbers of the original image; memories of 4 bits no longer
use a mode that the FPGA has for wider ones only, parts of the program lie in them; an Ethernet address of its own; the web page says when the converters have no clock. [All changes](../../behringer-sd16/soundgrid/CHANGELOG.md). Revision A stays at 1.7.0.

## 1.7.0, test release, 2026-12-29

Simulated only: 1.6.2 ran on a real DL32, this version has not. For both revisions, and for the S32 with the Xilinx FPGA.

- **SAFETY: an output can no longer jump to full level when somebody patches in LV1.** Every version before can do that. It is the likely cause of the jump that was seen with 1.6.1 on a real DL32; no box has shown yet that it is the cause.
  So the advice stays: no loudspeakers and no earphones when you patch for the first time, and watch a meter.
- New revision: the outputs are in the order measured on a real S32 with the same original FPGA image. With 1.6.0 they would have come out of other sockets.
- Outputs that keep playing lose nothing at a patch, and two patches right behind each other silence nothing.
- The FPGA of the old revision was nearly full before. An image of it is offered only if every timing check of its build has passed: its manifest says so.
- The outputs on the two lines of 8 channels are muted for whole frames. A lost clock or another clock master while sound plays could cut a word behind its sign bit, one sample of up to full level: every image so far has this, both
  revisions and the S32. Found and mended in the simulation (`rtl/adda_s32.v` of the S32, `make sim-mute` there). The whole box of the old
  revision was simulated with it through its own pads: as DL32 the scenes `ionic`, `role` and `rates`, as S32 `ionic` and `role`, with Verilator.

## 1.6.2, not released, 2026-12-28

Old revision only. The program is that of 1.6.0.

- Inputs and outputs in the order that was measured on a real DL32. For the S32 that order is assumed.
- **Ran on one real DL32** with LV1 at 48 kHz, and the original firmware came back after it. On an S32: never.

## 1.6.1, not released

Old revision only. The first image that ran on a real DL32: the block RAMs of the processor are named one by one. The compiler had built them wrongly in 1.6.0. Inputs and outputs were in another order, and an output jumped to full
level at a patch; the likely cause is closed in 1.7.0.

## 1.6.0, not released, 2026-12-27

The first version. **Its images for the old revision, DL32 and S32, are faulty and were never released:** a real DL32 stayed dark. That of the new revision has another FPGA and does not have this fault, but its outputs were in a wrong order. It was not released either.
