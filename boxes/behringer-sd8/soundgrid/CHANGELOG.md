# Changelog of ATSB for SoundGrid, the firmware for the SD8

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

Its sources are those of the SD16, and so are its versions: [their changelog](../../behringer-sd16/soundgrid/CHANGELOG.md).

## 1.7.2, revision B only, test release, 2026-12-31

**CAUTION: gain and 48 V are unlocked. Simulated only, never measured with this version: test with caution**, by the three steps of the [changelog of the sources](../../behringer-sd16/soundgrid/CHANGELOG.md), which has all changes.

## 1.7.1, revision B only, test release, 2026-12-29

**Simulated only.** Two faults that owners of a real SD8 revision B found: no link and no web page, and input 1 at input 9. A box without a converter clock says so. [All changes](../../behringer-sd16/soundgrid/CHANGELOG.md). Revision A stays at 1.7.0.

## 1.7.0, test release, 2026-12-29

**Simulated only, never run on a real SD8.** The changes are those of the SD16.

- **SAFETY: an output can no longer jump to full level when somebody patches in LV1.** Every version before can do that.
- Outputs that keep playing lose nothing at a patch, and two patches right behind each other silence nothing.

## 1.6.0, not released

**Simulated only, never run on a real SD8.** The changes are those of the SD16.

- **Known, likely cause closed in 1.7.0:** with 1.6.1, a build of the same sources for the Midas DL32, an output of a real DL32 jumped to full level at the moment of a patch. No loudspeakers and no earphones when you patch.
- **LV1 always comes first at 88.2 and 96 kHz**, also beside a computer with a small driver buffer.
- **The outputs wait as long as LV1 asks for**, so that several boxes can play together.

## 1.5.0, test release, 2026-12-26

**Simulated only, never run on a real SD8.** At 88.2 and 96 kHz all 8 inputs go to LV1 and to a recorder beside it. The recorder got no sound before.

## 1.4.0, 2026-12-26

First version for the SD8. **Simulated only, never run on a real SD8.**

- The firmware of the SD16 1.4.0 with 8 inputs: 44.1 to 96 kHz, port B as the backup of port A, gain in steps of 1 dB, web page, safe mode.
- The preamp chain has 72 bits. A word of any other length switches no gain and no 48 V.
- No gain and no 48 V is taken for a channel above 8, neither from LV1 nor from the web.
