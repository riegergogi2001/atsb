# Changelog of ATSB for AoIP, the firmware for the Midas DL32

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

Its sources are those of the SD16: [their changelog](../../behringer-sd16/aoip/CHANGELOG.md). This page lists what concerns the images of the DL32, and those of the Behringer S32 with the
Xilinx FPGA, which has the same gateware. Which of them have an image: [table](../../README.md).

## 0.3.6, revision B only, test release, 2026-12-31

**Simulated only, never written to a real one.** The clock of the converters is set up by the FPGA now: 64 x Fs to the clock chip and the ratio 8, as on the S32 with our AoIP, and nothing from the controller. A real DL32 with AoIP 0.3.5
showed "no converter clock, no sound" ([issue 8](https://github.com/riegergogi2001/atsb/issues/8), reported by magoostus, who found this way out for their own build first). There the chip got 1 x Fs and the settings of the
controller. Why these give no clock is not proven. Revision A runs with them and stays at 0.3.4.

## 0.3.5, revision B only, test release, 2026-12-29

**Simulated only, never written to a real one.** The network chips are looked for at every start, whichever type and address they have; the clock of the network has the numbers of the original image; memories of 4 bits no longer
use a mode that the FPGA has for wider ones only, parts of the program lie in them; an Ethernet address of its own; the web page says when the converters have no clock. [All changes](../../behringer-sd16/aoip/CHANGELOG.md). Revision A stays at 0.3.4.

## 0.3.4, test release, 2026-12-29

**Simulated only, never written to a real one.** The fixes of the [SD16 0.3.4](../../behringer-sd16/aoip/CHANGELOG.md): faults that begin after 24.86 days without a break, port B that was not heard while port A is flooded, and a mute
that takes whole frames on the two lines of 8 output channels.

- New revision: the outputs are in the order measured on a real S32 with the same original FPGA image. With 0.3.2 they would have come out of other sockets.

## 0.3.3, not released

Old revision only. **Simulated only, never written to a real one.**

- Only the build differs from 0.3.2, the program is the same and still calls itself 0.3.2: the block RAMs that the compiler had built wrongly are named one by one, and inputs and outputs are in the order measured on a real DL32 with
  SoundGrid. For the S32 that order is assumed.

## 0.3.2, not released, 2026-12-27

The first version. **Its images for the old revision, DL32 and S32, are faulty and were never released.** That of the new revision has another FPGA and does not have this fault, but its outputs were in a wrong order. It was not released either.
