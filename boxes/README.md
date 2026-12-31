# Boxes

| Box | Level | Firmware | Tested | Original firmware |
|---|---|---|---|---|
| **[Behringer SD16](behringer-sd16/README.md), revision A** (Xilinx FPGA) | Proven | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.4.0 | in development. On one unit: 1.2.0 for an hour at 96 kHz without an error, 1.3.0 [tested on a real unit](behringer-sd16/soundgrid/docs/validation.md), 1.4.0 the same, with the change of the port in both directions. **Known issue of every version before 1.7.0: an output can jump to full level at a patch**, so no loudspeakers while you patch: [limits](behringer-sd16/soundgrid/docs/limits.md#audio) | written back after a SoundGrid firmware by its owner, works |
| [Behringer SD16](behringer-sd16/README.md), revision A (Xilinx FPGA) | Simulated | ATSB for SoundGrid 1.7.0, 270 pages | simulated only. Closes the likely cause of the jump to full level at a patch: [test of a patch](behringer-sd16/soundgrid/docs/hardware-checklist.md#test-of-a-patch) | see above |
| [Behringer SD16](behringer-sd16/README.md), revision A (Xilinx FPGA) | Proven | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.2 | in development. On one unit since 2026-12-26: both networks at 96 kHz, cables pulled in turns, a night of music with 0.3.1; 0.3.2 on one network, for a short time. Not tried: a genuine redundant device or clock leader, sound at the inputs, gain, 48 V, a long run with the gaps counted | see above |
| [Behringer SD16](behringer-sd16/README.md), revision A (Xilinx FPGA) | Simulated | ATSB for AoIP 0.3.4, 290 pages | simulated only | see above |
| **[Behringer SD8](behringer-sd8/README.md), revision A** (Xilinx FPGA) | Proven | [OpenStagebox](https://github.com/normanalie/OpenStagebox) 1.1.1, image from the OpenStagebox project | on one unit | written back several times, but nobody has reported yet that the original firmware came back after an ATSB firmware |
| [Behringer SD8](behringer-sd8/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd8/soundgrid/README.md) 1.7.0, 270 pages | simulated only: [test list](behringer-sd8/docs/test-list.md) | see above |
| [Behringer SD8](behringer-sd8/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for AoIP](behringer-sd8/aoip/README.md) 0.3.4, 290 pages | simulated only: the same test list | see above |
| Behringer SD8 and SD16, revision B (Lattice FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2 and [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, [one source for all](../docs/lineup.md), up to 48 kHz. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | **SoundGrid 1.7.2 starts on a real SD8**, as 1.7.1 did: network on both ports, clock, 0 V at all inputs after the start, and the way back. Not tried: 48 V on, gain, sound. AoIP 0.3.6 is simulated only: [who saw what](behringer-sd8/docs/test-list-rev-b.md). No SD16 of this revision was reported | can be written, level Test. On two real SD8 it was written and works, before and after a firmware of ours or their own build, by the word of their owners |
| **[Behringer S32](behringer-s32/README.md), revision B** (Lattice FPGA) | Simulated | [ATSB for SoundGrid](behringer-s32/s32flex-plus/README.md) 0.2.3 and [ATSB for AoIP](behringer-s32/s32flex-plus/aoip/README.md) 0.4.0, sources here, each for [both kinds](behringer-s32/README.md#two-kinds-of-the-new-revision) of this box, with the changes of Eq-Libre | **simulated only, never written to a real S32 by ATSB Flasher**. With other tools one unit ran SoundGrid and AoIP 0.2.0 at 48 and 96 kHz | can be written, level Test: simulated only |
| [Behringer S32](behringer-s32/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.0, up to 48 kHz, 270 pages | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware. Our files are larger than the original |
| [Behringer S32](behringer-s32/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.4, up to 48 kHz, 290 pages | simulated only, no unit was seen | see above |
| [Midas DL32](midas-dl32/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for SoundGrid](midas-dl32/soundgrid/README.md) 1.7.0, up to 48 kHz, 270 pages | this version simulated only. 1.6.2 ran on one unit on 2026-12-28, with LV1 at 48 kHz; with 1.6.1 an output jumped to full level once at a patch, likely cause closed in 1.7.0 | can be written, level Test: written back over SoundGrid 1.6.2 by the owner of one unit, works. Our files are larger than the original |
| [Midas DL32](midas-dl32/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.4, up to 48 kHz, 290 pages | simulated only | see above, larger than what its owner went back from |
| [Midas DL32](midas-dl32/README.md), revision B (Lattice FPGA) | Simulated | [ATSB for SoundGrid](midas-dl32/soundgrid/README.md) 1.7.2 and [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, up to 48 kHz | simulated only. A real one had no clock and no sound with AoIP 0.3.5; that is closed in these, and an owner has sound with the same change in a build of their own ([issue 8](https://github.com/riegergogi2001/atsb/issues/8)) | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware |
| [Midas DL8](midas-dl8/README.md) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2 and [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, [one source for all](../docs/lineup.md), up to 48 kHz. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware |
| [Midas DL16](midas-dl16/README.md), revision B (Lattice FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2 and [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, [one source for all](../docs/lineup.md), up to 48 kHz. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware |
| [Midas DL16](midas-dl16/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2, up to 48 kHz, 270 pages. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware. Our files are larger than the original |
| [Midas DL16](midas-dl16/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, up to 48 kHz, 290 pages. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | see above |
| [Behringer S16](behringer-s16/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2, up to 48 kHz, 270 pages. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware. Our files are larger than the original |
| [Behringer S16](behringer-s16/README.md), revision A (Xilinx FPGA) | Simulated | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, up to 48 kHz, 290 pages. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | see above |
| [Behringer S16](behringer-s16/README.md), revision B (Lattice FPGA) | Simulated | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.7.2 and [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.6, up to 48 kHz. **Gain and 48 V unlocked, simulated only: test with caution**, by the [three steps](behringer-sd16/soundgrid/CHANGELOG.md) | simulated only, no unit was seen | can be written, level Test: simulated only. Nobody has reported yet that the original firmware came back after an ATSB firmware |
| Midas DL151, DL152, DL153, DL154, DL155, DL231, DL251, DL252, DL351, DL431, DL451 | Planned | none yet, and no date: [plan](../docs/midas-touring-plan.md) | nothing, no unit was seen | ATSB does not know these boxes well enough to write anything to them |

| Level | Means | In ATSB Flasher |
|---|---|---|
| **Proven** | exactly this firmware was written to a real unit of this model, revision and controller version, and ran there | written with one click; with **Check** and a warning first where nobody has put the original back after an ATSB firmware |
| **Simulated**, in the program "Test" | not proven on a real unit: only simulated, only a first short run, or a file that nobody vouches for | **Check** opens a page with what to watch out for; one more press writes it |
| **Not supported** | a revision that ATSB knows and has no firmware for | nothing is written |
| **Planned** | we want to support this model later. No firmware, no date | its drawing is shown, nothing is written |

"Proven" does not mean fit for a show. It counts only from a manifest in this folder: a package that somebody adds on his computer
cannot call itself proven.

You do not need to open the box to find its revision. Connect it in [USB update mode](../docs/restore-original.md#usb-update-mode):
ATSB Flasher shows the revision and refuses anything it does not support. The SD8 and the SD16 also need the Behringer 3.x
controller firmware, which the official 3.1 update brings.

**The SD8 and the SD16 have the same FPGA and the same USB identifiers.** An image says which box it is for in its manifest,
and the program refuses it for the other one.

Other projects: [s32flex](https://github.com/soundflex-audio/s32flex) (S32), on which the S32 firmware here is based, and
[OpenMixerProject/OpenStagebox](https://github.com/OpenMixerProject/OpenStagebox) (S32, DL32, S16), both GPL-3.0.

## A box folder

| File | Content |
|---|---|
| `box.json` | how the program recognises it, revisions, limits |
| `front.json` | optional: the drawing of its front, as data |
| `README.md`, `docs/` | hardware, authors, licence |
| `<firmware>/` | one firmware: sources and documents, or only the manifest (`<version>.json`) of an image made elsewhere |

`originals/` holds the SHA-256 of official updates, by which the program recognises the file you select. To add a box or a
firmware: [guide and template](../docs/add-a-box-or-firmware.md).
