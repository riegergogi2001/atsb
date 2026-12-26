# Changelog

Every part has its own version and its own changelog: [versions and releases](docs/releasing.md). This page lists what changed for
the repository as a whole.

| Part | Changelog |
|---|---|
| ATSB Flasher | [flasher/CHANGELOG.md](flasher/CHANGELOG.md) |
| ATSB for SoundGrid, firmware for the Behringer SD16 | [its changelog](boxes/behringer-sd16/soundgrid/CHANGELOG.md) |
| ATSB for SoundGrid, firmware for the Behringer SD8 | [its changelog](boxes/behringer-sd8/soundgrid/CHANGELOG.md) |
| ATSB for AoIP, firmware for the Behringer SD16 | [its changelog](boxes/behringer-sd16/aoip/CHANGELOG.md) |
| S32Flex+ SoundGrid and AoIP, sources for the Behringer S32 | [its changelog](boxes/behringer-s32/s32flex-plus/CHANGELOG.md) |
| ATSB VSC, the virtual sound card for the Mac | [its page](mac-aoip/README.md) |

## 2026-12-26

- New: [ATSB VSC](mac-aoip/README.md), a virtual sound card for the Mac on the audio network.
- New: sources of an AoIP firmware for the Behringer S32.
- [What the official updates say about each box](docs/original-updates.md), for whoever brings a firmware to another one.

## 2026-12-24

First state of the repository. Nothing has been released.

- The SD16 firmware and the desktop program of OpenStagebox, both based on commit `2a363a0` of
  [OpenStagebox](https://github.com/normanalie/OpenStagebox), in one repository with a folder per box.
- The program is called ATSB Flasher and works for any box that has a description file.
- Boxes that can be written: Behringer SD8 and SD16, revision A.
- Guide and template for a new box or firmware, rules for contributions, disclaimer.
