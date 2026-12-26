# Protocol notes

Facts that the code relies on, in our own words, each with its source and how sure we are. One section per part.

Sources, short names:
- **capture**: packets of real units, published with Inferno-FPGA, read by us
- **ifpga**: Inferno-FPGA (Apache-2.0), code and notes. Code taken over from it is named in the header of the file
- **netaudio**: netaudio (public domain). It has both ends of the flow requests and a complete receiver
- **statime**: Statime, branch for PTPv1 (Apache-2.0 or MIT)
- **inferno**: Inferno (GPL). A fact only, never its code

## Used by the gateware

- Audio packet: 0x02, seconds, samples in the second, samples channel after channel for each date, 24 bit big-endian (capture).
- UDP checksum 0, DSCP 46, identification 0, TTL 32 (capture, multicast flow).
- Bundles of others go to 239.255.x.y, port 4321 (capture).
- Unicast audio arrives on the port that the receiver named. Real receivers used 14337 (ifpga).
- The sample number of the first sample is a multiple of the packet size less 4 in the capture (39500 = 16 x 2468 + 12), so real units do not
  begin their packets at multiples of 16. Our receiver takes any number, our transmitter uses multiples.
- 400 packets of the capture: one is missing, the second; no other hole (decoded by us). Both are in our tests.

## Discovery, controller requests, transmit flows

### Discovery (mDNS, UDP 5353)

- Records, their keys and port: of two real units (capture). Ours have the same keys; `tests/test_control.py` lists every value that differs.
- PTR lives 4500 s, SRV and address 120 s, and what only we have carries the "replace" bit (ifpga, measured on a real unit). Text: 120 s, where the
  real unit says 4500: it names the multicast flow of a channel, and receivers stayed on a dead group until the text had 120 s (ifpga).
- A channel is answered with its SRV; text and address come along as additional records (ifpga: accepted by real receivers in this form).
- `fpp=a,b` of a channel. The two sources read it differently: inferno as most and least samples a packet, netaudio as least samples
  that the source likes, with an optional third number for the most. The requests seen by ifpga decide for netaudio: with `a` = 8 one unit
  asked for 8, one for 16, the software receiver for 60; with `a` = 16 the first asked for 16 too; with `a` = 4 there were requests for 4. So a
  receiver asks for its own habit, but never less than `a`. **We say `8,8`**: no request below 8 in either reading. The form with two
  equal numbers is known from a real unit (netaudio, `48,48`). A third number was not seen in a capture, so it is left out; whoever asks for
  60 gets 16, which worked with the software receiver (ifpga).
- `nchan`: channels that fit one flow, 8 for us. Real receivers ask for 2 or 4 (ifpga).
- `b.<flow>=<position>` appears only for channels in a multicast flow, and then receivers join the group and ask for no flow (capture,
  ifpga). Ours have it while a controller has put them into one: section "Multicast flows of ours".
- `model=_` and 16 hexadecimal digits: the 8 bytes of the model in the product record (guess from the shape). `channels=0x6000004d`: value of a
  real unit, meaning unknown; an invented one kept Dante Controller from talking to the unit (ifpga).

### Requests on port 4440

- Layouts: ifpga, corrected there against real units, and netaudio, whose strict parsers accept ours (`make test-netaudio`).
- Channel lists are asked for with 0, number of ranges, then first and last channel of each. We read the first one's start only.
- 0x1000: abilities in the first word (see Setup from a controller), channels at 12 and 14, slots a flow at 18 and 20, flows at 22 and 24, network interfaces at 30 (netaudio).
- 0x1100 properties: number of places and of those used, then number and value of each; the longer values begin behind the places; with bit 15 set the value is the offset of a longer one. 0x8301 latency of the outputs, 0x8205 that of
  unicast flows, 0x8306 and 0x8302 the least and the most, 0x8204 multicast, 0x8020 sample rate, 0x8021 clock domain (16 zeros: the default),
  0x0210, 0x0211, 0x0213, 0x0214 and 0x0310 samples a packet: usual, unicast, least, most, received (netaudio). 0x0062, 0x0063, 0x0222 and 0x8060 belong to
  AES67 and are left out; the others are copied from a real unit. The controller builds its choice of latencies from 0x8306 and 0x8302 (ifpga).
- 0x1101 sets properties with a list of the same form; the controller sends 0x8205 and 0x8301 with the same value (ifpga, netaudio).
- 0x2200: a flow is number, 0x11 for unicast by a receiver or 0x02 for multicast by a controller (netaudio, ifpga), rate, bits, one target, slots, offset of the target, channels, offset of
  a block with samples a packet, name and latency. The target begins with 0x0802, port, address (netaudio; ifpga sent 0x8002).
- 0x2204 (labels of flows), 0x2032 (formats): an empty list. An error to 0x2204 kept the controller asking without end (ifpga).
- 0x3300: the UDP ports of receivers, 14336 to 14589 and two more (netaudio). Without it the controller reports different clock
  domains (inferno, ifpga). 0x2320 and 0x4100 get 0x0030 (ifpga).

### Port 8800

- 0x1001 gives identity, address and port 8700 (ifpga, netaudio). Controllers also subscribe to records there (0x3010, netaudio); ifpga keeps
  silent on it and works with Dante Controller, so do we.

### Records from port 8700

- The controller builds its list from the repeated records, not from mDNS (ifpga). Real units send one about every 2 s (ifpga); we send
  one of eight every 250 ms, so each comes every 2 s.
- Head of 32 bytes: 0xffff, or 0xfffe for the heartbeat; length, number, process, identity, a fixed text, 0x07 and a version, type, 4 bytes.
  Heartbeats are numbered by themselves (capture).
- A record is asked for by unicast to port 8700, with type 0x61 for 0x60, 0xc1 for 0xc0, 0x13 for 0x11, 0x21 for 0x20, 0x81, 0x83, 0x85 for 0x80, 0x82, 0x84,
  0x1008 for 0x1009; the answer goes to the group (inferno, netaudio, ifpga). No source has a request by multicast. 0x63 identifies the unit (netaudio).
- 0x20 clock: 3 right or 2 not; control loop 1 stopped, 2 working, 3 locked; stratum of the leader; deviation in parts in 10^9; we, parent and grandmaster;
  port 4 listens, 6 leads, 9 follows; bit 2 of the word at 54 "can only follow"; muted because of the clock (netaudio, ifpga).
- 0xc0 product, offsets in its content: maker, product and serial number as 8 bytes each at 0, 8 and 16; version of the maker's software at
  24 and of his firmware at 28, each major, minor and patch in 16 bits; maker at 0x2c and name of the product at 0xac, 128 bytes each;
  version of the product at 0x12c; behind it, in records of version 0x0712 and later, the same as a text, which a reader shows in its place
  when there is one (netaudio). ifpga wrote the version elsewhere and saw an empty column. Ours: everything from `fw/version.h`, the
  serial number is our Ethernet address with FF FE in its middle, the text is version, date and commit of the build. What Dante
  Controller shows of the text was not seen.
- 0x60 board: versions of the network part at 0, 4 and 40 with a fourth number each further on, model as 8 bytes at 12 and as a name of 128
  at 0x38 (netaudio). The versions are those that ifpga copied from a real unit: they say what the network part speaks. `router_vers` of
  discovery is the version of a protocol (netaudio names it so), not of this software, so the two need not be equal and stay as real
  units have them. Our own version is in the product record only.
- 0x11 network: speed of the link in Mb/s at 6, then Ethernet address, address, mask, router (ifpga). We say 100: the gateware speaks at
  no other speed, so no record leaves on another one.
- Heartbeat: 0x8001 deviation, 0x8000 traffic of the network ports, 0x8002 peaks, 0x8003 delay and 0x8004 late packets of the receive flows
  (capture, netaudio, ifpga). Peaks: half dB below full scale, 0 is a clip, 253 nothing (netaudio; the real unit without a signal sends 253).
  So zeros for "not measured" would show clips.
- 0x8003 and 0x8004 with audio, from the heartbeat of a virtual sound card with 16 receive flows, five of them playing at 96 kHz (capture). 0x8003: number of flows, 0x18, rate, then 4 bytes a flow: 89, 91, 95, 97
  and 100, and 0 for the others. The largest delay since the record before, 0.93 to 1.05 ms there. That it is in samples at the rate beside it is **proven** by our own unit: we sent up to 65 at 96 kHz, and Dante Controller showed a peak of 677 us (0.3.1 on the box). "Largest" and "since" are **inferred**.
  0x8004: number of flows, 0x14, then 4 bytes a flow, all 0 there: late packets **in total**, not since the record before (netaudio, whose sample of a real unit has 65 and no more of them in 201 records). netaudio
  reads the first bytes of both as number of flows and number of the first one, 16 bits each, then the offset of the values. We send both so, since version 0.3.1.
- 0x8000: number of ports at 16 of the record, 16 bytes for each: bytes a second out, bytes a second in, errors out, errors in (netaudio; its samples of real units with audio have 547,206 and 627,966, and one with two
  ports has two entries). ifpga read the same two numbers as offset and way of the clock in ns, and thought that the lamp for the clock hangs on them; versions 0.1.0 to 0.3.0 followed it. The capture has 4,112 and 1,290 in every
  record of a unit without audio, and no offset of a clock stands still. That Dante Controller shows its columns "Utilization" and "Errors" from this is **inferred**: with 0.3.0, one entry of small numbers, it showed "0 Kbps, Errors 0"
  for the primary network and "N/A" for the secondary.
- 0x0102 "outputs have changed": what a controller does with it was not seen. Behind the head of 32 bytes, whose last four are the first word of
  the record, stand the number of bytes that follow and a bit for each output (netaudio: type and shape; the meaning of the bits is a guess).
  Version 0.1.0 had four zeros too many before them.

### Flows, port 4455

- Start (0x0100): offsets of name (10) and target (24), rate (12), bits (16), number of networks (20), slots (22), channels from 26, then the offset of a
  block with the samples a packet at its byte 4 (netaudio; ifpga finds them at the same place in requests of real units).
- Answer: number of the flow from 1, 4 bytes chosen by us, number of networks, result of each, 0. The first 6 bytes are the handle for stop (0x0101, handle
  only) and for other channels in the same slots (0x0102, handle, slots, channels) (netaudio). ifpga answered with the handle alone, and real units
  took it.
- Real receivers repeat the start every 5 to 38 s (ifpga), so a repeated one changes nothing. Whether they send signs of life to the source
  port of the audio like netaudio and inferno do (every 250 ms) was not seen. A flow that had some ends 4 s after the last, as in
  inferno. A flow without any ends 2 minutes after its last request (our own rule): three repeats may be lost, and it is less than the
  5 minutes after which most switches forget where an address was and send unicast audio to every port.
- Results: 0x0102 no such flow, 0x0103 old handle, 0x0312 other number of slots, 0x0321 target not possible (netaudio); 0x0315 no more flows,
  0x0301 format not possible (ifpga). netaudio uses 0x0301 for "no channel" and 0x03f0 for the other two; not settled.

### Multicast flows of ours

**No capture of Dante Controller making one exists.** 0x2201 and 0x2202 as netaudio builds them and ifpga reads them; accepted by the controller there (ifpga, inferred).

| Code | Content | Answer |
|---|---|---|
| 0x2201 make | places (10), used (11), offset R of each record. R: number, chosen by the controller; 2; rate 32 and sample size 32, 0 = ours; targets 16, 0 = the unit chooses the group; channels 16; the inputs; offset of a block of 20 bytes, which we pass over | made 16, 0, their numbers |
| 0x2202 end | how many 16, 0, their numbers | done, no content, also for one that is not there: a refusal is asked again without end (ifpga). A number 0 is skipped, as ifpga does |

- Refused: 0x0301 for what cannot be, 0x0315 for a number in use or no room. Which text the controller shows: guess. It probably counts the numbers down from the flows of 0x1000:
  the real A16R has flow 32 of 32 (inferred).
- Record in discovery, as the real unit has it (`tests/captures/netaudio_bund.txt`): `<number>@<unit>._netaudio-bund._udp.local`, SRV port 4321, text `id`, `nchan`, `fpp=16`, `rate`,
  `a.0=239.255.x.y`, `p.0=4321`; the channels get `b.<number>=<position>` (`netaudio_chan_A16R.txt`). Avahi and our own receiver read ours.
- Packet: 32 hops, priority 46, not to be cut, no UDP checksum, port 4321 (capture `dante_audio_multicast.pcap`).
- Record 0x0104 after a flow has begun or ended: number from netaudio, no content: guess.
- That a unicast receiver goes over to the multicast flow by itself, and back when it ends: manual of Dante Controller, not seen (inferred).
- Real units may guard their group with a name `<address>.in-addr.local` (inferno: a fact only); not seen in a capture, left out.

## Outputs: subscriptions and receive flows

### Orders and questions of a controller, port 4440

- 0x3010 subscribes: places (10) and entries (11), then for each entry output, offset of the channel name, offset of the unit name. The texts
  lie behind the places, 20 bytes each: with two places from byte 52 on (ifpga, taken from Dante Controller; netaudio). Both offsets 0, or an empty
  name: the subscription ends (netaudio; ifpga). 0x3014 ends one too: entries (10), then 0 and output (netaudio). Both are answered without content.
- 0x3000 lists the outputs, 20 bytes each: number, abilities (0x0400: cannot be renamed; ours 0; DVS says 0x0006, meaning unknown), offsets of the format, of the channel and unit
  subscribed to and of the own name, state in 4 bytes, 4 zeros (netaudio, ifpga). A list of 8-byte items made Dante Controller crash (ifpga).
- State: 0 none, 1 not found, 8 being set up, 0x01010009 plays from unicast, 0x0101000a from multicast, 0x0f no connection, 0x10 format, 0x12 no
  flow free here, 0x14 none free there, 0x15 the sender failed. The two bytes in front are bits for the network ports: expected, and audio is
  there (netaudio).
- 0x3200 lists the receive flows: its layout is below.

### Search

- Question for TXT and SRV of `<channel>@<unit>._netaudio-chan._udp.local`. SRV gives the port for requests, 4455 as a rule.
- `b.<bundle>=<position>` in the record: the channel is in a multicast flow. Its record `<bundle>@unit._netaudio-bund._udp.local` has the group in
  `a.0`, the port in `p.0`; the sender is not asked for anything (capture, ifpga). Whether a real sender lists a channel that is in
  two multicast flows with two such entries was not seen; if one does, we take the first that we can read, name and position together
  (our own rule).
- `fpp=a,b`: netaudio takes `a` for the least number of samples a packet, ifpga for the greatest. What real receivers did fits netaudio: with
  `8,2` one asked for 8, one for 16, the software receiver for 60; with 16 as first number the first one went to 16 (ifpga). We ask for 16, or
  `a` if that is more, and every second time for `a` exactly, which is right in both readings. An answer that comes before we have asked counts as the first time.

### Requests to the sender, port 4455

- Layouts as above under "Flows, port 4455". `0x1102` as version, also for senders that offer 0x1200 (netaudio). Any result with bit 15 set means
  done with a remark.
- 4 slots, unused ones 0, as one real receiver does (ifpga); more than 4 channels take another flow. A sender with a smaller `nchan` gets that.
- Other channels for a running flow: 0x0102 keeps the audio of the others without a gap (netaudio). ifpga refuses it: then all channels of
  this sender get a new flow, with a gap.
- The receiver keeps a flow with a datagram `KEEPALIVE` and a zero, 10 bytes, sent every 250 ms from its audio port back to the port that the
  audio comes from (netaudio).
- A sender that was asked twice may have made two flows to the same port. Seen by the number of samples that come, with the size of the packets that
  come and not the one asked for (a sender may send smaller ones, as we do above 48 kHz), or known because we repeated the
  request: such a flow is never changed, but ended and made again (our own rule).
- After such changes a record of type 0x0102 tells controllers to read the outputs again (netaudio: type only).

## Clock

- Sync: 124 bytes, every 250 ms, two-step, flags 0x0c (boundary clock, two-step). Follow_Up: 52 bytes, 90 us later, the same number in its
  header and at byte 42 (capture). `tests/test_ptp1.c` compares ours with both, byte by byte: only the two stratum fields differ.
- The real leader says stratum 0x99, variance 0x7060, not preferred, steps removed 0, clock identifier `DFLT`; the port of the clock that leads and
  of its parent is 0, while the port of the sender is 1 (capture). Its time counted from its start, 699 s there: a small time is normal.
- In a record of the clock state other units show 0x9b, and a software unit that never leads 0xff, in what looks like the same field (ifpga;
  that this is the stratum is our guess). So 254 is worse than every unit seen, and still allowed to lead.
- Sync and Follow_Up leave from ports of the unit's own choice, 49155 and 49156, only the target port is 319 or 320 (capture). Priority CS7
  for Sync, 46 for Follow_Up (capture); ours is CS7 for both. Ours leave from 319 and 320, as those of ifpga.
- Delay_Resp, 60 bytes, to the group: byte 49 is 1, then address, port and number of the asker, bytes 50 to 59 (statime). No capture of a real one.
- Order of the election: preferred, stratum, then the lower address of the clock that leads (statime; IEEE 1588-2002). We do not compare
  identifier and variance, which come between stratum and address: only two units with the worst stratum would get that far.
- Not known: whether Dante Controller and Virtual Soundcard accept a leader with stratum 254; what a real unit does with one.

## Groups

- IGMP version 2 with the option "router alert", TTL 1, priority CS6 (RFC 2236; ifpga does the same).

## Read from Dante Virtual Soundcard and Dante Controller, 2026-12-24

First answers of a genuine unit that we have for these requests: DVS on the owner's Mac, asked with version 0x2809. Controller: 4.18.1.1.

- 0x2200 with one flow (90 bytes): 2 places, 1 used, record at 16, address (0x0802, port, IPv4) at 44, state block at 52. **Every 32-bit object is on a multiple of 4.**
  Flow number 1. (genuine, decoded by us)
- DVS answers 0x2200, 0x3000 and 0x3200 as version **0x2801**, 0x1000 and 0x3300 as 0x2809. Real units answer 0x2204 as 0x2801 too (ifpga). (genuine)
- 0x3000: the flags of an output are 0x0006; ours have 0x0400, "cannot be renamed" (netaudio). First word of 0x1000: 0x1ff9; ours 0. (genuine)
- 0x3200 without a flow: 2 places, 0 used, both offsets 0. **With a flow: still not seen from a genuine unit.** (genuine)
- Our own answer to 0x3200, version 0.1.0: record at 28, address at **58**, state block at **74**, neither a multiple of 4; flow number 8. The controller asks again 0.14 ms after
  each answer, always from flow 1, about 540 to 660 times a second, whatever the bitmaps say, and logs "UpdateRxFlows" as failed. (capture `2026-12-24-flow-list-asked-without-end`)
- DVS as a sender: packets of 32 samples at 48 kHz whose first sample is 0.28 to 0.58 ms old, so the last ones are dated ahead; it says `latency_ns=10000000`. (captures, times
  reconstructed: inferred)

### 0x3200, the layout from version 0.2.0 on

R = start of a record, multiple of 4; `n` slots; `w` = 16-bit words of a bitmap, 1 for 12 outputs. Offsets count from the first byte of the packet.

| At | What |
|---|---|
| 10, 11 | places (8), used |
| 12 | offset of each record, 0 for an unused place |
| R | number 16, kind 1 16, rate 32, bits 32, network ports 1 16, `n` 16, `w` 16 |
| R + 18 | offset A of the address; `n` offsets of the bitmaps; offset S of the state |
| A, multiple of 4 | 0x0802, port 16, IPv4 |
| behind it | `n` bitmaps, bit 0 = output 1 |
| S, multiple of 4 | status 16: 9 unicast, 10 multicast, 8 being set up; 1 if audio is there 16; 0x0800, 0; latency in ns 32; 0 32 |

Example, flow 1, 4 slots, outputs 1 to 4, 48 kHz, 2 ms, 92 bytes, request number 0x7487:

    2801005c7487320000010801001c0000000000000000000000000000000100010000bb8000000018000100040001003c004400460048004a004c0000
    08023800a9fefc9600010002000400080009000108000000001e848000000000

Sources: netaudio (reads and writes this record; aligns address and state to 4), inferno the same (a fact only); alignment, first flow number and version agree with the genuine 0x2200.
That the alignment is what the controller misses is **inferred**: netaudio's reader does not check it, so our test with it could not see the fault. If the question
still comes without end: ask DVS for its 0x3200 while it receives from the box, before anything else is guessed.

## Addresses

- Before the address of the OUT switch is taken it is asked for with 0.0.0.0 as the sender (ARP probe, RFC 5227): three times, a second apart, then two seconds of
  waiting. An ARP frame with it as the sender, or such a question of another unit, means that it is not ours. The random waits of the RFC are left out.
- A DHCP request names the options 1 and 3 (option 55), or some servers leave mask and router out (seen with a MikroTik server, version 0.1.0).

## Setup from a controller

**No capture of Dante Controller changing a setting exists.** Layouts are those that netaudio builds and reads, unless noted; "guess" means that nobody has written it down. Any version in
the head is taken. A set is told from a question by length and content, never by the type alone.

### Port 4440. The text of a request begins at 10

| Code | Content | Answer | Then |
|---|---|---|---|
| 0x1001 name of the unit | text with its zero at 10; none: the default | done, no content | goodbye, new names; record 0x0120 (guess) |
| 0x2013 labels of inputs | places (10), used (11), each 0, channel, offset of the text; offset 0, no text, or an offset right behind the request: the default | done, 0x0000 | record 0x0103 |
| 0x3001 labels of outputs | places, used, each channel, offset | done, no content | record 0x0102 with the bits |
| 0x3401 one output label, version 0x2809 | 0x0600 at 16, 0x0101 at 18, channel at 20, 3 at 22, offset at 24, text at 26 | as 0x3001 (guess) | the same |
| 0x1101 properties | places, used, each number and value; 0x8301 or 0x8205 is the offset of the latency in ns. 0x0211 and 0x0310 may stand beside it (netaudio), they are passed over | the content again (ifpga, seen to work with the controller) | record 0x0106 (guess) |

- What offers them: bit 0x0010 in the first word of 0x1000 the labels of inputs; flag 0x0400 cleared in 0x3000 those of outputs (netaudio, inferno). ifpga has 0x0030 there and was renamed from the
  controller, so no further bit is needed for the unit (ifpga README, inferred). **Ours: 0x0030.** 0x0020 offers multicast flows (ifpga: with it Dante Controller sends 0x2201; the real units seen all have it), 0x1000 would offer other requests for them (0x2601).
- 0x2000 lists the fixed names of the inputs, 0x2010 the given ones; discovery has both, so a subscription by the fixed name survives (inferno: a fact only). Ours the same.
- What we refuse gets result 0x0022, as an unknown request: which one real units give is not known (guess).
- 0x8112 as result: there are more items, ask again from the next one (netaudio reads it so for 0x2000, 0x3000 and 0x3200).

### Port 8700. Offsets from the first byte; every answer is the record, to the group

| Type | Set | Record |
|---|---|---|
| 0x0013 address | 68 bytes, network port at 40, 0 or 1, at 42 **2 fixed, 0 automatic**; address 44, mask 48, name server 52, router 56. The same type with 40 bytes is the question, or the order about redundancy: changes nothing | 0x0011: at 40 **1 automatic, 3 fixed**; address 48, mask 52, name server 56, router 60; at 72 what waits for a restart: always 0, ours is in force at once |
| 0x0081 rate | 40 bytes, 32-bit 1 at 32, rate at 36; 0 at 32 is the question | 0x0080: at 32 0x0018, count at 34, rate at 36, rate wanted at 40, mode at 44: 0 fixed, 1 and 2 can be changed; rates from 48 on. Ours: wanted = current, mode 2 (inferno has the same record with 2 and all four rates; that 2 means "at once" is our reading) |
| 0x0083 encoding | none: 24 bits only | 0x0082, wanted 24, mode 0 |
| 0x0021 clock | at least 40 bytes, bit 1 of the 16 bits at 32: the byte at 36 is "preferred" | 0x0020: byte 38 preferred; the 16 bits at 76 must have neither 0x0020 (only follows) nor 0x0100, or the choice is not offered: 0x0214 instead of 0x0234 |
| 0x0090 restart | 36 bytes, 1 at 32, at 34 0 restart, 1 factory settings | none; the unit goes and comes back |
| 0x0077 clear | 36 bytes, 32 bits at 32: 0 question, 1 all, 2 all but the address | 0x0078, 40 bytes: 0 at 28, 3 at 32 (both are possible), what was done at 36 |
| 0x0063 identify | as before | none |

- What the board record offers, 32 bits at 52: 0x01 identify, 0x08 rate, 0x10 encoding, 0x1000 has a maker, 0x4000 fixed address (netaudio). 0x02 and 0x40 stand for restart and factory settings:
  **guess**, by elimination from 0xdb of a real unit, whose four abilities inferno names without their bits. **Ours: 0x0000504b.**
- Records that say what changed: 0x0101 inputs, 0x0102 outputs, 0x0103 labels of inputs, 0x0106 properties, 0x0120 the unit (numbers: netaudio). Only the content of 0x0102 is known, 0x0106 is said
  to have one 32-bit word of unknown meaning: it is the last word of the head, 0 in ours, so the packet ends there, 32 bytes. The others the same: guess.
- Preferred in our Sync: byte 77, which our own reader of the messages uses already (IEEE 1588-2002, statime). It goes before stratum and address in the election.

### Rates

- `rate=` in every channel record, the 32-bit rate in 0x1100 (0x8020), in the format of 0x2000 and 0x3000, in 0x2200, 0x3200, in the requests for flows at 12 and in the heartbeat 0x8003 (netaudio, inferno).
- The sample number in an audio packet runs from 0 to rate - 1 within its second (inferno, netaudio). Not seen in a capture at any rate but 48 kHz.
- What real units ask for above 48 kHz (samples a packet, channels a flow, `fpp`) is in no source.

## Two networks

What the design of 0.3.0 rests on ([redundancy.md](redundancy.md)). **No capture of a genuine redundant unit on both networks exists**, and no source has both ends of a flow with two targets: inferno has none, netaudio's own
sender refuses a request with more than one network. "Fixture" is the state of one real unit in netaudio's tests, with its second port unplugged.

| Fact | Source | Sure |
|---|---|---|
| "Redundant": the same audio on both ports; "switched": the second port is a switch port | manual of Dante Controller | proven |
| The second port has its own Ethernet address, the first one + 1; netaudio refuses a record with two equal ones. Without a server its address is 172.31.x.y, mask /16 | fixture, documents of Audinate | proven for one unit |
| DHCP on the second port | the fixture has mode 0 there, which netaudio reads as "automatic"; no document at hand is clear | inferred |
| `nred=<n>` in the channel record: n further networks | key in netaudio's reader, which adds 1 to it | key proven, meaning inferred. The real units of our captures do not have it |
| Request 0x0100: networks at 20, slots at 22, an offset for each target from 24, then the channels, the offset of the block, the block. Answer: networks at 16, a result for each from 18, an offset, 0 | netaudio, which reads the count but takes only 1; for 1 it agrees with ours and with real receivers (ifpga) | inferred |
| Stop and change of a flow have no word about networks | netaudio | inferred |
| 0x2200: targets at 12 of a record, an offset for each from 16, then the channels. 0x3200: the same count and offsets, one bit for each network at 2 of the state block | netaudio's readers | inferred, not used |
| 0x3000: the two bytes before the state are bits for the networks, expected and there: 0x0303 both, 0x0301 the first alone | netaudio | bytes proven for one network, 3 inferred |
| 0x0011: number of interfaces at 32, from 40 on 28 bytes for each; the last 4 bytes of the last one are 24 and an offset (+ 24) to what waits for a restart; between the two the flags, 1 redundant now, 2 redundant set | netaudio; two interfaces in the fixture | layout proven for one unit, flags inferred |
| 0x0013: network port 0 or 1 at 40; the order about redundancy has 40 bytes, 1 redundant, 0 switched. 0x2000 in the board record offers the choice | netaudio | port 1 used by us since 0.3.1, inferred; the choice is not offered |
| 0x0020: a record for each port of the clock, number 1 and 2, interface 2 and 3, one clock address for both; state 6 leads, 9 follows, 7 passive, 3 off; flag 2 no link | fixture | proven for one unit, which led |
| The clock runs on both networks; mostly one unit leads both, else one passes the time of the first on to the second. A follower goes on with the other network when one fails | manual of Dante Controller | proven, without the messages |
| How a unit passes time on: grandmaster in bytes 54 to 59, 67 and 77 of the Sync, steps in 90 and 91, whom it follows in 102 to 107 | IEEE 1588-2002, statime; steps 0 and these places in our capture of a leader | places proven, use inferred |
| Address and port of the clock on the second network, mDNS there, where signs of life go when the first network is out | nothing | guess |
| Multicast on the second network: 239.254.x.y, or the same 239.255.x.y | two port lists of Audinate that contradict each other | guess. The keys `a.0` and `p.0` of a bundle look as if `a.1` and `p.1` could follow |

What our program sends and takes there, after these facts: [interfaces.md](interfaces.md), section 6, "Two networks". netaudio reads our record of the interfaces as "redundant now and set", with the
second one automatic at 172.31.x.y, our clock with two ports, and `nred=1` as two interfaces (`make test-netaudio`, **Software**). Dante Controller shows the unit as "Redundant", primary and secondary with
their addresses (0.3.0 on the box; the speed of the secondary was "?" there, mended in 0.3.1).

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
