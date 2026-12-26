# Behringer S32

32 microphone inputs and 16 analog line outputs. The Midas DL32 is another box: this firmware is not for it.

| | | How known |
|---|---|---|
| Inputs and outputs | 32 analog inputs, 16 analog outputs | Measured on one unit with this firmware |
| FPGA | Lattice ECP5 25k (`LFE5U-25F`), CABGA381 package | Synthesis project and board tests. The official update also has an image for a Xilinx FPGA, so [two types exist](../../docs/original-updates.md) |
| MCU | GD32F303 Cortex-M3 | Firmware build and console |
| USB identifiers | Update mode `1397:00f7` (Lattice), `1397:00d6` (Xilinx); diagnostic console `1209:0002` | The first and the last seen on one unit, the second read from the official update |
| How the maker updates it | USB update mode, over the protocol of the SD8 and SD16. Our images begin at `0x08002000`: [memory and image file](docs/usb-image.md) | Seen and tested with a local flash tool |
| Way back to the original firmware | the official update 3.1, with ATSB Flasher or with the updater of Behringer; or a SoundGrid restore set | ATSB Flasher: simulated only. Not tried from the AoIP firmware; the restore set is not in this repository |
| 48 V and outputs at power-on | Inputs 17-32 at relay step 0 (-3 dB), 48 V off; outputs muted until the firmware starts | Software and host tests; physical checks deferred |

Firmware: **S32Flex+**, sources in [s32flex-plus](s32flex-plus/README.md), all at level **Test**:

| In ATSB Flasher | Version | Starts |
|---|---|---|
| SoundGrid and AoIP | 0.3.2 | SoundGrid; with MUTE ALL held at power-on, AoIP (compatible with Dante) |
| SoundGrid | 0.2.0 | always SoundGrid |
| AoIP | 0.3.2 | always AoIP |

**ATSB Flasher** recognises an S32 in its update mode and can write its original firmware and these three,
each as [one image file](docs/usb-image.md): **simulated only, it has never written a real S32.**
The type with the Xilinx FPGA is refused.

> **Before the first firmware of ours, write the official update once with ATSB Flasher and check that the box works.**
> It shows that ATSB Flasher can write this unit and that the unit works after a complete write of the original. It does not show the return from our firmware. Unplug everything before a write: 48 V and full-scale audio are real.

One real S32 ran both modes at 48 and 96 kHz and swapped between them in both
directions, with AoIP 0.2.0. AoIP 0.3.2 with two networks has not been on one yet.

| Read | For |
|---|---|
| [S32Flex+](s32flex-plus/README.md) | gateware, firmware, build and tests |
| [Dual-protocol boot](s32flex-plus/docs/multiboot.md) | layout, image hashes and hardware test results |
| [AoIP](s32flex-plus/aoip/README.md) | two networks, limits |
| [Hardware test](s32flex-plus/aoip/docs/hardware-test.md) | what is to be tested first |
| [The S32 over USB](docs/usb-image.md) | update mode, image file, how a firmware gets into the program, open questions |
| [Original firmware](../../docs/restore-original.md#s32) | the way back |

Licence: the SoundGrid and boot loader sources are `GPL-3.0-only`, see
[s32flex-plus/LICENSE](s32flex-plus/LICENSE). The AoIP sources in
`s32flex-plus/aoip/` keep `PolyForm-Noncommercial-1.0.0` with the MIT USB stub
and Apache-2.0 Inferno notice. Authors: xiaoyu and the S32Flex+ contributors,
with S32 AoIP port contributors, Rieger Gergő, Norman Alié and the OpenStagebox
contributors, and The RadioFoundry Authors. See
[LICENSES](../../LICENSES/README.md).
