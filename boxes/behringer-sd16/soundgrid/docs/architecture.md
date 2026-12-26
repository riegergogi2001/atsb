# Architecture of the SD16 firmware

One FPGA image holds the gateware and the program of a small soft processor. The original controller of the stagebox and its firmware (3.1) stay in place. The design comes from that of the
[SD8](https://github.com/normanalie/OpenStagebox/blob/2a363a0091e49d613119c7bcf77ef9aa0b872a49/docs/developer/firmware-architecture.md); this page describes what the SD16 does. File names are those below [`boxes/behringer-sd16/soundgrid`](../README.md). Words with a special
meaning are in the [glossary](../../../../docs/glossary.md), the status of everything in the [validation status](validation.md).

## Who does what

```mermaid
flowchart TB
  PA[PHY port A] & PB[PHY port B] <--> PS[rmii_in, port_select<br/>one port in use]
  PS --> RXQ[eth_rxq<br/>control, IPv4, ARP] --> SOC
  PS --> AUD[audio, play_bank<br/>streams, jitter buffer]
  SOC[soc: rv32i, 28 KB program<br/>RAM, registers] --> TXQ[eth_txq] --> PS
  SOC -- configuration --> AUD
  AUD --> PS
  AUD <--> LEV[level, meter, cut_watch] <--> ADDA[adda<br/>converter link] <--> CONV[CS5368 x 2, CS4385]
  LEV --> AES[aes3_tx<br/>outputs 9 to 12]
  SOC -- rate, trim --> SC[sample_clock] --> PLL[CS2000 PLL] --> ADDA
  MCU[Original controller] <--> BUS[mcu_bus] <--> SOC
  BUS -- gain, 48 V --> PRE[Relays, 48 V switches]
```

- **Audio never passes through the processor.** It only tells the audio block which streams to send, receive and play.
- **The original controller goes on doing its work**: it sets up the PLL and the converters, drives the LEDs, reads the OUT switch, and moves the gain relays and 48 V switches. It talks to
  the FPGA as to the image of the manufacturer (`rtl/mcu/mcu_bus.v`).
- **The program is one loop without interrupts** (`fw/main.c`): a received frame, the control plane, the periodic work.

| Part | Files |
|---|---|
| SoundGrid control plane, no access to the hardware, compared on the host with a reference | `fw/sg*.c`, `fw/servo.c`, `fw/identity.c` |
| When and how the audio block is programmed; when the outputs may be heard | `fw/audio.c`, `fw/outputs.c`, `fw/settle.c` |
| Mode, address, LEDs, receive phase | `fw/mode.c`, `fw/led.c`, `fw/rxphase.c` |
| IPv4 and the web | `fw/net*.c`, `fw/web*.c`, `fw/events.c`, `fw/peaks.c` |
| Registers seen by the program | `fw/hal.h`, memory map in `rtl/soc.v` |
| Registers of the audio block | top of `rtl/audio/audio.v` |

## The way of a sample

**In**: XLR → gain relays → CS5368 → `adda.v` → `level.v` (digital trim) → 32-bit float → transmit buffer → packet in `audio.v` → PHY.

**Out**: PHY → `audio.v` (address, token, stream and check sequence) → `play_bank.v`, the jitter buffer → 24 bits → `level.v` (fades, +18 / +24) → `adda.v` → CS4385 → XLR, or `aes3_tx.v`
for outputs 9 to 12.

Every sample has a **date**, the value of the sample counter of the clock master when it was taken. A receiver plays it a fixed time after its date, so packets may come early, late or in any order:
80 samples at 44.1 and 48 kHz, 160 at 88.2 and 96 kHz, 1.7 ms both.

## The clock

The 16 MHz crystal → `sample_clock.v`, rate + trim → word clock → CS2000 PLL, times 512 → converters. The same counter dates the packets, so network and converters cannot drift apart.

- **Master**: the trim is 0 and the crystal is the reference of the whole network. A beacon goes out 10 times a second with our counter.
- **Slave**: ten precise exchanges give the offset to the counter of the master, then `servo.c` sets the trim from the beacons.
- The place where a sample is handed over in the converter frame depends on the moment when the PLL locks. The program has the frame **seated** half a sample away from the critical points before it opens
  the outputs (`rtl/audio/adda.v`).

## The start-up

1. The FPGA configures itself. Preamps locked, outputs of the relays and 48 V switches off (ball L2 high).
2. The processor starts, with 48 kHz as the local clock. Nothing is sent on the network.
3. The original controller sets up the PLL and the converters and reports the OUT switch (register `0x0E`). No report within 15 s: error mode.
4. The switch has not moved for 1 s: the mode is fixed. The Ethernet address comes from the Device DNA of the FPGA and the mode.
5. Except in safe mode, the program releases the preamps.
6. SoundGrid, DHCP and the web page begin.
7. The converter frame is seated, and "normal operation" is reported. The controller opens the analogue outputs 0.9 s later.
8. The outputs fade in once a received stream has run for 3 s without a fault.

## 48 V and gain

A command, from LV1 (`fw/sg_preamp.c`), the web (`fw/web_api.c`) or JTAG, only changes the state that the program keeps. From there to the switch, **every one of these must be true**:

| Condition | Where |
|---|---|
| The program has written the key `PRE_KEY`. It does so once after the start, never in safe mode or in error. A restart of the processor takes it back | `fw/main.c`, `rtl/soc.v` |
| The OUT switch is not on 17-24, as the controller last reported it. On 17-24 the relays and 48 V go off at once | `pre_en` in `rtl/top.v` |
| No lock: 1 s on 17-24 locks until power-off | `pre_lock` in `rtl/top.v` |
| The original controller has read the message in its mailbox and sent the word for the relays, exactly 144 bits after it had chosen that destination | `rtl/mcu/mcu_bus.v` |
| The FPGA has sent these bits on itself and latched them, since the key was given | `rtl/mcu/mcu_bus.v` |
| Bit 27 of register `0x0E` of the controller is 1 | `soen_q` in `rtl/top.v` |
| Bit 16 of JTAG register 0 is 0, and the image was not built with `VARIANT=no-preamps` (`NO_PREAMPS`) | `rtl/top.v` |

- **At power-on everything is off** and stays so until a command comes. Nothing is stored.
- The state is one word for all 16 inputs, so every change sends all of them.
- The controller reads the mailbox only while it is told that port A has a link. It is told that for the port in use, A or B.
- **Restart of the processor alone** (its reset follows the clock manager of the FPGA, so a disturbance of the supply or of the clock can do it):
  everything starts at 48 V off and 0 dB. The relay outputs go off at once and stay off until the controller has taken a message written
  after that and its new word is latched. An older message that waits is thrown away.
  The audio packets stop at the same moment, so the drop of the 48 V does not reach the network (`restart` in `rtl/audio/audio.v`).
- `fw/sg_mute.c` keeps an input silent around a change of its 48 V, until 1 s after the controller has read that command. It opens after 31 s if the controller
  has not read it. Other commands do not lengthen the silence.
  It only watches the command and can neither cause nor delay one.
- In safe mode LV1 still shows and changes the settings kept by the program; the web shows them, and answers 423 to a gain or to 48 V on. They have
  no effect, and the digital trims stay at 0 dB.

## Registers over JTAG

Written with [`sd8_poke.py`](../../../../tools/diagnostics/sd8_poke.py) (USER2), lost at power-off. The tool knows channels 1 to 8 for `preamp`; for 9 to 16 write register 1 itself. **Register 1 switches 48 V on a real input.**

| Register | Bits | Meaning | Used in |
|---|---|---|---|
| 0 | 0 | 1, the default: the first data bit comes one BCLK after FS | `rtl/audio/adda.v` |
| 0 | 1, 2 | instant at which the ADC bit is taken, see the table in [88.2 and 96 kHz](#882-and-96-khz) | `rtl/audio/adda.v` |
| 0 | 4 | MCLK at 512 x Fs, for a test | `rtl/audio/adda.v` |
| 0 | 9:8 | reset of the converters: 0 as the controller says, 1 released, 2 held | `rtl/top.v` |
| 0 | 12 | inputs 1 to 8 straight to outputs 1 to 8 | `rtl/top.v` |
| 0 | 13 | square wave at -20 dB on outputs 1 to 8, 1 kHz at 48 kHz | `rtl/top.v` |
| 0 | 16 | gain relays and 48 V off | `rtl/top.v` |
| 0 | 17 | "normal operation" forced: the analogue outputs open. Does **not** release the preamps | `rtl/top.v` |
| 1 | 31:24, 19:16, 7:0 | a preamp command: number, carried out when it changes; channel from 0; bit 7 48 V, bits 6:0 step of the relays, 0 to 19. Through the same locks as every other command | `fw/main.c` |
| 2 | 15:0 | test signal, a sine at -24 dB, instead of these inputs, to the network only | `fw/main.c`, `rtl/audio/audio.v` |

State, firmware console and controller console are read with [`sd8_read.py`](../../../../tools/diagnostics/sd8_read.py) (USER1). Most of it is also in the [status record](../../../../docs/protocols/soundgrid/ionic-16.md#status-record-of-the-sd16), over the network.

## Processor and program memory

The processor (`rtl/cpu/rv32i.v`, our own) runs RV32I with the compressed instructions of RV32C, at 16 MHz, without interrupts.
`rtl/cpu/rvc_expand.v` makes a 32-bit instruction of each compressed one before it is executed; the rest of the processor does
not know the difference. The memory still gives whole words: the upper half of the last one is kept for the next instruction.

| | 32-bit instructions only | Compressed, and a global pointer |
|---|---|---|
| Program without the web page, GCC 16.2.0 | 22,822 bytes | 17,166 bytes |
| Program with it | 30,118 bytes, does not fit | 27,844 bytes, and 3,584 of the page beside it |
| Turn of the main loop without a frame, median | 2,278 cycles, 142 us | 2,151 cycles, 134 us |
| Turn with a frame, median / longest | 8,358 / 14,508 cycles | 8,033 / 14,065 cycles |
| Arrival of a frame to the start of the answer, median | 7,788 cycles, 487 us | 7,270 cycles, 454 us |

Simulated without the web page (`make loop-time NET=0`, scenario `ionic`, delays shortened). The memory has 28 KB, 14 block
RAMs in one column (`rtl/cpu/prog_rom.v`). With them all 32 block RAMs of the FPGA are in use. The size in the
FPGA is Pending: Yosys counts 212 LUTs and 16 flip-flops more, about 150 slices as densely as this design is packed.

Another version of GCC can give a larger program. With the web page only 128 bytes are free: if it does not fit, use GCC 16.2.0, or build with `NET=0`.

## Port B

What it does: [using the SD16](user-guide.md#port-b-the-backup-of-port-a). How it is built: `rtl/eth/rmii_in.v` receives each port with a phase of its own, `port_select.v` holds the rule and hands over between two
frames, `sg_listen.v` hears SoundGrid on the port not in use. The program has no part in the choice. After a change it looks for a receive
phase again if nothing is heard, and announces its IP address once.

## Web page and IPv4

DHCP, a link-local address when no server answers, a fixed address with the OUT switch on 9-16, `ping`, a page with the controls of the unit, and an HTTP interface, both without login:
[what they do](web-page.md).

- **Part of the normal image.** `NET=0` leaves it out, in the program (`make fw NET=0`, folder `build/fw-no-net/`) and in the image
  (`NET=0 make firmware BOX=behringer-sd16 FIRMWARE=soundgrid`, named `behringer-sd16-soundgrid-no-net.bit`). Both must agree: the parameter `NET` of `rtl/top.v` lets IPv4
  and ARP frames through the receive queue. `build_remote.sh` sees to it.
- **Room.** The program takes 27,844 bytes of 28,672, and 17,030 without the page. RAM: 444 bytes free above the 2 KB of the
  stack, 1,052 without; the deepest stack seen is 720 bytes. What the compiler puts into its callers decides about 1 % of the size either
  way: `APART` in `fw/util.h` and `NET_FLAGS` in `fw/Makefile` settle it, both found by measuring.
- **SoundGrid comes first.** The queue takes an IPv4 or ARP frame only while fewer than 2 frames wait, so 14 of its 16 places
  stay free for SoundGrid. The main loop handles one frame a turn, sends one at most, 566 bytes, and never waits for the transmitter.
  In the last 10 ms before the date of a configuration these frames are dropped: the last 8 belong to `fw/audio.c`.
- **Time.** At most 2 ms for a frame, from the start of the turn: `make test-top` fails above it. Worst cases in the complete-system simulation, with
  audio: 1.6 ms for a received segment made to cost time (lines of a few characters, a Host without end, TABs), 1.5 ms for a part of the details,
  1.3 ms for one of the state, 1.1 ms for one of the page, 1.1 ms for a DHCP answer, 0.7 ms for a DHCP question, 0.4 ms for an echo of 590 bytes,
  0.1 ms for ARP. With numbers of nines only, more than any value can have, a part would take 1.9 ms. So the state goes out in 5 parts and the
  details in 3 (`fw/web_state.c`), and the loop over a request (`web_feed()`) reads each byte once. Another version of the program can be 8 %
  faster or slower, by the way the compiler lays it out. A segment has 256 bytes at most (`NET_MSS`), because every byte is looked at; longer
  ones are dropped. A control frame that comes behind two of the costliest ones, with a state to send as well, waits about 5 ms
  (added up, not measured). Without the page the longest turn, a switch of configuration, already takes 8.8 ms. Beacons and
  synchronisation replies get their time from the gateware when they leave, so it stays right.
- **Requests that change something** (`fw/web_api.c`) end in the functions that the commands of LV1 use, so the lock, the silence around a switch of 48 V and
  the order of relays and trim are the same for both. A request is carried out when it is complete, and once: sending its answer again does not repeat it.
  A host that never hears the answer repeats its request for minutes; such a copy is refused, by the last connections remembered and by its
  age, 4 to 8 s (`fw/net_tcp.c`). What LV1 itself last sent is kept (`sg_host_gain()`), because LV1 is not told of a change.
- **The fixed address** (`net_fix()` in `fw/net.c`) is no second way to an address: `net_linklocal.c` tries it first, as it does with every address
  of our own choice, and nobody asks for a server. When it is taken, the next one tried follows from the Ethernet address, so that two units which
  both had to give it up do not go on alike. The main loop asks `mode_step()` on while the unit runs, so a turned switch counts after 1 s; only this address and
  `web_locked()` follow it. Another firmware of the box that uses these files can call `net_fix()` with an address of its own.
- **An address set on the page** (`fw/net_choice.c`) is tried while the old one goes on, then given to `net_fix()`. A request at the new address confirms it, else the one before
  comes back after 60 s. The switch is asked on every turn of the main loop, and only a change of its position ends the choice. The rights of 9-16 hang on the switch,
  not on having a fixed address (`choice_setup()`).
- **Who may set gain and 48 V over the web** is decided in one function, `web_locked()` in `fw/web_state.c`: the requests ask it when they are
  carried out (423), and the page reads its answer as `locked`. They are refused while the preamps are not driven, and while a host uses the unit
  (`sg_hosted()`: claimed, and its presence heard in the last 10 s; LV1 sends it 5 times a second), but not in the position 9-16.
  A host without a claim counts too, when both signs come from its address: it polls the clock (`clock.get_status`) and it says that it is there
  (`host_sign()` in `fw/sg.c`). A real device keeps its owner without a limit (WavesProtocol, byte map 10.10), so a computer that takes the place of
  the owner never gets the claim. Presence alone comes from every LV1 of the network, and the live view of ATSB Flasher polls without it.
  What the SD16 answers does not depend on it.
- Files: `fw/net.h` has the map. The page is `fw/web/page.txt` with `style.txt` and `script.txt`, packed by `fw/web/pack_page.py`. Most of it lies beside the
  program in the ninth bits of the block RAMs (`rtl/cpu/prog_rom.v`, `fw/page_rom.c`), the rest in the program. What it reads is described in `fw/web_state.h`. `fw/event_watch.c` decides what goes into the event log, `fw/events.c` keeps it. The peaks of the meters are kept for two readers (`fw/peaks.c`), because a read clears them.

Open: the timing of the gateware at 100 MHz with it, and a real DHCP server.

## Digital outputs

What they are: [using the SD16](user-guide.md#digital-outputs).

- Gateware: a second playback memory of 4 x 256 samples (`rtl/audio/play_bank.v`), 8 more steps of the sequencer after those of
  outputs 1 to 8, and the transmitter `rtl/audio/aes3_tx.v`, which runs on the clock of the converters.
- Cost, estimated with Yosys and not with ISE: 2 block RAMs, about 600 flip-flops and 600 LUTs, 3 to 4 % of the chip. At 100 MHz only
  what the number of outputs asks for: the choice of the memory, 4 flags, one more bit in the map.

## 88.2 and 96 kHz

- The word clock is the sample rate itself and the audio PLL still multiplies it by 512, so everything in the converter
  link runs twice as fast. MCLK becomes 128 x Fs, from which the CS5368 finds double speed by itself. The CS4385 is
  told: three SPI writes by the FPGA (`rtl/mcu/dac_speed.v`), after each set-up by the original controller, while the
  analogue outputs are muted.
- **The LV1 server first, a recorder beside it as far as the line goes.** Above 50 kHz 16 inputs take up to 63 of the 100 Mb/s, so two
  receivers of all of them do not fit. The server gets all of its audio, whatever its place in the list, and the streams without
  channels, which carry the clock, go to everyone. What is left, up to 96 Mb/s in all and 4 streams, goes to the others in the order of the
  list, whole streams only, and is sent after the audio of the server and the clock; the rest is refused in the answer to `set_config` (`0x27`). What the wire carries is counted, headers and
  gaps too (`tx_begin` and `tx_take` in `fw/sg_config.c`). The server is the one that sends us a stream marked as coming from a server, else
  one whose stream is not marked as going to a computer driver, else the one with the most channels, else the first.

  | Inputs to a recorder at 96 kHz, beside LV1 with | 8 inputs (SD8) | 16 inputs, as 11 + 5 or 10 + 6 (SD16) |
  |---|---|---|
  | 8 samples a packet (LV1 network buffer 40, 56) | all 8 | a stream of 5 |
  | 16 samples (80, 112) and 32 (160, 224) | all 8 | a stream of up to 11 |

  These are for a recorder with 32 samples a packet, as the SoundGrid driver of a computer has it.
- **LV1 may not show a refused stream.** At 48 kHz, with an earlier limit of 2 streams, the missing channels were simply
  silent. A recorder that asks an SD16 for more than fits gets the first stream and silence on the others: patch it 8 channels,
  which come as one stream.
- The outputs play 160 samples behind the clock, the same 1.7 ms as 80 samples at 48 kHz, and stay silent after a change of
  rate until the stream has settled, 3 s.

### Return of the ADC data

The weak point is the return of the ADC data. The CS5368 only promises its bit from 5 ns before to 5 ns after the
rising edge of BCLK at its own pin, and that instant comes back to the FPGA one round trip later. The bit is taken
10.2 ns after BCLK rises in the FPGA, which is right for a round trip between 5.2 and 15.2 ns; the estimate is 5 to
15 ns. Bit 2 of JTAG register 0 takes it on the edge itself instead, and clearing bit 1 half a bit later:

| JTAG register 0 | 96 kHz: taken after BCLK rises | 48 kHz |
|---|---|---|
| `03` (default) | 10.2 ns | 0 |
| `07` | 0 | 20.3 ns |
| `01` | 30.5 ns | 40.7 ns |
| `05` | 20.3 ns | 61.0 ns |

The gateware counts the converter frames in which one of the 8 bits after a sample is 1 (register `0x7C`, bits 15:0): the
CS5368 is taken to send zeros there, so each one is a misread frame. The same register changes the capture instant from the
program: 1, 2 and 3 give the instants of `01`, `07` and `05`. Simulated (`make test-adda`); the program only reports it.
**On the unit, read the counter first at 48 kHz: it must stay at 0. If it does not, the converter sends something else in
these bits and the counter means nothing.**

At 44.1 and 48 kHz the bit is taken on the edge that raises BCLK. With 9.3 ns from the clock to the pad and 2.1 ns of set-up (slow
corner, `ise/pads.txt`) that is 11.4 ns plus the board and cable delay before the ADC sees the edge, and the data sheet
promises the bit only 5 ns before it. In quad speed, with a BCLK of 18 ns, the same part has its bit ready 13 ns after
the previous rise at the latest, or 4 ns after the fall. At 48 kHz that is more than 30 ns before the rise, so about 17 ns are left.
This is an inference, not a promise. The next instant, `07`, would rely on the hold time instead, where only 5 ns are sure.

### Timing at the converters

At the pads, from the edges in simulation; the pads differ by less than 0.1 ns (`ise/pads.txt`), cable and duty cycle not included.
A seat changes none of these figures, and no period of MCLK or BCLK is cut or stretched by it.

| | wanted | 44.1 kHz | 48 kHz | 88.2 kHz | 96 kHz |
|---|---|---|---|---|---|
| FS before BCLK rises | ADC 20 ns, DAC 5 ns | 44.3 | 40.7 | 33.2 | 30.5 |
| FS after BCLK rises | DAC 5 ns | 44.3 | 40.7 | 11.1 | 10.2 |
| DAC data before BCLK rises | 3 ns | 44.3 | 40.7 | 22.1 | 20.3 |
| DAC data after BCLK rises | 5 ns | 44.3 | 40.7 | 22.1 | 20.3 |
| ADC data: board and cable, both ways, at most (slow corner) | | see above | see above | 4.7 | 3.8 |

### A sample that comes just when it is due

The jitter buffer is written at 100 MHz and read at 16 MHz, two clocks that nothing ties together. A block RAM may give any value when both meet in one
word (UG331, 3 ns before or after), up to full scale, or be left with one. So the slot of the date being played is never written (`rtl/audio/audio.v`).
That date is taken over once per sample, so nothing can move it within one: a new playback delay, an offset after a resynchronisation and the
servo all act at the next sample. It is known at 100 MHz within 40 ns, a write on its way lands 40 ns later, and the first slot is read 1 us after
the change. A sample left out is a gap like any other: the last value fades out over some 40 samples, and what follows fades in over
128. A network whose packets come with any time to spare never gets there. Simulated (`make test-conflict`).

### Seat of the converter frame

The DAC samples arrive in cell 128 of 256 after a seat, and at 88.2 and 96 kHz in 128 or 129: MCLK takes two cells there, and FS
must rise in the same half of it every time. The CS4385 asks for no phase between its clocks, only for synchronous ones; the CS5368
wants them derived from MCLK. A constant relation is kept because the CS5368 may be noisier in double speed when edges of the serial
port fall on its sampling instant: it must not differ from one start to the next.

The cell read afterwards moves by the 62.5 ns steps of the 16 MHz side (0.8 cells at 48 kHz, 1.5 at 96 kHz) and by half a cell of
resynchronisation. The sound does not: BCLK, FS and MCLK come from the PLL alone.

Cells of arrival at which samples are spoilt, found by moving the PLL over a whole sample in steps of 5 or 10 ns (`tb_adda_seat.v` with
`-DNOSEAT`), and the way there from the cells a seat leads to, with an ideal PLL:

| | 44.1 kHz | 48 kHz | 88.2 kHz | 96 kHz |
|---|---|---|---|---|
| Outputs spoilt | 255, 0 | 255 | 254 to 0 | 255, 0 |
| Inputs spoilt | up to 5 | up to 4 | up to 8 | up to 9 |
| Read after a seat | 127, 128 | 127, 128 | 126 to 130 | 128 to 130 |
| Free way down, up | 10.8, 11.3 us | 10.0, 10.3 us | 5.2, 5.5 us | 4.8, 5.1 us |

A seat loses the ADC frame that it cuts, and the one before if that was just being handed over; never a part of a frame. The inputs are silent
then, at a start and at a change of rate; at a change of the clock role alone they are not, so the program leaves the frame in place
then, unless it is more than 8 cells from the seat or an ADC frame has been misread (`fw/outputs.c`).

## Known and left as they are

- The FPGA sets the DAC up again, power down included, after **any** selection of the DAC by the controller, also one that
  changes nothing. If the controller selected it regularly at 88.2 or 96 kHz, the outputs would drop out each time. Look at
  the count of its peripheral traffic (`nspi`, JTAG state) on the unit first.
- The FPGA writes the speed of the DAC only after 16 ms without any access by the controller, its register bus included,
  and starts again if it is interrupted. The accesses known (every 40, 100 and 250 ms) leave such pauses. If there were a
  faster one, the DAC would stay in single speed at 88.2 and 96 kHz.
- Ethernet reception starts with sampling phase 1, the one inside the window that the data sheet of the PHY promises. When frames start and none is intact for 2 s, the
  program goes on to phase 3, then 0, then 2 (`fw/rxphase.c`), at most 6 s until a phase that works; the first intact frame
  keeps the phase until the next power-up ([clocking](../../../behringer-sd8/docs/clocking.md)). The change is Simulated
  (`make test-top TOP_SCENARIOS=hears-nothing`); on the unit phase 1 worked at once.
- The place where the samples of the 16 MHz side fall in the converter frame depends on the instant when the audio PLL locks.
  At 48 kHz, 2 phases in 1,042 repeat or drop samples of the inputs for as long as the lock lasts, and 2 those of the outputs
  (Simulated, ideal PLL; a real one has more jitter). A write to register `0x54` while the outputs are muted moves the frame
  half a sample away from both (`make test-adda-seat`: no phase left at 44.1 to 96 kHz, also with a PLL that wanders by
  600 ns), and keeps FS in the same half of the MCLK period, which at 88.2 and 96 kHz is two cells. The program asks for it
  after the 300 ms pause of every start and change of rate or clock role, and reports "normal operation", which opens the outputs, only when the frame has stayed there for 200 ms; it asks again when the PLL drifts
  away, and gives up after 3 s with a line on the console. Simulated (`make test-top`, scenarios `rates` and `drift`). What
  the converters do with the one frame that is cut is Pending.
- Above 50 kHz, when nothing marks the LV1 server and two receivers ask for the same number of channels, the first one
  listed comes first.
- From the change of rate until "normal operation" the inputs are digital silence (`adc_quiet` in `rtl/soc.v`): the ADCs give anything in the wrong
  speed, up to full scale. They stop at once, without a fade, and come back in 512 samples. A change of the clock role alone leaves them on.
- At a change of rate the clock moves first and the new configuration follows. What arrives in between belongs to the
  old rate; it is covered by the silence until the stream has settled, not by the order.

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
