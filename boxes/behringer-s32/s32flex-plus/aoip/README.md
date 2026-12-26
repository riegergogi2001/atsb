# S32Flex+ AoIP for the Behringer S32

The AoIP version of [S32Flex+](../README.md), and the AoIP mode of the combined one. How to build images, pack and write them is there.

> [!CAUTION]
> Not for live use. A wrong image, a 48 V setting or a clock fault can damage a box,
> a microphone or a loudspeaker. This folder has no image and no manifest, and
> ATSB Flasher does not program the S32.
>
> **There is no password.** Whoever is on the network can switch on 48 V with a browser. It is off at every start and needs a second, confirmed step.

> **For the Behringer S32 only, not for a Midas DL32.** A DL32 is not simply an S32: its original gateware drives eight more output lines, and it has another controller program. Nobody has tried this firmware on one.

AoIP gateware and firmware for the Behringer S32: 32 microphone inputs, 16 analog outputs, and Dante-compatible audio over two networks, port A and port B. With a web page for gain, 48 V and
output levels. This project has nothing to do with Audinate, Behringer or Waves, and none of them has approved it. "Dante" is a trademark of Audinate and stands here only for what the firmware
works with.

**Version 0.3.1 in these sources has not been on an S32 yet.** 0.2.0, with port A only, ran on one. The list for the first tests: [hardware test](docs/hardware-test.md), and for somebody who has an
AI agent beside the box: [test plan for agents](docs/agent-test-plan.md).

| Function | State |
|---|---|
| Audio at 48 and 96 kHz over port A | Hardware with 0.2.0: loopback on channel 2, 2026-12-26. 0.3.1: simulated from pin to pin, all 32 inputs and 16 outputs |
| Audio at 44.1 and 88.2 kHz | Simulated |
| Two networks: the same audio on A and B, either cable may go | Simulated, program and gateware each. No frame of this gateware has gone through port B yet; its pins are those of the SoundGrid gateware of this box. `PORT_B=0` builds the gateware without it |
| Latency tab: delay and late packets of each flow | Software |
| Gain and 48 V, all 32 inputs | Software. 0.2.0 passed a live on/off check of the state; voltage and preamps have not been measured. Inputs 17 to 32 start at relay step 0 (-3 dB), 48 V off |
| Mute of the outputs until a stream has settled under a locked clock | Software: the order of the start is the one of 0.2.0. At a change of the rate soft mute and relay close before the converters go into reset; in 0.2.0 they came some 40 ms after it |
| MUTE ALL | Software. All outputs are silent while the red button is held; they open 3 s after the release, as after a pause of the stream. In the combined version the same button, held at power-on, chooses AoIP; the outputs stay silent until it is released. The page says so. Its pin, PB11, low when pressed, and what it does come from public documents of the S32Flex projects: not tried on a box yet |
| Port LEDs | Software. A: green link, red none. B without a cable: flashes with what A receives. B with a cable: green in use, green with a short red while it looks for an address or has another clock, red when both cables lead into one network |
| Web page | Software. 0.2.0: read on one unit |
| Going back to the original firmware: [bring-up, section 5](docs/bring-up.md#5-rollback). ATSB Flasher does not do it for an S32 | Not tested from this firmware. A SoundGrid restore set is required before any flash; it is not in this repository |

## Known gaps

- The lamp beside each input is not driven by this firmware. It may hang on the 48 V itself: not confirmed.
- The AES50 SYNC lamps A and B are taken for the four port LEDs that the firmware drives: not confirmed.
- P16 (ULTRANET), ADAT, AES3 and the clock pairs of AES50 are not served. The gateware keeps their outputs low and their receivers off. They are possible later features.
- A program that crashes starts again by itself, 3 s later, with the outputs silent and 48 V off, and in the combined version as AoIP again: the crash is tested on an emulated processor and the choice of the loader on the computer, the whole not on a box. With USB plugged in it stays in the stock bootloader. One that hangs without a crash is not noticed, there is no watchdog. If neither page nor
  console answers: pull the power.

## Known fault of 0.3.1

A sender that **refuses to change a flow that already runs** (request 0x0102) can make every output of that sender play for about 260 ms and fall silent for about 470 ms, again and again:
two or three flows end each other. The edges are faded, so there is no click at full level, but the audio is unusable. Other senders are not disturbed. A first patch of 16 channels never did it in the tests; a
later change of one or two outputs did in up to 11 of 20 runs with 6 channels, and in up to 6 of 20 with 16. Inferno-FPGA is known to refuse; whether genuine devices or Dante Virtual Soundcard do is not known.
**Way out:** take all patches of that sender away and patch it anew in one go, or pull the cable for a moment. It is to be mended in 0.3.2 for all three boxes.

## What fits on the line

A port has 100 Mbit/s. A packet takes 75 bytes and 3 for each sample on it. The limits are those of 0.2.0:

| | Up to 48 kHz | Above |
|---|---|---|
| To others | 32 channels in all flows together: all 32 inputs once, 8 flows of 4 channels, 51 Mbit/s at 48 kHz | 1,300 bytes in the time of 16 samples, 62 Mbit/s at 96 kHz: 16 inputs in two flows of 8 (44 Mbit/s) and 6 channels more. **All 32 inputs at 96 kHz would take 88 Mbit/s and are refused**, "no room" |
| From others | 8 flows for the 16 outputs, asked for with 4 channels each | the same, 44 Mbit/s for 16 outputs at 96 kHz |

Every channel sent to a second receiver counts twice, unless it is a multicast flow. Port B carries the same packets as port A, so it needs the same and gives no room.

## Two networks

What it does and what not: the [SD16 firmware](../../../behringer-sd16/aoip/README.md#two-networks), whose program and network gateware this is. In short: a cable of each network into A and B, wait
until the page says "in use" for both, then patch; no "switched" mode; both networks need the same clock leader; both cables in one switch: B stays silent.

## Folder layout

| Path | Content |
|---|---|
| `rtl/` | gateware of the board: top level, clocks, SPI bridge, MDIO, converters, sequence of a sample, memories |
| `fw/` | program of the GD32: start and main loop, board, converters, preamps, LEDs, console. `fw/tests/`: its tests |
| `sim/` | benches of the whole gateware at its pins |
| `tools/` | [`s32_record.py`](tools/s32_record.py), which records what the box says during a test |
| `docs/` | [how the port is built](docs/port-plan.md), [hardware test](docs/hardware-test.md), [test plan for agents](docs/agent-test-plan.md), [bring-up of 0.2.0](docs/bring-up.md), [its review](docs/review-0.2.0.md), [SoundGrid study](docs/soundgrid-study.md) |
| `LICENSES/` | MIT text for `fw/s32_usb.c` |

Everything about the network, in program, gateware and web page, is in [`boxes/behringer-sd16/aoip`](../../../behringer-sd16/aoip/README.md) and is built from there.

The S32 has a Lattice ECP5 25k FPGA and a GD32F303 Cortex-M3 processor. The
firmware uses the stock USB bootloader entry. The program lies at `0x08002000` when it is alone in the
box, and at `0x0801D000` behind the loader (`SLOT=shared`). Packing it needs a key that is not in this repository.

## Build and test

Needed: Python 3.11 or newer, a C compiler, Icarus Verilog, Yosys, nextpnr-ecp5 and ecppack (OSS CAD Suite has them), `arm-none-eabi-gcc`; no C library for it. No target writes to a unit.

```sh
make synth               # gateware with both ports
make synth PORT_B=0      # gateware, port A alone
make fw                  # program alone in the box: build/fw/fw.bin, not packed
make fw SLOT=shared      # program for the combined version: build/fw-shared/fw.bin
make test-fw sim-top     # the usual tests, some 30 minutes; `make help` has all of them
make test-fault          # a crash, on an emulated processor: needs qemu-system-arm
```

| | 0.2.0 | 0.3.1, port A | 0.3.1, both ports | There is |
|---|---|---|---|---|
| LUTs | 7,502 | 8,302 | 10,388 | 24,288 |
| Block RAMs | 15 | 15 | 16 | 56 |
| 100 MHz clock reaches | 109.8 MHz | 118.2 MHz | 121.2 MHz | |
| Program, flash | 46,036 bytes | 53,152 bytes | the same | 253,952; 141,312 in the combined version |
| Program, RAM without the stack | 9,752 bytes | 11,000 bytes | the same | 45,056 |

## Authors and licence

Copyright (c) 2026 S32 AoIP port contributors: the port, its gateware and program of the board, and what one S32 showed. The default licence is
`PolyForm-Noncommercial-1.0.0`; see the repository
[LICENSES](../../../../LICENSES/README.md) and [LICENSE](../../../../LICENSE).

Parts of ATSB AoIP, Copyright (c) 2026 Rieger Gergő, Norman Alié and the
OpenStagebox contributors, are in adapted S32 modules and are built from `boxes/behringer-sd16/aoip`, under the same PolyForm Noncommercial 1.0.0 licence with its Required
Notice. `fw/arc.c`, `fw/info.c` and `fw/mdns.c` there are adapted from Inferno-FPGA (Apache-2.0): [notice](../../../../LICENSES/Inferno-FPGA-NOTICE.txt).
`fw/s32_usb.c` is adapted from the RadioFoundry GD32F30x USB stub under
the MIT licence; see [LICENSES/MIT-RadioFoundry.txt](LICENSES/MIT-RadioFoundry.txt)
and the repository [third-party notices](../../../../THIRD_PARTY_NOTICES.md).
