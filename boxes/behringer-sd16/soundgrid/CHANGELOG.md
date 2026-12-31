# Changelog of ATSB for SoundGrid, the firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

The port of the SD8 firmware of OpenStagebox began on its commit `2a363a0`. "Simulated only" means never looked at on a real
SD16. What was seen there, and with which version: [validation](docs/validation.md).

## 1.7.2, test release, 2026-12-31

Simulated only. For the boxes with the Lattice FPGA, and for the old DL16 and S16.

**CAUTION: gain and 48 V are unlocked on every box from this version on.** On the SD8, SD16 and S16 of revision B, both revisions of the DL16, the old S16 and the DL8 they were locked off before. They are **simulated only** there, never measured
with this version. Which input a command really reaches, and that 48 V stays off until it is asked for, only a meter can show. So before anything is connected:

1. All XLRs out. Measure every input at DC volts, pin 2 to pin 1 and pin 3 to pin 1: **0 V** after the start.
2. Switch 48 V on for one input at a time, and measure **all** inputs: about 48 V at that one, 0 V at the others. Off again: 0 V.
3. Then one dynamic microphone, gain from low to high, no loudspeakers and no earphones. Ribbon microphones, line outputs and computers only at inputs that were measured.

Whoever is on the network can switch 48 V on: there is no password.

- **SD8 and SD16 revision B, DL8:** the FPGA sends gain and 48 V to the preamps now. The latch of these boards rests high and is low while a word goes out, the other way round than on revision A. An owner of an SD8 had gain and 48 V in a build of their own
  ([issue 6](https://github.com/riegergogi2001/atsb/issues/6)); on an SD16 or DL8 nobody has. The chain of the DL8 is taken to have 72 bits as on the SD8: with another length gain and 48 V stay off.
- **DL16 and S16, both revisions:** the original controller is asked for gain and 48 V, in the message that the SD16 and the DL32 take. That theirs takes it is an assumption.
- The OUT switch on 17-24 at power-on still keeps gain and 48 V off on the SD8, SD16 and DL8.
- DL32 of the new revision: the FPGA sets the clock chip of the converters up ([its changelog](../../midas-dl32/soundgrid/CHANGELOG.md)).

## 1.7.1, revision B only, test release, 2026-12-29

Simulated only. For the newer boxes with the Lattice FPGA; revision A stays at 1.7.0, whose images do not change. The first real SD8 of revision B have shown what was wrong in 1.7.0
([issue 4](https://github.com/riegergogi2001/atsb/issues/4), a run of 1.7.0; [issue 6](https://github.com/riegergogi2001/atsb/issues/6), a build of its owner from our files).

- **Port A had no link, so no IP address and no web page, and its LED blinked red**, while LV1 worked with the box all the same. The box has two network chips that both answer at one address after a start; 1.7.0 took them for another type. Now it
  [looks for them](../../../docs/lineup.md#the-network-chips-of-the-lattice-boards).
- **SD8 and SD16: inputs 1 to 8 were at 9 to 16.** The two lines from the converters were the wrong way round: seen on the SD8, and for the SD16 it follows from the same board. DL16 and S16: the same change, read from the original image and not measured.
- SD8: inputs 9 to 16, which it does not have, stand still in LV1. An open line moved their meters.
- **A box whose converters have no clock says so:** the web page in the row PLL, and LV1 by a temperature of 0.0. It looked healthy to LV1 before, without sound.
- The clock of the network now has the numbers of the original images: the ones before were outside of the limits of the chip.
- Boxes of different models no longer have the same Ethernet address, and neither have SoundGrid and AoIP on one model. Two of the same model with the same file still do.
- 3.3 V for the bank of the crystal, the latch of the preamps at rest as in the original, T1 of the DL8 held low as in the original.
- DL32: its memories of 4 bits no longer use a mode that the FPGA has for wider ones only.
- **Open:** another owner of an SD8 heard nothing at the outputs with 1.7.0, saw no routes in LV1 with the box as clock master, and rising errors with another master. That may come from the missing link: without one the box never looks for a better instant to read the network, and its original controller hears "no link". The simulation cannot answer it, because it has neither the real network chip nor the real controller.

## 1.7.0, test release, 2026-12-29

Simulated, not on a box yet. The gateware has changed: every box needs a new image. Which boxes have one: [table](../../README.md). **Until a box has shown it: no loudspeakers and no earphones when you patch for the first time, and watch a meter.**
1.4.0 of the SD16 stays beside it, because it has run on a real one. It has the fault below.

- **SAFETY: an output can no longer jump to full level when somebody patches in LV1.** For a moment at each patch, the box sorted packets of the old patch by the table of the new one. An output could play another channel for one
  packet, and the last word of a packet, which is only its check sequence, could go to an output as if it were sound: at full level about half of the time. Every version before has this fault. It is the likely
  cause of a jump to full level that was seen on the meter of a real DL32 at a patch; that it is the cause has not been shown on a box.
  Now the old and the new patch each have a table of their own, every packet goes through the table that it belongs to, and the check sequence never gets to the outputs, however the network chip ends a frame. [How](docs/architecture.md#a-new-patch-while-sound-plays)
- **Outputs that keep playing lose nothing at a patch.** The first packets of the new patch, or the last ones of the old, were refused: up to four packets, a short dip on every output.
- As clock master, a second patch sent right behind the first one could silence all inputs and outputs for a quarter of a second. What plays now goes on until the second one begins.

## 1.6.0, not released

Simulated, not on an SD16 yet. No released ATSB Flasher has it: 1.7.0 came before. The gateware is that of 1.4.0.

- **Known, likely cause closed in 1.7.0:** with 1.6.1, a build of the same sources for the Midas DL32, an output of a real DL32 jumped to full level at the moment of a patch. No loudspeakers and no earphones when you patch.
- **LV1 always comes first at 88.2 and 96 kHz, also beside a computer with a small driver buffer.** 1.4.0 and 1.5.0 knew a computer only by the buffer of 1024. With 288 or 512 they could take it for LV1, and LV1
  lost a part of its inputs. Seen in the simulation, with values recorded from a real LV1.
- **The outputs wait as long as LV1 asks for**, so that several boxes can play together; before, always 1.7 ms. Never less than a packet needs, never more than the memory
  holds. A change while sound plays fades the outputs for some milliseconds and leaves the inputs alone: [how](docs/architecture.md#how-long-the-outputs-wait).
  While the outputs are silent it is written with the configuration. The stream then settles once more from there, so after a change of the sample rate they can stay silent about 0.2 s longer than
  with 1.5.0.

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
