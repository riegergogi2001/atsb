# What the official updates say about each box

For whoever brings a firmware of ours to another box. Read from the official 3.1 updates of the manufacturer on 2026-12-26, without running them. The updates themselves are **not** in this
repository: get them from the support pages of Behringer and Midas, and compare the checksums below.

| Box | Xilinx image | Lattice image | USB in update mode |
|---|---|---|---|
| Behringer SD8, SD16 | XC3S1400A, revision A | LFE5U-25F, revision B | `1397:00d5` (A), `1397:00f5` (B) |
| Behringer S32 | XC3S1400A | LFE5U-25F | `1397:00d6`, `1397:00f7` |
| Midas DL32 | XC3S1400A | LFE5U-25F | `26a0:0006`, `26a0:000d` |
| Midas DL16 | XC3S1400A | LFE5U-25F | `26a0:0005`, `26a0:000c` |
| Midas DL8 | none | LFE5U-25F | `26a0:df02` |

**Proven** from the files:

- There are two FPGA types only. IDCODE `0x02230093` for the Xilinx, `0x41111043` for the Lattice, whose full type is LFE5U-25F-8CABGA381.
- **The S32 and the DL32 get the same FPGA images**, byte for byte. Only the image of their controller differs.
- The SD8 and the SD16 get the same images.
- The Lattice image of the DL16 has the design name `S16_impl1`.
- All five updaters are built alike: images for the FPGA and the controller, sent in blocks of 2 KB over USB HID.
- Change log of 3.1, the same for all: "support for new PLL" and "delayed phantom power-on (to avoid psu overload)".

**Inferred**, to be checked on an opened box:

- The DL32 has the board of the S32, so a firmware for the one may run on the other. The S16 is related to the DL16 in the same way.
- The DL8 has the main board of the SD8 revision B, or nearly: its image gives a type to every pad that the SD8 image does, 116 of 117 with the same direction, and to a few more.
- Of the two USB numbers of a box the first is the Xilinx revision, as with the SD8 and SD16.
- One model can have one of two PLL chips.

**Not known** from them: what each pin does, the length of the preamp chain, which input a 48 V bit belongs to. A wrong guess puts 48 V on the wrong input.
All boxes of one FPGA type have the same IDCODE, so the IDCODE never tells which box it is. Never write the image of one box to another one because of this page.

A firmware of ours should not switch 48 V on at all inputs in the same moment.

## Checksums

SHA-256 of the archives as downloaded:

| File | SHA-256 |
|---|---|
| `Behringer_S32_Firmware_3_1.zip` | `0da797a1bc230c4f71ccfba2ad5aed07c6fedc93af448686583c7493c69ba616` |
| `Behringer_SD8_SD16_Firmware_3_1.zip` | `8ffdc9ab3b38a04a4b4e8c351e04a8710bbdbb3c1b378a5b6ddfbcd25aad8e52` |
| `Midas_DL16_Firmware_3_1.zip` | `ae6937fbe2638f2414eb6bf79194134eb538d5c2d0f39b4d01dc435427f455b0` |
| `Midas_DL32_Firmware_3_1.zip` | `fd6693ce3e063473ca7b0b18d93a3d1ee7bfcf5570c031ddea2d15d3015d18e4` |
| `Midas_DL8_Firmware_3_1.zip` | `494f239800442e126d01e9b8e7cf97f78e377d73bbb1e61c73cca81eecf5dcf7` |

Copyright (c) 2026 Rieger Gergő and the ATSB contributors. Product names are used only to say what this is compatible with.
