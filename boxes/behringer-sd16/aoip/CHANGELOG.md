# Changelog of ATSB for AoIP, the firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

## 0.3.6, test release, 2026-12-31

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
- SD8, SD16 and DL8: gain and 48 V stay off until the program has released the preamps and a whole word has been latched. **Here the OUT switch does not lock them**, unlike with SoundGrid.
- DL32 of the new revision: the FPGA sets the clock chip of the converters up ([its changelog](../../midas-dl32/aoip/CHANGELOG.md)).

## 0.3.5, revision B only, test release, 2026-12-29

Simulated only. For the newer boxes with the Lattice FPGA; revision A stays at 0.3.4, whose images do not change. The program is that of 0.3.4 but for one row of the web page; the gateware has the changes of
[SoundGrid 1.7.1](../soundgrid/CHANGELOG.md): the network chips are looked for, inputs 1 to 8 are on the right line, the clock of the network has the numbers of the original, and boxes of different models have different addresses.

- **A box whose converters have no clock says so** on its web page, in the row PLL.

## 0.3.4, test release, 2026-12-29

Not on a box yet: simulated and tested with software. The gateware is that of 0.3.2, on the boxes with 32 inputs with one change. 0.3.3 was a version of the S32 and of the old S32 and DL32 only, and never released.
Which boxes have an image of it: [table](../../README.md). 0.3.2 of the SD16 stays beside it, because it has run on a real one.

- **After 24.86 days without a break** a date from long ago counted as one that is still to come, for another 24.86 days or until power-off. All such dates are now asked for in one way (`fw/is_time.h`). What it ended:
  - The first cable ever in port B, a fixed address given back to automatic, or the address of the OUT switch on 17-24 taken by another unit: no address was asked for, and with one network the unit was gone.
  - No network at all for that long: when the cable was back no output looked for its sender, places of ended flows stayed taken, and a switch heard nothing of our multicast groups. All outputs stayed silent.
  - Port B used for the first time, or again, after that long: no heartbeat and no repeated record there.
  - A unit that leads the clock and goes from A to B alone: it said that it leads B, and sent no Sync.
  - The LEDs blinked again, for weeks, after somebody had once asked where the unit is.
- **Port B was not read while port A had more than the program can take**, a broadcast storm for example: the second network was away exactly when the first one was in trouble. Now B gets one frame after three of A.
- Boxes with 32 inputs (S32, DL32): a mute of the outputs takes whole frames. On the two lines of 8 channels it could cut a word, which for a quiet negative sample is one sample at full scale. With this firmware the words are zero by then as a rule;
  the same link is in the SoundGrid firmware of these boxes, where they need not be.

## 0.3.2, 2026-12-26

Played on one real SD16 on 2026-12-27, at 96 kHz on one network: outputs patched and changed while music played, no gap in 85 s.

The rest is simulated and tested with software. The gateware is that of 0.3.1.

- **A sender that refuses to change a running flow** (request 0x0102; Inferno-FPGA does) plays on after another patch. Two flows of it could end each other again and again: 260 ms of
  sound, 470 of silence. An output whose flow had to end for it now gets a flow that need not be changed (`fw/rx_flow.c`, `test-rx-two`).

## 0.3.1, test release

**Runs on one SD16 since 2026-12-26 as a test image (33a5d0e; b8421d4 before it).** The rest is simulated and tested with software: [state](docs/state.md).

- The unit names ATSB as its maker, and its page says "AoIP" in place of "Dante mode".
- The heartbeat says the largest delay and the late packets of each receive flow, for the Latency tab of Dante Controller. Both were zeros before.
- With two networks the copy that comes first counts: one that is late on B but was in time on A is no loss.
- Packets that come too early are counted, and shown on the page. From 88.2 kHz on the outputs wait 216 samples at most for a sender that wants a long latency, not 224: a computer that ran 0.4 ms ahead lost the ends of its packets.
- The heartbeat says how much audio goes through each network port, and the errors, also for the second one. Where they belong stood the error of the clock.
- An output that came to play from network A alone, because its sender was still starting, got the second network back only when it was patched again. Now the box asks again by itself, beside what plays.
- Port B stays in use after 49.7 days. It was away for 3 s then, and with B alone everything started again.
- The same sources make the firmware of the SD8 (`BOX=sd8`), 8 inputs and 8 outputs: [its page](../../behringer-sd8/aoip/README.md). The program of the SD16 is not changed by that, byte for byte.
- The speed of the second port is said. A controller can fix its address.
- A controller is told that the properties have changed when the sample rate has.

## 0.3.0, not released

Ran on one SD16 on 2026-12-26 with both networks: see the faults mended in 0.3.1. Simulated with gateware and program together, and tested with software: [state](docs/state.md).

- Redundancy: port A is the primary network, port B the secondary one. The same audio both ways on both, and the clock; one cable may go at any time without a sample lost.
- The page is there on both networks and shows what each is good for, which networks bring the audio of each output, and both cables in one network. The LED of B says the same.
- The unit is found, patched and set over B too, also with B alone. 48 V can be switched off over B while the cable of A is out.
- Not in it: "switched" mode, a fixed address for B. Patch after both cables are in: a unicast flow from before stays on A.
- The outputs open 3 s after a stream has come. In 0.2.0 it could take up to 10 s while the unit was busy on the network.
- The clock keeps its lock when the leader goes and another one is heard only for a moment.
- The program became 5.5 KB smaller and got 2 KB more memory, which the second network has used: 1.2 KB are free, and 0.6 KB of RAM.
- The build works out the deepest stack and stops when it does not fit.

## 0.2.0

Written to one SD16 on 2026-12-25, the first hours: clock leader at 96 kHz, all 12 outputs play, with short gaps in bursts in the first hour (2,268 counted; cause by the word of the owner: high load on the computer that sent the audio), 16 inputs sent, multicast both ways. Everything else is simulated or tested with software.

- 44.1, 48, 88.2 and 96 kHz.
- Set from Dante Controller: address, sample rate, latency, names, preferred leader, restart and clear.
- Digital outputs as receivers 9 to 12.
- Multicast flows when a controller asks for them.
- The OUT switch chooses address and sample rate at power-up. The lock of gain and 48 V on 17-24 is gone.
- Latency 1 ms at every start.
- A new latency while the outputs play gives no click. In 0.1.0 it could.
- The DHCP question asks for netmask and router.

## 0.1.0, not released

Ran on one SD16 on 2026-12-24: found and patched in Dante Controller, audio to the outputs without a click.
