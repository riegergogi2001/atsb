# Changelog of ATSB for SoundGrid, the firmware for the SD8

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

Its sources are those of the SD16, and so are its versions: [their changelog](../../behringer-sd16/soundgrid/CHANGELOG.md).

## 1.5.0, test release, 2026-12-26

**Simulated only, never run on a real SD8.** At 88.2 and 96 kHz all 8 inputs go to LV1 and to a recorder beside it. The recorder got no sound before.

## 1.4.0, 2026-12-26

First version for the SD8. **Simulated only, never run on a real SD8.**

- The firmware of the SD16 1.4.0 with 8 inputs: 44.1 to 96 kHz, port B as the backup of port A, gain in steps of 1 dB, web page, safe mode.
- The preamp chain has 72 bits. A word of any other length switches no gain and no 48 V.
- No gain and no 48 V is taken for a channel above 8, neither from LV1 nor from the web.
