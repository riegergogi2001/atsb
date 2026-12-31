# Changelog

Every part has its own version and its own changelog: [versions and releases](docs/releasing.md). This page lists what changed for
the repository as a whole.

| Part | Changelog |
|---|---|
| ATSB Flasher | [flasher/CHANGELOG.md](flasher/CHANGELOG.md) |
| ATSB for SoundGrid, firmware for the Behringer SD16 | [its changelog](boxes/behringer-sd16/soundgrid/CHANGELOG.md) |
| ATSB for SoundGrid, firmware for the Behringer SD8 | [its changelog](boxes/behringer-sd8/soundgrid/CHANGELOG.md) |
| ATSB for AoIP, firmware for the Behringer SD16 | [its changelog](boxes/behringer-sd16/aoip/CHANGELOG.md) |
| ATSB for SoundGrid, firmware for the Midas DL32 and the older Behringer S32 | [its changelog](boxes/midas-dl32/soundgrid/CHANGELOG.md) |
| ATSB for AoIP, firmware for the Midas DL32 and the older Behringer S32 | [its changelog](boxes/midas-dl32/aoip/CHANGELOG.md) |
| S32Flex+ SoundGrid and AoIP, sources for the Behringer S32 | [its changelog](boxes/behringer-s32/s32flex-plus/CHANGELOG.md) |
| ATSB VSC, the virtual sound card for the Mac | [its page](mac-aoip/README.md) |

## ATSB Flasher 0.14.5, 2026-12-31

- **Live draws every box as its own model**: an SD8 was shown as an SD16 ([issue 10](https://github.com/riegergogi2001/atsb/issues/10)). The firmware is the same as in 0.14.4.
- The first real SD8 of revision B passed the [test list](boxes/behringer-sd8/docs/test-list-rev-b.md) up to the way back, with SoundGrid 1.7.1.

## ATSB Flasher 0.14.4, 2026-12-31

- **CAUTION: gain and 48 V are unlocked on every box.** They were locked off, or never asked for, on the Behringer SD8 and SD16 of revision B, the S16, and the Midas DL8 and DL16. **ATSB for SoundGrid 1.7.2 and ATSB for AoIP 0.3.6** have them, simulated only. Measure before you connect anything: [three steps](boxes/behringer-sd16/soundgrid/CHANGELOG.md).
- **Midas DL32 of revision B: the converters get their clock from our FPGA image.** A real one had no clock and no sound with AoIP 0.3.5 ([issue 8](https://github.com/riegergogi2001/atsb/issues/8)). Do not use 0.3.5 or 1.7.1 on it any more. An owner has sound with the same change in a build of their own; ours is simulated only.

## ATSB Flasher 0.14.3, 2026-12-30

- **Eleven touring boxes of Midas are shown as Planned**, each with a drawing of its blue front: DL151 to DL155, DL231, DL251, DL252, DL351, DL431 and DL451. There is no firmware for them and no date, and nothing can be written to them: [plan](docs/midas-touring-plan.md).

## ATSB Flasher 0.14.2, 2026-12-29

- **Every box of revision B but the S32: SoundGrid 1.7.1 and AoIP 0.3.5, simulated only.** The first two real SD8 of this revision showed two faults of ours ([issue 4](https://github.com/riegergogi2001/atsb/issues/4),
  [issue 6](https://github.com/riegergogi2001/atsb/issues/6)): no link and no web page, and input 1 at input 9. **Do not use 1.7.0 or 0.3.4 on revision B any more** ([issue 7](https://github.com/riegergogi2001/atsb/issues/7)). [What is new](boxes/behringer-sd16/soundgrid/CHANGELOG.md). Revision A does not change.
- The way back to the original 3.1 works on both of these SD8, by the word of their owners. The [test list](boxes/behringer-sd8/docs/test-list-rev-b.md) begins with who saw what.
- The [test image without audio](boxes/shared/first-test/README.md) and a [comparison of a finished Lattice image with its sources](boxes/shared/lattice/netlist/README.md), sources only.
- The check of a finished Lattice image asks for 3.3 V at every bank of balls, for no memory of 4 bits in a mode that the chip has for wider ones only, and sees every part of the chip that may not be in an image: `JTAGG` and some others it had passed over.

## ATSB Flasher 0.14.1, 2026-12-29

- **Behringer S32 with the Lattice FPGA: AoIP 0.4.0 and SoundGrid 0.2.3, simulated only.** AoIP keeps what somebody has set over power-off, never 48 V, and has "Redundant" or "Switched" in Dante Controller: the rest of what Eq-Libre published
  ([issue 3](https://github.com/riegergogi2001/atsb/issues/3)). [What is new](boxes/behringer-s32/s32flex-plus/aoip/CHANGELOG.md).
  **A box that is Switched stays so over power-off and joins the networks at its two sockets: set Redundant again before it is used with two.** Settings are cleared on its page, or with MUTE ALL held from power-on. It needs ATSB Flasher 0.14.1.

## 2026-12-29

- ATSB Flasher 0.14.0: [what is new](flasher/CHANGELOG.md). It writes every box of the lineup: Behringer SD8, SD16, S32 and S16, Midas DL8, DL16 and DL32, in both revisions where there are two.
- **Safety: ATSB for SoundGrid 1.7.0** closes the likely cause of a jump to full level at the moment of a patch. Every version before has the fault, 1.4.0 too, which stays for the SD16 because it has run on a real one.
- S32: SoundGrid 0.2.2 and AoIP 0.3.4 for both kinds of the box with the Lattice FPGA, with the findings and changes of Eq-Libre ([issue 3](https://github.com/riegergogi2001/atsb/issues/3)). The [combined version is gone](boxes/behringer-s32/README.md#why-the-combined-version-is-gone).
- New folder for the [Behringer S16](boxes/behringer-s16/README.md); firmware for the [Midas DL8](boxes/midas-dl8/README.md), [DL16](boxes/midas-dl16/README.md) and [DL32](boxes/midas-dl32/README.md) in theirs. Level Test. All of it is simulated only; an earlier
  SoundGrid ran on one real DL32 of revision A. The DL16 of revision A has firmware for the first time.
- [Test list for the SD8 revision B](boxes/behringer-sd8/docs/test-list-rev-b.md).
- [Disclaimer](DISCLAIMER.md): no PoE on the network sockets.

## 2026-12-26

- New: [ATSB VSC](mac-aoip/README.md), a virtual sound card for the Mac on the audio network.
- New: sources of an AoIP firmware for the Behringer S32.
- [One source for the whole lineup](docs/lineup.md): a box is a description, one command builds an image of any of them. Gateware for the SD8 and SD16 revision B, and for both revisions of the [Midas DL16](boxes/midas-dl16/README.md), and the [Midas DL32](boxes/midas-dl32/README.md), simulated only.
- Sources of a [SoundGrid firmware for the Midas DL32](boxes/midas-dl32/soundgrid/README.md), both revisions, simulated only. The old one has all 32 inputs in the 32 block RAMs of its FPGA.
- [What the official updates say about each box](docs/original-updates.md), for whoever brings a firmware to another one.

## 2026-12-24

First state of the repository. Nothing has been released.

- The SD16 firmware and the desktop program of OpenStagebox, both based on commit `2a363a0` of
  [OpenStagebox](https://github.com/normanalie/OpenStagebox), in one repository with a folder per box.
- The program is called ATSB Flasher and works for any box that has a description file.
- Boxes that can be written: Behringer SD8 and SD16, revision A.
- Guide and template for a new box or firmware, rules for contributions, disclaimer.
