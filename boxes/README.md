# Boxes

| Box | Level | Firmware | Tested | Original firmware |
|---|---|---|---|---|
| **[Behringer SD16](behringer-sd16/README.md), revision A** (Xilinx FPGA) | Proven | [ATSB for SoundGrid](behringer-sd16/soundgrid/README.md) 1.4.0; the sources here are 1.5.0, level Test | in development. On one unit: 1.2.0 for an hour at 96 kHz without an error, 1.3.0 [tested on a real unit](behringer-sd16/soundgrid/docs/validation.md), 1.4.0 the same, with the change of the port in both directions. Known issue up to 1.3.0: [a rare loud click](behringer-sd16/soundgrid/docs/limits.md#audio) | written back after a SoundGrid firmware by its owner, works |
| | Test | [ATSB for AoIP](behringer-sd16/aoip/README.md) 0.3.1; the sources here are 0.3.2 | in development. On one unit since 2026-12-26: both networks at 96 kHz, cables pulled in turns. Not tried: a genuine redundant device or clock leader, sound at the inputs, gain, 48 V, a long run | see above |
| **[Behringer SD8](behringer-sd8/README.md), revision A** (Xilinx FPGA) | Proven | [OpenStagebox](https://github.com/normanalie/OpenStagebox) 1.1.1, image from the OpenStagebox project | on one unit | written back several times |
| | Test | [ATSB for SoundGrid](behringer-sd8/soundgrid/README.md) 1.5.0, the sources of the SD16 | simulated only: [test list](behringer-sd8/docs/test-list.md) | see above |
| | Test | [ATSB for AoIP](behringer-sd8/aoip/README.md) 0.3.2, the sources of the SD16 | simulated only: the same test list | see above |
| Behringer SD8 and SD16, revision B (Lattice FPGA) | Not supported | none | recognised and refused. No unit was seen | refused |
| **[Behringer S32](behringer-s32/README.md), revision B** (Lattice FPGA) | Simulated | SoundGrid and AoIP in one box 0.3.2, [ATSB for SoundGrid](behringer-s32/s32flex-plus/README.md) 0.2.0, [ATSB for AoIP](behringer-s32/s32flex-plus/aoip/README.md) 0.3.2, sources here | **simulated only, never written to a real S32 by ATSB Flasher**. With other tools one unit ran SoundGrid and AoIP 0.2.0 at 48 and 96 kHz | can be written, level Test: simulated only |
| Behringer S32, revision A (Xilinx FPGA) | Not supported | none | recognised and refused. No unit was seen | refused |
| [Midas DL32](midas-dl32/README.md) | Not supported | none, planned next | not here. Julian Ruppel has a SoundGrid port of his own running on one of the old revision | none |
| Behringer S16, Midas [DL8](midas-dl8/README.md), [DL16](midas-dl16/README.md) | Not supported | none, planned: [plan](../docs/midas-dl-plan.md) | no unit was seen. Known: [what their official updates say](../docs/original-updates.md) | none |

| Level | Means | In ATSB Flasher |
|---|---|---|
| **Proven** | exactly this firmware was written to a real unit of this model, revision and controller version, and ran there | written with one click |
| **Simulated**, in the program "Test" | not proven on a real unit: only simulated, only a first short run, or a file that nobody vouches for | **Check** opens a page with what to watch out for; one more press writes it |
| **Not supported** | ATSB knows its name, and has no firmware for it | nothing is written |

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
