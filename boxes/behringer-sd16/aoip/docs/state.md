# State of the SD16 Dante-compatible firmware

2026-12-26. An experiment.

- **Version 0.3.1, the sources here: two networks, and the delay of each receive flow for the Latency tab.** Its image was placed and routed and runs on one SD16 since 2026-12-26 (**Hardware**, next section). Everything else is **Simulated** or **Software**: next two sections. The steps still open:
  [the first hardware test of two networks](redundancy-test.md).
- **Version 0.1.0 was in the box** (commit 5ecc59d) and has run (**Hardware**): it boots, Dante Controller lists and patches it, Dante Virtual Soundcard
  follows its clock, and all 8 outputs play from there without a lost sample. Its two known faults: Dante Controller asks for the
  list of receive flows (0x3200) again without end once a flow exists, about 660 times a second; a MikroTik server gives it the mask 0.0.0.0, because the request does not ask for one. After some hours its
  queue had dropped more than 10,000 frames; audio was not harmed. What is known about that: "The proof of the whole".
- **Version 0.2.0 runs on the unit since 2026-12-25** (commit 20f67d5, 291 blocks written without a retry). **Hardware**, read from the unit and heard by its owner in the first
  hours: 96 kHz set by Dante Controller, clock leader, all 12 outputs fed by Dante Virtual Soundcard, in the first minutes no dropout, 0 damaged packets, 0 gaps; outputs 1 and 2 from a
  multicast flow; a multicast flow of 2 inputs and 4 flows of 4 inputs sent at the same time; mask 255.255.255.0 from the DHCP server; 48 V off. The question 0x3200
  without end is gone: some 18 control frames a second, where 0.1.0 had 660. Counted once and not since: 67 late packets, 65 control frames lost, 31 converter frames misread, all from the start or
  the change of rate; which of the two is not known.
  In the half hour after that, bursts of gaps: 2,268 in all, 413 late packets, none damaged; then 45 minutes without one. The cause, by the word of the owner: high load on the computer that sent the audio, and one burst
  was seen together with it.
- **Not tried on the unit:** sound at the inputs, gain, 48 V, the OUT switch on 9-16 and 17-24, a leader other than itself, what a multicast flow of its inputs sounds like, a long run.
  All that is said about these below is **Simulated** (Icarus Verilog) or **Software** (tests on the computer).
- **The image:** ISE 14.7, crystal said to have 60 ns (`ise/stage.py`), cost table 3 (`PAR_SEED`): every gate passed, 0.521 ns to spare at 100 MHz, 32 of 32 block RAMs, 290 pages.

## Version 0.3.1: the Latency tab, and what 0.3.0 showed on the box

**The delay of each receive flow.** The heartbeat records 0x8003 and 0x8004 have the largest delay and the late packets of each receive flow, which were zeros. The gateware counts them (`rtl/audio/flow_delay.v`),
`fw/info.c` takes them once a second. What they mean, also with two networks: [interfaces.md](interfaces.md), section 5, `AUD_LOOK_DELAY`; what other units send: [protocol-notes.md](protocol-notes.md). Page and heartbeat have
registers of their own.

**0.3.0 ran on the box on 2026-12-26** with both networks (**Hardware**). Seen there, and what became of it:

| Seen | Now |
|---|---|
| Dante Controller shows "?" for the speed of the secondary network | **Fixed**: 100 while B is in use, 0 without. `test-control` |
| A unicast request for our inputs was refused at 00:15, "unexpected error on transmitter"; at 00:26 five requests of the same computer were accepted | **Inferred, not captured**: it asked for 96 kHz while the unit was still at 48, and got 0x0301. That is the only code for it in our notes, and stays. After the change of the rate the unit says all 16 channels three times with the new rate, on both networks, and the record of the rate; the record "properties have changed" (0x0106) was missing and is sent now, because the rate is one of them. `test-two-ports` plays that order of events. **Guess**: that this makes a receiver ask again. A record for changed inputs (0x0101) is known by its number only and not sent |
| The clock of a computer settled again, it sent earlier and earlier, and 12,600 gaps came in 10 s with 0 late and 0 damaged | **Inferred**, and the simulation does the same: the end of a packet that is more than 255 samples ahead of the outputs finds no place. Counted now ("Too early" on the page, `early` in `GET /d`), and less likely, below |
| Found by the review of the change below, none of them seen on a box | **Fixed**: a second flow whose copy on B came first was dropped for a minute, and its first sign of life came late (`test-rx-try`); port B was away for 3 s after 49.7 days (`test-side`); a flow from A alone older than 24.9 days was not tried for as long again; multicast flows counted no bytes in the heartbeat (`test-rx-two`) |
| A sender with two networks started again, slower than its records. Outputs 1 to 4 came from A alone from then on, also after three more restarts, and pulling A was silence | **Fixed** (`rx_flow.c`): both networks are asked for again by themselves, beside the flow that plays. `test-rx-two` with first audio after 4 and 10 s, restarts with and without a goodbye, a sender that refuses for good, each with A pulled afterwards: the first two fail with the program before. Not seen with a genuine unit: that it gives a second flow while the first one plays (**inferred**: units give several to one receiver) |
| "N/A" for traffic and errors of the secondary, "0 Kbps, 0" of the primary | The record was there (0x8000), with the error of the clock where the traffic belongs. **Fixed** for both ports by the layout of netaudio, which has samples of real units. We say the audio that was asked for, not every frame, and of the errors the damaged audio packets |

**0.3.1 ran on the box on 2026-12-26** from 02:06 on, build b8421d4 (**Hardware**): 96 kHz, both networks in use, all 12 outputs from both. Single cables were pulled several times and no gap was counted. Once a packet was late on both
networks: 12 gaps, one for each output. The Latency tab showed a peak of 677 us and 653 on average with 1 ms set. 677 us are 65 samples: so the unit of record 0x8003 is samples at the rate beside it (**proven**). Record 0x8000 carried
about 13 Mbit/s out and 11 in for each network.

**The program of 33a5d0e, on the box since 03:35 the same day** (**Hardware**): both networks in use 12 s after it was written. All 12 outputs from both; cable A pulled four times and B twice, each time once the outputs had both again: they played
on, no gap counted, no click heard by the owner. The outputs were read twice a second meanwhile. The second flow for outputs on A alone, with a sender of our own on a computer:

| The sender | The outputs |
|---|---|
| takes the request with two targets and holds its first audio back for 6 s | from A alone after 6 s of silence, from both networks **10 s later by themselves**, no gap counted |
| refuses the first request with two targets | from A alone after 3 s, from both networks **60 s later by themselves**, no gap counted |

The box locked to the clock of a computer in about 9 s and stayed within some 7 us while the way of the clock was a good network adapter. Behind a USB adapter it did not lock in 50 s, and the outputs stayed silent: `follow.c` wants two
measurements of the speed that agree within 1 ppm. **Open.** A genuine device as leader was not tried.

**Late against early.** The ring has 255 samples for the latency and for what a sender dates ahead. One computer was 2.31 ms late under load and later some 0.4 ms early: 261 samples at 96 kHz, 239 at 88.2.

| Latency at most | 96 kHz: may be late, early | 88.2 kHz: may be late, early |
|---|---|---|
| 224 (0.3.0) | 2.33 ms, 0.32 ms | 2.54, 0.35 |
| **216** | 2.25 ms, 0.41 ms | 2.45, 0.44 |
| 208 | 2.17 ms, 0.49 ms | 2.36, 0.53 |

216 covers all that was seen at 88.2 kHz, and at 96 all but the last 0.06 ms of the late side. Early goes before late: a clock that runs ahead does so for seconds, with a hole in packet after packet, and a late packet is one hole. It is one
computer on one evening: `reserve`, `early` and the gaps on the page say whether the numbers hold. A longer ring needs a block RAM, and none is free.

**An output that crackles is not silenced.** `settle.c` cannot do it with what it sees: it gets the gaps of all outputs in one sum and has one switch for all of them, so one bad sender would mute the good ones. (12,600 gaps in 10 s are
105 a second for each output, with 3,000 packets: one hole in 29 packets on average, not one in every.) It would take a mark for each output in the gateware, some 25 slices (estimate), and a mute for each in the program.

**A fixed address for port B** can be set by a controller, with the layout of port A and 1 as the number of the port (netaudio; not seen from Dante Controller). In force at once, until power-off; DHCP stays the default. The address of
port A is refused. The record then says 3, "fixed", as for A (inferred).

**Sizes.** Program 38,615 of 38,912 bytes, 297 free (commit 33a5d0e) (0.3.0: 1,248 free with the text of its build); data 5,328 bytes, 560 free above the stack; stack 992 of 1,280; page 5,486 packed. **Synthesis** (XST 14.7, whole design, 0 errors, no map, no place and
route): 32 of 32 block RAMs, **8,625 slices** (0.3.0: 8,520), 25 more than the 8,600 of the contract for two networks, 9,389 flip-flops, 13,592 LUTs. The longest path at 100 MHz is in `eth_txq.v` as before, 9.75 ns estimated (0.3.0: 9.78).
What was added counts at 16 MHz; at 100 MHz there are some registers beside the paths that were there. Placed and routed for the test image of b8421d4: all constraints met, 0.094 ns to spare in the report, 0.494 ns to the true 10 ns.

**Tests**, on clean clones. The gateware is that of b8421d4 in all of them; the program changed once more after it, in 7ab00da.

| Tests | Commit | Result |
|---|---|---|
| the 27 on the computer, `test-ptp1` to `test-two-ports`, with `test-stage` | f9531d3 | every one passes; those but `test-stage` on d37541b too |
| the 29 on the computer, with the new `test-rx-try` and `test-side` | 33a5d0e | every one passes |
| scenes `handover` of `test-audio-rx-two`: all outputs from one flow that plays to another | with the scene | pass at 48 and 96 kHz, and fail when the change comes 9 us before a packet instead of behind it |
| `test-audio-rx`, 30 scenes with the new `delays` and `early` | b8421d4 | every one passes |
| `test-audio-rx-two`, 18 with the new `delays` | b8421d4, `big` f9531d3 | every one passes. `big` failed at b8421d4 by one sample in the new check of the delay: its packets ended 106 ns after the beginning of a sample, where the bench cannot say which one it is. They end 1 us later now |
| `test-system`, whose heartbeats have the delays of its sender at both rates | b8421d4 and f9531d3 | passes, twice |
| `test-same` against a6eee5a with `SAME_FLAGS=--delays`, 5 seeds, version set to 0.3.0: with no packet counted every register and frame is the same | 766943f | passes. Not run again: what came later changes the heartbeat, the records and the requests on purpose |

Not run, as agreed: `test-pull`, `test-flood`, `test-setup`, `test-switch`; nor `test-top`, `test-audio-tx`, `test-audio-tx-two`, `test-queue`, `test-cost`, `test-rvc`, whose sources have changed only in `audio.v` and `audio_rx.v`.
Checks that changed because the thing changed: 0x8000 was compared with the error of the clock, the speed of B with 0, record 0x0011 with itself after B was pulled, the most latency above 48 kHz with 224, and an output that came from A alone had to stay so.

**What to look at on the box.** Record the heartbeats of the unit (`udp port 8708`) for a minute on the computer with the controller, its Latency tab open and a virtual sound card playing to the unit, and compare:

| Not certain | Settled by |
|---|---|
| It is the largest since the record before, not the last one or a mean (**inferred**) | `reserve` in `GET /d` is the latency minus the same delay: with one flow, read once a second, the two agree within some samples |
| Late packets are a total (netaudio, a real unit in its samples) | choose the lowest latency with a sender that needs more until the page counts late packets, then 1 ms again: the tab must not go on counting |
| A late packet may say more than the latency chosen (**guess**; a real unit might stop there) | the same: the bar stands beyond the latency |
| The columns for traffic come from 0x8000, and the lamp of the clock does not (**inferred**; the record had 13 and 11 Mbit/s for each network on the box, what the columns showed is not noted) | the columns show the same for both networks and the lamp stays green. If it turns red, that record is the reason |
| A receiver that was refused asks again after the change of the rate (**guess**) | unit at 48, computer at 96 kHz: patch, see the refusal, set 96 kHz, wait 40 s with a capture of port 4455 |

## Version 0.3.0: two networks

Port A primary, port B secondary, the same audio both ways on both, one time. Contract: [redundancy.md](redundancy.md); as built: [interfaces.md](interfaces.md), sections 3 to 6.

### Gateware and program together

`make test-pull`, new: the firmware on the simulated unit and two networks around it (`sim/peers_two.py`). STAGE-A is in both, sends to 4 outputs, takes 3 inputs and can lead the clock; PLAIN-A on A alone sends
to one output and takes 2 inputs, PLAIN-B on B alone takes 2. 48 V is on. Each at 48 and at 96 kHz, 1 ms of latency, the copies on B up to 0.12 ms behind those on A:

| Scene | What happens while everything plays |
|---|---|
| `lead` | the unit leads both networks. A out 12 ms, back; B out 12 ms, back; A out once more, and the page on B switches the 48 V off; both cables in one switch |
| `follow` | STAGE-A leads both with a crystal 10 ppm fast. A out 60 ms, five Syncs, so the clock goes over to B, back; B out 60 ms, the clock goes over to A, back; both cables in one switch |
| `other` | STAGE-A leads A; a better clock with another time comes on B. A out 60 ms, back; B out 60 ms, back |

**Simulated, in every one of the six runs:** no sample lost or wrong at the outputs 1, 8, 9 and 12 from their opening to the end; the output fed by PLAIN-A silent while A was out, right before and after; every
sample of the inputs reached STAGE-A over one network or the other, and each receiver with one network while that was there; the audio opened once and never closed; no step between our dates and the
converters' own count, none in our Syncs on the other network; the gain never moved, 48 V only by the page. With both cables in one switch B said nothing but ARP and DHCP, and A played on.

| Run | Length | Our packets for STAGE-A: on A, on B | Leave after their last sample began | Play-out after the date | Our time against the reference |
|---|---|---|---|---|---|
| `lead48000` | 668 ms | 1,197, 909 | 9 to 40 us | 50.0 samples | all Syncs on both networks within 102 ns |
| `lead96000` | 671 ms | 2,404, 1,829 | 9 to 31 us | 98.0 | 102 ns |
| `follow48000` | 875 ms | 877, 443 | 10 to 39 us | 50.1 | moves by 160 ns against the leader |
| `follow96000` | 887 ms | 1,832, 957 | 9 to 40 us | 98.0 | 116 ns |
| `other48000` | 943 ms | 1,081, 835 | 10 to 39 us | 50.1 | 320 ns |
| `other96000` | 938 ms | 2,137, 1,713 | 9 to 43 us | 98.0 | 149 ns |

Longest turn of the main loop 9.5 ms, stack 864 bytes there and 992 in `test-system`. That the checks are not empty was tried on the files of a good run (`follow96000`), one thing changed at a time: a packet lost on B while A is out, one
for PLAIN-B lost, the dates 16 samples later from there on, a sample at an analogue output missing or played twice, the audio closed for a moment, a packet through a port without a cable. Each was noticed.

- **Only A**: `test-system`, `test-setup`, `test-flood` and `test-switch` run with no cable in B, unchanged, and nothing may leave there.
- **What the simulation does not have**: the real waits. A Sync comes every 12 ms instead of 250, and the waits of the clock and of port B are shorter by the same factor (`sim/system.mk.txt`); the cables were out for
  12 and 60 ms, 1.2 s of the unit's own time. With the real waits, up to 10 minutes: `make test-clock-two test-rx-two test-txflow-two test-two-ports`, **Software**, without the gateware. The request that the unit sends to its sender over B
  while A is out is only in those.
- **Not in any test**: a real unit with two networks. Whether it keeps sending while our cable of A is out is a **guess**.

### Found while joining the two halves

| Fault | Now |
|---|---|
| The gateware keeps our address on B once for all transmit flows. When B got another address without a cable being out (a server that gives another one), the program wrote it with the first flow while the others played on: some packets on B with a wrong IPv4 checksum, none on A | **Fixed** (`txflow_side_b()`): every flow stops on B first. `make test-txflow-two` fails without it |
| Two of the shortened waits of the simulation did not stand to each other as in the unit: B counted as another network after 6 ms, while a Sync of ours came every 12, and one was set under a name that no file knows | **Corrected** in the bench. In the unit 3 s stand against a heartbeat every second |

### The review of 0.3.0 (commits 1b700de and on)

Two independent reviewers, nine different findings. All right, all in the program, its tests or its comments; the gateware is unchanged. Each repair but that of the comment has a test that fails without it (**Software**: the finished program on
the model of the processor, with the waits of the unit, or its parts on the computer).

| Finding | Now | Proof |
|---|---|---|
| After both networks were away, or a restart by a controller, A is there before B is used, and an output asked for in that time stayed on A for good: the next pull of A was a gap of 3 s | **Fixed** (`side_address_b()`, `rx.c`, `rx_flow.c`): the sender is given the address that B had, as it always was with A. The other way round, nothing is asked for over B alone while A has a cable and no address yet. That a real sender takes an address that is not there yet is a **guess**; if not, A plays as before | `test-two-ports`: both out, B back 20 s after A, a restart, each with and without DHCP servers, then A pulled; `test-rx-two` |
| A sender that refused two networks once, or needed 4 s for its first audio, is asked for A alone until it is patched again | **Changed in 0.3.1**, where the box had shown it to be wrong. In 0.3.0 left so while it plays. **Changed**: forgotten when everything starts again. Said in the manual | the same two |
| B used in the void behind a switch port that opens after 30 s, then found to be in the network of A: everybody was told of a second network until power-off | **Fixed** (`side.c`): told only 3 s after somebody was first heard there, the DHCP server or anybody else. Until the port opens B still leads the clock into the void, and for up to a second after it | `test-two-ports` |
| Once both cables had been in one network, each later link of B began with 10 s of "same network as A" (found by both) | **Fixed** (`side.c`): the count is looked at only with a link | `test-web`, `test-two-ports` |
| With no cable in B, a multicast flow of a sender with two networks made one record more at each pause of its audio | **Fixed** (`rx_flow.c`) | `test-same`, new scene `redundant_sender`; `test-rx-two` |
| The clock goes over to a network with a longer way: our time moved by the difference, and above 167 us the outputs muted for 25 s | **Fixed** (`follow.c`): the difference is taken for that of the ways. Up to 0.8 ms longer our time moves by less than 1 us; at 1 ms it counts as another time | `test-clock-two` |
| B at 10 Mbit/s was used, and carried nothing | **Fixed** (`main.c`): as without a cable. A at 10 Mbit/s is as in 0.2.0: it does not work, and the page shows "10M" | `test-two-ports` |
| `test-two-ports` did not look at the levels of the outputs, so a mute by `settle.c` went unnoticed | **Fixed**, and tried with the line taken out: the test fails | itself |
| The comment beside `STACK_BYTES` had an old number | **Corrected** | read |

Found while repairing them:

| Fault | Now |
|---|---|
| The gateware gives a packet to one flow, but a multicast group could be in the table of B twice: an output patched while A was out, then a second one of the same bundle when A was back. The first was silent for 3 s | **Fixed** (`rx_flow.c`, `like()`): a group is there once, listens on both networks from the beginning, and gets its second copy by itself. `test-rx-two`, whose world gives a packet to one flow now too, as `packet_in.v` does |
| A receiver that repeats a request which could not be read with two networks, or that knows our two networks from before our last start, was refused | **Fixed** (`txflow.c`). `test-txflow-two` |

### In the design, not a fault of the parts

- With **another time on B**, A may be out for 3 s at most while the unit follows a leader on A, and not at all while it leads itself: then it takes the time of B, and mutes. Seen in the code and written in the contract (section 5);
  the scene `other` stays below it. Two networks need one leader.
- A unicast flow that was there before the cable of B gets no second copy until it is patched again (until 0.3.0); a multicast one from others gets it by itself.
- A cable that comes back: the unit listens there for 2.9 s before it leads that network again, because somebody else may have taken over. 0.2.0, which has one network, leads on at once. A unit that has network A alone and
  followed us is without a leader for so much longer.

### Sizes

Program **37,700 of 38,912 bytes**, 1,212 free; data 5,240 bytes, 648 free above the 1,280 kept for the stack; stack 992 at the deepest, worked out by the build and reached in the simulation. Page 5,475 bytes packed.
**Synthesis** (XST 14.7, whole design, 0 errors; estimates, no map, no place and route): **32 of 32 block RAMs, 8,520 of 11,264 slices** (7,211 before the second network, 6,955 in 0.2.0), 9,318 flip-flops, 13,365 LUTs, 2,220 of them as RAM; the longest path of the
100 MHz clock 9.78 ns, inside of `eth_txq.v` as before (0.2.0: 9.88 by the same estimate, and 0.521 ns to spare when placed). The limit of the contract was 8,600. Placed and routed for the image of a6eee5a: all constraints met, 0.074 ns to spare at 100 MHz with the crystal said to have 60 ns, 9,234 of 11,264 slices (81 %), 32 block RAMs.

### Tests of 0.3.0

All of `make test`, 40 tests with `test-pull`, on clean trees and in parallel parts: **every one passes**. Program and gateware are those of 066bb70 in all of them; what came after it are documents and tests.

| Tests | Tree | Kind |
|---|---|---|
| `test-pull` (six runs, 62 to 98 minutes each), `test-system`, `test-setup`, `test-flood`, `test-switch` (all four) | 066bb70 | Simulated |
| `test-queue`, `test-audio-rx`, `test-audio-rx-two`, `test-audio-tx`, `test-audio-tx-two`, `test-top`, `test-stage`, `test-cost`, `test-rvc`, `test-instructions`, `test-stack` | 529cec1 | Simulated, the last two Software |
| the 24 on the computer, `test-ptp1` to `test-led` | e494968 | Software |
| `test-same` against 3c40d68, the program before the second network, 12 seeds, with the version set to 0.2.0 for it: with no cable in B every register written and every frame sent is the same | e494968 | Software |
| netaudio, Avahi and Inferno, other people's software | the same program | Software |

- **Not run**: Statime (its image is gone; our side of that test builds again), `test-cpu-model` (the processor has not changed); map, place and route were run later, for the image of a6eee5a.
- **Tests changed, and why**: `test-control` and `test-netaudio` had the version 0.2.0 written into them and take it from `fw/version.h` now. The sides of `test-inferno`, `test-statime` and `test-avahi` that stand for our unit had not been
  adapted to the second network and did not build or stopped at the first line. `test-pull` is new. No limit was made wider.

## Room for a second network, made for 0.3.0

The same functions as 0.2.0 in less room. Numbers from before the second network.

| Change | Program free | RAM free | Block RAMs |
|---|---|---|---|
| 0.2.0 | 484 | 1,452 | 32 |
| The frame to send lies in the last KB of the processor RAM and is read there by the transmitter (`soc.v`, `eth_txq.v` with `EXT`) | 472 | 428 | 31 |
| The block that became free holds program (`prog_rom.v`, sixth part) | 2,776 | 428 | 32 |
| Push and pop in one code, Zcmp (`rtl/cpu/zcmp_steps.v`) | 3,264 | 428 | 32 |
| Multiplication, Zmmul (`rtl/cpu/mul_steps.v`) | 3,592 | 428 | 32 |
| Three flags of the compiler (`fw/Makefile`); 1,280 bytes for the stack instead of 2,048, checked by the build | 4,688 | 1,196 | 32 |
| Frames built in place, no buffer of their own | 4,656 | 2,044 | 32 |
| The time read again behind the network's part (below) | 4,652 | 2,044 | 32 |
| The program itself made smaller (next section) | **7,944** | **1,700** | 32 |

- **Slices, XST 14.7, both trees synthesised the same way**: 7,211 of 11,264, 0.2.0 has 6,955. The longest path at 100 MHz is the same one as before, inside of `eth_txq.v`, 9.75 ns by the estimate
  (0.2.0: 9.88). **Not placed and routed.**
- **Risks for the timing**, 0.521 ns were left in 0.2.0: the word address of the transmitter goes to the four block RAMs of the processor RAM instead of one, which the placer must keep near both the
  processor and the pads of port A; 19 block RAMs of program instead of 18; some 250 slices more around the processor (16 MHz, far from its limit).
- **The new instructions against an independent processor**: random programs on ours and on QEMU, 100 for each of five sets of extensions, all registers and 3 KB of memory equal (`make test-cpu-model`). Every
  compressed code against the disassembler (`make test-rvc`).
- **A fault that was in 0.2.0 too: the outputs could stay silent for up to 10 s instead of 3.** `settle.c` got the counts of the audio packets from after the network's part of a turn, and the time from
  before it. After a turn of 9.4 ms the next look therefore saw two counts "9 ms apart" that were taken a moment apart; if no packet had come in that moment, that was a hole of more than 5 ms, and
  the wait of 3 s began again, to its limit of 10 s while such turns are frequent. While the outputs play it could not close them: that takes 500 ms, and the error is one turn. In the simulation, whose
  shortened wait is 8 ms, it did close them. **Fixed** in `main.c`: the time is read again behind the network's part. No wait was made longer. Proof: `make test-settle` with the waits of the unit (10.0 s
  with the old time, 3.0 with the new one), and `make test-system`, which now fails when the time was not read again or is older than 0.1 ms at that place: without the repair it was up to 9.5 ms old.
- **Tests on the code before the program was made smaller** (Simulated and Software, clean trees): the 33 of `make test` pass, and `make test-cpu-model`. The four on the whole system ran on 8859489, the others on
  30cf56b, which differs in three files of the bench of the whole system only. The longest turn of the main loop was 9.6 ms, the stack 784 bytes in the simulation too. In all of them no word was written into a frame
  that was leaving. netaudio, Avahi, Inferno and Statime were not run.
- **One change in the bench**: the simulated sender ended its newest flow whichever one the unit named, and all its flows had one handle. After a change of the rate the unit asks for the new flow and ends the
  old one in either order; when the new one came first, the bench cut the new audio and `test-setup` failed. Now every flow has its own handle, and one that was never given is an error (`sim/peers.py`).

### The program made smaller

3,292 bytes less for the same functions, 34,260 to 30,968 (the rows were measured one after the other; 8 bytes are rounding). **Software and Simulated**, not on a unit.

| Saving | Bytes | Price |
|---|---|---|
| The address of the received frame is hidden from the compiler, which had worked it into every read as a number (`main.c`) | 548 | none, 0.1 ms faster |
| Functions in the order of their calls (`order_functions.py`) | 532 | the build takes 5 s instead of 2. 4 % faster |
| Fourteen functions kept out of their callers (`ONE_COPY`) | 412 | 48 bytes of stack; right for this program and this compiler only |
| Answers, requests and records with values in them are rows of steps too; one packet builder | 350 | a builder in use must not be used by somebody else |
| Five more options of the compiler (`fw/Makefile`) | 340 | as above: to be measured again when the compiler changes |
| Headers, ARP, DHCP, TCP and IGMP are rows of steps | 316 | five files of `base/` differ from the sd16 target; see "Time" |
| 32 bits for the small numbers in the state of flows and clock | 264 | 344 bytes of RAM |
| Follower of the clock: what it did twice stands once | 130 | none |
| Clock messages are rows of steps | 104 | none |
| Constants and texts in the first 2 KB | 96 | none |
| One function for the names of discovery, ours and those searched | 86 | none |
| A wanted transmit flow is built and compared whole | 76 | none |
| The page packed with `../../web/deflate.py` | 70 | a second more of the build |
| CRC without a table | 68 | 0.3 ms more for each connection of the web page |
| Names compared as they are before small letters are made of them | -20 | 1.2 ms less for the longest packet |
| The rows of steps written without a call for each step | -88 | without it answers took up to 22 % longer than before |

- **The same byte for byte**: `make test-same OLD=ca1d12e` runs the finished programs of before and after on the computer, on a model of the processor and of the registers, with the same network and hardware around
  them, and compares every register written and every frame sent, in order. Nine scenes: addresses taken, renewed, lost and defended; the OUT switch; no controller; discovery, names and settings; every request of the
  page; outputs patched to a sender that refuses, falls silent and changes; flows and multicast flows at each rate; leaders that come, go and jump; damaged requests on every port. 98 % of the code is run. All the same.
- **Time**, counted in the same scenes. The longest turn has 8.8 ms, 9.6 before; `make test-cost` gives 7.9, 1.2, 1.2, 0.57 and 3.4 ms, 0.2.0 has 8.7, 1.2, 1.2, 0.58 and 3.4. The list of the outputs (0x3000) takes
  2.9 ms as before, that of the flows (0x3200) 1.7 instead of 1.6. **Slower are the short ones**: a repeated record 1.4 to 1.9 ms instead of 1.0 to 1.7, a Sync of ours 0.75 instead of 0.53, a new transmit flow
  1.1 instead of 0.9. All in all the processor does 1 to 3 % more in these scenes, 10 % in the one in which it mostly waits for an address.
- **What did not pay**: the page itself. Each shorter way to write it saves some 7 bytes packed; to get all of it beside the program takes 434. Repeated pieces of code taken out by a tool: 400 bytes for a rewriter
  of machine code. Clang 22: 3 KB more than GCC. `-fbuiltin`: 48 bytes, but the compiler takes the loop of `strlen()` for a call of `strlen()`; the build refuses such a function now.
- **Tests on this code** (Simulated and Software, clean tree of 2026039; later commits change documents and a comment of a bench only): the 33 of `make test` pass, and `make test-same` with 12 seeds. In the
  whole system the longest turn of the main loop was 8.9 ms (0.2.0: 10.4), the stack 848 bytes at the deepest, which is what the build works out, and no word was written into a frame that was leaving. netaudio, Avahi, Inferno,
  Statime and `make test-cpu-model` were not run. The gateware is as it was.

## Version 0.2.0

44.1, 48, 88.2 and 96 kHz, 12 outputs (9 to 12 on two AES3 pairs), setup from Dante Controller, 0x3200 laid out again. What it is and its limits:
[interfaces.md](interfaces.md), section 9. Sizes: section 2 there.

Added after that, each with its tests: 1,072 bytes of program saved (Zcb, registers next to x0), the DHCP request that asks for mask and router, multicast flows
of our inputs, and the OUT switch (below).

### The review of 0.2.0, the last change (commits 7187125 to e7fa7c8)

Six findings of two reviewers, all of them right. Each fix has a test that fails without it.

| Finding | Now | Proof |
|---|---|---|
| Above 48 kHz a sender that is asked for 32 samples and sends 16, as this unit does itself, was taken for two flows: the next channel patched from it ended the flow and made it again, about 0.23 s of silence on the outputs that played | **Fixed** (`audio_rx.v`, `audio.v`, `rx_flow.c`): the gateware says how many samples the last packet had (`AUD(5)`), and the firmware counts with that, not with the size it asked for. A flow made twice is still recognised | `test-rx`, scene `smaller_packets`; `test-audio-rx` compares the new register in every scene but `edge` |
| A question in discovery made the unit read up to 31 bytes before the datagram when an input has a long name; a name that goes on in the head did the same for 2 bytes. No wrong answer came of it | **Fixed** (`mdns.c`) | `test-mdns`, under the sanitizers |
| A request to end multicast flow 0 ended all of them | **Fixed** (`arc.c`): 0 is skipped, the answer is still "done" | `test-txgroup` |
| Two comments no longer true (`txflow.c`, `clock.c`) | **Corrected** | read |
| No scene failed without the check that keeps a sample that is being played out of the output rings; the check itself was right | **New scenes** `now48000`, `now96000`: 33 and 36 collisions without it, none with it | `test-audio-rx` |
| The documents named the scene `switch` as the proof that nothing old is played after the switch opens; the scenes `rate` prove it | **Corrected**. The scenes are in `sim/audio_rx_scenes.py` now, moved unchanged | read |

The change in the gateware is 10 bits more in LUT RAM and 10 flip-flops, no block RAM (**inferred**; not synthesised). The trial synthesis below is of the code before it. Not tried with two units.

### The OUT switch and 1 ms (commit 2908fc8)

- **The switch chooses address and sample rate, and locks nothing** (the owner's word of 2026-12-24, 23:30): 1-8 automatic address, 48 kHz; 9-16 automatic address, 96 kHz; 17-24
  192.168.11.99/24 without a router, 96 kHz. Read once at power-up; what a controller sets wins until power-off, clear or factory settings. The safe mode and the lock of
  gain and 48 V on 17-24 are gone from gateware, firmware, page and tests.
- What protects the preamps now: nothing is driven before the firmware has read the switch and released them, nor after a restart of the processor alone before a new release and a new
  word of the controller (**Simulated**, `test-top`, and in every run of the whole system: the controller sends a word before the release, and not one cycle was on). 48 V is
  off at every start and only on after the confirmed request, in every position, through a change of the rate and with every setting of a controller.
- **96 kHz with the switch on 17-24, or on 9-16, has never been tried on a unit.** With this firmware a unit has only ever read 1-8. The controller of the box reports 0, which is
  1-8, when it starts, and then the real position; the firmware takes what has stood for 1 s. A position reported later than that would leave the unit on 48 kHz with an automatic address.
- **Multicast is possible in every position and never there by itself.** **Simulated** on each: no flow, no record and no write to the transmit flows before the controller asks, then two flows of
  8 inputs made, every sample in them right, ended, nothing after that; two at 96 kHz too. A network switch with IGMP snooping **and** a querier is needed, or every port
  carries them: all 16 inputs 22 Mbit/s at 48 kHz, 44 at 96.
- **1 ms of latency at power-up**, 2 before. What a packet needs beyond that the outputs take by themselves, and give back afterwards (interfaces.md, "Outputs and latency"):
  32 samples at 48 kHz 1.17 ms, 64 samples 1.83 ms at 48 and 1.17 ms at 96 kHz. DVS still gets the 4 ms that it asks for.

What a sender and the network may use, and what was left when each packet came up to 100 us late from its sender and up to 250 us late from the network (**Simulated**,
`test-audio-rx`; no gap and no late packet in any of them):

| Packets | Latency | From the last sample to the end of the packet: allowed | used at most | least left |
|---|---|---|---|---|
| 48 kHz, 16 samples | 48 samples, 1.00 ms | 667 us | 370 us | 15 samples, 312 us |
| 48 kHz, 32 | 56, 1.17 ms | 500 us | 386 us | 6, 125 us |
| 48 kHz, 64 | 88, 1.83 ms | 500 us | 415 us | 5, 104 us |
| 96 kHz, 16 | 96, 1.00 ms | 833 us | 370 us | 45, 469 us |
| 96 kHz, 32 | 96, 1.00 ms | 667 us | 387 us | 27, 281 us |
| 96 kHz, 64 | 112, 1.17 ms | 500 us | 415 us | 9, 94 us |

250 us are two ports of 100 Mbit/s that each finish a longest frame of somebody else first, or one and ten of a gigabit: a calculation, not a measurement of a network.

### The proof of the whole, and the two faults it found

Two simulations are new: `test-setup` (a controller sets everything up while audio runs) and `test-flood` (a controller that asks without end). Both faults were in the
product, both have a test that fails without the repair:

- **A flood of questions to our own address shut the clock out.** The queue kept half of its places free from broadcasts, but none from unicast. With 2,000 questions
  a second 5 of 7 questions of a follower were lost, and in the queue alone 14 of 14 clock messages. The last 4 places and the last eighth of the ring are for the clock now
  (`eth_rxq.v`, scene `orders` of `test-queue`).
- **Packets of 16 samples at 96 kHz where 32 were meant**, twice the packets for the sender and the line, no sound lost. It happened when two outputs are patched to one channel of a sender and
  the answer to the question of one came before the other had asked (`rx.c`, `test-rx`).

What a flood does, audio running both ways at 96 kHz, the unit leading (**Simulated**, `make test-flood`):

| Questions 0x3200 | Sent | Answered | Dropped | Slowest answer |
|---|---|---|---|---|
| each 0.17 ms after the last answer, as Dante Controller did | 18 in 40 ms | all | 0 | 3.2 ms |
| 660 a second | 27 in 40 ms | all | 0 | 16.6 ms |
| 2,000 a second | 61 in 30 ms | 24 | 37 | 19.7 ms |
| 10,000 a second | 303 in 30 ms | 24 | 279 | 20.1 ms |

- In all four no sample is lost or changed, either way. All 32 questions of a follower are answered, their times within 84 ns, and our Syncs keep their pace within 1.1 ms.
- Nothing grows: what cannot be answered is dropped and counted (Control, lost), no answer waits longer than a full queue takes, the stack stays at 784 bytes, and the answer
  afterwards is the same byte for byte. Each phase lasted 30 or 40 ms: hours are **not tested**.
- One answer takes 1.4 ms alone, so 600 to 700 a second are the most. At 660 the queue already fills slowly in the simulation, where Sync and follower come 20 times and
  more as often as in a real network.
- As a follower the unit gets every Sync out of such a flood as far as the queue is concerned (`test-queue`); the locked follower itself under a flood is **not tested**.
- **Dante Controller's own loop cannot fill the queue**: in the capture of 0.1.0 (4 s, 2,149 questions) it never has two questions out at a time. The 10,615 frames that the
  unit had dropped after some hours are therefore not explained by the loop alone. **Guess**: it leaves so little time that a burst of discovery traffic, of which only 8
  frames may wait, no longer finds room.

**The whole list was run again after the review, on a clean tree of e7fa7c8**: every target of `make test`, in parts, passes, and netaudio
and Avahi too. Later commits change documents only. The numbers of `test-system` in this file are of that run. Inferno and Statime were not run. The program of the SoundGrid
target is byte for byte that of the commit before the Dante target (d760f24) once its old `net_dhcp.c` is put back, 28,388 bytes; with the DHCP request it has 28,408. Its page is identical. Checked again on e7fa7c8. No change since the DHCP request touches a file outside of this folder.

**Not known**, the multicast flows above all: what Dante Controller shows, which numbers it chooses, whether a receiver goes over to the group by itself. One that does not
hears a gap, because its own flow ends when a multicast flow has all of its inputs. The address of the OUT switch is given up when somebody else claims it, also while audio runs.

### What stood in the way of `test-system` before the four additions

All of it in the bench or the test:
- a frame handed over while another one is played changed that one (46b2367, next section);
- the shortened wait for channels patched together, 6 ms, was less than the 19 ms between the questions for two of them while the unit announces itself:
  the second then came by a change of the flow, which needs more time than the simulation has. 30 ms now (71f860b); the unit waits 200 ms;
- the test counted the new announcement from the record that answers the order for the rate, but its first packet leaves before that one (e8ad3f5).

### The three samples with shifted bytes at 96 kHz

Seen once in the simulation of the whole system, on code 0a4c856, on outputs 1, 8, 9 and 12, and taken for a fault of the gateware. **It was the bench.** What
shows it:

- The frame on the wire was already wrong. The live player of `sim/rmii.v` shared a counter with the part that reads new frames: while byte 395 of a packet
  of 435 was on the line, the test handed over a frame of 60 bytes, and the packet went on at byte 61. So 770 bytes left. From there on each place
  held what belongs one byte later in a date (396 and 61 differ by 11 modulo 12, the length of a date).
- The two frames of that run, played again by the old player alone, give the same bytes as the converters got: `e14121 e14221 e14321` in place of
  `11e15d 11e15e 11e15f`, and `e14100 e14200 e14300` for the other channel. With the player of 46b2367 the frame is right.
- Its check sequence was right, so nothing could refuse it: byte 395, which was sent, and byte 60, which was counted, are both the zero of an empty slot.
- Every other sample of that run was right.

`audio_rx.v` was read for a way of its own to do this, at 88.2 and 96 kHz: a byte can only be out of step if one is lost on the way in, which the check
sequence sees; the copy, 0.12 us a date, stays ahead of the next packet, 0.24 us a date at best and 5.9 us later; what ends during a copy
waits in one place, and nothing that needs a second one can end so soon. None of it depends on the sample rate but the date. The scenes `burst88200` and `burst96000` of
`test-audio-rx` press on that: they pass, and fail with a copy half as fast and with one that does not wait.

## The image of version 0.1.0

`sd16-dante1`, built from commit 5ecc59d with four program memories, ISE 14.7, default cost table: **BUILD_OK, every gate passed.**

| | |
|---|---|
| Timing | all constraints met, 0.197 ns to spare at 100 MHz. A trial build of the code before the merge: 0.115 ns |
| Slices | 7,088 of 11,264 (62 %) |
| Block RAMs | 28 of 32 |
| Program | 31,264 of 32,768 bytes |
| Image | 592,792 bytes, 290 pages: exactly the largest that has been written to a unit so far. One page more is not proven |
| SHA-256 of the .bit | 32b03df5aae6608922834e68ed93da4bfa5ee8b60021cc45f7b5f978ecbc0387 |

The merge brought a repair for 48 V: after a restart of the processor alone, `top.v` enabled the relay outputs with the word latched before
it, old 48 V included. `make test-top` has a scene for it that fails on the old code. No image of a commit before 5ecc59d may be used.

## What there is

One gateware (`rtl/top.v`, `rtl/soc.v`) and one firmware (`fw/main.c` and the files around it) that run together in a simulation:
the unit starts with 48 V off, gets an address, leads the PTPv1 clock when nobody else does, announces itself, answers a
controller, sends its 16 inputs to whoever asks, plays what it is subscribed to on its 12 outputs, takes its
settings from a controller, and has gain and 48 V on the web page of the SD16. Label, maker, model, version and build come from `fw/version.h`
everywhere. 24 bit only.

## Commands

All in `boxes/behringer-sd16/aoip`. Needed: cc, python3, iverilog, riscv64-elf-gcc. Nothing touches a network or a unit.

| Command | What it does |
|---|---|
| `make help` | lists every test |
| `make test` | all of them; some hours of computing, most of it the simulations: take single tests in parallel. `B=build/<name>` gives a run its own folder |
| `make test-system` | gateware and firmware together with a network that answers |
| `make test-pull` | the same with two networks and cables that are pulled, six runs of an hour each; `PULL_SCENES="follow96000"` for one |
| `make test-cost` | the time of the costliest calls on the simulated processor, 6 s |
| `make fw` | the program with its size and its deepest stack |
| `make test-cpu-model` | the processor against QEMU on random programs, 4 minutes; not part of `make test` |
| `make size FILES="mdns.c dns.c"` | bytes of single files |
| `make test-stage` | collects and compiles the folder for an ISE build, in `build/gateware/stage/ise` |
| `make test-netaudio NETAUDIO=…`, `test-avahi`, `test-inferno INFERNO=…`, `test-statime STATIME=…` | other people's software against ours, in containers without a way out; not part of `make test` |

A build made while a file under `boxes/behringer-sd16/aoip` or `tools/firmware` differs from its commit carries a `+` behind the commit name, and
`test-web` and `test-version` compare the build with git at that moment: run `make test` on a clean tree and change nothing meanwhile.

## Proven, and how

| What | How | Test |
|---|---|---|
| Gateware and firmware together: start, DHCP address, clock leader, discovery, answers to a controller, a flow of 3 inputs to a receiver, a subscription of outputs 1, 8, 9 and 12 with search, request, audio and play-out, gain and 48 V by web requests, 96 kHz ordered by the controller while all that runs, giving way to a real leader | **Simulated**, waits of the firmware shortened, 360 ms of the unit | `make test-system` |
| A multicast flow of 8 inputs at 96 kHz beside the other flow: made by the controller, found in discovery, every sample right, none sent without a locked clock, on again in the new time once the unit leads again, none after its end | **Simulated** | `make test-system` |
| Setup by a controller while the unit is patched: name, three labels, latency 4 ms, preferred leader, a fixed address with mask and router, 96 kHz and back to 48; each read back and seen where it takes effect. Every sample right both ways in each of the three stretches, all 12 outputs at 0 between them; a sample is out 4 ms after its date, 2 ms after 96 kHz has cut the choice; a real leader does not displace the preferred unit; no frame from the old address; 48 V off in every message | **Simulated** | `make test-setup` |
| Endless 0x3200 questions with audio both ways at 96 kHz: see "The proof of the whole" | **Simulated** | `make test-flood` |
| OUT switch at power-up, all three positions: address (DHCP; the fixed one after three questions; DHCP if another unit has that), 48 or 96 kHz before the audio opens for the first time and in discovery from the first packet on, two multicast flows of 8 inputs made, used and ended, 48 V only after the confirmed request, on 9-16 outputs that play with 1 ms at 96 kHz; the switch turned while the unit runs changes nothing | **Simulated** | `make test-switch` |
| In that simulation: 48 V off in the first message to the preamps, on only after the confirmed request, unchanged by the change of the rate; an input silent around its 48 V switch; outputs at 0 until a flow has settled (31.5 ms after its first packet at 48 kHz, 57.3 at 96), all 12 at 0 from the change of the rate to the first new packet, and again without a locked clock although the sender goes on; no audio packet of ours without our lock | **Simulated** | `make test-system` |
| In that simulation: every sample right both ways at 48 and 96 kHz; the times in our Follow_Ups run as the wire does, within 97 ns, and move by 4.6 us with the change of the rate (half a sample is allowed); a Delay_Req is stamped 15 ns off, up to 84 in `test-flood`; audio packets leave 9 to 31 us after their last sample began; a sample is on a digital output 50.0 samples after its date at 48 kHz, 48 of them latency, and 98.0 at 96 kHz, 96 of them, with packets that come 150 to 400 us after their last sample; the IPv4 header checksum of every frame of the unit is right | **Simulated**. The delay inside of the PHY is not in it | `make test-system` |
| What single calls cost the processor at 16 MHz: our largest discovery packet 9.0 ms; 32 questions for channels of other units in one packet 1.2 ms; a response of another unit while 8 outputs wait for one sender 0.6 ms, for 8 senders 3.2 ms | **Simulated**, processor and memories alone | `make test-cost` |
| Gateware alone: receive filter and queue, time stamps, audio packets sent and received at 44.1 to 96 kHz with those of a real unit, 12 outputs, the digital ones decoded from the wires, changes of the rate, the audio switch, packets as late as a few network switches make them, the preamps off until their release | **Simulated** | `make test-queue test-audio-tx test-audio-rx test-top` |
| The folder for an ISE build is complete and compiles, one size of the program memory, 38 KB | **Software**. Xilinx primitives, fit and timing are not checked | `make test-stage` |
| PTPv1 messages against a capture of a real leader; the follower in 11 scenes; who leads among several units; our own cable out for 3 s to 11 minutes, as follower and as leader | **Software**, **Simulated** network | `make test-ptp1 test-follow test-clock` |
| Discovery, when the unit announces itself, controller answers, records, every setting from a controller, 300,000 random datagrams that leave gain and 48 V alone, transmit flows with their end and their header checksum for 65,536 receivers; parsers against damaged input | **Software**, against records of real units | `make test-control test-mdns test-txflow test-requests test-packet` |
| Subscriptions and receive flows with senders that lose, repeat, refuse and restart, and one with a channel in two multicast flows | **Software** | `make test-rx fuzz-rx` |
| Web page, its JSON, 48 V only with the whole confirmed request, TCP, addresses | **Software** | `make test-web test-page test-gain test-led` |
| Label, maker, model, version, date and commit the same in discovery, records, answers, web page, `GET /s`, `GET /d` and the program | **Software** | `make test-version` |
| Other people's software: netaudio's parsers, the resolver Avahi, the sender Inferno, the follower of Statime | **Software**, inside containers without a way out; not part of `make test`. netaudio and Avahi pass on e7fa7c8. The other two were **not run again on the code of 0.2.0 as it is now**: on commit 8c2b1d7 Inferno passes with the container images built earlier that day, started as `tests/inferno/run.sh` starts them; `make test-inferno` itself stops where it builds the image again, because the copy of the Inferno sources at hand has lost its submodules. Statime: **not run** for the same reason, and no image of it is left; its leader program compiles | `make test-netaudio test-avahi test-inferno test-statime` |

## What the review of 0.1.0 found, and what became of it

Twelve findings of two reviewers, ten different ones. Each fix of a fault has a test that fails on the code before it; for the cable
it is the test with what `main.c` did before in the place of the new call.

| Finding | Now | Proof |
|---|---|---|
| The IPv4 header checksum of our audio was wrong for about one pair of addresses in 30,000; such a receiver drops every packet | **Fixed** (`txflow.c`: the carries are added twice) | `test-txflow` walks 65,536 receivers; `test-system` checks every frame |
| A question for a channel of another unit was compared with all our 16 channel names: 32 in a packet held the main loop for 53 ms. A response of another unit was read once for each output that searches: 3 ms | **Fixed** (`mdns.c`, `dns.c`, `rx.c`, `rx_find.c`: a name is judged by its first label): 2.3 ms and 0.6 ms. With outputs waiting for 8 different senders that are away a response still costs 3.2 ms | `test-cost`, new; `test-control` with 32 such questions |
| A transmit flow to a receiver that never gave a sign of life was sent for ever, and is flooded to every port once the switch has forgotten the receiver | **Fixed** (`txflow.c`): such a flow ends 2 minutes after its last request; real receivers repeat it every 5 to 38 s | `test-txflow`, scene `gone` |
| A channel listed in two multicast flows: the output joined the second and played the position of the first, another channel than its own | **Fixed** (`rx_find.c`): the first entry is taken whole | `test-rx`, a sender with two bundles |
| After the unit's own cable was out the clock started again: half a minute of silence, and another time for whoever followed us | **Fixed** (`clock.c`, `main.c`): the clock keeps time and speed; a follower is locked again 2.2 to 2.4 s after the cable is back, a leader leads on. After more than 10 minutes without the network it starts again as before | `test-clock`, scenes "our own cable is out" |
| A new address was not announced when the last announcement was 25 to 50 days old | **Fixed** (`mdns.c`) | `test-mdns`, new |
| Dead write to the sample counter in `main.c` and `sim/board.c` | **Fixed**: removed | `test-top`, `test-system` |
| `state.md` said the block RAMs were never synthesised | **Corrected**, see Sizes | the XST report |
| A sender whose record asks for more than 5 ms of latency is played with 5 ms without a word | **Open**, by choice: what a computer really sends is not known, and refusing such a sender would shut out one that may work. Written into the first hardware test below | read only |
| A new leader with the same time whose crystal is about 90 ppm or more off costs the lock for 40 s | **Open**, by design: the loop follows a step of 60 ppm within the 167 us that keep the lock, not 100 ppm. Both are scenes of the test now | `test-follow`, scenes 9 and 10 |

## Sizes, measured

- Version 0.2.0. For the code as it is now: "After 0.2.0", above. Program, linked with link-time optimisation, `riscv64-elf-gcc 16.2 -march=rv32ic_zcb -Os`: **36,380 of 36,864 bytes**, 484 free, 760 bytes of the web page
  in it. RAM: 4,692 bytes of data, 1,452 free above the 2 KB kept for the stack. Web page: 5,366 bytes packed. Since version 0.2.0 as it was before the additions: savings -1,072, DHCP
  request +24, multicast flows +1,892, OUT switch +356, packet size +4, the switch for address and rate with the page rows for it and for the latency in use +100, review -8. Budgets and block RAMs: [interfaces.md](interfaces.md),
  sections 2 and 9.10. Trial synthesis with XST 14.7 on 2908fc8, before the 10 bits of the review: **32 of 32 block RAMs, 6,935 of
  11,264 slices** (61 %; 6,957 with the lock by the OUT switch), 10,532 LUTs, no error. These are estimates of the synthesis: 0.1.0 had 6,528 there and 7,088 when placed, so about 7,500 can be
  expected (**inferred**). After placement and routing: a trial build of 6f9206c, before the OUT switch and the review, passed every gate with 0.092 ns to spare at 100 MHz, 7,478 slices and 290 pages. For the code as it is now: **not known**.
- Bytes of single files, compiled alone: `make size`.

## What the simulations showed about time

- The processor does between 2 and 3.5 million instructions a second (integration and review measured it differently), not the 4 to
  5 of the plan. In the simulation of the whole system the longest turn of the main loop
  was 10,423 us and 91 turns took more than 1 ms in 360 ms; the stack was 800 bytes at the deepest. **The rule of 1 ms a turn is not kept.** Nothing was lost by it:
  clock messages and received frames have a turn of their own between any two of ours, and the audio does not pass the processor.
- A frame costs 0.5 to 1 ms; a discovery packet of ours or a heartbeat nearly 3 ms; the list of our 16 channels 9 ms to build,
  10 with its sending. A packet with 32 questions about other units costs 1.2 ms, 37 us a question.
- While the unit announces itself, 20 packets after it has an address and twice more a second apart, the processor is busy for
  about 60 ms; a subscription or a page made in that time is slow.

## What does not work, or is not there

- Two networks with a genuine device that has two: unknown. On one SD16 they ran with a controller, a virtual sound card with one network and a sender of our own with two.
- Multicast flows of ours with Dante Controller, a real receiver or a switch with IGMP snooping: unknown. No capture of a controller that makes one exists. Without
  snooping and a querier they fill every port.
- The limits in `docs/interfaces.md`, sections 7 and 9: nothing is kept over a power cycle, 8 flows and 32 channels of
  fan-out, no AES67. Of two networks: [redundancy.md](redundancy.md), section 1, and the list in the [README](../README.md).
- A sender that asks for more than 5 ms of latency is played with 5 ms: its packets that come later than 5.3 ms after their time
  stamp are dropped while the output shows as playing.
- A change of leader between two clocks 90 ppm or more apart mutes for 40 s.
- The turns of the main loop, above.

## Not tested

- Two networks with a real device that has two (on the unit: with Dante Controller and a sender of our own). Any version with a switch with IGMP snooping or a real Dante device; the inputs, gain and 48 V.
- A restart of the processor alone with the firmware itself, which would read the switch again: `test-top` does it with a program of its own.
- The OUT switch on 9-16 and 17-24 on a unit; latency of 1 ms with a real network and a real sender.
- The follower locked to a **real** leader. Together with the gateware it follows a simulated one, 10 ppm fast, with its two measurements of the speed 80 ms apart instead of 8 s (`make test-pull`); with its real waits:
  **Simulated** network, `make test-follow`, `make test-clock`, `make test-clock-two`.
- Multicast reception, 44.1 and 88.2 kHz, restart and clear, together with the gateware and the firmware.
- The only cable out and back, together with the gateware: `test-clock` does what `main.c` does, it does not run it. With two networks `test-pull` runs it.
- Jitter and slip of the audio PLL; the delay of the PHY.
- Real values of the waits: the simulation of the whole system runs with shortened ones (Sync every 12 ms, listening 5 ms, settle
  6 ms, 48 V silence 14 ms).

## Open risks, the largest first

1. 0.3.0 fills all 32 block RAMs and 81 % of the slices when placed, with 0.074 ns to spare at 100 MHz where 0.2.0 had 0.521: a further change of the gateware may miss the timing. Both receivers at once have run in one box for some hours, not longer.
2. The image may need 291 pages, one more than was ever written (the whole FPGA uncompressed). 0.2.0 had 290.
3. Guesses in what a controller is told: the content of the record "outputs have changed", results of refused settings, record 0x0120 after a
   new name ([protocol-notes.md](protocol-notes.md)). 297 bytes of program are free.
4. The turns of the main loop. On a network with many units the discovery traffic of the others costs time too; frames that find
   no room in the queue of 16 are counted on the web page (Control, lost).
5. A receiver that neither repeats its request within 2 minutes nor gives signs of life loses its flow. Seen in real units: a
   repeat every 5 to 38 s. One that is slower would hear a gap every 2 minutes.
6. Unicast audio to us is told apart by its UDP port alone; a stranger who sends to a port in use is played.
7. The web page has no login: whoever reaches the unit can switch 48 V on with the full request.
8. A leader of ours whose cable is out leads on alone and says "locked" on its page and LED; it has no flows then, so nothing plays
   and nothing is sent.
9. A source name longer than 56 characters is cut on the web page (never in what a controller is told).

## Before an ISE build

The image of 0.1.0 was made in this order, synthesis in Docker, the rest in the licensed ISE machine:

1. A clean tree on the commit to build, and `make test` on it. The build stamp in the page and in the product record names that commit.
2. `make test-stage`: the folder `build/gateware/stage/ise` is what ISE gets, built there with `bash build.sh <folder>` (ISE 14.7 on Linux).
3. `ise/stage.py` has already left out what of the sd16 target does not hold here: the area group for its 14 program blocks, the
   check that goes with it. The second port is used since 0.3.0. If the sd16 target has changed at those places, staging
   stops and says so.
4. After synthesis, read in the report: 32 `RAMB16BWE`, none of the memories of section 2 of `docs/interfaces.md` on LUTs; the processor
   RAM as dual-port block RAM, because the transmit frame is its last KB.
5. After place and route: every timing constraint met, the 100 MHz domain above all; slices below 11,264. `check_reports.sh` in the
   staged folder reads the reports.
6. The size of the image in pages of the USB protocol, against the largest that was ever written (290 pages).
7. The tests with other people's software on that commit; Statime needs its sources with their submodules again (see "Proven").

## The first hardware test of 0.2.0

Only with the owner's word, each time. Programming erases the memory of the stagebox: the images to go back to (0.1.0 and SoundGrid) and the proven way to write
them must be at hand before anything is written. Nothing into the ULTRANET sockets. Stop and unplug the unit if other devices lose their clock or their audio.

1. **Alone.** Nothing on inputs and outputs, OUT switch on 1-8, a network of its own with one computer. The switch no longer locks the preamps: their protection is that nobody
   confirms 48 V on the page. Start a capture (Wireshark), then power up. Expected:
   LEDs, link, an address with its **mask not 0.0.0.0** from the MikroTik server, 48 kHz, latency 1 ms, 48 V off, `locked` 0, 0 lost under Control, the commit of the build in `GET /d`.
2. **The OUT switch**, off and on for each. 9-16: address by DHCP, 96 kHz, 48 V off, `switch` 1 in `GET /d`. 17-24: 192.168.11.99 after about 4 s and 96 kHz, never tried before, `switch` 2; the
   computer needs an address in that network. Turn the switch while the unit runs: nothing may change. Then back to 1-8, off and on.
3. **Dante Controller sees it**: 16 transmitters, **12 receivers**, version 0.2.0, clock leader.
4. **The question 0x3200.** Patch one channel of Dante Virtual Soundcard to output 1 and capture 10 s. Good: a few questions, then quiet. If they still come without end: the
   audio is not harmed, keep the capture, and ask DVS for its own 0x3200 while it receives from the box (protocol-notes.md).
5. **Audio at 48 kHz**, level down, meters or headphones only: DVS (latency 4 ms, more than 5 is cut; the page must say 4.0 ms in use, and 1.0 again once DVS is unpatched) to outputs 1 to 8, then 9 to 12 on the two AES3 sockets, then inputs 1 and 16 to DVS. 10 minutes:
   0 gaps, 0 damaged, 0 late.
6. **Settings, one at a time**, each looked up in the controller and on the page: name, a label, latency 1 and 4 ms, preferred leader, a fixed address and back to automatic. Patches must come back by
   themselves. Then off and on: all of it is gone, as intended.
7. **96 kHz**, by the controller, with something quiet playing (DVS to 96 kHz too): silence without a click on analogue **and** digital outputs, sound again after some seconds, the same back to 48.
   Then once from power-up with the switch on 17-24.
8. **Multicast**: only on a network switch with IGMP snooping and a querier; otherwise every port gets all of it. Make a flow of 2 inputs in the controller, look which number it chooses and whether DVS goes over to it, delete it.
9. **A real leader**, if there is a device: the unit gives way, is silent until locked, then plays; play from it with 1 ms and watch the gaps, note the time to the lock and the offset that the controller shows (the delay of the PHY is not in our
   constants). Unplug the leader: the unit leads on without a gap.
10. **Last, gain and 48 V**, nothing connected but a meter: gain of one input, then 48 V of one input with the confirmation. Measure it at the socket, change the rate (it stays), power off and on (it is off).
11. **Some hours with the controller open**: note "Control, lost" at the beginning and the end.

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
