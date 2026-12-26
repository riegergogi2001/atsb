# Moving the network part to another FPGA or another box

For somebody who has another board and wants this firmware on it. Each file says at its head what in it has to be looked at; this page has the whole and the order. What it says
about this design is read from the sources. It was moved once, to a Lattice ECP5 with a microcontroller beside it: the [Behringer S32](../../../behringer-s32/s32flex-plus/aoip/README.md), 32 inputs and
16 outputs. Look there first. What this page says about other chips is **not tried**.

> 48 V, mutes and converter resets are dangerous when a pin floats or a clock is missing. Find them out first, on an opened unit, and bring the box up without the preamps.
> Never load an image that was made for another board.

## 1. The parts, and what each needs from the chip

```
 PHY -> pads -> eth_rx -> rx_filter -> eth_rxq  -> processor -> eth_txq -> \
                      \-> audio_rx -> output_ring -> converters             >- pads -> PHY
        converters -> input_ring -> audio_tx ----------------------------> /
```

There are two networks, so the row from the PHY to `audio_rx` is there twice, and both audio copies meet in `output_ring`. On the way out one `audio_tx` and one `eth_txq` serve both ports. **For a board with one
port**: tie the inputs of the second half of every pair of signals to 0 and leave its pads out; nothing of the first port changes. The rule how the second one gives way is in `audio_rx.v`.

| File | Does | Chip-specific |
|---|---|---|
| `rtl/top.v` | pads, clocks, resets, this board | **yes, write it anew**: DCM_SP, IBUFG, IBUF, BUFG, IOB, BSCAN_SPARTAN3A |
| `base/sd16/rtl/eth/rmii_in.v` | when an RMII input is taken | **IDDR2**, one per pin. A plain flip-flop at the right instant will do |
| `rtl/eth/eth_rx.v` | dibits to bytes, CRC | no |
| `rtl/eth/rx_filter.v` | who gets the frame | no |
| `rtl/eth/rx_front.v` | receiver, filter and counters of one port; there are two | no |
| `rtl/eth/eth_rxq.v` | queue of the processor, time stamps, one for each port | LUT RAM |
| `rtl/eth/rx_queues.v` | which port has how much of the memory of the queues | no |
| `rtl/eth/rx_memory.v` | that memory | two block RAMs, one write and one read port each |
| `base/sd16/rtl/eth/eth_txq.v` | one frame of the processor to the wire | none of its own: with `EXT` = 1 it reads the frame through the second port of the processor RAM (`soc.v`), which must be able to read with the 100 MHz clock while the processor writes elsewhere. With `EXT` = 0 it has a block RAM, one write and one read port |
| `base/sd16/rtl/eth/mdio_poll.v` | link and speed from the PHY | no, but it knows the registers of the PHY |
| `rtl/audio/packet_in.v` | audio packets of one port: flow, time, what is left to copy; there are two | small LUT RAMs |
| `rtl/audio/packet_memory.v` | their samples until the check sequence is known | small block RAM with one clock |
| `rtl/audio/audio_rx.v` | the copy into the output rings, and which port may write where | a small LUT RAM |
| `rtl/audio/flow_delay.v` | largest delay and late packets of each flow, for the heartbeat | a small LUT RAM |
| `rtl/audio/audio_tx.v` | samples to packets, for both ports at once | 4 words of LUT RAM |
| `rtl/audio/tx_head_b.v` | header bytes that differ on the second port | LUT RAM, 128 bytes |
| `rtl/audio/net_time.v` | seconds and samples | no |
| `rtl/audio/audio.v` | puts the parts of the audio together: registers, the sequence of a sample, counters | a small LUT RAM |
| `base/sd16/rtl/audio/level.v`, `meter.v` | levels with their fades; peaks | small LUT RAMs, a multiplier |
| `rtl/audio/input_ring.v` | samples and packet headers | **true dual port block RAM, 32 bits wide** |
| `rtl/audio/output_ring.v` | jitter buffer | **true dual port block RAM, 27 bits wide, old word read while written** |
| `rtl/soc.v`, `rtl/cpu/`, `base/sd16/rtl/cpu/` | processor and registers; `zcmp_steps.v` and `mul_steps.v` are plain logic and can be switched off in `soc.v`, the compiler follows | program in block RAM with its parity bits, loaded with the image |
| `base/sd16/rtl/audio/sample_clock.v` | sample clock that the program can trim | no; the PLL chip behind it belongs to the box |
| `base/sd16/rtl/dna.v` | number of the chip, for the Ethernet address | **DNA_PORT**. Elsewhere: another unique number |

The two memories marked true dual port are the only real trap. The notes at the head of both files say what to do when the block RAM of the other chip is narrower. The RAM of the
processor needs a second port too, but only to read, 32 bits wide, with the clock of the transmitter: the frame to send is its last KB (`soc.v`).

Registers and memories start with the values in the sources, zeros mostly: the Spartan-3A loads them with its image. Some memories have their zeros written for the simulation only
(`ifdef SIM`). A chip that does not clear its memories needs a reset for them, `flows` in `packet_in.v` and `outs` in `audio_rx.v` first.

## 2. The clocks

| Clock | Here | Must be |
|---|---|---|
| `clk` | 100 MHz, from the crystal | twice the 50 MHz of RMII and locked to it. `audio_tx.v`, `packet_in.v` and `audio_rx.v` count on 8 cycles a byte |
| `clk16`, `c16` | 16 MHz | at least 152 cycles a sample: 14.6 MHz at 96 kHz. More for more channels (`audio.v`). Above 22.5 MHz the 9 bits of `cyc` are too few at 44.1 kHz |
| converters | made by a PLL chip from `wclk`, a word clock of the trimmed sample rate | one source for converters and sample counter, or samples are lost or doubled |

Between `clk` and `c16` four ways are used: Gray code, a toggle through flip-flops with data that stands still behind it, a word read twice, and settings in small memories that are written at 16 MHz and read at
100 MHz (`outs`, `flows`), of which one may be read wrong while it is written. `R_COUNTERS` is read once only: it is for the page alone. So the two need not be related.
Tell the timing tool so, or it will try to meet paths that are none.

**The sample clock is the heart.** The network has one time, and the box must follow it: the program measures the difference (`fw/follow.c`) and trims `sample_clock.v` in steps of
1/16384 Hz. Another box needs some way to pull its converter clock by about 100 ppm in fine steps.

## 3. What the program needs of the hardware

Registers in `fw/hal.h`. For the network alone, and nothing else:

| Register | For |
|---|---|
| `R_MS` | milliseconds |
| `R_ST`, `R_TRIM`, `R_CLKCTL` | sample counter and rate, fine adjustment, word clock |
| `R_PORT` | the port that the next line speaks of. With one network only: never written |
| `R_RX`, `R_RX_TS`, `R_RX_CYC`, `RX_FRAME` | next received frame and the instant when it began |
| `R_TX`, `R_TX_TS`, `R_TX_CYC`, `TX_FRAME` | frame to send, and the instant when it began to leave |
| `R_STATUS`, `R_MAC_LO`, `R_MAC_HI` | link, our address |
| `AUD(0)` to `AUD(12)`, `AUD(27)` | audio block: switch, time, latency, flows, outputs, headers, levels |

Everything in `fw/` but `main.c`, `web_state.c`, `rx_flow.c`, `txflow.c` and `info.c` is free of hardware, and the last three only call `aud_write()` and `aud_read()`: that is how the tests run them on a
computer. `tests/platform.c` is the smallest example of another platform.

**With a microcontroller beside the FPGA** leave out `soc.v` and the processor, and bring these registers out over its bus. Whole frames in one transfer: 1,514 bytes. Speed is not critical, the
gateware takes every time stamp, but for one place: `behind_a_packet()` in `rx_flow.c` counts its reads in place of a clock. From seeing a packet to writing `AUD_OUTPUT` it needs 8 us at least, or outputs change in the
middle of a copy and lose up to 64 samples; with a slow bus its 400 looks hold the main loop for longer than the 2 ms that they take here. Define `hal_us()`, a count of microseconds, in your `hal.h`, and it uses that.
A box adds its numbers to `fw/box.h`, brings a `hal.h` and a `shadow.h` of its own, and a main file that includes `port_look.h`, `audio_open.h` and `net_turn.h`: `boxes/behringer-s32/s32flex-plus/aoip/fw`. The program wants 38.5 KB of code, some 1.5 KB more without the instructions beyond RV32IC, and 7.5 KB of RAM, frame to send and stack included, little-endian, no floating point, no operating system. `main.c` is a loop without interrupts; its order
is explained in [interfaces.md](interfaces.md), section 6. Compilers for other processors: the files of `base/sd16/fw` read words of a frame at addresses that are a multiple of 2.

## 4. More channels

Fewer, and another name: `fw/box.h` has what differs between two boxes with this board, `tests/box.py` the same for the tests, and `ise/stage.py` makes the gateware for the box of the program.
The [SD8](../../../behringer-sd8/aoip/README.md) is done that way. For more channels than the gateware has:

| What | Where |
|---|---|
| inputs, up to 32 | `adc` and `ph` in `audio.v`, `s_a` in `input_ring.v`; parameters `IW` of `audio_tx.v`, `CW` of `level.v` and `meter.v`; `fw/box.h` |
| outputs, up to 16 | `o`, `ph`, the rings in `audio.v`; parameters `OUTPUTS` and `OWN` of `audio_rx.v`; `fw/box.h` |
| flows | 3 bits everywhere: `flows`, `seen`, `sn`, `senders`, `f`, and the ports 14336 to 14343 in `rx_filter.v`; `RX_FLOWS`, `TX_FLOWS` |

What ends first is the line, not the FPGA: 100 Mbit/s and the round of `audio_tx.v` give 32 slots up to 48 kHz ([interfaces.md](interfaces.md), section 5). Every channel sent to a second receiver
counts twice, unless it is a multicast flow. The lists of channels in discovery and answers grow too, and with them the time that the processor needs.

## 5. In which order

1. An image with every output in its safe state: 48 V off, outputs muted, converters in reset. Prove the way back to the original firmware before anything else.
2. Clocks and PHY. Receive with `eth_rx.v` and count frames with a right CRC (`n_crc` in `top.v`): not one bad in an hour before going on.
3. Processor or microcontroller with `net_*.c`: DHCP and ping.
4. Discovery and requests (`mdns.c`, `arc.c`): the box shows up in the controller. No audio yet.
5. The clock (`ptp1.c`, `follow.c`): locked, the difference below a sample for an hour. Measure `POS_RX_LATE` and `POS_TX_EARLY` in `hal.h` for the new board, or simulate them as `sim/test_top.py` does.
6. The outputs, with something that may break at the other end of the cable, then the inputs with the preamps off.
7. Gain, and 48 V last, one input with nothing connected.

## 6. The simulations are the safety net

They need no FPGA tool, only Icarus Verilog, Python and a C compiler. Run them before the first change and after each one.

| Test | Tells you |
|---|---|
| `make test-queue` | receive filter and queue, floods too |
| `make test-audio-rx`, `make test-audio-tx` | every sample at its place, at all four rates, and no memory read while it is written |
| `make test-audio-rx-two`, `make test-audio-tx-two` | the same with two networks, either of them out |
| `make test-top` | the whole FPGA at its pins. Its bench has the SD16 around it: write another for another box |
| `make test-system` | program and gateware together with a clock leader, a sender and a receiver |
| `make test-pull` | the same with two networks, and cables that are pulled while audio runs. Six runs of an hour or more each: take single ones |
| `make test-follow`, `test-rx`, `test-txflow`, `test-control` | the program alone, on the computer |

A memory in the simulation behaves worse than a real one on purpose: it gives random data when both sides touch one word at once (`output_ring.v`, `input_ring.v`). Keep that in a
new memory: it has found real faults.

## 7. Licence

The sources are under PolyForm Noncommercial 1.0.0 and come in part from OpenStagebox; `fw/arc.c`, `fw/info.c` and `fw/mdns.c` are adapted from Inferno-FPGA (Apache-2.0). They cannot be put
together with GPL code and passed on, unless the holders of the rights agree.

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
