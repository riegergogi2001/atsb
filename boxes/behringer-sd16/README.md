# Behringer SD16

16 microphone inputs, 8 line outputs. Supported: hardware revision A.

Two firmwares, both in development and not for live use:

- **[ATSB for SoundGrid](soundgrid/README.md) 1.4.0**: proven on a real unit. 1.5.0, with a recorder beside LV1 at 96 kHz, is a test version. [What was seen, and with which version](soundgrid/README.md#state).
- **[ATSB for AoIP](aoip/README.md) 0.3.1**, compatible with Dante: level Test. 0.3.2 mends one fault and is a test version. It runs on a real unit with two networks; sound at the inputs, gain and 48 V have not been tried.

| Read | For |
|---|---|
| [ATSB for SoundGrid](soundgrid/README.md) | the box as a Waves IONIC 16 for LV1 |
| [ATSB for AoIP](aoip/README.md) | the box on a network compatible with Dante; port B is the secondary network |
| [Hardware](docs/hardware.md), [ULTRANET measurements](docs/ultranet-measurements.md) | what is known of the board |
| [Web page](web/README.md) | the page shared by every SD16 firmware |
| [Original firmware](../../docs/restore-original.md) | the way back |

Licence: `PolyForm-Noncommercial-1.0.0`, ported files also MIT, see [LICENSES](../../LICENSES/README.md). Parts are based on OpenStagebox.
