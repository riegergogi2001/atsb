# Behringer SD16

**From SoundGrid 1.7.2 and AoIP 0.3.6 on, gain and 48 V are unlocked on this box in revision B. Simulated only, never measured: test with caution**, by the [three steps](soundgrid/CHANGELOG.md) before anything is connected.

16 microphone inputs, 8 line outputs. ATSB Flasher shows which hardware revision you have.

**Revision B** (Lattice FPGA): ATSB for SoundGrid 1.7.2 and ATSB for AoIP 0.3.6, level Test, up to 48 kHz. Simulated only, never written to a real SD16. Two real SD8, whose board it shares, showed two faults of the versions before, closed in these; that inputs
1 to 8 are on the right line now follows from that board and is not measured on an SD16. Gain and 48 V are open and not measured:
start with the [test list of the SD8 revision B](../behringer-sd8/docs/test-list-rev-b.md), and do for all 16 inputs what it says for 8.

**Revision A** (Xilinx FPGA) has two firmwares, both in development and not for live use:

- **[ATSB for SoundGrid](soundgrid/README.md) 1.4.0**: proven on a real unit, but **an output can jump to full level at the moment of a patch: no loudspeakers while you patch.** 1.7.0, a test version, closes the likely cause; it also has a recorder beside LV1 at 96 kHz and outputs that wait as long as LV1 asks for. [What was seen, and with which version](soundgrid/README.md#state).
- **[ATSB for AoIP](aoip/README.md) 0.3.2**, compatible with Dante: proven on a real unit, still in development. 0.3.2 mends one fault and has played on it too, on one network so far. 0.3.1 runs with two networks and played a night of music; sound at the inputs, gain and 48 V have not been tried. 0.3.4, a test version, ends faults that begin after 24.86 days without a break.

Which image of the two test versions is ready stands in the [table](../README.md).

| Read | For |
|---|---|
| [ATSB for SoundGrid](soundgrid/README.md) | the box as a Waves IONIC 16 for LV1 |
| [ATSB for AoIP](aoip/README.md) | the box on a network compatible with Dante; port B is the secondary network |
| [Hardware](docs/hardware.md), [ULTRANET measurements](docs/ultranet-measurements.md) | what is known of the board |
| [Web page](web/README.md) | the page shared by every SD16 firmware |
| [Original firmware](../../docs/restore-original.md) | the way back |

Licence: `PolyForm-Noncommercial-1.0.0`, ported files also MIT, see [LICENSES](../../LICENSES/README.md). Parts are based on OpenStagebox.
