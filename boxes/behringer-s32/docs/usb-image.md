# The S32 over USB: update mode, image file, and how a firmware gets into ATSB Flasher

**Nothing on this page was done to a real S32 with ATSB Flasher.** The program was tested with a simulated one.

| Mark | Means |
|---|---|
| **Seen** | on one real S32, by the author of the [S32 port](../s32flex-plus/README.md), with his own tools |
| **File** | read from the official update 3.1, without running it |
| **Unknown** | nobody has told us |

## Update mode

| | | |
|---|---|---|
| How to get there | USB in, then power on | Seen |
| USB identifiers | `1397:00f7` with the Lattice FPGA, `1397:00d6` with the Xilinx one | first Seen, both File |
| Text it shows on USB | the program accepts any, and puts it into the diagnostic report | Unknown |
| Version of the original controller program | the program names none | Unknown |
| Transfer | blocks of 2,048 bytes, each confirmed: the same as for the SD8 and SD16 ([`sdx_protocol.py`](../../../flasher/src/atsb/flashing/backends/sdx_protocol.py)) | Seen, File |
| Reading back | no command for it is known, so what is in a box cannot be saved or compared | Unknown |

| Blocks | Memory | |
|---|---|---|
| `0x0000` to `0x0003` | the update mode itself | ATSB Flasher never sends them. The notes of the port say that the update mode refuses them; no test of it is written down |
| `0x0004` to `0x007F` | controller, from `0x08002000`, 248 KB | written in the form that the update mode expects: [below](#no-key-and-no-program-of-the-manufacturer-in-our-files) |
| `0x1000` to `0x11FF` | external flash of the FPGA, 1 MB | written as it is |

A bitstream stands in the external flash as a record: its length in 4 bytes, highest first, then the `.bit` file, then `0xFF` up to a whole block. The FPGA loads the one at block `0x1000`.

The page order and the length limit of the SD8 and SD16 repair a fault of their Xilinx board. They do not apply here: blocks go in order, with the true length.

**The Midas DL32 gets the same FPGA image from its maker, but another controller program.** Its vendor number on USB is `26a0`. The program does not look for it, and an image for the S32 names its box.

### Why the write ends without the start command

The official updater ends with a start command (File). A real S32 obeyed it and started our program with the cable in; others of its writes were ended without it, by USB out, power off and power on, and started too (Seen, with our programs).
ATSB Flasher leaves it out, for our firmware and for the original: no firmware starts by itself with loudspeakers connected, and the write can be repeated at once. That the original also starts without it was not seen.
Whether the outputs are silent in update mode is open too, so nothing stays connected during a write.

### When a write breaks off

**The box must be written again, and must not be used before.** What it does when it is switched on without USB depends on how far the write came:

| Broken off | What may start |
|---|---|
| single firmware or original, in the bitstream | the program that was there before, without its bitstream |
| the same, in the program | a program that is half new and half old |
| combined, in the loader | the same |
| combined, behind the loader, before the first bitstream is whole | nothing: the loader checks the chosen program and its bitstream, and stops with all LEDs blinking |
| combined, in the last bitstream | **SoundGrid starts, whole and checked.** Only with MUTE ALL held does the loader look at both bitstreams and stop |

This is read from the sources of the loader, not tried. A bitstream that was in the box already and is the same counts as whole.

Another order would not mend it, as far as the facts go. For the last line, the second bitstream could be sent before the first; but the update mode was only ever seen to write the first one first, and what it erases when the length at
block `0x1000` arrives is not known. For a single firmware, its first block could be sent last; that would help only if the update mode refused to start an unfinished program, and nothing says that it does. So the order stays the one that
real units were written in.

## The image file

A manifest pins one file, and a firmware of the S32 has two or five parts. `.s32image` holds them. All numbers are little endian.

| Offset | Size | Content |
|---|---|---|
| 0 | 8 | `ATSB-S32` |
| 8 | 2 | version of the format, 2. Version 1 held the programs in the form of the update mode and is not read any more |
| 10 | 2 | number of parts |
| 12 | 32 | `behringer-s32/B`, the box and the revision, filled with zeros |
| 44 | 8 for each part | first block, then length in bytes |
| behind | | the parts, one after the other, nothing behind them |

The parts are sent in the order of the file. There are two layouts and no other one:

| Version | Parts, by their first block |
|---|---|
| SoundGrid, or AoIP | bitstream `0x1000`, program 4 |
| combined | loader 4, SoundGrid program 18, AoIP program 58, SoundGrid bitstream `0x1000`, AoIP bitstream at the next multiple of 4,096 bytes behind it |

The single ones are in the order of the official update. In the combined one the loader is first, [which helps when a write breaks off](#when-a-write-breaks-off), but not in every case.

A file is refused, when it is made, added and written, for: another format version, box or FPGA; another layout; a part that is not made of whole blocks, overlaps another one or leaves its memory; a wrong length or filling
of a bitstream; a program without its head or with a wrong check sum; anything missing or left over. Damage inside a program or a bitstream is found only by the SHA-256 of the manifest. The code: [`s32_image.py`](../../../flasher/src/atsb/flashing/backends/s32_image.py).

### No key and no program of the manufacturer in our files

The update mode takes a controller program only with a head (at `0x1C`: tag `S32 `, length, CRC-32 of the words without length and check sum, mark `byTZ`) and masked with a pattern that Behringer uses for every S32. So:

- **That pattern is not in this repository, not in ATSB Flasher and not in a release**, and no file of ours holds a program masked with it. Our image files hold our own programs as they were built.
- **ATSB Flasher asks once for the official update 3.1**, which every user downloads from Behringer himself. It is the same file that brings the original firmware back, so nobody writes our firmware to an S32 without having the way back.
- When it checks and writes a firmware, the program reads the pattern out of that file, on the computer of the user, and keeps it in the memory only. It is not stored, shown, logged or sent. The code: [`s32_packing.py`](../../../flasher/src/atsb/flashing/backends/s32_packing.py).
- **One table is the same as in the original program**: 20 numbers that say how the relays and switches of a microphone input are set for each step of gain. They describe the circuit of the box and say nothing about the pattern.
- The purpose is that our own program runs on a box that belongs to its user. The official update is not changed, not copied into anything of ours and not passed on.

This says what the program does. It is no legal advice, and the law differs between countries. Behringer has not approved any of this.

**Licences.** SoundGrid and the loader are GPL-3.0-only, AoIP is under PolyForm Noncommercial. They are separate programs that the file only stores side by side. The file itself says nothing of licences: its
manifest does, in `licence` and `redistribution`. See [LICENSES](../../../LICENSES/README.md#s32-images).

## Bringing a firmware into the program

The manifests are in `soundgrid/`, `aoip/` and `combined/` beside this folder. Each needs its final image at build time.

1. Build, from a commit that is public ([how](../s32flex-plus/README.md#build-and-install)): `make images VERSION=combined`. The same for `soundgrid` and `aoip`. `make pack` and a key are only for the tools of the port, not for this.
2. Make the image file and a draft of its manifest, outside of the repository:

   ```sh
   python3 flasher/scripts/pack_s32.py boxes/behringer-s32/s32flex-plus/build/combined --version 0.3.1 --commit <commit> --out <folder>
   ```

   What it checks, and what that shows:

   | Check | Shows | Does not show |
   |---|---|---|
   | `BUILD`, written by `make images`: commit, whether anything was changed, version, port B, SHA-256 of the raw files | bitstreams and raw programs are those that one run left; `--commit` is the commit of that run | that somebody did not write the list by hand |
   | the loader names length and check sum of both bitstreams | in the combined version, the bitstreams are those that this loader starts | that a real box starts them |

   A build with uncommitted changes is refused. One without port B gets `port-a` in its id and "port A" in its name, so it is another firmware.
3. Read the draft. It is right for the checks, and says `simulated`. Complete `validation`, `limitations` and `facts` with what is known of **this file**.
4. Put only the `.json` into `boxes/behringer-s32/soundgrid/`, `aoip/` or `combined/`, one folder for each firmware, with a `README.md`. Name the main one in `firmware_choices` of [`box.json`](../box.json).
5. Put the `.s32image` into the folder of the images (`ATSB_IMAGES`). Raise the version of ATSB Flasher to 0.13.0: the manifests ask for it, because an older program has no protocol for the S32.
6. Update the tables in the [root README](../../../README.md) and in [boxes](../../README.md), then `make test` and the [release steps](../../../docs/releasing.md#atsb-flasher).

`proven` only after exactly this file ran on a real S32, on the word of its owner.

## Open questions, for somebody with a real S32

1. What does it call itself in update mode? Tools > Details and log shows the product, manufacturer and serial texts. **Nothing is written for this.** The official updater also asks for the USB text with number 4 and expects it to begin with `FW` (File): is it there?
2. Does a unit have a serial number of its own on USB? Without one, two at once are refused, and the program remembers what it wrote only until the unit is unplugged.
3. Does the original firmware 3.1, written with ATSB Flasher, start and work with a console? This is the first write to do, before any firmware of ours.
4. Does the **original** start after USB out, power off and on, without the start command? With our programs an S32 did.
5. What do its LEDs show in update mode?
6. What happens when the cable is pulled in the middle, does the repeat work, and what does the box do if it is switched on without USB before that? Does the update mode look at a program before it starts it?
7. Are the outputs silent and is 48 V off in update mode, during the write and at the first start? Measure with nothing connected.
8. Does the original firmware come back over a firmware of ours? Only this shows the way back.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.
