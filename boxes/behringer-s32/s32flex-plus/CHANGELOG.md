# Changelog

Copyright (c) 2026 xiaoyu and the S32Flex+ contributors.

## 2026-12-26, a record of each build

- `make images` writes `BUILD`: commit, uncommitted changes, version, port B and the raw files. `make pack`
  checks these files, then writes `PACKED`. The script that makes the
  [one image file for ATSB Flasher](../docs/usb-image.md) reads `BUILD` and the raw files.
- `make pack` writes `SHA256SUMS` again, with the packed programs in it.

## 2026-12-26, two ports in SoundGrid

Simulated, not on an S32 yet. Gateware and program belong together (`REG_ID` is new).

- The port in use stays in use when the other cable comes back. All streams went back to port A
  at once, where the switch port can still be blocked for half a minute, and a loose cable made
  them swing to and fro.
- The gateware reads the links, 0.18 ms at most. The processor did it every 100 ms, some 10 ms
  each time, in which it did nothing else.
- Streams that change the port cost the others no packet, and none of their own while both
  cables are in. A swap emptied all queues.
- With both cables in a switch without LAG, the look for one every 10 s swapped the tables
  twice, for nothing and with lost packets. It does not any more, and broadcasts that arrive
  a second time meanwhile are left out.
- A reply that waited for a port when that lost its link kept the buffer, and nothing could be
  answered at the other port either. It is dropped now.
- Port B alone after power-on: used after 4 s. A port without SoundGrid is left once.

## 2026-12-26, three versions, AoIP 0.3.1

Not on an S32 yet. What to test: [aoip/docs/hardware-test.md](aoip/docs/hardware-test.md).

- Three versions from one set of sources: SoundGrid, AoIP, and both with the loader:
  `make images VERSION=soundgrid|aoip|combined`.
- The AoIP mode is 0.3.1 in place of 0.2.0: two networks, the Latency tab, every fix since
  0.2.0, MUTE ALL, and the handling of a crash. Its network part is built from
  `boxes/behringer-sd16/aoip`; the copy of 0.2.0 is gone.
- A crash of the AoIP program comes back as AoIP. The loader would have started SoundGrid.
- The loader takes the lengths and check sums of the bitstreams from the files it is built
  with, and the installer reads them out of the loader. They were typed into both, and a
  bitstream from another version of the tools was refused.
- `tools/relink_sg.py` is gone: `make images` and `make pack` do its work.

## 2026-12-26, AoIP label hardware check

- Flashed the rebuilt AoIP MCU with the `AoIP mode` label on one S32 (23/23 blocks
  OK).
- AoIP channel 1 loopback passed at 48 and 96 kHz; meters returned to -94 dB after
  the tone. Results are in `docs/multiboot.md`.

## 2026-12-26, all-in-one source drop

- Replaced the AoIP-only S32Flex+ 0.3.1 source package with S32Flex+ all-in-one:
  one firmware set for SoundGrid and AoIP, selected with Mute All at power-on.
- Both modes support 48 kHz and 96 kHz.
- Added the dual-protocol loader, two MCU slots and the in-place external flash
  bitstream swap.
- Included the AoIP mode sources under `aoip/`; the mode is called AoIP.
- Hardware on one S32: SoundGrid 48/96 kHz loopback, AoIP channel 1 loopback at
  48/96 kHz, and swap in both directions.
- Source only: no image, no manifest and no key. ATSB Flasher does not write an S32.
