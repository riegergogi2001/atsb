# S32Flex+ for the Behringer S32: SoundGrid and AoIP

> [!CAUTION]
> Not for live use. A wrong image, a 48 V setting or a clock fault can damage a box,
> a microphone or a loudspeaker. This folder has no image and no manifest. ATSB Flasher
> can write an S32, [simulated only](../docs/usb-image.md).
>
> **There is no password.** Whoever is on the network can use the web page and
> switch on 48 V. It is off at every start.

> **For the Behringer S32 only, not for a Midas DL32.**

S32Flex+ is the firmware for the Behringer S32, in three versions from the same sources:

| Version | What is in it | Start |
|---|---|---|
| **SoundGrid** | the SoundGrid program and gateware | always SoundGrid |
| **AoIP** | the AoIP program and gateware, compatible with Dante, two networks | always AoIP |
| **Combined** | both, and a loader | **Mute All** at power-on: released is SoundGrid, held is AoIP |

All support 48 and 96 kHz. This project has nothing to do with Audinate, Behringer or
Waves, and none of them has approved it. "Dante" is a trademark of Audinate and stands
here only for what the firmware works with.

In the combined version the loader shows port A green for SoundGrid and red for AoIP
until the program starts; then each program uses the LEDs its own way. A fault in the
loader blinks all LEDs and keeps the FPGA in reset. If the AoIP program crashes, the
box is to start again as AoIP, whatever the button says: tested in parts on the computer, not
on a box. With USB plugged in it stays in the stock bootloader instead.

## Function and state

| Function | State |
|---|---|
| SoundGrid at 48 and 96 kHz | Hardware: 48/96 kHz loopback on one S32, channel 2 loopback, meter and level checks. All 32 inputs were checked at both rates for 48 V control |
| SoundGrid on two ports | Simulated: [how it works](#two-ports-in-soundgrid). Not on a box yet |
| AoIP at 48 and 96 kHz, port A | Hardware with AoIP 0.2.0: channel 1 loopback on one S32. **AoIP 0.3.2, which is here now, has not been on an S32 yet**: simulated from pin to pin, 32 inputs and 16 outputs |
| AoIP over two networks: the same audio on ports A and B, either cable may go | Simulated. No frame of this gateware has gone through port B yet; its pins are those of the SoundGrid gateware. `PORT_B=0` builds it without |
| Swap between SoundGrid and AoIP | Hardware with the images before AoIP 0.3.1: the loader swapped the external flash sectors in both directions and booted both modes. The loader has changed since (below) and has not been on an S32. Swap time and power-loss recovery are not measured |
| Gain and 48 V, all 32 inputs | Software and host tests. Inputs 17-32 start at relay step 0 (-3 dB), 48 V off. An earlier build passed a live on/off state check on all 32 inputs |
| Port LEDs | Software and host tests; port A link/activity colours were checked on hardware. With a cable in port B its LED shows the second network: [AoIP](aoip/README.md) |
| Web page | AoIP mode: packed page and state endpoints were read on one unit. Gain and 48 V controls are in the page |
| Going back to the original firmware | Use the [stock Behringer update](../../../docs/restore-original.md). Keep a SoundGrid restore set before any flash; it is not in this repository |

What to test first with AoIP 0.3.2: [hardware test](aoip/docs/hardware-test.md).

## Two ports in SoundGrid

Both cables go into the **same** SoundGrid network. Port B is the backup of port A and, on a
switch that is set up for it, carries more streams.

| | One switch, nothing set up | Both ports in a static LAG |
|---|---|---|
| Both cables in | one port is used, the other waits | both are used: a stream goes through the second port when the first has no room |
| A cable is pulled | all goes on over the other port | the streams of that cable go to the other one, as far as they fit; the rest is refused until the cable is back. A stream that keeps its port loses no packet. When the first port is the one that goes, its streams come first on the second one, and what overflowed to there may be refused |
| The cable comes back | nothing moves. The port in use stays in use | the refused streams come back, the others stay where they are |

- **It is not seamless.** Each stream goes through one cable. When that one is pulled, the
  audio has a gap: the time in which the PHY notices it (not known), 0.18 ms at most until the
  gateware has read it (simulated), and some milliseconds of the processor to write the tables
  (calculated, not measured). The AoIP mode is seamless: it sends and receives everything twice.
- **What fits on one port** is 84.5 Mbit/s. 32 inputs to one unit take 53 at 48 kHz and 105 at
  96 kHz, with 8 samples a packet. So 32 inputs at 96 kHz need the LAG, and lose streams when
  a cable is pulled. The order of the streams in the controller says which stay.
- The box looks for a LAG by itself, with a small broadcast every 10 s: if it does not come back at the
  other port, it takes the switch for one. That is wrong for two separate networks, and for up to 10 s
  when a switch port is still blocked. Streams without room on the first port are lost then, as
  they would be with one cable; the others are not touched.
- After power-on port B is used alone only when it has had a link for 4 s and A none.
- When no SoundGrid is heard for 3 s after a change, and the other port has a link, it goes back
  once. So port B in a foreign network does no lasting harm.
- Only the link is looked at: a switch that hangs with its lights on is not noticed.

## Limits and gaps

- 44.1 kHz and 88.2 kHz are not supported yet. The clock path is fixed to the
  48 kHz family.
- ADAT is held quiet at 96 kHz. AES3 timing runs at double rate, but its
  channel-status rate bits are not changed yet.
- AoIP on hardware: port A and channel 1 only, with 0.2.0. [Limits](aoip/README.md)
- Holding Mute All for 5 s in SoundGrid resets the box. In the combined version the button is
  then still held, so the box comes back as AoIP; so it does if SoundGrid restarts by its
  watchdog in the moment when somebody holds the button. In AoIP the button silences the outputs.
- A power loss during a swap can damage both bitstreams. The loader stops on the
  record check; recovery needs USB and `tools/multiboot_install.py`.
- Every write to a real S32 so far was done with the local tools. ATSB Flasher takes all parts as
  [one file](../docs/usb-image.md) and has only been simulated. 48 V and full-scale audio are real: read the ATSB safety
  [disclaimer](../../../DISCLAIMER.md) first.

## Folder layout

| Path | Content |
|---|---|
| `fpga/` | SoundGrid ECP5 gateware, integrated testbench and `run.py` |
| `mcu/s32-core/` | SoundGrid control plane, preamp/48 V, clock servo and registers |
| `mcu/s32-fw/` | Bare-metal GD32F303 SoundGrid firmware |
| `mcu/s32-boot/` | Boot loader library: layout, image checks, sector swap and tests |
| `mcu/s32-loader/` | Bare-metal GD32F303 dual-protocol boot loader |
| `aoip/` | what the S32 needs for AoIP: gateware and program of the board. The network part is built from [`boxes/behringer-sd16/aoip`](../../behringer-sd16/aoip/README.md), as for the SD16 and SD8 |
| `tools/` | `mcu_image.py` packs a program, `s32flash.py` writes one image, `multiboot_install.py` all five of the combined version |
| `Makefile` | builds and packs the three versions |
| `docs/multiboot.md` | Layout, image hashes and hardware test notes of the combined version |

## Build and install

The source needs Python 3, Icarus Verilog, Yosys, nextpnr-ecp5, ecppack,
`arm-none-eabi-gcc` and Rust with the target `thumbv7m-none-eabi`. `make pack` and the tools below also
need the S32 image key; [ATSB Flasher needs none](../docs/usb-image.md#no-key-and-no-program-of-the-manufacturer-in-our-files).
The key and compiled images are not in this repository.

```sh
make images VERSION=combined          # or soundgrid, or aoip: build/<version>, with SHA-256
make pack VERSION=combined KEY=<key>  # the programs, packed for the bootloader
make test                             # SoundGrid, loader and installer; AoIP: make -C aoip help
```

Always write images of one build together: the loader accepts only the two bitstreams
it was built with, and other versions of the tools make other bitstreams.

1. Put the S32 in stock USB bootloader mode (`1397:00f7`): remove power, connect
   USB, then apply power.
2. Write. Do not remove USB or power meanwhile.
   - Combined: `python3 tools/multiboot_install.py --key <key> --dry-run`, then the same
     without `--dry-run`.
   - SoundGrid alone, and AoIP alone with `aoip` for `soundgrid`:
     `python3 tools/s32flash.py fpga build/soundgrid/soundgrid.bit --no-go`, then
     `python3 tools/s32flash.py flash build/soundgrid/soundgrid-program.packed.bin --no-go --key <key>`.
3. Unplug USB and power-cycle the box.
4. For the original firmware, enter stock bootloader mode and run the official
   Behringer S32 firmware 3.1 update.

Each version may be written over each other one: they use the same flash from the same
beginning. The installer checks tags, slot bases, header CRCs, and that the loader
accepts both bitstreams, before any write. It does not send the start command;
power-cycle after it.

## Tested on hardware

One S32 unit ran the combined version **as it was before AoIP 0.3.1**, with fresh approval for
each exact image (2026-12-26). The images of now have not been on a box:

- Loader `build/s32loader_mcubin.bin`: 6,144 B, SHA256
  `0d67d0b280ba58f04028b34a3ef5a1c383dd1d468ba06a530804e5f55afd935d`.
- SoundGrid MCU `build/s32flex_sg_slot_mcubin.bin`: 71,680 B, SHA256
  `b23977fec2205dc62e65a6ab6857e65a809f79f3a554d49e049731abb8cc546c`.
- SoundGrid bitstream `fpga/build/top.bit`: 358,317 B, SHA256
  `030b14ae6a60817f8715b8a37e6d1802974da67dd64e3452d09886fa4b20128f`.
- AoIP bitstream `aoip/build/top.bit`: 267,195 B, SHA256
  `a5ddeda226a7c81e32eb2640a1ea2b65d03e118afb0e7d49403341b5fdb310c9`.
- AoIP MCU `build/aoip_slot_mcubin.bin`: 47,104 B, with the `AoIP mode` label.
  SHA256
  `7e8f4b17f3228e96cf41fce9f4c566f9d8682644b4bc9c5d32b7e81ded73ce31`.
  Flashed as blocks 58..80 on the S32; 23/23 blocks wrote OK.

SoundGrid loopback passed at 48 and 96 kHz. AoIP channel 1 loopback passed at 48 and
96 kHz with S32 input 1 and output 1 at -14 dB and DVS input 1 at -13.46/-13.47 dBFS.
Meters returned to -94 dB after the tone. Full results and limits are in
[docs/multiboot.md](docs/multiboot.md).

## Authors and licence

Copyright (c) 2026 xiaoyu and the S32Flex+ contributors.

- The SoundGrid gateware, firmware, boot loader and tools are
  **GPL-3.0-only**; see [LICENSE](LICENSE). They are based on
  [S32flex](https://github.com/soundflex-audio/s32flex) and use work from
  WavesProtocol (MIT), SoundFlex (MPL-2.0) and OpenStagebox (GPL-3.0: by its licence that of
  [OpenMixerProject](https://github.com/OpenMixerProject/OpenStagebox), not the project of the same name by Norman Alié).
  **Changed from the original** in December 2026 by TMG0U5BY (one firmware for 48 and
  96 kHz, the loader) and Rieger Gergő (two ports in SoundGrid, the loader, tests); see the
  [changelog](CHANGELOG.md). This folder shares no source with the parts of ATSB under
  another licence. An image of it may only be shared with these sources and this licence.
- The AoIP mode sources in `aoip/` keep **PolyForm Noncommercial 1.0.0**; see
  [aoip/LICENSE.txt](aoip/LICENSE.txt). They come from S32 AoIP port contributors,
  Rieger Gergő, Norman Alié and the OpenStagebox contributors, with ATSB AoIP
  sources adapted from Inferno-FPGA (Apache-2.0). `aoip/fw/s32_usb.c` uses the MIT
  licence; see [aoip/LICENSES/MIT-RadioFoundry.txt](aoip/LICENSES/MIT-RadioFoundry.txt).

See the repository [licence notes](../../../LICENSES/README.md) and
[third-party notices](../../../THIRD_PARTY_NOTICES.md).
