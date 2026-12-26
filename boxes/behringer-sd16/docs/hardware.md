# Behringer SD16 hardware

The SD16 has the main board of the [SD8](../../behringer-sd8/docs/hardware.md), with the same FPGA, balls, controller, PLL and Ethernet PHYs. This page lists what differs or what is known only of the SD16. Labels as in the
[SD8 page](../../behringer-sd8/docs/hardware.md). Everything comes from **one** revision A unit.

| | SD16 | Status |
|---|---|---|
| USB | VID `0x1397`, PID `0x00D5` as the SD8; the product string `SD16 xx.xx` tells them apart | **Verified** |
| Official update | one file for both models, same content for both | **Verified** |
| FPGA and pinout | XC3S1400A-4FT256, [balls of the SD8](../../behringer-sd8/docs/fpga-pinout.md) | the balls that our image uses for port A, PLL, converters, controller bus and preamps work: **Verified** |
| Balls used by the official image | all of them documented for the SD8, with the same directions | **Verified** in that image |
| Inputs | 16: two CS5368. Inputs 1 to 8 on ball A6, 9 to 16 on ball B6 | **Verified**: each on its own channel in LV1 |
| Hi-Z inputs | 15 and 16, by the marking | **Verified** |
| Outputs | 8, one CS4385 | **Verified** by ear |
| Preamp chain | 144 bits, 16 times 9 (SD8: 72) | **Verified**, counted by the FPGA |
| Double speed, 88.2 and 96 kHz | works on both converters | **Verified** by ear, not measured |
| Ethernet reception | sampling phases 1 and 3 work on port A | **Verified** |
| Port B | works as port A does: audio and control in both directions | **Verified** |
| ULTRANET sockets | [four balls driven by the official image](../../behringer-sd8/docs/fpga-pinout.md#connected-but-not-declared); that they lead there is **Inferred**, the supply on the sockets **Unknown** | see the [measurements](ultranet-measurements.md) |

## Safety

- **Each of the 16 inputs can put out 48 V.** Never enable it on an input wired to an output or to unprotected equipment.
- **Plug nothing into the ULTRANET sockets** before they have been measured. No console, computer or network switch, ever.
- **Ball L2 must be driven high from the configuration of the FPGA on.** It is the output enable of the gain relays and 48 V switches, active low, and their shift registers hold random bits at power-up. An image that does not declare L2
  has it pulled down. Under JTAG EXTEST with all outputs released the same can happen.
- **SD8 and SD16 images fit the same FPGA.** Nothing in a bare image says for which one it was made: check the name of the file. ATSB Flasher tells apart only the images that it knows.
- Going back to the original firmware: [what is known](../../../docs/restore-original.md#sd16).
- The unit contains mains voltage. Opening it is at your own risk.

How gain and 48 V are commanded, and every lock on the way: [architecture](../soundgrid/docs/architecture.md#48-v-and-gain).

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
