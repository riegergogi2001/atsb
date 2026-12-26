# Two networks: the contract for version 0.3.0

Port A is the primary network, port B the secondary one: two separate networks, the same audio on both, no gap when either cable is pulled. Binding for the two who
build it, GATEWARE and FIRMWARE, who work at the same time and need nothing else from each other. **Built in version 0.3.0, on one box since 2026-12-26.** Where the two did something else, and why, is in
[interfaces.md](interfaces.md): sections 4 and 5 for the gateware, 6, "Two networks", for the program; those hold. What came out of the tests: [state.md](state.md). What is not mentioned stays as
[interfaces.md](interfaces.md) has it; what others say on the wire is in [protocol-notes.md](protocol-notes.md), "Two networks".

Three rules stand above everything here:

1. **A guess must never harm the primary network.** Where the two collide, B gives way.
2. **With no cable in B everything is as in 0.2.0**, on the wire, in the records and on the page.
3. **The audio needs no decision of the program when a cable goes.** Both copies are always sent and always taken; which one fills a place first does not matter.

Words: *side* = A or B. *B is in use* = state 2 or 3 of section 4.

## 1. What it does, and what it does not

| Does | |
|---|---|
| All 16 inputs and 12 outputs over both networks | at every rate, unicast and multicast, in every position of the OUT switch, latency 1 ms as before |
| Clock | follows on one network, goes over to the other without losing the lock; leads both; leads the one that has no leader with the time of the other |
| A device with one port, or that offers one network | exactly as in 0.2.0, over A |
| Page and `ping` | on both networks, each on its own address |

**Left out, and to be said in the manual:**
- "Switched" mode, the second port as a switch: the gateware forwards nothing, ever.
- A unicast flow that runs when the cable of B comes in plays on from A, and gets both networks a while later (changed in 0.3.1, section 6). To be sure at once: both cables first, wait until the page
  says that B is in use (some 11 s without a DHCP server), then patch. A cable that was in at the time of the patch and comes back works again by itself. So does everything after both cables were
  out or the unit was restarted by a controller, also when A is there before B: the request names the address that B had (section 6).
- An output whose sender refused two networks, or had no audio within 3 s, plays from A alone at first, and the page says "A only". Both are tried again after a while, at a sender that never does it once a minute.
  (Until 0.3.0 it stayed so until it was patched again. On the unit that was wrong: a sender with two networks that started slower than its records lost its second network for good, and nobody had touched anything.)
  None of this holds for multicast from others: nobody is asked, so the second copy comes by itself.
- A network whose cable is back counts again with its address, some seconds later (11 without a DHCP server; B 3 s at least). Whoever pulls the other cable before that has no network, and
  everything starts again.
- B at 10 Mbit/s is not used: the gateware speaks 100 only. The page says "no cable" for network B, and "10M" for the port.
- The ways through the two networks may differ by up to 1 ms for the clock: beyond that the time of the other network counts as another one.
- A fixed address for B set by a controller: built in 0.3.1 after all. Without one B finds its address by itself, also with the OUT switch on 17-24, where A has 192.168.11.99.
- The lists of flows (0x2200, 0x3200) show the primary target only: a wrong layout of 0x3200 has once kept a controller asking 660 times a second.
- Multicast packets of others with more than 256 samples (8 channels of more than 32) are taken from B only while A brings nothing: when A is pulled or comes back, one of these may be missing.
- With both cables in, each port has 2 KB of queue for the processor where A alone has 4.
- A break in the middle of a network behind a switch, lights still on, is covered for audio at once, and for the clock after 0.8 s.

## 2. Registers

Everything of 0.2.0 keeps its address and meaning; bits that were 0 get one. **This block goes into `fw/hal.h` as it is**; whoever needs it first commits it, the other finds it.

```c
/* Two networks: docs/redundancy.md. */
#define R_PORT        REG(0x4C)   /* W/R: bit 0 PORT_B, bit 1 PORT_MDNS_B. R: 15:8 frames with an address of ours as sender that came in at the other port, wraps: steady() */
#define PORT_B        1u          /* R_RX, R_RX_TS, R_RX_CYC, RX_FRAME, R_COUNTERS, R_RXPHASE and R_RXCHECK are those of port B; in force for the next access */
#define PORT_MDNS_B   2u          /* port B takes discovery (224.0.0.251) for the processor too */
#define ST_RX_A       0x200u      /* R_STATUS: a frame waits in the queue of port A, */
#define ST_RX_B       0x400u      /* of port B, whatever R_PORT says */
#define TX_ON_B       0x10000u    /* R_TX, beside the length: the frame leaves through port B */
#define MAC_B_XOR     0x03        /* our address on port B: byte 2 of R_MAC_LO's with these bits changed, 0x3d becomes 0x3e. The gateware does the same */

#define AUD_SEND_B    4u          /* AUD_CTL: audio leaves on port B too; at 0 that line is silent. May change at any time, in force from the next packet on */
#define AUD_RX_FLOW_B 11          /* W: aud_rx_flow() for port B; there bit 21 = the second byte of the group is 254, not 255 */
#define AUD_RX_254    (1u << 21)
#define AUD_TX_HEAD_B 12          /* W: aud_tx_head(): the bytes of the packets on port B that differ: `at` 0 to 5, 24 to 33, 36, 37. Others are ignored */
#define AUD_TX_B      0x20u       /* beside aud_tx_flow(): the flow leaves on port B too, */
#define AUD_TX_NOT_A  0x40u       /* and not on port A */
#define AUD_LOOK_B    8u          /* beside the flow in AUD_LOOK: AUD(4) and AUD(5) speak of port B */
/* Read:  AUD(0) 31:16 packets kept from port A.  AUD(1) 15:0 damaged on A, 31:16 on B.  AUD(3) 15:0 late on A, 23:16 least time to spare on A, 31:24 on B.
 *        AUD(6) IPv4 address, as it lies in the frame, of the sender of the last packet of the chosen flow kept from B.
 *        AUD(7) 15:0 kept from B, 31:16 late on B. */
#define AUD_FROM_B    6
#define AUD_COUNT_B   7
```

- After configuration, and when the processor starts again (`resetn`), `R_PORT` is 0. `R_RXPHASE` of B starts with 1 like A's and survives a restart of the processor.
- Writing `R_RX` gives back the frame of the chosen port. One frame leaves at a time through either port, so `R_TX_TS` and `R_TX_CYC` need no port.
- A settings word written the way 0.2.0 does (`aud_tx_flow()` without the new bits, `AUD_CTL` = 3) does what it did there.
- "Late" of B counts too what B lost for want of room (section 3). Both copies of a packet are counted where they are kept, so a sum over both ports is about double.

## 3. Gateware

**Pads.** As in the SoundGrid firmware of this box, whose port B has run on the hardware: a second `rmii_in`, `txen1` and `txd1` in the flip-flops of the pads, changing with `tgl`. `ise/stage.py`
must no longer leave out the pads of port B.

**Link told to the original controller.** `mcu_bus` gets `link0 | link1`. That controller takes no message with gain and 48 V while port A is said to have no link: with A pulled, 48 V could
not be switched off any more. The firmware, not the gateware, then shows A as dead (section 8).

**Filter.** One per port, B with its own address. New in both: a frame whose sender (bytes 6 to 11) is either of our two addresses is not wanted by anybody, neither queue nor audio. If its check
sequence is right and it is the address of the *other* port, `R_PORT` 15:8 counts it. B takes 01:00:5e:7e:xx:xx as well as 7f for audio and IGMP, and mDNS only with `PORT_MDNS_B`.

**Queue of the processor.** The same two block RAMs of 512 x 32.
- No link on B: port A has both, 1,024 words, with the limits of today. B takes nothing.
- Link on B: each port has one. Places: 16 each. A frame of low priority is lost when 8 places or **384 words** are taken, itself included, so the longest frame (379 words) fits an empty queue; every other
  frame but the clock's when 12 places or 448 words are.
- The change to two halves happens in an instant when A's queue is empty and no frame is coming in at A: no frame of A is lost for it, B waits as long as it takes. Back to one, only after B
  has had no link for 4 s, and both are empty. On the side of the processor the start of the next frame becomes 0 within 1 us, long before a frame can be complete.

**Reception of audio.** Each port has its own parser, table of flows, `seen`, counters and time check (`rtl/audio/audio_rx.v`); the settings of the outputs and the copy into the rings are there once.
- The packet memory of 512 samples: A begins at 0, B at 256 and goes on at 0. **A may have all 512, as today.** B takes a packet of more than 256 samples only while A has no link. If a
  packet of A passes 256 samples, what B has in the memory is given up.
- One write port for two parsers: a sample takes 24 cycles to come, so one waits a cycle.
- The copy works date by date, 12 cycles each, and looks before each date: **A first, always.** So A is as fast as today but for one date, 0.12 us. Flow, slots and count go through the
  pipeline with the sample.
- B's copy is stopped, and what waits behind it dropped, as soon as the next packet of B would write over a sample that is still to be copied. With packets of up to 48 dates it never comes to that: A
  needs 5.8 us at most, and the next packet writes 5.9 us after the end of the last. Never a wrong sample, whatever comes.
- The two copies of a sample meet in its place of the output ring. The first fills it, the second writes the same again, or finds that it has been played and is not written: the check of today.
  **Simulated** on the final 0.2.0, both copies through its one receiver, 0 to 700 us apart, single ones missing or damaged, each network out for 16 packets, latency 96 samples, 48 and 96 kHz: every
  sample right, 0 gaps; with both copies of some packets lost 72 and 60 gaps. Two receivers at once: not tested.

**How far apart the copies may be.** Each network alone must be in time: a copy counts if its packet has ended before its first sample is played. With 16 samples and 1 ms that is 667 us after the last sample at 48 kHz, 833
at 96, for the sender and everything on the way (**Simulated**: 700 us at 48 kHz and 1 ms is too late, 400 is not). A network that is later than that gives no redundancy; the page shows its least time to spare.

**Transmission of audio.** One round and one serialiser for both ports, bit by bit at the same instant; only the bytes of `AUD_TX_HEAD_B` differ, byte 8 (A's with `MAC_B_XOR`, made here), and the check
sequence, which each port has for itself. So the times of [interfaces.md](interfaces.md), section 5, hold as they are: a frame of the processor holds the round up the same, whichever port it takes. Each line carries what A carried in 0.2.0, or less.
- A frame of the processor for one port is a pause on the other.
- Bytes 26 to 29 are the same for all flows: they may be kept once. The program writes them for every flow all the same.
- `AUD_TX_B` and `AUD_TX_NOT_A` are read with the size right before a packet, so B is switched on and off without a mark on A.
- The order of writing for B: flow without `AUD_TX_B`, 5 us, header of B, flow with it. A goes on. For the header of A while B plays: the same with `AUD_TX_NOT_A`.

## 4. Firmware: two sides

`net.port`, `net.ip` and `net.mac` say through which port, from which addresses a frame leaves; `net_use(port)` sets them. Whoever handles a received frame runs with those of its port, so **every
answer goes back the way the question came**. There is no routing. `net_use(0)` stands before all periodic work that does not say otherwise.

| State of B | When | What happens there |
|---|---|---|
| 0 no cable | no link, or one of 10 Mbit/s | nothing |
| 1 looking | link, no address, or not yet cleared | ARP and DHCP only |
| 2 in use | link for 3 s, an address, and no frame of ours heard at the other port for 10 s, or never since the link came (what was counted before the link does not matter) | everything |
| 3 in use, other time | as 2, but a leader there has another time than we (section 5) | everything; its audio cannot be played |
| 4 same network | a frame of ours was heard at the other port | everything received is dropped but ARP and DHCP; nothing else is sent, `AUD_SEND_B` = 0 |

A has 0, 1, 2 and 3 in the same sense, and is never silenced.

- **Two cables in one switch**: state 4. A sends a heartbeat every second to 224.0.0.233, which every switch passes on, so B hears it within a second, and goes on hearing it. No loop, since nothing
  is forwarded; no address twice, since B has its own; no two leaders, since B does not speak. When the networks are apart again B comes back by itself after 10 s.
- **Address of B**: `net_dhcp.c` and `net_linklocal.c` as for A, their variables once per port, and 172.31.x.y with mask /16 in place of 169.254. No server: some 11 s after the cable.
- **Reading the queues**: A before B, but after three frames of A in a row one of B that waits.
- `rxphase.c` runs for each port with its own state.

| Event | Then |
|---|---|
| A goes, B in use | **No flow ends, `AUD_CTL` is not touched, the clock keeps its lock.** The address of A is gone; what is sent to groups goes nowhere until A is back |
| A back with the address it had | announced again, groups joined again on A. Flows go on, untouched |
| A back with another one | the same; our flows get the new sender in the header of A (section 3), receive flows go on from B alone until patched again, or by E3 |
| B goes or comes, or has another address | nothing on A changes. Groups joined and headers of B written again |
| A goes while B is not in use, or both go | as in 0.2.0: all of it starts again |
| Restart by a controller | both sides are without a link for 2 s, so everything starts again |
| Change of the sample rate | as in 0.2.0, flows of both sides end |

"Told" is a flag: set when B is in use for the first time after power-up and 3 s have passed since somebody was first heard there, if only the DHCP server, and it stays, so that pulling B changes no record. The second condition is
for a switch that passes nothing on for its first half minute (spanning tree): B is then in use in an empty network that may be that of A. When the port opens it notices that within a second or so; until then it
speaks there, which is the one way left in which it can be heard twice in a network. Only a request that we cannot read clears it (section 6). Only with it do our records speak
of two networks (section 7).

## 5. Clock

There is one time. `src` is the side whose leader we follow, or none: then we are the leader ourselves. *Rank* is that of `ptp1.h`: preferred, stratum and address of the grandmaster; *steps* are bytes 90 and 91 of its
Sync. Every Sync is noted with its side: rank, steps, sender, when, and whether its time is **ours within 1 ms** (from its Follow_Up).

| | Rule |
|---|---|
| Start | follow A; B only if A has no link or no Sync for 1.5 s |
| Change of `src` | (a) its leader silent for 800 ms, and the other side has one with our time; (b) the other side has a better rank, and our time; (c) after 2.9 s of silence also to a leader with another time: to A always, to B only if A has no link. Windows of `follow.c` are cleared, TRACK goes on, nobody mutes in (a) and (b): the difference is taken for that of the ways through the two networks, so our time does not move. **Never back without one of these reasons** |
| Another time on the other side | not followed while `src` lives, not driven out unless a controller has made us preferred, shown as state 3 |
| We become the leader | as in 0.2.0: 2.9 s without a Sync on `src` and no other side by the rules above. Time and speed are kept |
| We lead a side | it is in use, we are locked, and nobody else has been heard there for 2.9 s, counted from when it came into use. As leader ourselves, or **with the time of the leader that we follow on the other side**: his address, stratum and "preferred" in bytes 54 to 59, 67 and 77, steps + 1, his address in 102 to 107 |
| We stop leading a side | at once when a Sync comes there whose (rank, steps, sender) is lower than ours |
| We stop being the leader | as in 0.2.0 when a better one is on A. If it is on B only and A has a link: we just stop on B |
| A Sync whose grandmaster is us | is another box passing our time on: not followed, not counted as heard |
| Against going round in circles | for 10 s after a leader was lost, no Sync with the same grandmaster and more steps than his is believed |
| Preferred | as in 0.2.0, on both sides |

Why it leads a side with the time of the other: if our own cable A is out and we are the leader on B, the boxes on A would otherwise each run on their own crystal, and drift away.

- On B our clock address is that of A (`dev.mac`), the port number 2 in place of 1. Delay_Req and its answer go through the side they belong to.
- Sync and Follow_Up leave side after side, each with its own departure. `POS_RX_LATE` and `POS_TX_EARLY` hold for both.
- `clock_net()` is told of each side; the lock ends only when none is left.

## 6. Flows and groups

**From us** (`txflow.c`), a request with two networks:

- Count 2 at 20, slots at 22, the offsets of the two targets at 24 and 26, the n channels from 28, the offset of the block at 28 + 2n; we put it at 30 + 2n. One network: as today. The target on the side of the request must be the asker's own address, the other one
  must be a unicast address with a port.
- A starts at once, as in 0.2.0. B is asked by ARP once a second until it answers, then its header is written and `AUD_TX_B` set. Admission does not count B.
- The same request again changes nothing on A; a new or other target on B changes B only. The answer has count 2 and result 1 for both networks as soon as A works: 26 bytes.
- **Cannot be read with two networks** but with a right first target at 24: served as one network, "told" is cleared and we announce again, so that nobody asks that way any more. Asked the same again it is served the same again.
- Count 2 is read when B is in use or we are "told": a receiver may know our two networks from before our last start.
- A request over B for a flow that is there keeps it alive. A new one is refused with 0x0321 (extra E1 lets it in).
- **Life.** A sign of life counts from either side. A flow with two targets does not end while our A is away. When the time is up otherwise, both targets are asked by ARP for 3 s: it ends if
  A answers, for then the receiver is there and does not want it, or if nobody does. If only B answers, the cable of the receiver is out: the flow stays.

**To us** (`rx_flow.c`):

- Two targets are asked for if the record of the channel has `nred` of 1 or more and B is in use, or was and is not known to be the network of A: A and B, both to port 14336 + flow. While B is
  away the address in the request is the last one it had, as it is with A. Whether a real sender takes an address that nobody answers for is a **guess**; if not, it is asked for A alone as below.
- While A has a cable and no address yet nothing is searched over B: what is asked for there stays on B alone.
- The table of B in the gateware is written only for a sender with `nred`, unicast and multicast alike: on the other network a stranger may use the same group. A group of such a sender is listened to on both networks whatever is
  plugged in, and is there once in the table: the gateware gives a packet to one flow.
- Refused, or no audio within 3 s: at once the request of 0.2.0 with one network, so that A plays soon. The third try without an answer is one network too. That is forgotten when a flow that has played ends, as when the
  sender starts again, and after silence also when one network brought no audio either: then it was not the second target.
- **From A alone to both** (`try_two()`, `take_over()`): a flow that plays from A alone, whose sender has `nred` and with B in use, is asked for once more with two targets, **as a second flow to another port of ours, beside the
  one that plays**: 10 s after that has begun, 60 s after a refusal, and 60 s after each try that failed. When packets of it come from both networks the outputs go over to it right behind a packet of the old flow, so none is missing,
  and the old one is stopped. The flow that plays is never asked for again itself: our own sender takes that without a gap, but what a genuine unit does with it is **not known**. It needs a free place of the 8 and, for some
  seconds, room at the sender for one flow more. Without either everything stays as it is. **Software**: `test-rx-try`, `test-rx-two`, `test-two-ports`. **Simulated**: outputs that change right behind a packet, at 48 and 96 kHz, whichever flow its sender sends first (`test-audio-rx-two`,
  scenes `handover`). Program and gateware together, or a box: not yet.
- Alive means packets from A **or** B. Whether a sender sends twice (`twice`) is judged from the packets of A, or of B if A brings none. A place is free again when both sides are silent.
- Signs of life go to A while A brings packets. After 1 s without: to B, to the address in `AUD_FROM_B`, whose Ethernet address is asked for when the first packet comes from B; and every 5 s the
  request itself with the same number, to port 4455 there, as real receivers do.
- `settle.c` gets the packets of both sides added, and the damaged ones of A only: a bad cable in B does not keep the outputs shut.

**Groups.** `igmp.c` keeps each place for both sides. Those of others: on B the group in `a.1` of the bundle record if there is one, else the same as on A. Ours: the same group on both. The clock group on both.

## 7. What we tell others

With "told" only; without it every byte is that of 0.2.0.

| Where | What |
|---|---|
| Channel records | `nred=1` before `at2`. Bundle records: unchanged |
| 0x0011 | two interfaces of 28 bytes, 148 bytes in all: count 2 at 32; B from 68 on: mode 0 for an address of its own choice, 1 from a server; at 92 the 24 and the offset 76; at 96 the flags 3; zeros behind |
| 0x3000, outputs that play | first byte: networks expected, 1 or 3; second: networks that bring audio now, 1 A, 2 B, 3 both. Then 9 or 10 as today |
| 0x0013 for port 1, or the order about redundancy | changes nothing; answered with 0x0011 |
| 0x0020 | as today, with the state of A: 6 when we lead there, 9 when we follow there, 7 otherwise. Second port: extra E2 |
| 0x1000, 0x1001 on 8800, 0x2200, 0x3200, heartbeat, board record | unchanged: one network |

No request over B reaches gain or 48 V either. The page on B has the rules of the page on A.

## 8. Page and LEDs

New fields; every old one keeps its place, width and meaning. `rx`, packets, is the sum of both sides. `port` is 0, and 1 only while A is not in use and B is.

| Answer | Field | |
|---|---|---|
| `GET /s` | `nets`, 2 x 1 digit | state of A and B, section 4 |
| | `ways`, 12 x 1 | of each output: 1 audio from A, 2 from B, 3 from both, in the last look at its flow |
| `GET /d` | `ipb` 4 x 3, `reserveb` 3, `lostb` 5, `rxb` 5, `crcb` 3 | of B: address, least time to spare, late, packets kept, wrong check sequences |
| `GET /e` | `ways`, 8 x 1 | where each of our flows goes: 1, 2, 3 |

- `/d` has some 985 bytes of 999: the length in `web.c` gets four places.
- What the page says of B: "no cable", "looking for an address", "in use", "in use, but its clock has another time", "**same network as A: not used**". Beside each output that plays: both, A only, B only. **An output that should be redundant and
  is not must be visible before the show.**
- LED of B: off, or green when in use, short red flashes in states 1 and 3, red in 4. LED of A without a link while B has one: "fault", not "no link", or the controller stops taking gain and 48 V (section 3).

## 9. What is known, and what if it is wrong

Sources and marks: [protocol-notes.md](protocol-notes.md). No capture of two networks exists.

| Taken for true | Sure | If wrong |
|---|---|---|
| Port B sends and receives | Hardware, one port at a time (SoundGrid 1.4.0, same box) | - |
| Both at the same time | not tested | seen in the first hour on the unit, section 10 |
| B has 172.31/16 and its own Ethernet address; two interfaces in 0x0011 | proven for one unit | a controller shows B wrong |
| `nred=1` | key proven, meaning inferred | nobody asks for two: as 0.2.0 |
| Request with two targets | inferred, no capture | from us: refused, asked again with one, 1 s later on A. To us: section 6, one network. **A plays in both cases** |
| Results in the answer, 1 for both | guess | the receiver may complain about B |
| A sender takes a second target that is not there at the moment | guess | refused: A alone, tried again once a minute |
| Signs of life or the request over B keep a real sender sending | guess | a sender that wants them on A stops some seconds after **our** A is out: a gap. The first thing to try with a real redundant unit |
| Real receivers do one of the two over B | guess | covered by ARP, section 6 |
| Clock: address of A and port 2 on B; a leader with steps 1 is followed | inferred from IEEE 1588-2002 | on B others follow nobody or somebody else; on A it concerns only the case that A has lost its leader, where 0.2.0 led with its own rank |
| Same group on B, 239.254 for others | guess | multicast plays from A only |
| Flags 3, bytes 3 in 0x3000 | inferred | a wrong icon |
| mDNS on B like on A | guess | concerns B only |

## 10. Building it

**Files.** GATEWARE: `rtl/`, `ise/`, `sim/tb_*.v`, `sim/rmii.v`, `sim/board.c`, `sim/audio_*.py`, `sim/test_audio_*.py`, `sim/test_queue.py`, `sim/test_top.py`, sections 2 to 5 of interfaces.md, porting.md. FIRMWARE: `fw/`, `base/sd16/fw/`, `tests/`,
the other files of `sim/`, the rest of interfaces.md, protocol-notes.md. The new rows of the page go into `fw/web/aoip.txt`. Nobody: `docs/state.md`, until both are joined. No name in `hal.h` goes away, no port of `soc.v` changes its meaning.

**The bench of the whole system**, so that both can write their half: `tb_top.v` with SYSTEM has a PHY model for each port (address 0 and 1), and `cosim.py` talks to it like this.

| Direction | Line | |
|---|---|---|
| in | `F ...` as today for A, `G ...` the same for B | a frame, played in order on its port |
| in | `C <a> <b>` | cables, 1 in, 0 out, from now on. Out: DV falls at once, in the middle of a frame too, frames for the port are lost, what the unit sends is not written; the link bit falls 0.3 ms later |
| out | `<silence> <ns> <bytes>` as today for A, `B <silence> <ns> <bytes>` for B | what the unit sent |
| out | `r <ns>` as today for A, `s <ns>` for B | start delimiter of a frame played |

At the start both ports of the bench have what 0.2.0 had: A in, B out. So all tests of today run as they are.

**Order.** Each step ends with its tests and all older ones.

| | GATEWARE | FIRMWARE |
|---|---|---|
| 1 | registers of section 2 in `soc.v`, port B received, two queues, filter; frames of the processor on B | `net_use()`, address, ARP, `ping` on B; states of section 4; counting of own frames |
| 2 | audio from both ports | clock |
| 3 | audio to both ports | flows, groups |
| 4 | `test-top`, synthesis, `ise/` | records, page, LEDs |
| 5 | together: `test-system` with two networks | extras in their order |

**On the unit, before anything else is believed**: both cables in two networks, one hour: wrong check sequences of both ports 0, `ping` on both, both states 2.

**Program and RAM**, estimated, not compiled. Full version for 7,000 and 700 bytes free:

| Core | Program | RAM |
|---|---|---|
| `net_use()`, two queues, sending through B | 250 | 24 |
| Address of B: DHCP and own choice | 300 | 72 |
| ARP answers handed on; own frames, states | 200 | 16 |
| Clock, section 5 | 800 | 90 |
| A goes and comes | 120 | 8 |
| Our flows: two targets, ARP, header of B, life | 750 | 72 |
| Receive flows: two targets, back to one, life over B | 550 | 136 |
| IGMP and groups of both kinds | 300 | 72 |
| Records, `nred`, 0x3000 | 230 | 0 |
| Page over B; fields, rows, texts; LEDs; receive phase of B | 500 | 24 |
| **Sum** | **4,000**, up to 4,600 | **514** |

| Extra, in the order of building; **the last one is dropped first** | Program | RAM |
|---|---|---|
| E1 discovery on B: answers, announcements, search while A is away, requests of new flows over B. Without it nobody finds the box while only B is plugged in | 500 | 12 |
| E2 clock record with two ports | 200 | 0 |
| E3 after A is back and a flow has had no audio from A for 10 s: its request once more. Never while A brings audio | 200 | 8 |
| E4 records and heartbeat on B | 120 | 4 |
| **Sum** | **1,020** | **24** |

That leaves at least 1,300 for what the review finds. **If only 4,600 are reached**: no extra. If the core itself does not fit, these go, in this order: the fields of B in `/d` but its address, `a.1` of others, the request every 5 s over B. Never the
states of section 4, the rule against circles, the return to one network, a check, a mute or a test. The one who builds says what went.

**Gateware**: block RAMs 32 of 32, none new.

| Part | Slices, XST | |
|---|---|---|
| Before | 7,280 | trial of the room that is being made now |
| Second receive front with its queue | 415 | synthesised alone |
| Two halves of the queue memory | 40 | estimated |
| Second parser, time check, tables, order of the copy | 340 | estimated; one time check that serves the ports in turns would save about 100 |
| Header of B, second check sequence | 200 | 383 LUTs, synthesised alone |
| Registers, counters, choice of the port | 70 | estimated |
| **Sum** | **8,350**, limit 8,600 | placed about 9 % more: 9,100 of 11,264 |

Timing at 100 MHz: only place and route can tell. If it fails or the slices run out, these go first: Zbb of the processor (210 slices for 136 bytes), the group 239.254, `AUD_LOOK` of B but its count.

**Time of the processor.** No new call over 1 ms. Leading on both sides costs 8 frames a second more, about 1 %. `make test-cost` stays within 5 % of its numbers. With discovery on B (E1) the packets of all units come twice: `PORT_MDNS_B` is only on when E1 is built
and B in use.

## 11. Tests

All of today's pass **unchanged with B unplugged**; `tb_top.v` keeps its check that nothing leaves through B in these. "No sample lost" means: every date of every output is played with its own value, gaps 0, collisions 0, and every sample of ours reaches
a receiver that listens to both networks. Each scene has a control that must fail, both copies lost.

| Test | New scenes | Passes when |
|---|---|---|
| `test-queue` | the whole table on B; own frames of either port; both ports at once, frames ending in the same cycle; B's link comes and goes in the middle of traffic on A; B flooded | A loses no frame through B or the change; clock messages of both sides kept in a flood; own frames never shown, counted only from the other port; time stamps within 135 ns on both |
| `test-audio-rx` | `pull<rate>`: A out for 16 packets, back, B out, back, single losses in turns, never both. Copies 0, 8, 40, 400 and 500 us apart at 48 kHz and 1 ms; 700 us at 96 kHz, and at 48 kHz with 2 ms | no sample lost, at all four rates |
| | `damaged`: every second packet of A and the others of B damaged; a frame cut in the middle | no sample lost; damaged counted per port |
| | `same`: ends of the two copies from 3 cycles apart to the same cycle and 3 the other way | no sample lost |
| | `big`: 8 x 60 samples on A with B beside it; the same on B alone | A as today; B dropped, no wrong sample; all of it when A has no link |
| | `both`: 64 dates and the shortest behind each other on both ports, 8 flows | A right as in `chase` and `burst`; from B never a wrong sample |
| | `strange`: B brings another time, unknown flows, other data | the outputs do not notice |
| `test-audio-tx` | both lines at every table of today; B on and off in the middle; `AUD_TX_NOT_A`; the header of A changed while B plays | same bits at the same instant but for the listed bytes, both check sequences right, whole packets only, time to spare as in interfaces.md |
| `test-top` | frames in and out of B at the pins, time stamps of B; A without a link and B with one | stamps within 40 ns as for A; the original controller still takes gain and 48 V; preamps as today |
| `test-clock` | two networks, up to four boxes and a real leader. Follower: A out, back, B out, back. Leader: the same. A leader on A only, on B only. Two leaders with different times. All cables of A out at the leader for 10 minutes. The leader dies. A box of 0.2.0 on A | the lock is never lost by a single cable, as follower and leader; times of two boxes on either side within 10 us in quiet times; one leader a side within 6 s; **no box follows itself, over any number of others**; other time on B: A does not notice |
| `test-txflow` | two targets; second one wrong, missing, without ARP; repeat; request over B; receiver's A out, ours out, for 10 minutes; receiver gone | A is written exactly as with one target; B never written while it sends; the flow lives or ends as section 6 says |
| `test-rx` | senders with two networks, with one, that refuse two, that answer and send on one only, that forget without signs of life; A out for 10 minutes; B late | audio on A at the latest 1.5 s after a refusal and 3 s without any answer; no flow ends by a single cable; no wrong channel ever |
| `test-control`, `test-netaudio` | records with and without "told"; netaudio reads 0x0011 with two interfaces and `nred` | without it byte for byte as in 0.2.0; pulling B changes nothing |
| `test-requests` | the random datagrams over B too | gain and 48 V untouched |
| `test-web`, `test-udp`, `test-led` | page on both sides; states; 172.31; both cables in one switch | an answer never leaves through the other side; state 4 within 2 s, nothing but ARP and DHCP after it |
| `test-system`, new `test-pull` | a redundant peer and a plain one, audio both ways at 96 kHz, 48 V on: A out, back, B out, back, each while a frame is on the line; then both cables in one network | no sample lost either way; no write to `AUD_CTL` but of bit 2; the message with 48 V unchanged; the plain peer as in 0.2.0 |

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
