# Third-party notices

| Component | Where | Licence |
|---|---|---|
| [OpenStagebox](https://github.com/normanalie/OpenStagebox), © 2026 Norman Alié and the OpenStagebox contributors | the base of the SD16 firmware, the program, the tools and most documents. Taken over from its commit `2a363a0`, then changed and extended by Rieger Gergő | [PolyForm Noncommercial 1.0.0](LICENSE), with its Required Notice |
| [WavesProtocol](https://github.com/shaneyake/WavesProtocol), © 2026 shaneyake | `third_party/WavesProtocol/`, unmodified. The SoundGrid control plane of the SD16 is a C port of it: in `boxes/behringer-sd16/soundgrid/fw/` the files `sg.c`, `sg.h`, `sg_config.c`, `sg_tables.c`, and the identity `sg_id_d` in `identity.c`. `boxes/behringer-sd16/soundgrid/tests/host/sg_reference.py` changes its reference for the tests | [MIT](third_party/WavesProtocol/LICENSE). The text must also go with an image that somebody shares |
| [Inferno-FPGA](https://github.com/Nickster90s/Inferno-FPGA), © 2025-2026 Nick | `boxes/behringer-sd16/aoip/fw/`: `arc.c`, `info.c` and `mdns.c` are adapted from its commit `a9b541b`, and changed; also built into the S32 AoIP mode (`boxes/behringer-s32/s32flex-plus/aoip/`); by way of these, `mac-aoip/src/`: `control.rs`, `records.rs` and `discovery.rs` | [Apache-2.0](LICENSES/Apache-2.0.txt), [notice](LICENSES/Inferno-FPGA-NOTICE.txt). Both must also go with an image that somebody shares |
| S32Flex+ SoundGrid gateware, firmware, boot loader and tools, © 2026 xiaoyu and the S32Flex+ contributors | `boxes/behringer-s32/s32flex-plus/` (except `aoip/`) | [GPL-3.0-only](boxes/behringer-s32/s32flex-plus/LICENSE). Based on [S32flex](https://github.com/soundflex-audio/s32flex); uses work from WavesProtocol (MIT), SoundFlex (MPL-2.0) and [OpenMixerProject/OpenStagebox](https://github.com/OpenMixerProject/OpenStagebox) (GPL-3.0), a project of the same name as the one above |
| ATSB AoIP, © 2026 Rieger Gergő, Norman Alié and the OpenStagebox contributors | the adapted S32 AoIP gateware and firmware modules in `boxes/behringer-s32/s32flex-plus/aoip/`, which is also built from `boxes/behringer-sd16/aoip/` | [PolyForm Noncommercial 1.0.0](boxes/behringer-s32/s32flex-plus/aoip/LICENSE.txt), with its Required Notice |
| RadioFoundry GD32F30x USB stub, © 2026 The RadioFoundry Authors | `boxes/behringer-s32/s32flex-plus/aoip/fw/s32_usb.c` (adapted for the S32) | [MIT](boxes/behringer-s32/s32flex-plus/aoip/LICENSES/MIT-RadioFoundry.txt) |
| [serde_json](https://github.com/serde-rs/json), © Erick Tryzelaar and David Tolnay, with what it needs (serde_core, itoa, memchr, zmij) | not in the repository; inside the program of `mac-aoip/` | MIT or Apache-2.0 (memchr: MIT or Unlicense; zmij: MIT) |
| [cc](https://github.com/rust-lang/cc-rs) for Rust, © Alex Crichton, with shlex and find-msvc-tools | only runs while `mac-aoip/` is built | MIT or Apache-2.0 |
| [libc](https://github.com/rust-lang/libc) for Rust, © the Rust Project developers | not in the repository; inside the program of `mac-aoip/` | MIT or Apache-2.0 |
| Qt, PySide6, hidapi, Python, PyInstaller | not in the repository; inside a packaged ATSB Flasher | see [its notices](flasher/THIRD_PARTY_NOTICES.md) |

Whoever shares an image of the SD16 firmware passes on both "Required Notice" lines, the PolyForm Noncommercial licence and
the MIT text of WavesProtocol.

Tools that you install yourself and that are not distributed here: Xilinx ISE 14.7, GNU compilers, Icarus Verilog,
OpenOCD.

The program icon was drawn for ATSB; the mark of its check boxes comes from OpenStagebox, same licence (`flasher/scripts/make_icons.py`). There is no picture of a manufacturer.
