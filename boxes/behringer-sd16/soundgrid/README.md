# ATSB for SoundGrid: firmware for the Behringer SD16

> [!CAUTION]
> **Not for live use.** [What was seen on a real SD16](#state), and what was not.
>
> **The sources here are 1.5.0: 1.4.0, which runs on one real SD16, and a recorder beside LV1 at 96 kHz, which was simulated only.** 1.3.0 and every version before have a known fault: a packet that arrives almost too late can, in rare
> cases, give one loud click on an output. In 1.4.0 it is closed, which was seen in the simulation only. Do not use any of them on a large system.
>
> 1. **Any input can put out 48 V.** Connect no ribbon microphone, no line output and no output of the SD16 to an input while you test.
> 2. **Plug nothing into the ULTRANET sockets.** They carry a supply that nobody has [measured](../docs/ultranet-measurements.md).
> 3. **There is no password.** Whoever is on the network can switch on 48 V with a browser, on 1-8 as long as LV1 does not use the unit. Safe mode, OUT switch on 17-24, is the only lock.
> 4. **Outputs can jump to full scale** when a clock or a bit goes wrong. No loudspeaker and no earphones during tests.
> 5. **Only an SD16 revision A, and only an image with `sd16` in its name.** An SD8 has the same FPGA, and a bare image does not say which box it is for.
> 6. **Going back to the original firmware** worked on a real SD16 after an earlier version, not yet tried from 1.4.0: see [restoring the original firmware](../../../docs/restore-original.md#sd16).

FPGA image that makes an SD16 **revision A** appear on a SoundGrid network as a Waves IONIC 16. LV1 needs no driver for it. The original controller firmware (3.1) stays in place. Derived from the
[SD8 target](https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/firmware/targets/sd8/README.md), whose main board it shares.

| | |
|---|---|
| Inputs | 16, gain from -3 to 60 dB in 1 dB steps, 48 V on each |
| Outputs | 8 analogue; 9 to 12 as two AES3 pairs, not to be used yet |
| Sample rates | 44.1, 48, 88.2 and 96 kHz, as clock master or slave. As slave only simulated |
| Ports | A, and B as its backup in the same network |
| Control | LV1, a web page and an HTTP interface. While LV1 uses the unit, gain and 48 V on are LV1's |
| Fixed IP address | OUT switch on 9-16: 192.168.10.100, for setting up. Else DHCP |
| Safe mode | OUT switch on 17-24 at power-on: gain and 48 V locked off by the hardware |

## State

Everything was seen on **one** SD16, revision A. Details and all other functions: [validation](docs/validation.md).

| | 1.2.0 | 1.3.0 | 1.4.0 |
|---|---|---|---|
| 96 kHz with LV1, clock master | **one hour without an error** | tested by the owner, works; nearly four hours without a network error, LV1 connected for part of it; [two short cracks on one input](docs/validation.md#which-image-ran-and-what-was-seen) with 48 V, cause open | works, first run of minutes |
| As clock slave, and a change of the clock role | simulated, never tried on the unit | simulated, never tried on the unit | simulated |
| Port A, port B as its backup | both, and the change in both directions | port A only | both, and the change in both directions |
| Gain | on all 16 inputs as LV1 asked | in use, not checked | as LV1 asked, read on all 16 |
| 48 V | on and off on one input; the voltage was not measured | in use on one input, not checked | on and off on one input by LV1; the voltage was not measured |
| Web page, address by DHCP | yes | address and netmask; the new parts of the page are simulated | yes; the 48 V button by keyboard is simulated |
| Fixed address, address set on the page | not in it | simulated | simulated |
| 44.1, 48 and 88.2 kHz | by ear, with an earlier image | simulated | simulated |
| Rare loud click from a late packet | possible | possible | closed, simulated |
| Digital outputs 9 to 12 | simulated | simulated | simulated |
| Back to the original firmware | done once, works; which of the two it was is not noted | see 1.2.0 | not tried |

1.3.0 is [Proven](../../README.md): it ran on the unit from 2026-12-24 on, and its owner tested it. That does not lift its known fault. 1.4.0 passed the complete
simulation, runs on the unit since 2026-12-25, and is Proven too, on the word of its owner.

It presents itself with the vendor and device number of the IONIC 16, a product of Waves, because LV1 chooses its module by them. They are not assigned to this project.

## Read next

| You want to | Read |
|---|---|
| use it | [Using the SD16](docs/user-guide.md), [web page](docs/web-page.md), [HTTP interface](docs/http-api.md), [limits](docs/limits.md) |
| know what has been tested, and how | [Validation status](docs/validation.md) |
| understand it | [Architecture](docs/architecture.md), [glossary](../../../docs/glossary.md), [hardware](../docs/hardware.md) |
| test a unit | [Hardware checklist](docs/hardware-checklist.md) |
| write or restore a unit | [ATSB Flasher](../../../flasher/docs/user-guide.md), [the way back](../../../docs/restore-original.md#sd16) |

## Layout

| Directory | Content |
|---|---|
| `rtl/` | Verilog: top level, processor, Ethernet, audio, controller bus |
| `fw/` | C program of the soft processor; `fw/web/`: what only this firmware shows on the web page of the SD16 ([`../web`](../web/README.md)) |
| `constraints/` | pinout and timing |
| `sim/`, `tests/` | test benches, host tests, simulation checks |
| `ise/` | ISE 14.7 project files, Linux build script, the checks that a build must pass |

Start with `rtl/top.v` and `fw/main.c`. Every file says at its top what it is for.

## Build and test

Needed: Python 3.11, a C compiler, Icarus Verilog, and a RISC-V GCC that knows `rv32ic` / `ilp32` (`brew install riscv64-elf-gcc`). It is found by its usual names, another prefix goes into `CROSS`. No hardware. From the root of
the repository:

```sh
make -C boxes/behringer-sd16/soundgrid test                             # everything, an hour or more: the complete system is simulated many times
make -C boxes/behringer-sd16/soundgrid help                             # the single tests, most of them take seconds
make -C boxes/behringer-sd16/soundgrid fw                               # processor program only
ISE_HOST=user@build-host make firmware BOX=behringer-sd16 FIRMWARE=soundgrid   # FPGA image, needs ISE 14.7 on a Linux computer
```

`make test` at the root of the repository does **not** test this firmware. With the web page the program nearly fills its memory: GCC 16.2.0 leaves 608 bytes. What GCC 13.2 of Ubuntu 24.04 made of 1.3.0 was 396 bytes too large; it has not been tried with 1.4.0. `NET=0` leaves the page out and fits with both. All options: [build and
test](docs/build-and-test.md).

## Author

Ported from the OpenStagebox firmware for the SD8 and extended. The control plane is a port of
[WavesProtocol](../../../THIRD_PARTY_NOTICES.md) by shaneyake.

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors, and for what was taken over from the SD8, Copyright (c) 2026 Norman Alié and the OpenStagebox
contributors. Each file says which. Licence: [PolyForm Noncommercial 1.0.0](../../../LICENSE).
