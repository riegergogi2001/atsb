# Licences

Unless a folder or a file says otherwise, everything here is under the PolyForm Noncommercial License 1.0.0
(SPDX: `PolyForm-Noncommercial-1.0.0`), see [LICENSE](../LICENSE). It is source-available, not an OSI open-source licence,
because it does not allow commercial use.

| Part | Licence |
|---|---|
| Program, SD16 firmware, tools, documentation | [PolyForm-Noncommercial-1.0.0](PolyForm-Noncommercial-1.0.0.txt). Based on OpenStagebox by Norman Alié |
| `boxes/midas-dl32/docs/preamps-of-the-old-revision.md` | © 2026 Julian Ruppel, who gave these notes to the project. They have no licence of their own: ask him before using the text elsewhere |
| `third_party/WavesProtocol/` | [MIT](MIT.txt), © 2026 shaneyake |
| `boxes/behringer-s32/s32flex-plus/` (SoundGrid, boot loader, tools) | [GPL-3.0-only](../boxes/behringer-s32/s32flex-plus/LICENSE), © 2026 xiaoyu and the S32Flex+ contributors. The folder is separate from the program and the program imports no code from it. Its images: [below](#s32-images) |
| `boxes/behringer-s32/s32flex-plus/aoip/` | [PolyForm-Noncommercial-1.0.0](../boxes/behringer-s32/s32flex-plus/aoip/LICENSE.txt), © 2026 S32 AoIP port contributors and contributors named in its notice; includes [MIT](../boxes/behringer-s32/s32flex-plus/aoip/LICENSES/MIT-RadioFoundry.txt) USB stub and Apache-2.0 Inferno notice |
| Code ported from it, listed in the [third-party notices](../THIRD_PARTY_NOTICES.md) | PolyForm-Noncommercial-1.0.0 AND MIT: keep both notices |
| `fw/arc.c`, `fw/info.c`, `fw/mdns.c` of the [AoIP firmware](../boxes/behringer-sd16/aoip/README.md) and of the S32 AoIP mode in [`s32flex-plus/aoip/`](../boxes/behringer-s32/s32flex-plus/aoip/README.md), adapted from Inferno-FPGA | PolyForm-Noncommercial-1.0.0 AND [Apache-2.0](Apache-2.0.txt), © 2025-2026 Nick: keep both notices, [this one](Inferno-FPGA-NOTICE.txt) too |
| The image of the SD8 firmware, inside a released ATSB Flasher | PolyForm-Noncommercial-1.0.0, © 2026 Norman Alié and the OpenStagebox contributors: keep the [notices of his project](OpenStagebox-THIRD_PARTY_NOTICES.md), here as he wrote them |

Older files say "the OpenStagebox contributors" in their notice; it stays as it is. Files without a notice are covered by this table.

A box folder may have its own licence. Its LICENSE file then applies to that folder only. The noncommercial limit of the
other parts does not restrict it, and its licence does not extend to them.
Whoever shares a part passes on its licence and every line that starts with "Required Notice:".

## Which licence fits where

| Licence | A box folder of its own | In one image or program with code under PolyForm Noncommercial |
|---|---|---|
| PolyForm Noncommercial 1.0.0 | yes | yes |
| MIT, BSD, ISC, Zlib, 0BSD, CC0 | yes | yes, keep the notices |
| Apache-2.0 | yes | yes: copy of the licence, NOTICE file, changed files marked |
| MPL-2.0 | yes | yes: its files stay under it, with their source |
| CERN-OHL-P / CERN-OHL-W | yes | P yes; W: ask first |
| LGPL | yes | program: only as a shared library that can be replaced. Firmware image: no |
| GPL, AGPL, CERN-OHL-S | yes, if fully independent | **no**, not in one program. Separate programs in one file: only as described under [S32 images](#s32-images) |
| CC BY-NC | documents and pictures | not for code |
| None, "personal use" without a licence text, no derivatives | **no** | no |

**GPL.** It forbids further restrictions, and a noncommercial limit is one. So a GPL box shares no source file with the other
folders, the program imports no GPL code, and a GPL image is a separate file that the program only copies to the box. Whoever
publishes such an image also provides its complete source.

### S32 images

An `.s32image` ([format](../boxes/behringer-s32/docs/usb-image.md#the-image-file)) can hold a SoundGrid program with its gateware and the loader (GPL-3.0-only) beside an AoIP program with its
gateware (PolyForm Noncommercial). They stay **separate programs, only stored side by side**: each has its own processor program and its own bitstream, none links code of the
other, and only one runs at a time. The build of the AoIP bitstream reads one list of the board from the other folder, `fpga/board.txt`: which pin of the chip goes where. The manifest names the licence of every part. ATSB Flasher copies the file to the box, and the code that makes and reads it was written new for it. The facts about the format (places, head, check sum) are on that page and in the GPL tools of `s32flex-plus/`; no code was taken from those.

Whoever passes such a file on, alone or inside ATSB Flasher, adds the texts that its manifest names in `redistribution`, and for the GPL parts the complete source of exactly that build.

**SoundFlex.** The [README of the SoundGrid sources](../boxes/behringer-s32/s32flex-plus/README.md#authors-and-licence) says that they use work of SoundFlex under MPL-2.0, but no file there is marked with that licence, so the `licence` of a manifest does not list it and its
`redistribution` says why.

**Open:** which files hold that work is a question for the author of the port. The images hold the programs as the published source builds them, without a key or a program of the manufacturer: none is needed to make them ([how a box takes them](../boxes/behringer-s32/docs/usb-image.md#no-key-and-no-program-of-the-manufacturer-in-our-files)).

This page is not legal advice.
