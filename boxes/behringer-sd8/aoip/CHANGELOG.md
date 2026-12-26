# Changelog of ATSB for AoIP, the firmware for the SD8

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

Its sources are those of the SD16, and so are its versions: [their changelog](../../behringer-sd16/aoip/CHANGELOG.md).

## 0.3.2, test release, 2026-12-26

**Never run on a real SD8.** The fix of the SD16 0.3.2: a sender that refuses to change a running flow plays on after another patch.

## 0.3.1, 2026-12-26

First version for the SD8. **Never run on a real SD8.**

- The firmware of the SD16 0.3.1 with 8 inputs and 8 outputs: compatible with Dante, two networks, 44.1 to 96 kHz, gain and 48 V over the web page.
- The preamp chain has 72 bits. A word of any other length switches no gain and no 48 V.
- No gain, no 48 V and no channel above 8 is taken, neither from a controller nor from the web.
- Digital outputs are not offered: the balls that lead to the ULTRANET sockets are left alone.
