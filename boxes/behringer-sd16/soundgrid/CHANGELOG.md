# Changelog of ATSB for SoundGrid, the firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

The port of the SD8 firmware of OpenStagebox began on its commit `2a363a0`. "Simulated only" means never looked at on a real
SD16. What was seen there, and with which version: [validation](docs/validation.md).

## 1.5.0, test release, 2026-12-26

Simulated, not on a box yet. The gateware is that of 1.4.0.

- **A recorder beside LV1 at 88.2 and 96 kHz.** It got no sound; now it gets the streams that still fit on the line. LV1 always comes first, gets
  all of its inputs, and never waits for a packet of the recorder. An SD8 sends all 8 inputs to both. An SD16 sends 16 to LV1 and one stream of up to 11 to the recorder, or of 5 when LV1
  runs with a network buffer of 40 or 56: [what fits](docs/architecture.md#882-and-96-khz).

## 1.4.0, 2026-12-25

Runs on one real SD16 with LV1 at 96 kHz, and changes there between ports A and B. What is new below was seen in the simulation only.

- **The known fault of every version before is closed, in the simulation:** a packet that comes just when its sample is due gives a short gap that fades out
  and in, no longer a possible loud click. [Limits](docs/limits.md#audio).
- A stream that is switched off can no longer send one packet of a wrong length at that moment.
- A change of the clock role no longer costs each input one sample: the converter frame stays where it is.
- The web is locked also next to an LV1 that works with the unit without having claimed it, such as a computer that takes the place of
  the one that had. LV1 gets the same answers as before.
- 48 V can be switched on from the keyboard too, with Space or Enter held for 2 s. Any other key ends the hold, so that a release which the browser does not
  tell of, as on a Mac while Cmd is down, never completes it. Tried in one browser, Chromium.
- 0.7 ns are left at 100 MHz, 0.05 before. 0.8 KB of the program memory are free, 0.1 before, and a turn of the main loop takes a fifth less time.

## 1.3.0, not released

The name “ATSB for SoundGrid” is new and only in the manifest and the documents. Written to one SD16 on 2026-12-24, only the first minutes were watched.

**Known fault**, also in every version before: a packet that arrives almost too late can, in rare cases, give one loud click on an
output. Closed in 1.4.0, seen in the simulation only. [Limits](docs/limits.md#audio).

- At 44.1 and 48 kHz the converter frame is always seated at the same cell, 128; it was 128 or 129. Same
  samples as before. At 88.2 and 96 kHz it stays 128 or 129, half as long there. Simulated only.
- Every DHCP question asks for netmask and router. Some servers send them only then, and the web page showed 0.0.0.0.
  Seen on the unit.
- The IP address can be set on the web page and over HTTP, until power-off. It is tried first; when nobody opens the page there within 60 s, the
  one before comes back. Simulated only.
- With the OUT switch on 9-16 the unit has the fixed IP address 192.168.10.100 instead of asking a DHCP server, and the web may set
  gain and 48 V also while LV1 uses it. Both follow the switch while the unit runs. One box at a time: the address is the same in every SD16. Simulated only.
- While LV1 uses the unit, gain and 48 V on are refused over the web, because LV1 does not follow such a change. 48 V off stays
  possible. The page says "Controlled by LV1". Simulated only.
- After a change of the sample rate the inputs are silent until the converters run at the new one; wrong samples went to the
  network before. After a restart of the processor alone no more audio packets leave, so the drop of the 48 V is not heard. Simulated only.

## 1.2.0, not released

Ran on one SD16 on 2026-12-24, one hour of it watched at 96 kHz. Its sources are not in this repository.

- Control from the web page and an [HTTP interface](docs/http-api.md): gain, line mode, 48 V, output level,
  identify, clear; the page shows network, ports, clock and error counts. No login. The page opens by its IP address only. 28 KB of program
  memory, with most of the page in the ninth bits of its block RAMs.
- Port B is a [backup of port A](docs/user-guide.md#port-b-the-backup-of-port-a). When A loses its link
  and SoundGrid is heard on B, everything goes on there with the same address; it stays on B until B loses its link. Page, status record,
  LEDs and event log show the port in use.
- The soft processor runs compressed instructions (RV32IC) and the program reaches its variables through a
  global pointer. At that point the program took 17,970 bytes instead of 22,822, in the same memory, and ran a little faster.
- Line outputs 9 to 12 of the IONIC panel, as two AES3 pairs on the pins thought to lead to the ULTRANET sockets.
  **Nothing goes into these sockets before they have been [measured](../docs/ultranet-measurements.md).**
  `AES_PINS=0` builds the image without those four pins. Simulated only.
- The outputs stay silent until the received stream has run for 3 s without a fault, after a start, a change of
  the clocks or a stop of the stream of 500 ms. Lost packets while it plays never cause this. It replaces the second of silence
  after a change of rate.
- After a restart of the processor alone, the old 48 V and gains came back until the original controller read its
  next message. The relay outputs now stay off until then. Simulated only.
- An input is silent for 1 s after its 48 V is switched, counted from the moment when the original controller has
  read the command, but for 31 s at most. Simulated only.
- The OUT switch on 1-8 now does what 9-16 did, all sample rates and the same address. The mode with 44.1 and 48 kHz only is gone. LV1 sessions made on 1-8 need the stagebox assigned once.
- The outputs fade before a change of sample rate or clock role. Simulated only.
- An IPv4 address by DHCP, or a link-local one when no server answers, `ping`, and a [web
  page](docs/web-page.md) with the state, the gains, the meters, the reserve of the network and the last 24 events. `NET=0` builds the image without them.
