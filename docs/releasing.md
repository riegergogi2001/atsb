# Versions and releases

Every firmware has its own version and changelog, and so has ATSB Flasher. There is no version of the whole repository;
its [changelog](../CHANGELOG.md) lists what concerns no single part, and links the others.

| What | Version in | Changelog | Tag |
|---|---|---|---|
| a firmware | its manifest, or the top heading of its changelog while there is none | `boxes/<box>/<firmware>/CHANGELOG.md` | `<box>-<firmware>-<version>`, for example `behringer-sd16-soundgrid-1.3.0` |
| ATSB Flasher | `flasher/src/atsb/__init__.py` | [flasher/CHANGELOG.md](../flasher/CHANGELOG.md) | `flasher-<version>` |
| ATSB VSC | `mac-aoip/driver/Info.plist` | the table of tests in [its README](../mac-aoip/README.md) | none: it is inside ATSB Flasher |

Versions are `MAJOR.MINOR.PATCH`.

## A firmware

1. Build, then test on hardware with an approved plan, for the SD16 its [checklist](../boxes/behringer-sd16/soundgrid/docs/hardware-checklist.md).
2. Write the manifest of the exact file that was tested, with its [level](../boxes/README.md), and update the validation document, the
   changelog and the table of the boxes. `flasher/tests/test_boxes.py` compares them.
3. ISE writes the build time into the header of a `.bit` file, so a rebuilt file never has the same SHA-256.
4. An image that is given to others needs both Required Notice lines, the PolyForm Noncommercial licence and, for the
   SoundGrid firmware, the MIT text of WavesProtocol beside it. It never goes into Git.

## ATSB Flasher

1. Raise `__version__`, complete the changelog, run `make test`. Set `MIN_SERIAL` in `updates/config.py` to the serial of the newest update list, once there is one.
2. Build with the firmware images, on macOS with `make flasher IMAGES=<folder> MAC_PACKAGE=<ATSB-VSC.pkg>` (the second is the installer of [ATSB VSC](../mac-aoip/README.md), built from the same commit), on Windows with `scripts/build.ps1`: [how](../flasher/README.md#build).
   Every image that a manifest pins must be there, and nothing else is taken. `release-manifest.json` lists what is inside.
   `scripts/verify_release.py` starts the finished program alone, looks for the licence and for manufacturer content, and
   writes `SHA256SUMS`.
   0.11.0 was signed and notarized. From 0.12.0 on the Mac version has no signature of an Apple developer: the notes of the release say so and link [the steps](../flasher/docs/user-guide.md#first-start-on-a-mac).
3. Packed Qt is under the LGPL: keep it unmodified, with its licence texts. Whether the noncommercial licence of the program
   fits all conditions of the LGPL is an open question; a release of the sources alone avoids it.

4. For the programs that are out: make the signed [update list](updates.md#publish-it-on-github) and put it into the release `updates` of the public repository, after the release itself.

Publishing is a separate, manual decision of the owner of the repository.
