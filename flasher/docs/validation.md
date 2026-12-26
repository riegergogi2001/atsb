# Validation of ATSB Flasher

ATSB Flasher is OpenStagebox Manager 0.9.0 under a new name, without its LV1 driver part.
Under its new name it has written a real SD16 from the command line, see below; **its window has not written a real box yet**, neither that of 0.11.0 nor one since. The
other hardware results were made with the Manager or with the development tool of OpenStagebox; the USB protocol and the write operations are the same code.

| Mark | Meaning |
|---|---|
| **Hardware** | observed on a real box |
| **Software** | automated or manual test of the real code, without the stagebox |
| **Simulated** | test against a simulated stagebox, network or host |
| **Pending** | not done |

## ATSB Flasher 0.13.0

The two lines about the packaged macOS program and its signature are about the release 0.11.0. 0.12.0 and 0.12.1 have no signature of an Apple developer.

| Item | Status | Detail |
|---|---|---|
| Operations, errors, pages, one-click choices, live side | **Simulated** | program tests on macOS, with simulated boxes and placeholder images |
| Any box: rows, words, write, interrupted write and original firmware of an invented box with an invented USB protocol | **Simulated** | no line of the program was made for it |
| Levels: one click only for proven firmware, the extra statement for everything else, also on the command line | **Simulated** | the rules, with placeholder images |
| Two definitions for one unit, two packages with one id, an image that its manifest gives to another box, memory that differs after the write | **Simulated** | each is refused or reported |
| Adding packages, known and own images and official updates in the window, selected or dropped | **Simulated** | placeholder files; a drop as an event of the program, not with the mouse |
| Window with light and dark appearance, three sizes, keys, (i), liability text before the first write | **Simulated** | macOS. Looked at there as a real window, light and dark; not seen on Windows |
| Images inside the program: only what a manifest pins, all of them, no file of a manufacturer; the same file added by the user is shown once | **Simulated** | small made-up files; the real ones: self-test of the packaged program |
| Updates: signature (vectors of RFC 8032), changed, cut, too large and redirected downloads, older lists, file names, full disk, cancel, writes that come first | **Simulated** | a server on the same computer, plain HTTP. HTTPS was tried by hand with a certificate of our own: refused if unknown, also by a packaged macOS program; accepted if known, from source only |
| Updates from a real server, with the real key and a public certificate; on Windows | **Software** | the download code took the files of the release 0.12.0 from GitHub, on macOS 26.5: with the one redirect, size and SHA-256 checked. A second redirect and a missing file were refused. The first update from one released version to the next, and Windows: Pending |
| The program replaces itself (Mac) | **Software** | two real builds on macOS 26.5 with Apple silicon, a list signed with the real key on this computer: one click in the window, 6 seconds, the new version opened; also from the command line. Made-up programs: one that does not start, a wrong version or identifier, a changed one, a folder without rights, an end that comes late. In /Applications, on an Intel Mac and from GitHub: Pending |
| The program moves to Applications (Mac) | **Software** | made-up programs in made-up folders: an older, the same and a newer copy, another program, no rights, the mark of a download. The real program, started from a real download: Pending |
| Packaged program, macOS | **Software** | release 0.11.0, build of 120420d with 5 images: its self-test on a copy with a simulated USB library, on macOS 26.5 with Apple silicon. No older macOS was tried |
| Packaged program for an Intel Mac | **Software** | release 0.12.0: all tests and its self-test through Rosetta on Apple silicon, which offers no AVX. Every system function it cannot do without is in the SDK of macOS 15.2. Not started on a real Intel Mac |
| macOS signature and notarization | **Software** | release 0.11.0: accepted by Apple, and by Gatekeeper on the build Mac for a copy marked as downloaded |
| This Mac: installed and packed version, the words of the button, a changed package, a build without one | **Simulated** | made-up packages; the Installer was not started |
| ATSB VSC 0.2.0 installed over 0.1.0 from its package | **Hardware** | 2026-12-26, one Mac, with the command `installer` and an earlier build of 0.2.0: Core Audio loads the driver without a signature of an Apple developer |
| The package opened by the button, and its removal | **Pending** | |
| First start of the program without an Apple signature on another Mac | **Pending** | |
| Packaged program, Windows | **Pending** | |
| Windows | **Pending** | not run there under this name |
| Write and restore on a real box | **Pending** | |
| Windows signature | **Pending** | |

## The S32, new in 0.13.0

**We know of no real S32 that was written with ATSB Flasher.** What was seen on a real one, with other tools: [the S32 over USB](../../boxes/behringer-s32/docs/usb-image.md).

| Item | Status | Detail |
|---|---|---|
| Recognition by the USB identifiers with any text, the Xilinx type refused, a DL32 not looked for | **Simulated** | what a real unit says is not known |
| Blocks of a single and of the combined firmware, of a long bitstream, and of the original; no restart command | **Simulated** | placeholder images; the exact list of the blocks |
| Image files of the builds of 2026-12-26, SoundGrid, AoIP, AoIP without port B, combined | **Software** | made with `pack_s32.py`, with build records written by hand, because these builds are older than `BUILD`. The check sums that the real loader names are those that the script works out. All but the third were also written to the simulated S32, once, by hand, in an earlier form of the script |
| `make images` and `make pack` with their records | **Software** | with false tools in place of synthesis, compiler and packer; with the real ones **Pending** |
| S32 programs in the form of the update mode, made from the official update of the user | **Software** | with the real official update 3.1 and the three real builds: every byte for the box is the same as from the packer of the port. Our files hold no part of that pattern. Not written to a real S32 |
| Units without a serial number: no record of another one, an exchanged unit refused before the write | **Simulated** | |
| The official S32 update 3.1 recognised, that of the DL32 refused | **Software** | the files from the website, on one computer. In the automated tests: made-up ones |
| The original firmware written | **Simulated** | with made-up content; once by hand with the real file, to the simulated S32 |
| Wrong image files, 45 cases: each refused when read, and wrong parts also when the file is made | **Simulated** | |
| An S32 image to an SD16, an SD8 image to an S32, both ways with the original firmware | **Simulated** | each refused, in the checks and in the backend |
| Cable out, a block without answer, a second S32, an SD16 and a DL32 beside it | **Simulated** | an interrupted write is recorded and can be repeated. What a real box does after one is only [read from the sources](../../boxes/behringer-s32/docs/usb-image.md#when-a-write-breaks-off) |
| The SD8 and SD16 after the common USB part was moved | **Simulated** | their tests are unchanged, among them the comparison with the reports of the flasher that wrote a real SD8 |
| Any write to a real S32, its start afterwards, the way back | **Pending** | [open questions](../../boxes/behringer-s32/docs/usb-image.md#open-questions-for-somebody-with-a-real-s32) |
| A packaged program with S32 images | **Pending** | |

## On the SD8, as OpenStagebox Manager 0.9.0

| Item | Status | Detail |
|---|---|---|
| USB data identical to that of the development tool used on the real SD8 | **Software** | byte for byte |
| Recognition of the official 3.1 file, refusal of 3.0 | **Software** | |
| Install OpenStagebox firmware on a real SD8, from Windows 11 | **Hardware** | one SD8, Manager build `e346396d`, 2026-12-18 with the earlier 1.1.1 build; Manager build `9a66e588` with build 73cb996, 2026-12-18 |
| Restore the official 3.1 firmware on a real SD8, from Windows 11 | **Hardware** | same unit and build |
| Unplugged USB, two stageboxes, cancel (checklist A3, A6, A8) | **Pending** | |

## On the SD16, as OpenStagebox Manager 0.9.0

State on 2026-12-24. The SD16 (USB 1397:00D5, product string `SD16 03.00`, XC3S1400A) is a second device; the lines
above are about the SD8.

| Item | Status | Detail |
|---|---|---|
| Official 3.1 update written completely | **Hardware** | one SD16, from macOS: 256 blocks, 0 retries, controller 01.02 to 03.00. The box was not seen running with a console before the next image |
| SoundGrid test images written, FPGA part only | **Hardware** | several times on the same unit: 291 blocks, 0 retries. No read-back exists |
| Restoring the original firmware from a SoundGrid image | **Hardware** | once, by the owner of the unit: works, his word. With which program and from which version is not noted |
| Recognised by the packaged macOS application | **Hardware** | one SD16 in update mode, read-only USB listing, build of commit 24e0652, 2026-12-23: model, revision A, controller 03.00 |
| ATSB for SoundGrid 1.3.0, then called SoundGrid, written with one click | **Hardware** | 2026-12-24, by its owner, with the copy of the Manager that ATSB started from: 271 blocks, 0 retries |
| ATSB for SoundGrid 1.4.0, written with the command line of ATSB Flasher | **Hardware** | 2026-12-25, one SD16, macOS, build of ed2df38: 272 blocks confirmed, restarted by itself |
| Restore with the Manager itself | **Simulated** | with a placeholder image and a test manifest |
| SD8 image refused on an SD16, SD16 image refused on an SD8 | **Simulated** | in the checks, before the first block and in the backend |
| Revision B refused | **Simulated** | no unit seen |
| Live side: one, two and eight boxes, lost and found, a new address, wrong, slow and huge answers, a foreign web server | **Simulated** | simulated boxes; servers on the same computer |
| Live side on a real box, AoIP 0.2.0 | **Hardware** | 2026-12-25, one SD16, from the sources, one minute: 122 readings of the state and 60 of the details, none failed, half of them within 15 ms. Levels were not compared: nothing was playing on its sockets |
| Live side on a real box, SoundGrid; several real boxes; the search for boxes on a real network; Windows | **Pending** | the two requests themselves were tried on SoundGrid 1.4.0 next to LV1: 80 readings, none failed |
| One-click choices of the SD16: waiting, time limit, cancel, wrong or second stagebox, unplugged while writing, changed files | **Simulated** | macOS, placeholder images. On a real SD16 only the plain write above |
| Restart by itself after the last block | **Hardware** | owner's observation on one SD16: it restarted and ran with USB still connected |

## Programming method

| Item | Status | Detail |
|---|---|---|
| OpenStagebox firmware written over USB with the development tool | **Hardware** | from macOS, up to 290 pages, the limit accepted by the program |
| Official audio/network part written back | **Hardware** | several times |
| Official controller part written | **Hardware** | once |
| Replacement of an image that did not start | **Hardware** | several times |
| USB programming from Windows | **Hardware** | Windows 11, with the Manager: see the Manager lines above |
| Programming interrupted on purpose | **Simulated** | |
