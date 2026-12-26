# Behringer S32

32 microphone inputs and 16 analog line outputs. The Midas DL32 is another box: this firmware is not for it.

| | | How known |
|---|---|---|
| Inputs and outputs | 32 analog inputs, 16 analog outputs | Measured on one unit with this firmware |
| FPGA | Lattice ECP5 25k (`LFE5U-25F`), CABGA381 package | Synthesis project and board tests. The official update also has an image for a Xilinx FPGA, so [two types exist](../../docs/original-updates.md) |
| MCU | GD32F303 Cortex-M3 | Firmware build and console |
| USB identifiers | Update mode `1397:00f7`; diagnostic console `1209:0002` | Seen on one unit |
| How the maker updates it | USB update mode; our images begin at `0x08002000` | Seen and tested with a local flash tool |
| Way back to the original firmware | SoundGrid restore set | Not tried from the AoIP firmware; the restore set is not in this repository |
| 48 V and outputs at power-on | Inputs 17-32 at relay step 0 (-3 dB), 48 V off; outputs muted until the firmware starts | Software and host tests; physical checks deferred |

Firmware: **S32Flex+**, as SoundGrid, as AoIP, or both in one box, sources only in
[s32flex-plus](s32flex-plus/README.md). There is no image and no manifest, and
ATSB Flasher does not program the S32: the program lists the box as Not supported.
One real S32 ran both modes at 48 and 96 kHz and swapped between them in both
directions, with AoIP 0.2.0. AoIP 0.3.1 with two networks has not been on one yet.

| Read | For |
|---|---|
| [S32Flex+](s32flex-plus/README.md) | gateware, firmware, build and tests |
| [Dual-protocol boot](s32flex-plus/docs/multiboot.md) | layout, image hashes and hardware test results |
| [AoIP](s32flex-plus/aoip/README.md) | two networks, limits, known fault |
| [Hardware test](s32flex-plus/aoip/docs/hardware-test.md) | what is to be tested first |
| [Original firmware](../../docs/restore-original.md) | the way back |

Licence: the SoundGrid and boot loader sources are `GPL-3.0-only`, see
[s32flex-plus/LICENSE](s32flex-plus/LICENSE). The AoIP sources in
`s32flex-plus/aoip/` keep `PolyForm-Noncommercial-1.0.0` with the MIT USB stub
and Apache-2.0 Inferno notice. Authors: xiaoyu and the S32Flex+ contributors,
with S32 AoIP port contributors, Rieger Gergő, Norman Alié and the OpenStagebox
contributors, and The RadioFoundry Authors. See
[LICENSES](../../LICENSES/README.md).
