# Behringer SD8

**From SoundGrid 1.7.2 and AoIP 0.3.6 on, gain and 48 V are unlocked on this box in revision B. Simulated only, never measured: test with caution**, by the [three steps](../behringer-sd16/soundgrid/CHANGELOG.md) before anything is connected.

8 microphone inputs, 8 line outputs. ATSB Flasher shows which hardware revision you have.

**Revision B** (Lattice FPGA): ATSB for SoundGrid 1.7.2 and ATSB for AoIP 0.3.6, level Test, up to 48 kHz. **SoundGrid 1.7.2 starts on a real one:** network, clock, 0 V at all inputs after the start, and the way back. 48 V on, gain and sound were not tried with it yet, and AoIP 0.3.6 is simulated only. They close two faults that owners of real ones found
in 1.7.0 or in a build of their own ([issue 4](https://github.com/riegergogi2001/atsb/issues/4), [issue 6](https://github.com/riegergogi2001/atsb/issues/6)): no link and no web page, and input 1 at input 9. Do not use 1.7.0 and 0.3.4 on it.
The way back to the original 3.1 worked for both. What was seen, by whom, and what to look at now: [test list](docs/test-list-rev-b.md).

**Revision A** (Xilinx FPGA) has three firmwares. Which image of the first two is ready stands in the [table](../README.md).

- **[ATSB for SoundGrid](soundgrid/README.md) 1.7.0**, the first choice in ATSB Flasher: up to 96 kHz, two ports. Simulated only: the [test list](docs/test-list.md) says what a real SD8 has to show.
- **[ATSB for AoIP](aoip/README.md) 0.3.4**, compatible with Dante, two networks: in development. Simulated only, the same test list.
- **OpenStagebox 1.1.1**, shown as **SoundGrid 48 kHz**: proven on a real SD8.

The rest of this page is about the last one. The sources, the image and the driver for Waves LV1 are in
[its project](https://github.com/normanalie/OpenStagebox), not here. This folder holds only what ATSB Flasher needs to
recognise and write the image of release 1.1.1.

The released ATSB Flasher has it inside. One that was made without images asks for the `.bit` file of
[release v1.1.1](https://github.com/normanalie/OpenStagebox/releases/tag/v1.1.1), and accepts it by its SHA-256 only. The
[notices](../../LICENSES/OpenStagebox-THIRD_PARTY_NOTICES.md) of that project go with the image.

ATSB Flasher does not install the LV1 driver. Use the Manager of that project for it, or set the OUT switch to A17-24, where
the box needs none.

| Read | For |
|---|---|
| [Hardware](docs/hardware.md) | board, controller, USB, JTAG |
| [FPGA pinout](docs/fpga-pinout.md), [clocking](docs/clocking.md), [converters and preamps](docs/audio-converters-and-preamps.md), [flash memory](docs/flash-memory.md) | details. The SD16 has the same main board |
| [Original firmware](../../docs/restore-original.md) | the way back |

Licence of this folder: `PolyForm-Noncommercial-1.0.0`, © 2026 Norman Alié and the OpenStagebox contributors. The hardware
documents come from OpenStagebox, commit `2a363a0`, with changes.
