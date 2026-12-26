# ATSB: rules for agents and contributors

The repository must build and make sense alone, for someone who has nothing else, and must be fit to be public at any time.

## Map

| Path | Owner of |
|---|---|
| `boxes/<box>/box.json` | how the program recognises a box, and what it may do with it |
| `boxes/<box>/<firmware>/` | one firmware: sources, tests, documents, changelog, or only the manifest of an image made elsewhere |
| `boxes/<box>/front.json` | the drawing of its front, as data, from our own description |
| `DISCLAIMER.md`, marked part | the only text about risk and liability: the program shows it from there |
| `docs/box-template/` | what a new box and a new firmware start from. The checks accept it as it is, also in place |
| `boxes/originals/` | SHA-256 of the official updates, nothing else of them |
| `boxes/behringer-sd16/soundgrid/` | the only SD16 firmware. `fw/identity.h`: network identities. `constraints/sd16.ucf`: pins |
| `boxes/behringer-sd16/web/` | the only web page of the SD16, for every firmware of it. A firmware keeps what only it shows in its own `fw/web/` |
| `mac-aoip/` | the AoIP program for the Mac. Its answers to a controller are those of the SD16 firmware: change both, or name the difference in `tests/against_firmware.py` |
| `flasher/src/atsb/flashing/` | the only implementation of the USB protocols. The rest of `flasher/src/` names no box, except the live side |
| `flasher/src/atsb/live/` | the only way to a running box. Two requests, both only read |
| `flasher/src/atsb/updates/` | the only downloads, and the only check of a signature. Format: `docs/updates.md`. The private key never enters the repository |

Never add a second implementation of something listed here.

## Commands

`make help`, `make test`, `make check`. Details: the README of each folder.

## Hard rules

1. **No manufacturer content.** No file, extract, decompiled code, manual, picture, licence or key. Facts needed for
   interoperability are written in our own words. In doubt, leave it out and say so.
2. **No compiled, captured or private file**: no `.bit`, `.dll`, `.exe`, capture, address, account, workstation path.
   `make check` enforces part of this. Do not widen its allowlist to make it pass. The released program holds the firmware images: they come
   from a folder of the person who builds, and only what a manifest pins is taken (`flasher/scripts/prepare_resources.py`). Never an official update.
3. **No reference to private material**, not even by name or link.
4. **Hardware is written only when its owner asks for it, each time.** Never program, reset or power-cycle a unit from a
   test. Protect people and gear: 48 V and full-scale audio are real.
5. **Do not touch** clocks, synthesis options, placement seeds, pin constraints or the page order of the USB protocol
   without a hardware test plan.
6. **`proven` is a promise.** A manifest says it only for the exact payload, revisions and controller versions that ran on a real unit,
   on the word of the owner of that unit.
7. **Never change a pinned hash or version to make a build pass.** A new hash means a new build: validate it first.
8. **Say what was really tested**, with the words of the validation documents: Hardware, Software, Simulated, Pending.
   A result holds for the exact file that was tested.
9. **Do not weaken** authentication, signature or licence checks of any product.
10. **Keep every copyright notice, the Required Notice lines and the licence texts.**
11. Do not publish, push, tag or release without the owner's explicit approval.

## Conventions

- English for documents, comments, identifiers and commits.
- Every source file of a firmware names its copyright holder: `make check` looks for it.
- The tests of the SD16 look for the console messages of its program: both change together.
- Code of a box stays in its folder. Extract common code when a second box needs it.
- Small commits, one subject each. `make test` passes before a merge.
