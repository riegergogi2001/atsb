# From 0.2.0 to 0.3.1: how the port is built

Copyright (c) 2026 S32 AoIP port contributors, Rieger Gergő and the OpenStagebox contributors.

The port began as a copy of ATSB AoIP 0.2.0. It becomes 0.3.1 with the same sources as the SD16, so that a fix there is a fix here.

## What comes from where

| Part | From | In this folder |
|---|---|---|
| Network program: clock, discovery, requests, flows, two networks, web | `boxes/behringer-sd16/aoip/fw` and `base/sd16/fw`, compiled where they lie, with `BOX_S32` (`fw/box.h` there) | nothing |
| Web page | `boxes/behringer-sd16/aoip/base/web` and `fw/web/aoip.txt`, packed with `--box S32` | nothing |
| Main loop: the turn of the network, when the audio opens | `net_turn.h`, `audio_open.h`, `port_look.h` of the SD16 | start-up, converters, rate change, preamps, console |
| Registers | names and numbers in `hal.h` of the SD16 | `fw/hal.h`: the same over SPI, and what only the S32 has |
| Gateware of the network: receivers, filters, queues, packets in and out, delay of each flow | `boxes/behringer-sd16/aoip/rtl`, with parameters for 16 outputs and 32 inputs | nothing |
| Gateware of the board: clocks, SPI, MDIO, RMII pads, converters, sequence of a sample, memories | the port | `rtl/` |

What must be another in a shared file is a constant, a parameter or a small hook, never a copy. The program of the SD16 stays the same byte for byte, and its gateware is meant to be the same
logic with the parameters left out; no test here compares the two.

## Copies that stay, and why

- `rtl/audio_s32.v`: 32 inputs at 96 kHz leave 2 cycles for each, the SD16 takes 8. The sequence of a sample is another one.
- `rtl/input_ring.v`, `rtl/output_ring.v`: the block RAM of the ECP5 has no two full ports at 27 or 32 bits.
- `rtl/eth_txq.v`: reads its memory a cycle earlier, or 100 MHz are not met here.
- `rtl/s32_rmii_in.v`, `rtl/s32_mdio_poll.v`: the pads and the PHYs of this board, with another register for the speed.
- `fw/s32_led.c`: the LEDs keep the meaning that the author gave them.
- `fw/s32_main.c`: `web_hw()`, `sg_level()`, `net_send()` and the loop over the sampling instants in `slow_tick()` do what those of the SD16's `fw/main.c` do, over registers behind SPI. To share them would
  change the program of the SD16.

## The ring stays at 256 samples

There is block RAM for 512. It would allow 5 ms at 96 kHz where 2 are offered now, and it would change the width of the latency, of the delays in the heartbeat and of the least reserve in both
programs. It makes nothing simpler or safer, so it is left.

## Port B

Its pins in `../../fpga/board.txt` have never carried a frame in this port. The gateware has a parameter `PORT_B`, 0 unless `make synth PORT_B=1` is asked for. With 0 its transmitter stays low, as in
0.2.0, and the program is told that there is no cable.

## Risks

| Risk | Answer |
|---|---|
| The pins of port B are wrong | off by default. The outputs among them were driven low by 0.2.0 already |
| A register takes some 20 us over SPI, 0.5 us on the SD16 | the one place that counted reads uses a clock of microseconds (`hal_us()`) |
| 16 outputs take longer to copy than 12 | each port has a packet memory of its own, simulated |
| Nobody here has an S32 | simulations, tests on the computer, and a [list of tests](hardware-test.md) for the author, port A alone first |
| 32 inputs at 96 kHz do not fit 100 Mbit/s | the limits of 0.2.0 stay ([README](../README.md#what-fits-on-the-line)) |
