# Validation of the SoundGrid firmware for the SD16

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

State on 2026-12-25. One SD16, revision A, with the Behringer 3.1 controller firmware, and Waves LV1 16.

| Mark | Meaning |
|---|---|
| **Hardware** | observed on the real SD16 |
| **Software** | automated or manual test of the real code, without the stagebox |
| **Simulated** | test against a simulated stagebox, network or host |
| **Pending** | not done |

## Which image ran, and what was seen

Not released. All of these ran on the same unit. The commits are those of the development before this repository, except c371cb9, which is the state
that it was imported from.

| Image | On the unit | What was seen |
|---|---|---|
| an earlier one, then 43cc5f4, then 2d51dfb | 2026-12-23 | the lines below that name them |
| **1.2.0** (11dfb38) | 2026-12-24 | with LV1, clock master at 96 kHz: inputs and outputs work, by ear, and the gain in the box is the one that LV1 asked for, on all 16. **One hour at 96 kHz on port B, a record every 10 s: no error counter moved.** Change of port in both directions. 48 V of input 1 switched on and off. Web page and address by DHCP |
| **1.3.0** (c371cb9) | 2026-12-24, 23:21 | written without a retry. With LV1, clock master at 96 kHz, port A: there is sound, address and netmask by DHCP. **Nearly four hours without a restart, nothing lost, damaged or late**, LV1 connected for part of them. The owner tested it and says that it works; he did not note function by function. No record of this image exists for port B, the other sample rates, the voltage of 48 V and the fixed address |
| **1.4.0** (4a9fbb0) | 2026-12-25, 03:33 | written with 0 errors, on the network 12 s later. **With LV1, clock master at 96 kHz: works, the owner's word.** Gain on all 16 inputs as LV1 asked, 48 V of input 2 on and off by LV1, address by DHCP, web page. 65 packets of each stream were lost in one moment, when LV1 connected; then none, until the cables were pulled. **Change of port in both directions**, see below. This is a first run of minutes. All 70 tests of the simulation suite passed on a62e069, which differs only in the 48 V button of the web page; after that change the host tests and the scenarios `web`, `ionic-9-16` and `setup` ran again. The sources here give the same program, byte for byte, and the same gateware |

A function counts as **Hardware** only where it was looked at, not because the image that holds it ran, and a result with 1.2.0 is not one with 1.3.0. That
holds although the level of 1.3.0 and 1.4.0 is Proven, which says that these images ran and work. "Hardware" below names the versions that did it.

**Open, seen with 1.3.0:** two short cracks on one input with 48 V on and 56 dB of gain. A recording of all 16 inputs shows them on that input alone, as a step that
dies away slowly, with no packet missing. That looks like the analogue side, cable, microphone or 48 V feed; the cause is not known.

In the same run the event log of the unit showed clipping on inputs 1 and 2 and on all outputs, for about five seconds and some three minutes after the
start. That is explained: the owner was plugging jacks in and out at that moment (his word). It is no sign of a fault.

## Item by item

| Item | Status | Detail |
|---|---|---|
| LV1 16 accepts it as an IONIC 16, clock master, audio at 44.1, 48, 88.2 and 96 kHz | **Hardware** | 43cc5f4, by ear, not measured; 96 kHz as clock master with 2d51dfb, 1.2.0, 1.3.0 and 1.4.0 too |
| One hour at 96 kHz without an error | **Hardware** | 1.2.0, port B, LV1 in use: control frames, packets, gaps, check sequences and ADC frames, no count moved. No longer run has been done |
| Gain and 48 V from LV1 | **Hardware** | an image before 43cc5f4, relay steps of 2.5 dB. 1.2.0: gain on all 16 inputs as asked, 48 V of input 1 on and off, in the record. The voltage has never been measured with a meter |
| Clock slave, and a change of the clock role | **Simulated** | `test-sg`, complete system, `ports-slave`; `role`: no input loses a sample while the role changes, new in 1.4.0. On the unit it has only ever been the clock master |
| Reception at the instant of the PHY data sheet, phase 1 | **Hardware**, port A | 2d51dfb and 1.2.0: 0 changes of the phase. The images before used phase 3 |
| Change to another phase when nothing is heard | **Simulated** | complete system, `hears-nothing`; each phase alone, `phases` |
| Converter frame seated before the outputs open, always in the same half of the MCLK period, at cell 128 (88.2 and 96 kHz: 128 or 129) | **Simulated** | `test-adda-seat`, complete system, `rates`, `drift`. On the unit the cell read 127 to 129 with the gateware before this one, 127 to 128 at 96 kHz with 1.3.0 |
| Processor with compressed instructions | **Hardware** | 2d51dfb and every image since run with it. Every code: `test-rvc`, `test-cpu` |
| Faults on the LED of port A, late beacons as clock slave, status record | **Simulated** | `test-mode`, `test-sg`, `test-tunnel` |
| Tool that asks for the status record | **Hardware** | every image from 2d51dfb on answered it; `test-status` |
| Gain in 1 dB steps, -3 to 60 dB: relay step and digital trim | **Simulated** | every value within 0.001 dB in the digital part; relays that move late never take the level above the old and the new gain; accuracy of the relays **Pending** |
| Trim locked in safe mode and in the image without preamps | **Simulated** | complete system, `switch-safe` and `locked` |
| Preamps locked by the position of the OUT switch at any time, also when it is reported late or moved while running; after 1 s there locked until power-off | **Simulated** | complete system, `late-safe`, `moved-safe`; 1-8 and 9-16 reported late work, `late-1-8`, `late-9-16` |
| 48 V: off at start-up, on only from a valid frame, impossible when locked | **Simulated** | off on all 16 after the start in the record of 1.2.0 (**Hardware**); not measured |
| 48 V and gains stay off after a restart of the processor alone, also with an old message unread | **Simulated** | `test-mcu`, complete system, `bumped`, `moved-safe` |
| Outputs +18 / +24 dBu | **Simulated** | exactly half the level, ramp of 1.3 ms |
| Power supply lamps | **Simulated** | bytes of the reply; what the panel shows is **Pending** |
| Lost and damaged packets in the reply that LV1 polls | **Simulated** | what the *Errors* column shows is **Pending** |
| Input silent for 1 s around a switch of its 48 V, the command itself unchanged | **Simulated** | `test-mute`, also with a command that the controller reads late or never, complete system; the thump was never measured |
| Outputs silent until the received stream has run for 3 s without a fault; lost packets while it plays never start this | **Simulated**; a clean start by ear: **Hardware**, 1.2.0 | `test-settle`, complete system, `resume`; the distorted sound at a connection that it is for was heard on the unit before, its cause is not known |
| Inputs silent from a change of rate until the converter link works again: nothing that the ADCs give in the wrong speed reaches the network | **Simulated** | complete system, `rates`, `aes`. How long the silence is with a real PLL is **Pending** |
| No audio packet begins after a restart of the processor alone | **Simulated** | complete system, `restart` |
| Outputs faded before a change of rate | **Simulated** | complete system, `rates`; whether the change clicked before was never noted on the unit |
| Event log, time to spare of the streams, digital silence in good packets | **Simulated** | `test-net`, `test-rxstat`, `test-cuts`, `test-late` |
| Gain, 48 V, output level over the web; refused in safe mode, without the confirmation, and from other web sites | **Simulated** | `test-net`, complete system, `web`. Gain and 48 V were set from the page on the unit with 1.2.0 (**Hardware**); nothing is noted of the refusals |
| Gain and 48 V on refused over the web while a host uses the unit; 48 V off allowed; free 10 s after the last sign of the host | **Simulated** | `test-net`, with the frames of a host; the page in a browser against the program on a computer. Since 1.4.0 also next to a host that works without a claim: a host that only lists the unit, a tool that only asks, the owner gone while another one works, four hosts in every order. **No real LV1 without a claim has been tried.** That LV1 does not follow a change on the web was seen on the unit (**Hardware**, 1.2.0). With 1.3.0 the unit reports the lock while LV1 is there |
| 48 V on with Space or Enter held for 2 s, with the rules of the finger | **Simulated**, new in 1.4.0 | `test_hold.py`: any other key, a lost release, the loss of the focus and the pointer end the hold. Chromium against the program on a computer, also with LV1 coming during the hold. Safari is **Pending** |
| Program memory with the web page in the ninth bits of the block RAMs | **Hardware** | 1.2.0 and 1.3.0 run with it, and the page opens; `test-rom`, `test-cpu` |
| Link-local address, `ping`, web page | **Hardware** | 2d51dfb read only, 1.2.0 with the controls, also over port B. What 1.3.0 changed on the page is **Simulated** (`test-net`, complete system, `web`) |
| Fixed address with OUT on 9-16, tried before it is used, given up for another device, followed when the switch is turned | **Simulated** | `test-net`, two units in one network too; complete system, `ionic-9-16`, `late-9-16`, `switch-safe`, `setup` |
| IP address set on the page: tried first, back after 60 s without a visitor, ended by the switch | **Simulated** | `test-net`; complete system, `setup`; the page in a browser against the program on a computer |
| DHCP | **Hardware**, one kind of server | 1.2.0 got its address, 1.3.0 also the netmask. `test-net`, with replies of 300 to 548 bytes |
| Port B as the backup of port A | **Hardware** with 1.2.0 and 1.4.0, a few changes at 96 kHz | audio, LV1 and the page go on over B, and back over A. Gap: 2 packets of each stream in one change, 325 ms in another, where B had been plugged in for only 4 s. 1.4.0, both cables in: changed in the millisecond in which the cable was pulled, 2 packets of each stream lost from A to B, 3 from B to A; 0.7 s where A had just been plugged in. Both ports must be in the SoundGrid network: with A in another VLAN it rightly stayed on B. `test-ports`, complete system, `ports*` |
| Fade-in after a gap in playback; a packet that comes too late is a gap, not old audio | **Simulated** | |
| Outputs 9 to 12 as two AES3 pairs at 44.1, 48, 88.2 and 96 kHz | **Simulated** | preambles, parity, channel status, CRC and all 24 bits checked by a receiver written from the standard, also through changes of rate. Clock jitter and what a real receiver does with it: **Pending** |
| Outputs 1 to 8 unchanged by them, bit for bit and with the same delay | **Simulated** | bench of the audio path on the gateware before and after |
| Outputs 9 to 12 in the FPGA: timing, block RAMs, pads | **Software** | in the images of 1.2.0 and 1.3.0, all gates passed. Nothing has been plugged in |
| Balls T13, R13, P12, P13 are outputs of the official image, with the standard, drive and slew used here | **Verified** | read out of the official image, next to outputs and inputs that are known |
| That they lead to the ULTRANET sockets, which pair is which, polarity, level, coupling and supply of the sockets | **Pending** | inferred, **nothing measured**. [Measurements](../../docs/ultranet-measurements.md) before anything is plugged in |
| Set-up and hold times of both converters, from their data sheets | **Simulated** | `test-adda`; [figures](architecture.md#timing-at-the-converters). The return of the ADC data at 44.1 and 48 kHz relies on more than the data sheet promises |
| Safe mode: no latch and no output enable, whatever the network and the controller send | **Simulated** | complete system, `switch-safe` |
| All 16 inputs on their own channel in LV1; preamp chain of 144 bits | **Hardware** | |
| Noise of the inputs at 96 kHz, nothing connected | **Hardware** | 43cc5f4: -81 to -96 dB on the meters of LV1, no sign of misread bits |
| Timing closure of the FPGA | **Software** | 2d51dfb, 1.2.0 and the images of 1.3.0 (`../1.3.0.json`) and 1.4.0 (`../1.4.0.json`): built, all gates passed. 1.4.0 has 0.717 ns to spare at 100 MHz, 1.3.0 had 0.052 |
| PLL figures, margin of the ADC data over the board cable, a measured signal, distortion | **Pending** | hardware only |
| What LV1 does with a refused stream at 96 kHz | **Pending** | hardware only |
| No click when a packet arrives at the last moment | **Known fault** up to 1.3.0, found by reading. 1.4.0: **Simulated** | `test-conflict`, with a memory that gives any value when both of its clocks meet in one word: the gateware before plays wrong samples, up to full scale, this one none. [Limits](limits.md#audio) |
| A stream switched off never sends a packet of a wrong length | **Simulated**, new in 1.4.0 | `test-tx-switch`, switched off in the very cycle in which a packet starts, and on again |

Writing the image over USB, and going back to the original firmware: [validation of ATSB Flasher](../../../../flasher/docs/validation.md).

Record results with the exact build. A result obtained with one file does not validate a rebuilt one.
