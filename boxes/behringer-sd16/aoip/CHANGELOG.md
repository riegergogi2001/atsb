# Changelog of ATSB for AoIP, the firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

## 0.3.2, test release, 2026-12-26

Simulated and tested with software, not on a box yet. The gateware is that of 0.3.1.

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
