# Licences

Unless a folder or a file says otherwise, everything here is under the PolyForm Noncommercial License 1.0.0
(SPDX: `PolyForm-Noncommercial-1.0.0`), see [LICENSE](../LICENSE). It is source-available, not an OSI open-source licence,
because it does not allow commercial use.

| Part | Licence |
|---|---|
| Program, SD16 firmware, tools, documentation | [PolyForm-Noncommercial-1.0.0](PolyForm-Noncommercial-1.0.0.txt). Based on OpenStagebox by Norman Alié |
| `boxes/midas-dl32/docs/preamps-of-the-old-revision.md` | © 2026 Julian Ruppel, who gave these notes to the project. They have no licence of their own: ask him before using the text elsewhere |
| `third_party/WavesProtocol/` | [MIT](MIT.txt), © 2026 shaneyake |
| `boxes/behringer-s32/s32flex-plus/` (SoundGrid, boot loader, tools) | [GPL-3.0-only](../boxes/behringer-s32/s32flex-plus/LICENSE), © 2026 xiaoyu and the S32Flex+ contributors. The folder is separate from the program and the program imports no code from it |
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
| GPL, AGPL, CERN-OHL-S | yes, if fully independent | **no** |
| CC BY-NC | documents and pictures | not for code |
| None, "personal use" without a licence text, no derivatives | **no** | no |

**GPL.** It forbids further restrictions, and a noncommercial limit is one. So a GPL box shares no source file with the other
folders, the program imports no GPL code, and a GPL image is a separate file that the program only copies to the box. Whoever
publishes such an image also provides its complete source.

This page is not legal advice.
