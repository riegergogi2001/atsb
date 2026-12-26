# The first hardware test of two networks

For version 0.3.0 and later, on one SD16, with its owner's word each time. What has been done is right below. What was simulated: [state.md](state.md), "Version 0.3.0". The order matters: each step rests on the one
before it, and a step that fails ends the test.

**Done on 2026-12-26 with 0.3.0, once each and not in this order:**
- Both networks in use after power-up, page and ping over both, the controller shows the unit as redundant (step 3, for minutes, not an hour).
- A pulled for 43 s while the unit led the clock: B stayed in use, our multicast flows went on there, no fault counted (part of step 4).
- A sender of our own with two networks to outputs 1 to 4 at 96 kHz: "A and B"; A pulled twice: "B only", `gaps` unchanged, no click heard, both again after about 6 s (steps 6 and 7). B pulled while A had no address yet: no
  answer over either network until A had one, as expected.

**With 0.3.1 (b8421d4), the same day:** all 12 outputs from both networks at 96 kHz, single cables pulled several times, no gap counted (steps 7 and 9, in part). One packet was late on both networks once: 12 gaps, one for each output.
With 33a5d0e the same again, either cable several times, no click heard, and the outputs came back from A alone to both networks by themselves: [state](state.md).

**Not done: all other steps, and none with a device of another maker that has two networks.**

Write down for every step: time, what was pulled, the page before and after. Best with a capture (Wireshark) on **both** networks from before the start: captures of our own unit on both networks exist since 2026-12-26 (not in the repository), none of a genuine unit with two,
and it settles most of the guesses in [protocol-notes.md](protocol-notes.md).

## Before

- The images to go back to, and the proven way to write them, are at hand. Nothing in the ULTRANET sockets. **Nothing connected to the inputs** but a line source for step 6 on inputs whose 48 V is never
  switched on. Outputs to meters or a recorder, no loudspeaker, no earphones.
- **Two networks with no connection between them**: two switches, or two VLANs on one switch with untagged ports. Look at it with a computer first: on a port of B nothing of A may be seen. One port in the
  wrong VLAN looks like a fault of the box.
- No spanning tree delay on the ports of the box ("edge port"), or each cable takes half a minute. IGMP snooping with a querier in **both** networks, or no multicast flows at all.
- A computer in each network, or one with two network ports. Dante Controller, set to both networks.
- Best: one device that really has two networks, set to "redundant", with a cable in each. Without one only steps 1 to 5, 9 and 10 say something. Dante Virtual Soundcard has one network: it plays over A
  alone and falls silent when A is pulled. That is right.

What the page says: the rows **Network A** and **Network B**, beside each output that plays "A and B", "A only" or "B only", the same beside each line of "Sent to". Numbers: rows "Reserve on B",
"Received, late on B", "Damaged on B", and `GET /d`: `crc`, `crcb`, `lost`, `lostb`, `reserve`, `reserveb`; `GET /s`: `gaps`, `damaged`, `nets`, `ways`.

**Normal, no fault:** each cable that is pulled may cost one wrong check sequence (`crc` or `crcb`) and one damaged packet, the frame that was on the line. `gaps` must stay the same all the same. `gaps` does not count a silence of 255 samples or more (2.7 ms at 96 kHz, 5.3 at 48):
record the tone at every pull.

## Steps

| | Do | Page | Dante Controller | Failed if |
|---|---|---|---|---|
| 1 | **A alone**, power up, patch, 10 minutes | A "in use", B "no cable", LED B off | as with 0.2.0: one network | anything is other than with 0.2.0 |
| 2 | **B alone**: power off, cable in B only, power up | open it at the address of B: from the server there, or 172.31.x.y after some 10 s. A "no cable", B "in use", LED A red, B green | in network B the unit appears | no address, no ping |
| 3 | **Both, one hour, nothing patched.** Both cables in, power up. Ping both addresses all the time | both "in use", both LEDs green | two addresses, "redundant". What it shows is **not proven**: note it | `crc` or `crcb` counts, "phase" changes, a ping is lost, "Control, lost" goes up all the time. **Go no further: two receivers at once have run in this box for some hours only** |
| 4 | **Clock, the box leads.** Pull A for 1 minute, back, 1 minute, pull B, back | "Role" leader all the time, LED of the other port green | the box leads both networks; the other units keep their lock | another unit loses its lock, or two leaders in one network for more than 6 s |
| 5 | **Clock, another unit leads.** The same pulls | "Role" follower, "Leader" the same or the port of the same unit in B; "Offset" stays below 5 us | the lock of the box stays | the page says it is not locked, the outputs mute |
| 6 | **Patch now**, not earlier, once both say "in use": the unit with two networks to outputs 1 and 9, inputs 1 and 2 of ours to it, a steady tone both ways, recorded | outputs "plays, A and B", "Sent to" "A and B", `reserveb` like `reserve` | both networks at the subscription | "A only": the unit did not take or understand two networks. It plays all the same; keep the capture of the request |
| 7 | **Pull A**, 10 s, back | at once "B only"; A "no cable"; `gaps` as before; after A is back "A and B" within some seconds | a warning for the primary network, no loss of the subscription | `gaps` goes up, or the recording has a mark |
| 8 | **Pull A for 5 minutes.** This is the largest guess: whether a real sender goes on when only network B hears from us | "B only" to the end | | the audio stops some seconds after the pull: the sender has given us up. Keep the capture of B: which of our packets came last, what did it answer |
| 9 | **Pull B**, 10 s and 5 minutes, back | "A only", then "A and B"; nothing of A changes | | anything on A changes |
| 10 | Twenty pulls, A and B in turns, 20 s between them; at 48 and at 96 kHz | `gaps` as at the beginning | | one gap, or a mark in the recording |
| 11 | **A break behind the switch**: the uplink of the switch of A pulled, not our cable. The lights stay on | audio "B only" at once; the clock goes over after 0.8 s | | a gap |
| 12 | **Both cables in one switch**, while audio plays over A | within some seconds B "same network as A: not used", LED B red | no second unit, no address twice | the switch storms, two leaders, a mark in the audio. Pull B at once |
| 13 | B back into its own network | without a link in between "in use" about 10 s after the last frame of ours was heard there; with the cable pulled 3 s after its link, or when it has an address | | later than that |
| 14 | **Last, 48 V.** One input with nothing but a meter. On with the confirmation over the page of A; pull A: the meter stays. **Off over the page of B while A is out**: the meter goes to 0 | 48 V of that input, then off | | the voltage moves by a cable, or cannot be switched off over B: pull the power |
| 15 | Both out for 10 s, both back. Then the same with B back 30 s after A. Then a restart by the controller. After each, once both are "in use", pull A for 10 s | silence while both are out, sound again by itself about 3 s after the audio is back; "A only" at first, **"A and B" without patching** once B is in use; no gap when A is pulled | two networks at the subscription | "A only" for good: the sender did not take an address on B that was not there yet. Keep the capture of the request and of its answer |

## What must not be taken for a fault

- A unicast flow from before the cable of B was in comes from A alone for some 10 s more, a minute at most.
- A unicast flow that was patched while A was out comes over B alone until it is patched again.
- A gap when the second cable is pulled before the page says "in use" for the network of the first again: that is both networks away.
- An output that says "A only" although both networks are in use: its sender refused two networks, or had no audio within 3 s. Give it a minute, it is tried again by itself. If it still says so, the sender does not
  understand our request.
- Network B "no cable" with the lights on: look at the row "Port B", 10M is not used.
- With leaders of two different times ("in use, but its clock has another time") the box keeps the time of A. When A is pulled it takes the time of B and mutes: at once if it
  led the clock itself, after 3 s if it followed. Two networks need one time: let the same unit lead both.
- A sender whose own cable of A is out is not found by a new subscription while our A is in.

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
