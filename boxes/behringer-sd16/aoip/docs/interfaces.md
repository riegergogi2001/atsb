# Interfaces of the SD16 Dante-compatible firmware

Binding for everybody who writes a part. Written before the parts and kept up with them. What was tested and how is in
[state.md](state.md); a sentence here is **Not tested** unless one of the two says otherwise. An experiment.

One clock, one processor program. 44.1, 48, 88.2 and 96 kHz, 24 bit. 16 inputs are sent, 12 outputs receive; of an SD8 (`fw/box.h`) 8 and 8,
which leaves the gateware as it is but for the length of the preamp chain and the balls of the digital outputs. The gateware has two Ethernet ports for two networks
(sections 2 to 5; what was asked of it: [redundancy.md](redundancy.md)); a program that knows only port A uses it as one with a single port.

**Sections 1 to 8 describe version 0.3.1**, which is 0.3.0 with the delay of each receive flow (`AUD_LOOK_DELAY`), gateware and program, which has been in a box, as have 0.3.0 and 0.2.0. 0.2.0 is the same but for the second network and the smaller program; what of it was seen there: state.md.
[Section 9](#9-version-020-the-contract) keeps what was decided for 0.2.0 and the limits.

## 1. Who does what

| Part | Files | Owner |
|---|---|---|
| Gateware: filter, time stamps, audio both ways, memories | `rtl/`, `sim/`, `ise/`, `fw/hal.h`, sections 3 to 5 of this file | gateware |
| What each of the two networks is good for, and what begins again when one comes or goes | `fw/side.*`, `fw/restart.*`, `net_use()` | clockweb |
| We are seen and asked: mDNS answers, controller requests, repeated records, transmit flows | `fw/mdns.*`, `fw/arc.*`, `fw/info.*`, `fw/txflow.*` | txctl |
| What a controller sets: names, latency, rate, address, preferred leader, restart, back to the defaults | `fw/arc_set.c`, `fw/info_set.c`, `fw/names.*`, `fw/address.*`, `fw/rate.*` | settings |
| Our outputs: subscriptions, search, flow requests, their part of the controller requests | `fw/rx.*`, `fw/rx_*.c/.h` | rxctl |
| Clock leader and follower, UDP, IGMP, main loop, web page, gain, 48 V, LEDs | `fw/clock.*`, `fw/ptp1.*`, `fw/follow.*`, `fw/lead.*`, `fw/udp.*`, `fw/igmp.*`, `fw/main.c`, `fw/preamp.c`, `fw/led.*`, `fw/web*`, `fw/version.h`, `fw/sg.h`, `fw/events.h`, `fw/shadow.h`, `fw/link.ld`, `fw/Makefile`, `fw/order_functions.py` | clockweb |
| The whole: what the firmware calls itself, the simulation of gateware and firmware together | `fw/version.h`, `fw/stamp.sh`, `sim/system.mk.txt`, `sim/test_system.py`, `sim/test_pull.py`, `sim/cosim.py`, `sim/peers.py`, `sim/peers_two.py`, `sim/cost.mk.txt`, `sim/cost.c`, `sim/tb_cost.v`, `tests/same.mk.txt`, `tests/same/`, `tests/version.*`, `tests/test_version.py`, `README.md`, `docs/state.md` | integration |
| Shared and finished: identity, packet builder and its rows of steps, DNS names, fake platform for tests | `fw/device.*`, `fw/msg.*`, `fw/stencil.*`, `fw/dns.*`, `tests/platform.*`, `tests/packet.mk.txt`, `Makefile` | nobody changes them without telling all; a bug is fixed there, never worked around |

Each owner adds `tests/<part>.mk.txt` (or `sim/<part>.mk.txt`), nobody edits the common Makefile.
Each owner writes protocol facts and their source into an own section of [protocol-notes.md](protocol-notes.md).

## 2. Memory plan

XC3S1400A: 32 block RAMs of 2 KB plus 256 bytes of parity each.

| Use | Shape | Blocks | SoundGrid image |
|---|---|---|---|
| Program, the web page in its parity bits | 4 x 2,048 x 36, 1,024 x 36 and 512 x 36 = 38,912 bytes, page 4,864 bytes | 19 | 14 |
| Processor RAM, 7 KB; its last KB is the transmit frame of the processor, read by the transmitter through the second port | 2,048 x 32, by byte | 4 | 4 |
| Receive queues of both ports: all of it port A, or one block each (`rx_memory.v`) | 2 x 512 x 32 | 2 | 2 |
| Transmit frame of the processor | in the processor RAM | 0 | 1 |
| Output ring, outputs 1 to 8 x 256 dates | 2,048 x 27: sample 24, date bits 9:8, filled 1 | 3 | 4 |
| Output ring, outputs 9 to 12, a memory of its own: XST makes 7 blocks of one with 3,072 words | 1,024 x 27 | 2 | in the one above |
| Received audio packets of both ports, until the CRC of each is checked (`packet_memory.v`) | 512 x 24, one sample a word | 1 | 1 |
| Input ring: 16 inputs x 32 dates, bits 23:0; settings of the transmit flows, bits 31:24 | 512 x 32 | 1 | 4 |
| **Sum** | | **32** | 30 |

- The program may have 38,912 bytes: four memories of 8 KB, one of 4 KB and one of 2 KB, which is the block that the frame to send had.
  Beside them lie 4,864 bytes of the page (`PAGE_BESIDE`, 1,216 words, in `fw/shadow.h`); `pack_page.py` puts the rest of it into the
  program. There is one size only.
- 32 of 32, counted and synthesised (XST 14.7): nothing is left. A whole fifth memory of 8 KB would need 34.
- The frame to send is the last KB of the processor RAM (`TX_FRAME`, 0x00011C00). The longest frames are 842 bytes (UDP: 42 + `PKT_MAX`),
  590 (echo), 570 (a segment of the page), 342 (DHCP); `net_send()` checks the length of every one. A frame that leaves cannot be
  changed: the gateware drops writes to that KB while `R_TX` reads 1, and the transmitter cannot reach the rest of the RAM
  (`rtl/soc.v`; `make test-top` writes into a leaving frame).
- Files: `fw.hex` to `fw3.hex` with 2,048 lines each, `fw4.hex` with 1,024, `fw5.hex` with 512; 9 hexadecimal digits a line, page first, as
  `bin2hex.py --beside` writes them. Program addresses 0x0000 to 0x97FF; the page is read at 0x80040000 + 4 x half byte. Above either: undefined.
- The program is in LUT RAM nowhere. Settings of the receive flows and of the outputs are. Headers, slots and sizes of the transmit flows
  are in bits that the samples of the input ring leave free (`input_ring.v`), which saves about 300 slices. The times
  of our packets, 4 x 49 bits, are in LUT RAM (`audio_tx.v`), and so are the header bytes that differ on port B (`tx_head_b.v`).
- The processor has the codes of **Zcb** that become instructions of RV32I (`ZCB` = 1 in `soc.v`; 0 in the sd16 target, whose expander then does
  what it did before), and the program is built for `rv32ic_zcb_zcmp_zmmul`: GCC 14 or newer. Small variables lie last in the RAM, within reach of gp (`fw/link.ld`).
- The area group for the 14 program blocks at the end of `base/sd16/constraints/sd16.ucf` does not fit: the build must leave these lines out.

Linked, GCC 16.2, `make fw`:

| | Version 0.1.0 | Version 0.2.0 | The same functions in less room | **Version 0.3.1** | Limit |
|---|---|---|---|---|---|
| Program, with what of the page is not beside it | 31,264 | 36,380 | 30,968 | **38,615** | 38,912; 36,864 in 0.2.0 |
| RAM, data | 3,288 | 4,692 | 4,188 | **5,328** | 5,888, with 1,280 bytes of stack beside it; 6,144 and 2,048 in 0.2.0 |
| Stack at the deepest | 752 seen | 800 seen | 848, worked out | **992**, worked out and seen | 1,280 |
| Page, packed | 5,071 | 5,366 | 5,296 | **5,486** | none of its own: it ends in the program |

- **Every frame is built where the transmitter reads it**: `net.buf` and `udp_data()` lie in `TX_FRAME`. So a frame costs no second buffer and no copy; only the data of an echo is copied, out
  of the receive queue. Rule 1 of section 6 carries it: once a call has sent, nothing may be written there until the next turn. The simulations of the whole system count such writes and fail
  on the first (`check_end()` in `sim/system_checks.py`).
- **The stack is worked out, not measured**: `fw/check_stack.py` follows every branch and call of the finished program, and the build fails when more than `STACK_BYTES` of `fw/Makefile` can be
  in use. That needs a program without interrupts, recursion and calls through pointers; one of these stops the build too (`make test-stack`).

How the program is kept small, for whoever writes more of it ([state.md](state.md) has what each point brought):
- **A packet is a row of steps** (`fw/stencil.h`): fixed bytes, zeros, and the numbers and addresses that are its arguments. Only lists are loops of `msg_put()`. The headers of every frame,
  ARP, DHCP, TCP and the clock messages are such rows too.
- **There is one packet builder**, `msg` (`fw/msg.h`), as there is one place for a frame. Whoever calls something that builds a packet while his own is not finished begins it again, as `start()` in
  `fw/txflow.c` does. `net_ip_head()` and `arp_ask()` build with it too.
- **A constant or text that the code names lies in the first 2 KB** (`.near` in `fw/link.ld`) as long as it has 256 bytes at most; larger tables are for what is reached through one name.
- **Functions lie near their callers**: the program is linked twice, and `fw/order_functions.py` makes the order from the first link. A call within 2 KB has 2 bytes, else 4.
- **The state that is looked at most has 32 bits a field**, also where 8 would do (`fw/follow.h`, `fw/rx_parts.h`): words within 128 bytes of the start of a struct have short codes, bytes have not.
- **`ONE_COPY`** (`fw/shadow.h`) keeps a function on its own where the compiler would put it into its caller. Measured, not guessed: most are better left to the compiler.
- `make test-same OLD=<commit>` runs the program of an earlier commit and the one of now side by side: for a change that is to change nothing.

The processor is the one of the sd16 target, RV32IC, with the extensions that `rtl/soc.v` switches on by its parameters. With all of them 0 it is that of the SoundGrid firmware,
cycle for cycle.
- Zcb: more compressed loads and stores. Zcmp: `cm.push` and `cm.pop` save and restore registers in one code, in place of the routines of
  `-msave-restore`. Zmmul: multiplication in 34 cycles, made of adders: a multiplier block of the FPGA shares input wires with a block RAM, all 32 are in
  use, and whether more multipliers can be placed beside them was not shown.
- `fw/Makefile` takes `-march` from `rtl/soc.v` (`fw/check_instructions.py march`) and refuses a program that holds any
  other instruction (`check`, up to `_code_end`; `make test-instructions`).
- `make test-rvc` compares every compressed code with the disassembler, `make test-cpu-model` runs random programs on the processor and on QEMU for each set of extensions.

## 3. Registers

Addresses, bits and encoders: `fw/hal.h`. **The registers begin at 0xFFFFF800** (0x80000000 up to 0.1.0 and in the sd16 target): the last 2 KB of the
addresses are reached from x0, without loading an address first. Offsets as in the sd16 target, `AUD(n)` = 0x80 + 4n, except:

| Register | Change |
|---|---|
| 0x00000000 | program 38 KB: word address bits 15:2 |
| 0x00010000 | RAM 7 KB, then at 0x00011C00 the frame to send, 1 KB, in place of 0x80020000 |
| 0x08 `R_ST`, written | **sample rate in Hz**: 44100, 48000, 88200 or 96000; 18 bits, not checked. From the next cycle on; the sample counter goes on from its value. After configuration 48000. Reading it gives the counter |
| 0x3C `R_RATE` | the rate written |
| 0x14 `R_RX_TS` | sample counter at the **start** of the frame, not at its end |
| 0x24 `R_RX_CYC`, read | cycles of 16 MHz since that sample began, up to 363 at 44.1 kHz. Writes stay `R_DBG(0)` |
| 0x28 `R_TX_TS`, 0x2C `R_TX_CYC`, read | the same for the last frame sent by the processor. Writes stay `R_DBG(1)`, `R_DBG(2)` |
| 0x18 `R_TX` | length only, no word replaced at departure |
| 0x44 `R_CLKCTL` | bit 0 word clock to the PLL, bit 2 converters in double speed: 1 up to 48 kHz, 5 above. Bit 1 (half rate, sd16 only) is ignored and reads 0 |
| 0x4C `R_PORT` | the port that the receive registers speak of: `R_RX`, `R_RX_TS`, `R_RX_CYC`, `RX_FRAME`, `R_COUNTERS`, `R_RXPHASE`, `R_RXCHECK`. In force for the next access; 0, port A, when the processor starts. Bit 1: port B takes discovery. 15:8, read: frames of ours that came in at the other port, from another clock, read with `steady()` |
| 0x0C `R_STATUS` | bit 9: a frame waits in the queue of port A, bit 10: of port B, whatever `R_PORT` says |
| 0x18 `R_TX`, bit 16 | the frame leaves through port B. Taken with the length, only while no frame leaves |
| 0x74 `R_RXPHASE` | one for each port, both 1 after configuration, kept when the processor starts again |
| 0x6C, JTAG registers at 0x80030040 | gone, read 0 (JTAG register 0 still sets the converter link) |
| `AUD(0)` to `AUD(12)` | new, see section 5; 11, 12, and reads of 6 and 7: port B |
| `AUD(27)`, reads of `AUD(8)` to `AUD(31)` | levels and peaks, unchanged; channels 24 to 27 are outputs 9 to 12 |
| `AUD(28)` `AUD_AES_RATE` | `{double, 48 kHz family}`: 0 44.1, 1 48, 2 88.2, 3 96 kHz. What the channel status of the digital outputs says. After configuration 1 |
| `AUD(29)` `AUD_PEAK_SEL` | bit 0: reads of `AUD(24)` to `AUD(27)` give outputs 9 to 12 instead of 1 to 4 |
| 0x80010000 | received frame, up to 1,514 bytes |

Rules between the two sides:
1. The rate and `R_CLKCTL` are written only while `AUD_CTL` is 0 and `R_MCU_RUN` is 0 (section 6). The gateware need not be right otherwise.
2. `AUD_OFF`, `AUD_SEC_POS` and `AUD_SEC` are written after the rate, for the new rate: `date` = `sec` x rate + sample in the second, modulo 2^32.
   They must fit each other: reception works from the pair too.
3. The pair {`AUD_SEC`, `AUD_SEC_POS`} is at most some seconds old and never in the future.

### Converters

The original controller knows 44.1 and 48 kHz only. With bit 2 of `R_CLKCTL` `adda.v` gives the clocks of double speed, and `dac_speed.v` writes
register 0x03 of the DAC, 0xC1 above 48 kHz and 0xC0 back: only while "normal operation" is reported, 16 ms after the controller's last use of the
bus. Both files are those of the sd16 target, connected as there. **Simulated** at the pins through 96, 44.1, 88.2 and 48 kHz (`make test-top`).

### Time stamps

- Taken in the 16 MHz domain: `{st, cycles since the last tick}`, both in the same cycle, when the event arrives there. No own copy of
  `sample_clock.v` is needed. `hal_pos()` makes 48 bits of it: samples, and 1/65536 of a sample.
- Received: the start delimiter is seen at 100 MHz (`eth_rx.v`), a toggle crosses, the stamp waits and goes to the entry of the frame in
  the queue when the frame is accepted. It belongs to the frame shown until `R_RX` is written.
- Sent: the rising edge of `txen` of `eth_txq`. Stable from the end of the frame to the start of the
  next one. Audio packets do not touch it.
- `POS_RX_LATE` and `POS_TX_EARLY` in `hal.h` are the constant parts. **Simulated** at the pins (`make test-top`), and corrected by it from 600 to
  340 and from 1500 to 1800: 40 ns either way are left. The delay inside of the PHY is not in them. An error of both in the same
  direction shifts our time, half a microsecond is no harm.

## 4. Receive filter (queues of the processor)

Each port has a receiver of its own (`rx_front.v`): `eth_rx.v` makes bytes of the wire for everybody, `rx_filter.v` decides, `eth_rxq.v` keeps. The address of port B is that of A with
0x03 changed in its third byte (`MAC_B_XOR`); the gateware makes it from `R_MAC_LO` by itself. A frame needs a right CRC, no VLAN tag, and a
line of this table. IPv4 is taken without options and in one piece only; IGMP may have options, no fragments either.

| Target address | Taken |
|---|---|
| ours | ARP; IPv4, but not UDP to ports 14336 to 14343 (audio) |
| broadcast | ARP; UDP to port 68 |
| 01:00:5e:00:01:81 (224.0.1.129) | UDP to ports 319 and 320; IGMP |
| 01:00:5e:00:00:fb (224.0.0.251) | UDP to port 5353; at port B only with `PORT_MDNS_B` |
| 01:00:5e:00:00:01 (224.0.0.1) | IGMP |
| 01:00:5e:7f:xx:xx (239.255.x.x), at port B 01:00:5e:7e:xx:xx (239.254.x.x) too | IGMP; the audio itself goes to the audio block only |

A frame whose **sender** is one of our two addresses is wanted by nobody, neither the queue nor the audio: it can only be our own, come back because both cables lead into one network. With a
right check sequence, and sent through the other port, it counts in `R_PORT`.

**Who has the memory** (`rx_queues.v`). Without a link at B port A has all of it, with the limits below, and what comes at B is lost. With one each port has one half and 16 places; the change
is made at an instant when nothing of A waits and none of its frames comes in. A gets the half of B back when B has had no link for 4.2 s and both queues are empty. **Simulated**: 187 changes
under two busy lines, no frame of A lost, none of B damaged (`make test-queue`, scene `change`).

- Broadcast ARP and mDNS are taken only while fewer than 8 frames wait and less than half of the ring is full: the rest stays free for
  clock and control. What of them is refused counts as lost.
- The last 4 places and the last eighth of the ring are for clock messages (224.0.1.129) alone. The processor answers 600 to 700 questions a second; whoever
  sends more to our own address keeps the queue full, and before this rule none of 14 clock messages got through such a flood (`make test-queue`,
  scene `orders`): a follower would have lost its leader.
- In half a memory, 512 words, broadcast ARP and mDNS are taken up to 384 words, so that the longest frame, 379 words, fits an empty queue; everything but clock messages up to 448.
- 16 frames at most, 4 KB in all, a single one up to 1,514 bytes. What finds no room is lost and counted in `R_COUNTERS`; a frame
  left out by the table is not counted.
- Heartbeats and info records of other units (224.0.0.231, 224.0.0.233) never reach the processor.

## 5. Audio block

`date`: network sample number, 32 bits, = `sec` x rate + sample in the second. `now` = `R_ST` + `AUD_OFF`.
Nothing in the block knows the rate but `net_time.v`. **Simulated** at 44.1, 48, 88.2 and 96 kHz (`make test-audio-tx test-audio-rx test-top`).

The sequence of a sample, in cycles of 16 MHz: 0 to 127 the 16 inputs, one every 8; 128 to 139 the 12 outputs; 140 to 151 their places
emptied; then rest. A sample has 166 cycles at 96 kHz, 333 at 48.

### Switch: `AUD_CTL`

Bit 2, `AUD_SEND_B`: what is sent leaves through port B too. It may change at any time, in force from the next packet on, and nothing else notices; alone it sends nothing.

Zero after configuration. `AUD_RECEIVE` = 0: the outputs fade to silence and stay there, whatever arrives, also when the ring holds
samples. `AUD_SEND` = 0: no audio packet starts, one under way ends properly. `main.c` alone writes it, only while the clock is
locked. When it opens again, no sample from before is heard: both output rings are emptied first, 0.24 ms at 48 kHz and 1.6 ms at 96, and packets that come
until then, or while it is closed, are dropped without being counted. The first packet of ours leaves once 16 samples are stored.

### Seconds: `AUD_SEC_POS`, then `AUD_SEC`

The packets carry seconds and samples, so the gateware keeps `{sec, start}`. At each tick, if `now - start` is a second or more, `sec` goes
up by one and `start` by the rate. The pair written may be some seconds old: it catches up, one second a tick, once `AUD_CTL` is not 0.
It must not lie in the future. Written only while `AUD_CTL` is 0; `main.c` waits for nothing: until the pair has caught up nothing is sent and
nothing received, and the 16 samples before our first packet are counted from then on.

### Transmission

- 8 flows, each 1 to 8 slots, 8 or 16 samples a packet. The headers are bytes 0 to 42 written by the processor: Ethernet, IPv4 with
  its checksum, UDP with checksum 0, and the constant 0x02. The gateware adds seconds and sample number of the **first**
  sample (4 + 4 bytes, big-endian), then the samples: for each date all slots, 24 bit, high byte first; a silent slot is zeros.
- A packet is due when `now` + 1 is a multiple of its size, counted from the last sample taken, which is stored 9 us after it began. 44,100 is no
  multiple of 8 and 88,200 none of 16, so a packet may go on into the next second: it carries second and sample of its first sample, noted when
  that came. It leaves at once, flow after flow, before a waiting frame of the processor; a frame that has begun
  ends first. Rounds of 8 samples that come while one is under way wait, 3 at most; above 48 kHz two do.
- The input ring holds 32 dates: the first sample of a packet of 16 is overwritten 17 samples after the last was stored, 354 us at 48 kHz and
  177 us at 96. What `txflow.c` allows (section 6, "Flows at each rate") keeps within that. **Simulated** with the processor sending 842 bytes all the
  time; "to spare" is from the end of a sample on the line until its place is taken again:

  | Rate, flows | Packet starts after its last sample | To spare |
  |---|---|---|
  | 48 kHz, 32 slots | 9 to 195 us | 154 us |
  | 44.1 kHz, 32 slots | 9 to 195 us | 185 us |
  | 96 kHz, 4 x 4 slots x 8 samples | 9 to 119 us | 137 us |
  | 96 kHz, 8 + 8 + 6 slots x 16 | 10 to 149 us | 23 us |
  | 96 kHz, 8 + 8 + 3 slots x 16 and 1 x 8 | 12 to 160 us | 13 us |
  | 96 kHz, 3 + 3 + 3 + 2 + 2 + 2 + 1 slots x 16, 1,293 bytes: the worst that is allowed | 11 to 172 us | **1 us** |

  So the 1,300 bytes of section 6 are the most: a longer frame of the processor than 842 bytes, or one flow more, and samples are overwritten.
- Order of writing: `aud_tx_flow(f, 0, 0)`, header and slots, then `aud_tx_flow(f, slots, samples)`. A flow that is switched off sends no
  further packet, but one that has begun reads its header during its first 4 us and its slots for 21 us at most: **at least 5 us
  between the switch-off and the first header byte**, or that one packet has a wrong IPv4 checksum. `txflow.c` works out the header in
  between, which takes longer. Slots alone may change at any time; a packet under way may then have some samples of each input.
- The samples have their digital trim (`level.v`), as in the sd16 target.

**Two ports.** One sender drives both lines, bit by bit at the same instant, so all times above hold for both, and a frame of the processor holds the round up whichever port it takes. Bytes 0 to
5, 24 to 33, 36 and 37 of a packet on port B are those of `AUD_TX_HEAD_B`, byte 8 is that of A with 0x03 changed, and the check sequence is its own. **Simulated** with every table above
(`make test-audio-tx-two`).
- `AUD_TX_B` beside the size of a flow: it leaves through port B too. `AUD_TX_NOT_A`: not through A. Read with the size, right before a packet: only whole packets, and no mark on the other port.
- Order of writing for B: flow without `AUD_TX_B`, 5 us, header, flow with it. For the header of A while B goes on: the same with `AUD_TX_NOT_A`. The bytes that are not in the list above come from
  the header of A on both ports: whoever changes them changes them for B too.
- Our own address on port B, bytes 26 to 29, is kept once for all flows, the last one written holds. **Before another one is written take B away from every flow**, or `AUD_SEND_B`: the others would
  send it with the old checksum.

### Reception

- 8 flows. Unicast: our address and UDP port 14336 + flow; the port is the only match. Multicast: group 239.255.x.y as written, port
  4321. The first byte is 0x02 (others: dropped). IPv4 without options, not cut.
- At port B: `AUD_RX_FLOW_B`, a table of its own; its groups may be 239.254.x.y (`AUD_RX_254`). The outputs are tied to flows once: flow f of A and flow f of B are the same audio.
- The packet waits until its CRC is checked. Then, for each output that `AUD_OUTPUT` ties to this flow: start at its slot and take every
  `slots`-th sample until the packet ends. So one slot may feed several outputs, and the number of samples per packet need not be known:
  64 dates are used at most, what comes after them is ignored. The end of the samples is that of the UDP length; a packet whose
  UDP length goes past the frame is dropped.
- The date comes from our own pair, taken together with `now`. With `k` = second of the packet - `sec`: if `k` is -1, 0 or 1, date = start of our
  second + `k` x rate + sample, else the packet is of another time. No multiplication, right at every rate. A packet is used if the first sample is 0 to 255
  dates old, or up to 16 in the future; others are counted as of another time, not as kept, and `AUD_LOOK` does not see them. Its first
  sample older than the output position: late, counted, the samples that are still in time are used.
- The copy goes date by date, all 12 outputs for one date before the next: 7.7 us for 64 dates. The next packet overwrites the first samples 5.9 us
  after the end of this one, and stays behind the copy. The shortest frame ends after 6.7 us: it waits for the copy, one place. **Simulated**: 12
  outputs of 64 dates followed at once by the next 64, and by the shortest frame, at each rate (`make test-audio-rx`, scenes `chase`). With port B the copy of A begins 0.12 us later at most;
  8 flows of 1 to 8 slots without a pause on the line, damaged packets and frames for others between them, at 88.2 and 96 kHz (scenes `burst`).
- A sample is stored if it is played 1 to 255 dates from now. Further ahead its place may still hold one that is to be played. This is judged when
  the sample is written, against the date played at that moment, not once for the packet.
- `AUD_LATENCY` may be written at any time; it is taken over at the next tick, together with `now`. So the date played changes at ticks only, and
  the receiver knows it 0.1 us later. The outputs read their places 8.2 to 8.9 us after the tick and empty them until 9.6 us: a place is never written
  while the other clock uses it. A block RAM would give garbage then, up to full scale. **Simulated** with a memory that does so and counts it
  (`output_ring.v`; every scene of `test-audio-rx` asks for none). The scenes `latency` press on the change of the latency, `now` on the sample that
  is being played: either fails without its part of the rule.
- Place in the rings: `{output, date[7:0]}`. `date[9:8]` lies beside the sample, so that one from another lap is never played; a sample
  played is marked empty.
- An output plays the date `now - AUD_LATENCY`. A sample missing: `level.v` fades. Nothing for 255 samples: silent.
- An output is in the converter 2 samples after the date `AUD_LATENCY` says, that is `AUD_LATENCY` + 2 after the sample was taken (simulated).
- `AUD_LOOK`: UDP source port and count of packets kept of one flow, read at `AUD(4)`, and the samples in its last packet, all slots together, read at
  `AUD(5)`: a sender may send smaller packets than we ask for, so only that tells one flow of small ones from two of large ones. The source port is where the signs of life go. Both stay when the flow is
  programmed anew: only a change of the count says that a packet of the new sender has come.
- Reads that speak of port B: `AUD(1)` 31:16 damaged, `AUD(3)` 31:24 least time to spare, 255 none came, and 0 while B has no link; `AUD_COUNT_B` 15:0 kept, 31:16 late, of another time, or lost for want of
  room; `AUD_FROM_B` the IPv4 address of the sender of the chosen flow; and with `AUD_LOOK_B` beside the flow in `AUD_LOOK`, `AUD(4)` and `AUD(5)`. Every packet counts where it is kept, so a flow from both ports
  counts twice. Two losses within 0.3 us count once.
- `AUD_LOOK_DELAY` beside the flow in `AUD_LOOK`: `AUD(4)` then gives what `flow_delay.v` has counted of that flow since the last such write, and the write begins it anew: 23:16 largest delay in samples,
  0 none came, 255 that much or more; 15:0 packets since then of which at least the first sample came too late, or of another time. Delay: network time at the end of the packet minus the date of its first sample. That is
  `AUD_LATENCY` minus the time to spare of `AUD(3)`, but goes on above the latency, so a late packet shows by how much.
  - **With two networks the first copy of a packet counts, and it alone.** One that is late on one network and was in time on the other is no loss, and the slower network adds no delay to what is heard. Late on
    both counts once. What each network does by itself is in `AUD(3)`, `AUD_COUNT_B` and on the page.
  - Not counted here: damaged packets, those that port B had no room for, and packets of another time from the network that is not the one heard. A flow on B alone may be counted from its 512th sample on only.
    A copy of a packet that the first network has lost counts only if nothing newer came before it.
  - **One reader for each**: `info.c` alone writes `AUD_LOOK_DELAY`, once a second for the heartbeats of both networks. `web_state.c` alone reads `AUD(3)`. Neither begins the values of the other anew.
- **Packets that come too early**, `AUD(2)` 31:16, of both ports together: the last sample was more than 255 ahead of the outputs, so the end of the packet found no place and is a hole. The latency and what the
  sender dates ahead share the 255: `rx.c` takes 224 samples of latency at most up to 48 kHz and 216 above, which leaves room for a last sample 31 or 39 ahead of the clock. (5 ms at 48 kHz, chosen in the controller, are
  240 and leave 15.) A packet whose first sample is more than 16 ahead is taken for one of another time, and counts as late. **Simulated**: scenes `early`.
- Outputs 9 to 12 come out of the block with the same tick as 1 to 8 and go to `aes3_tx.v` of the sd16 target: pair A (balls T13, R13) 9 and 10,
  pair B (P12, P13) 11 and 12. The wires are low while the converters have no clock. They have no mute but their level and the switch.
- Reading `AUD(3)` gives the late packets and the time to spare together, and begins the latter anew.

**Both ports.** Each has its own receiver and time check (`packet_in.v`); the two copies of a sample meet in its place of the output ring, and nobody compares them: the first one fills it, the
second writes the same again or comes after it was played and is dropped. So nothing is decided when a cable goes. Each network alone has to be in time.
- The packet memory is one for both. A begins at sample 0 and may have all 512; B begins at 256. The copy looks before each date, port A first.
- B gives way: it loses what it still has to copy when its own next packet would write over it, everything when a packet of A goes past 256 samples, and packets of its own beyond 256 samples when A has or gets anything there. While A is silent B has all of the memory.
  Beside [redundancy.md](redundancy.md), section 3, which asks for the link of A instead: after its cable is in again a switch may let nothing through for seconds, and packets of more than 256 samples would have been
  missing on both sides that long. What is left of that limit: one such packet may be lost when A goes or comes back.
  Every sample is checked 17 cycles before it is written, so none is ever read after another has taken its place (`audio_rx.v`).
- **Simulated** (`make test-audio-rx-two`): either network out for 16 packets, single packets missing in turns, damaged or cut ones, the copies up to 500 us apart at 1 ms up to 48 kHz and 700 us
  above, packets that end in the same cycle, both lines full: no sample lost, and in every scene each write into the rings is compared with what belongs there. With packets missing on both sides the gaps
  are there, as they must.

Statistics of single flows (`rx_stat.v`), the watch for digital silence (`cut_watch.v`), and the test tone are left out.

## 6. Processor program

### Rules

1. A call handles one frame, sends **one** frame at most, never waits. Whoever may send says so by its result.
2. There is one packet buffer (`udp_data()`), it is gone after the next frame of anybody. A received datagram is gone after the call.
   `txflow.c` works out the headers of a flow in it too: whoever answers a request that starts one begins the answer afterwards (`groups()` in `arc.c`).
3. No access to the hardware outside `main.c` and `outputs.c`; the audio block through `aud_write()` and `aud_read()`. Everything else is
   tested on the computer.
4. The RAM starts at zero, variables with another start value do not link. No division in a loop: the processor
   has none, each costs a call of up to some hundred cycles; a multiplication takes 34 cycles. No 64-bit division at all.
5. A turn of the main loop without a frame should stay under 1 ms at 16 MHz. **Not kept.** The processor does between 2 and 3.5 million
   instructions a second (measured twice, differently), not 4 to 5: a frame costs 0.5 to 1 ms, a discovery packet or a heartbeat of ours nearly 3 ms, the list of
   our 16 channels 9 ms. What a frame of others costs depends on what is in it: a packet with 32 questions about other units 1.2 ms,
   a response of another unit 0.6 ms while outputs wait for one sender that is away, 0.3 ms more for each further such sender
   (`make test-cost` measures these calls on the simulated processor and fails when one gets slower). In the simulation of the
   whole system the longest turn was 10,420 us, and 93 turns of 357 ms took more than 1 ms. Nothing waits for more than a turn: see Order.
   A name in a question or a response is judged by its first label (`dns_label_ends()`) before anything is compared in full:
   whoever adds a comparison per channel or per output to that path brings the 53 ms of one packet back.
6. Text and tables `static const`; strings in packets through `msg_text()`.
7. A request is checked completely before it changes anything. Every offset inside of a packet comes from the network: compare it with
   the length, `msg_copy_text()` does it for texts.
8. The time `ms` of a turn is read twice: at its start, for the network, and again behind it, for the outputs, the gain, the mutes and the LEDs, because the network's part can take 10 ms.
   A count of the hardware is judged with the time at which it was read: `settle.c` took a turn of 9.4 ms for a hole in the audio when it got the time from before
   (`make test-settle`).

Files of `base/sd16/fw` are compiled where they are (list in `fw/Makefile`). An `#include` in them finds its own neighbour first;
`fw/shadow.h` puts our headers in front, with the same guards.

### Who gets a datagram (`udp.c`)

| Our port | To |
|---|---|
| 319, 320 | `clock_packet()` |
| 4440, 8800 | `arc_request()`, with the time, which `rx_arc()` needs; orders go on to `arc_set()` |
| 4455 | `txflow_request()` |
| 5353 | bit 7 of byte 2 (response) set: `rx_mdns()`, else `mdns_query()` |
| 8700 | `info_request()`; orders go on to `info_order()` |
| 14592 | `rx_reply()` |
| 14848 to 14855 | `txflow_alive()` |
| 68 | not taken, `net_frame()` does DHCP |
| others | dropped |

ARP answers go to `arp_answered()` in `main.c`, which hands them to `txflow_arp()` and `rx_arp()`. On a port that is not used (below, "Two networks") only ARP and DHCP get further than `net.c` and `udp.c`.

IGMP goes to `igmp_message()`. TTL: 255 for mDNS, 1 for other groups, 64 for one host. What goes to ports 319 and 320 has DSCP 56.
`arc_request()` and `mdns_query()` get the time too.

### Order

`net_turn()` in `main.c`, only when the transmitter is free: report the departure of a clock message; change the sample rate if that was asked for; look at both ports (`side_step()`) and take note
of a network that has come or gone or has another address (`restart_step()`: with one network alone flows, groups and the announcement start again; the clock is only told when the address goes or
comes back, `clock_net()`, and keeps its time); one received frame, of A before B, but one of B that waits after three of A; every other turn the clock, which goes before everything of our own. If the clock had
nothing to send: the addresses and the web (`address_tick()` for each port, on every such turn, as in the sd16 target: an answer of the web goes out
segment by segment), then the other jobs in turns until one of them has sent a frame: groups, discovery, records, flows out, flows in, and the first three once more for B while it is used. `apply_clock()` then writes the clock
results, and opens or closes the audio.

While the unit announces itself, 20 packets after it has got an address and twice more a second apart, the processor is busy for
60 ms each time: every turn then builds a packet of nearly 3 ms. Received frames and the clock still have their turns in between,
but questions for senders and steps of the flows are rare then: a subscription made in that time takes some 50 ms longer. The next output that
has something to ask gets its turn, not simply the next one (`rx_tick()`).

The outputs themselves open later: `settle.c` of the sd16 target, as it is, judges from the counts of the audio block when what
comes may be heard (`heard()` in `main.c`). That is 3 s after the first flow runs without a gap or a damaged packet under a locked
clock, 10 s at most with faults that do not stop; again after every closing of the audio by `apply_clock()` and after 0.5 s
without any packet. A flow that is added while another one plays does not wait. Until then `outputs.c` keeps the digital level
of the outputs at zero.

### Two networks

The contract is [redundancy.md](redundancy.md); this is how the program does it. **Software**, and **Simulated** together with the gateware, with the tests named below; both copies of the audio meet in the gateware.
On a box since 2026-12-26; what is still open: [the first hardware test](redundancy-test.md).

- `net.port`, `net.ip` and `net.mac` say which port a frame leaves through and with which addresses; `net_use()` in `fw/side.c` sets them. Whoever handles a received frame runs with those of its
  port. Outside of that they are those of A, and whoever changes them puts them back. `net.ips` has our address on each port: whatever is about A, whoever asks, takes `net.ips[SIDE_A]`.
- State that each network has for itself is an array with `net.port` as its index: DHCP, the address of our own choice, IGMP, discovery, records, the leader (`lead.c`). There is one TCP connection
  for the web page, which remembers its port.
- `fw/side.c` says when B is used: a link of 100 Mbit/s for 3 s, an address, and no frame of ours at the other port for 10 s. `side_told` is what our records say about it, once somebody has been heard
  there; `side_address_b()` is the address on B that a sender is given, also while B is on its way back.
- `fw/restart.c` has the table of the events. As long as one network is there no flow ends and the lock stays.
- With no cable in B the program writes the same registers and sends the same frames as before the second network, byte for byte: `make test-same OLD=3c40d68 SAME_FLAGS=--page`.
  One exception, in registers only: a multicast group of a sender with two networks is prepared for port B at once.

| Part | What it does with two networks |
|---|---|
| Clock (`clock.c`) | notes the leader on each network: rank, steps, sender, and whether its time is ours within 1 ms. Follows one (`src`), goes over in `choose()`, leads the others in `lead_where()`. What must never be believed: `in_circle()` |
| Flows from us (`txflow.c`) | a target on each network, `plays` says where the flow leaves. The network of the request at once, the other one after an ARP answer; `begin()` puts a header in without a mark on the other port |
| Flows to us (`rx_flow.c`) | `sides`: the networks listened to; `ways`: those that brought audio in the last look; `route()`: over which one the sender is spoken to |
| Records | two interfaces, two ports of the clock, `nred=1` |

Where the contract was silent or would have done harm:

| | Built |
|---|---|
| The request over B while A is silent | every 3 s, not 5: a sender that drops a silent receiver after 4 s and takes no sign of life over B would leave a gap |
| The request once more after A is back (E3) | goes over B, with our new address in it: over A the sender would take us for another receiver and send twice. At once, not after 10 s, because A brings nothing then |
| Somebody worse leads a network that we could lead | we take it over if that one has our time already: nobody mutes, and the two times cannot drift apart |
| A Sync that is not believed, because it may be our lost leader in a circle | still counts as somebody who leads there, so that not two lead |
| Another leader is heard for a moment after ours, and falls silent too | we lead 3 s after our own, still locked. 0.2.0 lost the lock there for half a minute. **The one difference on A alone** |
| After both networks were away A is there before B is used, by 1 to 10 s | senders are asked for both at once all the same, with the address that B had. Waiting for B would be silence, and asked for A alone the output would stay there |
| The way through the other network is longer | the difference goes into `delay` as soon as a window of Syncs is full (`follow.c`). Learned from the answers alone our time would move by it first, and beyond 167 us the lock would end |
| A second target with address or port 0 | the receiver has no address there now: served on A, and "told" stays |
| A flow that was there before B, and a new output for the same sender | gets a flow of its own on both networks; the old one is left alone. A multicast one is there once and listens on both networks from the beginning, because the gateware gives a packet to one flow only |
| Second address of ours in the records while B is out | the last one that it had, so that a cable changes no record. In the clock record the port says "no link", disabled |

| Test | What it shows of two networks |
|---|---|
| `test-clock-two` | up to four units on two networks: every cable out for 1 to 100 s and at random, a leader on one side only, two with different times, one that dies: no lock lost, nobody follows himself; the way through B up to 0.8 ms longer: our time does not move |
| `test-txflow-two`, `test-rx-two` | which cable is out for ten minutes, a request that cannot be read, senders that refuse, say nothing or send on one side only; random scenes |
| `test-control`, `test-netaudio` | nothing said before B is used; then two interfaces, two ports of the clock, `nred=1`, kept when B is pulled; answers on the network that asks |
| `test-requests`, `test-two-ports` | random datagrams on both ports: gain and 48 V untouched |
| `test-web`, `test-udp`, `test-led` | address of B, what a port that is not used answers, both cables in one network, the page on both sides |
| `test-two-ports` | the finished program: each cable out for up to 3 minutes while audio runs and 48 V is on: the audio is never closed, no output muted, no flow ends; everything found again on both after both were out or a restart, with and without servers; one network, also behind a port that opens late; 10 Mbit/s |
| `test-pull` | **Simulated**, gateware and program together at 48 and 96 kHz: either cable out and back, as leader, as follower of a leader on both networks, and with another time on B; both cables in one switch; 48 V switched off over B while A is out. No sample lost, no step in the time |

Size with all of it: section 2. A turn with nothing to do takes 0.49 ms, 0.41 before.

Between the two halves: the gateware keeps our address on B once for all transmit flows (section 5), so `txflow_side_b()` takes B away from every flow before it writes the first header with another one
(`make test-txflow-two`).

A unicast flow that was there before the cable of B, or whose sender did not take two targets, plays from A and is tried with both networks again beside that ([redundancy.md](redundancy.md), section 6). Known limits: a sender whose cable of A is out is not found by a new subscription while ours is
in: the search goes over B only while we have no A. A flow asked for while A was out comes over B alone until it is patched again.

### State shared

| What | Written by | Read by |
|---|---|---|
| `dev` | `device_init()`; `name` by names.c; `latency_ns` by arc_set.c (1, 2, 4 or 5 ms; 1 or 2 above 48 kHz) and by a change of the rate; `next_rate`, `preferred` by info_set.c; `rate` by clock_rate(), called by main.c; `position` at the start only; `identify_until` by info.c and the web | all |
| `clk` | clock.c | main.c, info.c, arc.c, web |
| `txflow[]` | txflow.c | arc.c, web |
| `rx_out[]`, `rx_changes` | rx.c | web; info.c (record 0x0102) |
| `net.ips[]`; `net.port`, `net.ip`, `net.mac`, `net.talks` | net.c; `net_use()` | all |
| `side_b_used`, `side_told` | side.c; txflow.c clears the second | all |

### Clock

`clk.locked` opens the audio. As leader it is set at once, our own time always runs; as follower by `follow.c`. `steps` must change whenever `off`,
`sec` or `sec_pos` stop being the continuation of what they were: `main.c` then closes the audio, writes them and opens it.
We lead only when nobody does: after 2.9 s without a Sync, also after a start. A Sync of another unit that ranks higher (preferred,
then stratum, then address) ends it at once; our stratum is the worst that may lead, 254, so real units win. While we follow, a worse
leader is left alone, unless a controller has made us preferred (byte 77 of our Sync): then we take over as soon as we are locked to it,
with its time and speed, and nobody mutes for it. A box of ours that gives way and had never followed anybody is silent for half a minute:
it has no speed of a leader yet (`make test-clock`). A follower that takes over keeps the time **and the speed** that it had found, so nobody mutes; without such a
time ours begins at second 1 with `trim` 0. While we lead, `off` and `trim` do not move: seconds, samples and clock messages come from
one count (`lead.c`). `clock_tick()` takes the sample counter too, for the time in the Sync itself; the exact one is in the Follow_Up.

Without an address, so also while the cable is out, nothing of the clock is received and `clock_tick()` is not called. `main.c`
says so with `clock_net()`, and the clock keeps time and speed: a follower is not locked until it has heard its leader again, about
2 s after the address is back, and a leader leads on alone, so whoever followed it finds the time that it had. After more than 10
minutes the clock starts again. **Software**, `make test-clock`, which does what `main.c` does. A new leader with the same time is
followed without losing the lock if its crystal is 60 ppm from the old one, and by the error seen there up to about 80; with 100 ppm
the lock is lost for 40 s (`make test-follow`, the scenes with 60 and 100 ppm).

### Web page

One page for both firmwares of the box, in `boxes/behringer-sd16/aoip/base/web`: markup, style, meters, gain, 48 V and the requests are there once,
and a change there changes both. What only this firmware shows is in `fw/web/aoip.txt`: the label, the clock rows, the latency and
the side panel with the 12 outputs and the transmit flows. `pack_page.py` puts the two together; nothing of the SoundGrid firmware
is in our page, nothing of ours in its page (`make test-page`).

The server and the requests are `web.c` and `web_api.c` of the sd16 target, as they are. `fw/web_state.c` is ours. A field that the
sd16 target has too has its name and its meaning there (`clock` counts 0 to 3 as it does), because the common part of the page
reads it; `fw/web_state.h` has the list.

| Request | Answer | How often the page asks |
|---|---|---|
| `GET /s` | state: label, whether the preamps are locked, clock, gain, 48 V, levels, state of the outputs | every 200 ms |
| `GET /d` | details: addresses, ports, counters, clock, converters, source of each output | every 2 s |
| `GET /e` | the 8 transmit flows. In the sd16 target this is the event log: both fill the side panel | every 2 s |

The state of both networks, where the audio of each output comes from and where each of our flows goes: `nets` and `ways` in `GET /s` and `GET /e`, B in the details of `GET /d` (`fw/web_state.h`). The page is reached on both
networks with the same rules, each at its own address.

Label and version come from `fw/version.h` through `GET /s`; the page does not spell them (next section). Reading `AUD_SEC_POS`
begins its least spare time anew: only `GET /d` reads it, once. A source of an output is shown with its first 34 characters
of 63 that there can be. That makes room for 12 outputs, a name of 31 characters and the build in the parts that the details go out in.

`address` in `GET /s` says how the address was found (0 by itself, 1 DHCP, 2 fixed by a controller, 3 by the OUT switch, 4 and 5 as 0 and 1 because somebody else has that of the switch), `preferred` whether a controller wants us to lead, `rate` is the
one in use, `aes` has the levels of outputs 9 to 12 as in the sd16 target. `locked` is 1 only until the preamps are released after the start; there
is no `safe` any more. `behind` is the latency in use, in samples: the page shows it beside the one chosen. `switch` in `GET /d` is the position at power-up, and the row "Switch
gives" says what it stands for. The page says that settings hold "until power-off". No request of the web
changes a setting of the network. The sockets of outputs 9 to 12 are in the common page, because both firmwares have them; "Given by" is
a part of each firmware. The packed page and the program of the SoundGrid firmware stayed the same byte for byte when they moved.

### Label and versions

`fw/version.h` is the one place: `FW_LABEL` ("AoIP"), `FW_MAKER`, `FW_MODEL`, the three numbers of the version, and the build:
`FW_DATE` and `FW_COMMIT`, the date and the short name of the git commit that the sources are, with a `+` behind it if a file below
`boxes/behringer-sd16/aoip` or `tools/firmware` differed. `fw/stamp.sh` writes those two to `build.h` in the build folder; no clock is read, so the
same sources give the same program. Where they go:

| Where | What |
|---|---|
| Product record 0xc0 (`info.c`) | maker and model, each as 8 bytes and as a name; our Ethernet address as the serial number; version as software, firmware and product version; version, date and commit as the text of the product version |
| Board record 0x60 (`info.c`) | model, as 8 bytes and as a name. Its versions are those of the network part and stay as a real unit has them |
| Discovery (`mdns.c`) | `mf=`, `model=` (the 8 bytes in hexadecimal), `router_info=`. `arcp_vers`, `router_vers`, `cmcp_vers` and `server_vers` say which protocols we speak, not which firmware this is |
| Answer 0x1003 (`arc.c`) | the model |
| `GET /s` | `firmware`: version, date and commit, as the page shows them in the row Firmware; `label`, which the page shows in its status line |
| `GET /d` | `label`, `version`, `built`, `commit`, beside `name`, `mac` and `ip` |

The label is for the owner's own page. No name that goes on the network has the word in it: the unit is `SD16-` and three bytes of
its address until a controller calls it something else, the maker `ATSB`, the model `SD16`. `make test-version` reads `version.h` and compares every row of this table, the
program itself, and what `stamp.sh` does with a changed and with a new file.

### Outputs and latency

`rx_flow.c` writes `AUD_LATENCY`: the largest of `dev.latency_ns`, **1 ms at power-up**, and what the senders in use need, also in `rx_reset()`. It is one value for all
outputs. A sender needs the `latency_ns` of its record, 224 samples at most, and at least the length of its packets and 0.5 ms for their way. So the outputs go to the
latency that a packet needs by themselves, and back when that sender is gone:

| Packets of | 48 kHz | left for sender and network | 96 kHz | left |
|---|---|---|---|---|
| 16 samples | 48 samples, 1.00 ms | 667 us | 96, 1.00 ms | 833 us |
| 32 | **56, 1.17 ms** | 500 us | 96, 1.00 ms | 667 us |
| 64 | **88, 1.83 ms** | 500 us | **112, 1.17 ms** | 500 us |

"Left" is from the end of the last sample of a packet to the end of the packet at our port: sending, its own length (35 us for 4 channels of 32 samples) and every
switch are in it. Packets of 32 samples at 48 kHz would fit into 1 ms with 333 us left; the 0.5 ms are kept by choice, the same as in 0.1.0. We
ask for 16 samples up to 48 kHz and 32 above, so 1 ms holds where the sender follows. **Software** `test-rx`, **Simulated** `test-audio-rx` (scenes `short`, `middle`, `long`): each
packet up to 100 us late from its sender and 250 us from the network, which is two ports of 100 Mbit/s that finish a longest frame of somebody else first. No gap.
What a controller is told is the latency chosen, not the one in use. A computer as sender needs 4 ms. A sender whose record asks
for more is played with 224 samples, 4.7 ms at 48 kHz and 2.3 at 96, and nothing says so: its packets that come later than 5.3 ms after their time stamp are
dropped by the gateware (`audio_rx.v` takes what is up to 255 samples old) while the output shows as playing. **Not tested** with a
real sender.

`rx_flow.c` judges a sender by the count of `AUD_LOOK`, which stands still while `AUD_RECEIVE` is 0. So it asks for no flow before `clk.locked`, keeps
the running ones without a judgement while the lock is lost, and takes a sender of another time for one without audio. A place in the table is used
again only after it has been silent, because the port alone tells unicast flows apart.

### A change of the sample rate

`main.c` alone does it, in this order, in `net_turn()`, when no frame waits in the transmitter and none has a departure to report:

| Step | What | Effect |
|---|---|---|
| 1 | `outputs_pause(1)` | digital level of **all 12** outputs to 0 while the flows still play: exactly 0 after 128 samples; returns after 192. "Normal operation" ends, the original controller mutes the analogue side |
| 2 | `AUD_CTL` = 0 | no new packet, nothing received |
| 3 | `st` = `R_ST`, then at once `R_ST` = rate | |
| 4 | `R_CLKCTL` = 1 or 5; `AUD_AES_RATE` | converters change while muted, AES3 goes on with silence |
| 5 | the clock is told: rate and `st` (`clock_rate()`, which sets `dev.rate`) | see below |
| 6 | latency above 2 ms becomes 2 ms at 88.2 and 96 kHz | |
| 7 | all flows end, both ways; subscriptions stay and are searched again; everything is announced again; records 0x80, 0x20, 0x0102 | receivers read `rate=` anew |
| 8 | `apply_clock()` opens the audio once the clock is locked, `outputs_tick()` ends the pause after 300 ms and the seat, `settle.c` waits its 3 s | sound |

- Digital outputs have no other mute than the digital level: step 1 before step 3 is what keeps noise off them.
- **1 before 2.** The other way round, as `main.c` had it at first, the outputs fade by the switch, which takes up to 215 samples and not 128: 35/2^23
  of full scale (-108 dB) was left when the rate changed. **Simulated** both ways (`make test-top` has the order above).
- Time through the change: the time in seconds and ns at `st` at the old rate becomes a sample number at the new one, rounded; `steps` + 1. So the
  time moves by half a sample at most and followers keep it. Leader: locked at once. Follower: the speed found is kept, scaled to the rate; it
  begins again at PLACE, not SPEED, about 10 s. **Software**, `make test-clock`, between all four rates.
- Time stamps taken before `st` belong to the old rate: a PTP frame received or sent at a local position before `st` is dropped, and a request or
  Sync that waits for its partner is forgotten.
- A rate that is the current one changes nothing. A rate that is not offered changes nothing. Both are answered with record 0x80.
- 48 V, gain, trims and the preamp messages are not touched by any step.

Numbers of each rate, calculated. A double rate has the factors of its half; only the shift differs:

| Rate | position = ns x F >> | F | ns = (sample x 65536 + part) x L >> | L | cycles of 16 MHz to 1/65536 sample, x 256 |
|---|---|---|---|---|---|
| 44,100 | 30 | 3,103,261,618 | 32 | 1,486,077,098 | 46,242 |
| 48,000 | 30 | 3,377,699,721 | 32 | 1,365,333,333 | 50,332 |
| 88,200 | 29 | 3,103,261,618 | 33 | 1,486,077,098 | 92,484 |
| 96,000 | 29 | 3,377,699,721 | 33 | 1,365,333,333 | 100,663 |

`sample x 65536` needs more than 32 bits from 65,536 samples on. `POS_RX_LATE` (108 ns) and `POS_TX_EARLY` (572 ns) are times: they scale with the
rate. So do the thresholds of `follow.c` that stand for times (5, 2 and 167 us, 1 ms, 250 ppm, 1 ppm); its loop gains do not, they are Hz per sample.


- After a start, also of the processor alone, `main.c` mutes in the same way and sets 48 kHz: the gateware may be at another rate then.

### Flows at each rate

- Transmit, up to 48 kHz: 32 slots in all, as today. Above, a request is refused with "no room" if either sum over all flows, the new one included, would be
  passed: **75 + 3 x slots x samples: 1,300 bytes** (one round of all flows; the last one must begin 168 us after the round starts, behind a processor
  frame of 69 us), and the same with flows of 8 samples counted twice: **1,400 bytes** in the time of 16 samples, 67 % of the line. So 16
  channels fit as 2 x 8 or 4 x 4, with 8 or 16 samples, and nothing beside them.
- One multicast flow of 8 channels is 11 Mbit/s at 48 kHz and 22 at 96, for any number of receivers: up to 48 kHz four of them fit, above two, which are all
  16 inputs, and one unicast flow of up to 6 channels beside them.
- Receive: we ask for 16 samples up to 48 kHz, for 32 above: the same packet rate, and 8 flows of 4 channels take 88 Mbit/s instead of 102.
- Latency written: the largest of the choice of the controller and the need of the senders, as today, but the need counts up to **224 samples** only. A
  software sender dates its packets up to 18 samples ahead, and with 240 its last samples land at the edge of the 255 dates that the ring can hold
  (**inferred** from captures; no gap was counted). The least margin behind a packet is a time: 24 samples up to 48 kHz, 48 above.
- Choices offered: 1 to 5 ms up to 48 kHz, 1 to 2 ms above (properties 0x8306 and 0x8302). Accepted: 1, 2, 4, 5 ms, and 1, 2 ms.
- A sender of another rate: the output shows "format" (0x10) and is looked for again, as today, against the rate in use.

### Multicast flows of ours

A controller makes them (0x2201) and ends them (0x2202); receivers find them in discovery and ask us for nothing. `txflow.c` keeps them in the same table
as the flows to receivers, marked `group`. No gateware changed for them.

- One to 8 inputs, always 16 samples a packet, to port 4321 of 239.255.x.y: x from our address, y different for each place of the table and each time a flow is made. Two
  units with the same group: end one and make it again. A record that names a target is refused: nobody can point our audio at an address.
- The number of a flow is its place, 1 to 8, chosen by the controller. A number in use, or no room on the line: result 0x0315.
- Flows to receivers that carry nothing but inputs of the new flow end when it is made, and make room for it: such receivers go over to the
  multicast flow (manual of Dante Controller, **inferred**). One that does not hears a gap until it repeats its request.
- They live until a controller ends them, clear or factory settings, or power-off; no receiver keeps them alive. While there is no address they wait, then go on
  from the new one. After a change of the rate they are let in again from the highest number down; what has no room ends. The clock: `AUD_CTL` stops them like
  every packet of ours, and they go on when it is locked again.
- Each beginning and end is said with record 0x0104 and in discovery. **An announcement costs 60 ms of the processor**, so those that a flow causes begin a second apart at
  least, however often somebody makes and ends one (`SOON` in `mdns.c`); questions are answered at once all the same.
- **On a switch without IGMP snooping, or with it but without a querier, every port gets every such flow**: one box at 96 kHz fills 44 of the 100 Mbit/s of each. Above
  one box at 96 kHz the network needs both.

### Names

- Unit: 1 to 31 letters, digits and "-", none at either end. Channels: 1 to 31 printable characters without "=", ".", "@", unique among the inputs or among the
  outputs, defaults of the others included, capital letters counted as small ones. Anything else: the whole request is refused and nothing changes. An empty name gives the default back:
  `SD16-xxxxxx`, `01` to `16`, `01` to `12`.
- The names live in one module, `names.c`; `channel_name()` becomes the default behind it. RAM: 28 x 32 bytes.
- After a change: goodbye (time to live 0) for the records with the old name, then the new ones; the record that says what changed. One old channel name waits
  for its goodbye at a time, a second change before that replaces it: receivers then keep the older name for at most its time to live.

- The default name of an input stays its own when it has got another one: the list 0x2000 has it, 0x2010 the given one, and discovery answers for
  both. So a subscription by number survives a new name, and the default is never taken back.
- The list of our channels in discovery goes out in two packets when the names are long, the list of the outputs (0x3000) in pages, result 0x8112.
  All other lists fit one packet with the longest names; a `_Static_assert` keeps 0x3200 so.

### OUT switch

Read once, at power-up, by `mode.c` of the sd16 target, into `dev.position`. It chooses two defaults and nothing else (`device.h`); turned while the unit runs it changes nothing.

| Position | Address | Sample rate |
|---|---|---|
| 1-8 | found by itself: DHCP, else 169.254.x.y | 48 kHz |
| 9-16 | found by itself | 96 kHz |
| 17-24 | **192.168.11.99**, mask 255.255.255.0, no router: `SWITCH_IP` in `address.c`, nowhere else | 96 kHz |

- Gain and 48 V work in every position. There is no safe mode and no lock by the switch, unlike in the sd16 target.
- `main.c` sets the rate before the unit says a word on the network and before the audio opens for the first time.
- A rate set by a controller wins until power-off; clear and factory settings go back to that of the switch.
- Multicast flows are possible in every position, and none exists until a controller makes one.

- The fixed address is asked for three times, a second apart, and taken two seconds after the last question, so 4 s after the link. No DHCP server gets a word.
- If somebody answers for it, or asks for it at the same moment, it is not taken: the address is found by itself, and the page says so in the row "Given by".
  It is also given up when somebody claims it later: a switch may pass nothing on for the first half minute, so the questions may never have arrived. That is a new address
  in the middle of a show, but two units with one address work even less. Then it is left alone until the cable was out or the unit restarts.
- All units on 17-24 want the same address: one of them has it, the others find their own.
- What a controller says wins until power-off, a fixed address and "automatic" alike; it is not asked for first, as before. Clear and factory settings go back
  to the switch. A controller is told "fixed" for the address of the switch, with its mask, and "automatic" when it could not be taken.

### Address, restart, clear

- `address.c` stands between `main.c` and `net.c`. Automatic: `net_tick()` as today. Fixed: DHCP and link-local are told once that there is no link
  (`dhcp_second(0)`, `linklocal_second(0)`), after which neither answers nor acts; `tcp_tick()` every turn; the address is set while there is a link and taken
  away without one. No file of the sd16 target changes for it. It also says which mask and router are in use, for records and page.
- An address is taken at once, not at the next restart. Refused: first byte 0, 127 or above 223; a mask that is not in one piece or outside of /8 to /30; host part all
  zeros or ones; a router other than 0 outside of the net. The answer is record 0x11 with what is in force.
- Restart asked for by a controller = the cable out for 2 s, for the network part only: the existing path of `net_turn()`. It begins 0.3 s after the request, so that the last answers
  still leave. Settings, subscriptions, gain and 48 V stay.
- Clear and factory settings: subscriptions, names, labels, latency, rate, preferred, our multicast flows and, unless the request says to keep it, the address go back to their
  defaults, then a restart. Gain and 48 V are not settings of the network: they stay as they are.
- **No request of a controller calls `sg_phantom_set()`**, directly or not. These packets have no password; the web request with its confirmation stays the only way to 48 V.

## 7. Left out

| Left out | What happens instead |
|---|---|
| Keeping subscriptions and settings over a power cycle | the controller patches and sets again (a preset does it): no safe place to store them (section 9.1) |
| Name server | not kept, and shown as none: nothing here asks one |
| Multicast flows to a group of the controller's choice, the newer requests for them (0x2601) | refused; the group is always ours, 239.255.x.y |
| Fan-out beyond 8 flows or 32 slots | the request is refused with "no room" |
| Packets of 4 samples or less, more than 16 | below 8 refused; 16 sent to whoever asks for more |
| AES67, PTPv2, device lock, other encodings than 24 bit | not offered |
| Event log and LV1 fields on the web page | not in our page; `GET /e` gives the transmit flows instead of the log |
| "Switched", the second port as a switch | the gateware forwards nothing. A controller is not offered the choice |

Kept: 16 transmit channels, 12 receive channels, patching both ways, reception of multicast flows of others, the web page with gain and
48 V and its safety rules.

## 8. Safety

- 48 V off after every start, switching it on needs `?confirm=yes`, the input is silent until 1 s after the controller has read it (`sg_mute.c`).
- The gateware drives the preamps from the release by the firmware on, once the switch has been read, and until the processor starts again (`pre_en` in `top.v`); then not before a
  new release **and** a new word of the controller. The OUT switch locks nothing (the owner's decision of 2026-12-24).
- Outputs silent until `clk.locked`, twice over: `AUD_CTL`, and `outputs.c` for the converters. After that they stay silent until the
  flows have settled (section 6, Order): **Software** for `settle.c` itself (`settletest` of the sd16 target), **Simulated** in our
  main loop with its waits shortened (`make test-system`).
- **No request of a controller reaches gain or 48 V**: these packets have no password. **Software**: right, damaged and random datagrams for every port
  that a controller uses leave both as they were, with the files that the unit has (`make test-requests`).
- A change of the sample rate: the level of all 12 outputs is down and has faded before anything of the clocks moves (section 6).
- **Simulated**, gateware and firmware together (`make test-system`): the first message to the preamps has 48 V off and no later one
  has it on before the confirmed request; an input fades to silence when its 48 V is switched; the outputs stay at 0 until a flow
  has settled, and go back to 0 when a better clock takes over and ours is not locked to it yet, although the sender goes on; no
  audio packet leaves then either.
- **Simulated**, gateware alone: no packet starts and no output leaves 0 before `AUD_CTL` opens; when it closes the outputs only fade, in 255 samples
  at most, and stay at 0 while packets go on coming; after it opens again with another time nothing old is played (`make test-audio-rx`,
  scenes `switch` for the closing and `rate` for the opening, where old samples would be played if the rings were not emptied; `make test-audio-tx`). The preamps off until the release, although a word has come, off again when
  the processor alone starts again, and on in every position of the switch, at the pins: `make test-top`; with the firmware: every test of the whole system.

## 9. Version 0.2.0: the contract

Written before the parts. What was built of it is in sections 1 to 8 now; numbers say how they were found. Wire layouts:
[protocol-notes.md](protocol-notes.md), "Setup from a controller".

### 9.1 Decided

| Wish | Decision |
|---|---|
| Endless question 0x3200 | record laid out again with every 32-bit object on a multiple of 4, lowest free flow first, answered as version 0x2801. The cause is **inferred**; only Dante Controller can confirm it |
| Receivers 09 to 12 | in. Same reception, mute, level and settling as outputs 1 to 8; then two AES3 pairs |
| 96 kHz | in, and 44.1 and 88.2 kHz: the gateware does not depend on the rate, the firmware has a row for each in one table |
| Address, rate, latency, names, labels, preferred leader, restart, clear | in, from the controller |
| Any of it kept over a power cycle | **Left out**: no safe place. The flash shares clock and data with the original controller, which drives both lines while the box runs; a garbled command can erase the image or set the page size for good. That the box cannot become unbootable by it cannot be shown |

What follows from the last row: a setting holds until power-off. It survives a cable that was out, a change of rate and a restart
asked for by a controller. Power-off gives the defaults back: address and sample rate as the OUT switch says (section 6), 1 ms, default names, not preferred. A wrong
fixed address is therefore cured by switching off and on. No record says that something is stored, and the page says "until power-off".

Limits in numbers:
- **Latency at 88.2 and 96 kHz: 1 or 2 ms.** 256 dates are 2.7 ms at 96 kHz; 512 dates for 12 outputs need 9 block RAMs in place of 5, 36 in all.
- **At 88.2 and 96 kHz all 16 inputs go to one receiver**, about 51 Mbit/s with 4 channels of 16 samples; to two it is 102 on a line of 100.
- **Nothing is plugged into the ULTRANET sockets** before they are measured. That the four balls lead there is inferred.
- Program memory: a fifth memory of 8 KB beside the ring of outputs 9 to 12 would need 34 block RAMs. So the fifth is a half one.

### 9.10 Budgets

| | Now | Limit for 0.2.0 | Expected |
|---|---|---|---|
| Slices, placed | 7,088 | 8,200 of 11,264 | 7,700: AES3 157 and DAC speed 55 synthesised alone, the rest estimated |
| Slices as XST estimates them | 6,528 | 7,500 | 7,100, **synthesised: 6,935** |
| Block RAMs | 28 | 32 | 32, **synthesised: 32** |
| 100 MHz | 0.197 ns to spare | constraint met | open: only place and route can tell |
| Program | 31,264 | **36,864, at most 36,350 before the review** | 34,400: 33,100 for a trial with 12 outputs, two rates and a rough mock of the settings, 1,300 for the rest |
| RAM, data | 3,288 | 5,120 | 4,600 |
| Page, packed | 5,071 | 5,600 | 5,400 |
| Image | 290 pages | 291: the whole FPGA uncompressed, 594,412 bytes | 290 or 291. **291 is one more than was ever written** |

If the program does not fit, these go, in this order: the second form of the request for output labels (0x3401), 44.1 and 88.2 kHz (table rows), clear and factory settings.
Never a check, a mute or a test.

### 9.11 Tests that prove it

| Function | Test | Level |
|---|---|---|
| 0x3200: every 32-bit object on a multiple of 4, flow 1 first, version 0x2801, the example of protocol-notes.md byte by byte, lists of 1 to 8 flows | `test-rx`, `test-control`, `test-netaudio` | Software. The end of the endless question: Dante Controller only |
| Long lists: 12 outputs with names of 31 characters come in pages, 0x8112, nothing cut | `test-rx` | Software |
| Outputs 9 to 12: exact samples, same date as 1 to 8, gap, fade, silence while `AUD_CTL` is 0 | `test-audio-rx` | Simulated |
| AES3 at the four balls: valid stream, right samples, channel status of each rate | `test-top` with the decoder `base/sd16/tests/sim/aes3.py` | Simulated |
| Copy of 12 x 64 followed by the next long packet, and by the shortest frame | `test-audio-rx` | Simulated |
| 44.1, 88.2 and 96 kHz both ways, packets across a second, the fullest transmit table that section 6 allows with the processor sending 842 bytes all the time | `test-audio-tx`, `test-audio-rx` | Simulated |
| 48 kHz: packets, instants and headers as before | the scenes of today, unchanged | Simulated |
| Rate change at the pins: DAC register 0x03 = 0xC1 above 48 kHz and 0xC0 back, ADC samples right, outputs 0 from before the change until the audio opens | `test-top` | Simulated |
| Preamps off until the release and after a restart of the processor, whatever the OUT switch says | `test-top` | Simulated |
| Follower at each rate; change of rate as follower and leader: time kept within a sample, lock again | `test-follow`, `test-clock` | Software |
| Admission of flows above 48 kHz, refusals | `test-txflow` | Software |
| Multicast flows: header as a real unit's, records found by our own receiver, by netaudio and by Avahi, life through address, rate, name and time, damaged requests | `test-txgroup`, `test-control`, `test-requests`, `test-netaudio`, `test-avahi` | Software |
| A multicast flow in the whole system: every sample, none without a locked clock, again once it is locked | `test-system` | Simulated |
| Each setting: the question changes nothing; a set does; damaged, short and out of range ones do not; answer and record; back to the default | `test-control`, `test-requests` (random datagrams) | Software |
| 48 V: no datagram on 4440, 8700, 8800 or 4455, random or valid, changes `sg_phantom()` | `test-requests` | Software |
| All settings of a controller in the whole system, with audio at 48, 96 and again 48 kHz | `test-setup` | Simulated |
| A controller that asks without end: audio, clock, what is dropped | `test-flood`, `test-queue` | Simulated |
| Fixed address of the OUT switch on 17-24: asked for, taken, refused in every way that somebody can have it, given up, cable, a controller's word, clear | `test-web`, `test-control`; with the gateware: `test-switch` | Software; Simulated |
| Each position: address, rate from the first packet on, two multicast flows made, used and ended, none before; the switch turned while the unit runs | `test-switch`; defaults after clear: `test-control` | Simulated; Software |
| Fixed address: no DHCP, announced, cable out and in, back to automatic; `test-net` of the sd16 target unchanged | `test-web` | Software |
| Common page: ours has 28 sockets; SoundGrid page and program identical before and after | `test-page`, and a comparison of the files | Software |
| Whole system: 96 kHz asked for by the controller while 48 V is on and an output plays; silent through it, plays again, 48 V message unchanged; outputs 9 to 12 | `test-system` | Simulated |

### 9.12 Files, one owner each

| Owner | Files |
|---|---|
| **GATEWARE** | `rtl/`, `ise/`; `sim/` but for the files below. `sim/board.c` is the program of the gateware bench and belongs here |
| **FIRMWARE** | `fw/` with `hal.h`; `tests/`; `sim/system.mk.txt`, `sim/test_system.py`, `sim/cosim.py`, `sim/peers.py`, `sim/cost.mk.txt`, `sim/cost.c`, `sim/tb_cost.v`; `boxes/behringer-sd16/aoip/base/web/`; `base/sd16/fw/web/soundgrid.txt`, only to move parts into the common page; `README.md`, `docs/protocol-notes.md` |
| Sections of this file | GATEWARE: 3, 4, 5 and the table of block RAMs in 2. FIRMWARE: 1, 6, 7, 8 and the rest of 2 |
| Nobody | `docs/state.md`, until both are joined. Everything else of `base/sd16`: a need there is reported, not built |

Between the two:
- `soc.v` keeps the names of its ports; new ones are outputs, so `tb_cost.v` compiles with either version. Module `soc` and `top` lose `ROM_PARTS`.
- `tb_top.v` with SYSTEM writes, beside the files of today, `aes.txt`: the changes of the four wires, in the format of `base/sd16/sim/tb_top.v`, for `aes3.py`.
- `hal.h` keeps every name of today; new: `AUD_AES_RATE` = 28, `AUD_PEAK_SEL` = 29, `R_ST` written as the rate, and `hal_pos(st, cycles, factor)`, `factor` being the last
  column of the rates in section 6: `board.c` is linked without the table of the rates. `POS_RX_LATE` and `POS_TX_EARLY` stay as they are, for 48 kHz. **The first commit of FIRMWARE** is this
  change, with the two calls of `hal_pos()` in `sim/board.c` (factor 50332); GATEWARE leaves those two calls alone and changes the rest of that file.
- Whoever ends last runs `make test-system`.

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
