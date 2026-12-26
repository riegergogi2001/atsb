# The first test of 0.3.2 on an S32

Copyright (c) 2026 S32 AoIP port contributors, Rieger Gergő and the OpenStagebox contributors.

For the author of the port, who has the box. The short list; every step with commands and numbers is in the [test plan for agents](agent-test-plan.md), under the same number. Nothing of 0.3 has been on
an S32 yet: it is simulated and tested on the computer.

**Which version:** the numbers below are for the AoIP version alone, the simplest case: begin with it. Then the combined one, test 10.

**Before:** all inputs empty, 48 V off, outputs to a recorder or a meter, no loudspeaker and no headphones. Your last working pair of images (`a5ddeda2...` and `1b313bda...`, [bring-up](bring-up.md), section
3.11) at hand, and the SoundGrid restore set.

| | Do | Right if |
|---|---|---|
| 1 | Write the **gateware without port B** (`make images VERSION=aoip PORT_B=0`) and the new program, both of one build. Never one of them with an old other one | the console says `aoip regs ok`, `s` answers, the page says 0.3.2 |
| 1a | With a voltmeter at inputs 1, 16, 17 and 32, before anything is connected to an input | 0 V. The voltage has never been measured on this box |
| 2 | **Port A alone, as before:** 48 kHz, 96 kHz, back; your loopback on channel 2; then more channels; gain; LEDs | everything as with 0.2.0. If not, stop here: the rest rests on it |
| 3 | With that gateware a cable into **port B**: `d` on the console | bits 21 to 19 of `status` say 6 (100 Mbit/s): the PHY of B is alive |
| 4 | Write the **gateware with port B** (the program stays). First port A alone once more, then B alone: page and ping over B | an address on B. If not: see "Port B" below |
| 5 | **Both cables, two separate networks.** Wait until both are "in use", then patch. Pull A, wait, back; pull B, wait, back; ten times each, at 48 and at 96 kHz, with a recorded tone | `gaps` does not move, no click |
| 6 | Both cables in one switch | B silent, its LED red, A plays on |
| 7 | One hour, then a night | no gap, no restart (`ms` on the console goes on) |
| 8 | **MUTE ALL**, see below | |
| 10 | **The combined version** (`make images VERSION=combined`, [how](../../README.md#build-and-install)): power on with MUTE ALL held, then without, three times each. Time the change. Then test 2 and 5 once more in AoIP, and your SoundGrid loopback | AoIP, SoundGrid, as chosen; both play as alone |
| 11 | **SoundGrid on two ports** ([what is right](../../README.md#two-ports-in-soundgrid)): both cables in one switch, a tone from input 1 to LV1 and back to output 1, recorded. Pull A, wait 10 s, back, wait a minute; pull B, the same; five times each, at 48 and 96 kHz. `mode` on the console says the port. Then once more with a static LAG, if the switch has it | one short gap at each pull, none when a cable comes back, none in the minutes between |
| 9 | **Last, all inputs empty again, with a meter:** 48 V, one input at a time | that input and no other, and off again |

**Going back:** write your last pair in the same way, gateware first. The bootloader over USB is always there: USB plugged in, then power on. The other way round to start the program: **power on without USB, plug it in 5 s later.** With USB in at power-on the box stays in its bootloader (`1397:00f7`), which is no fault.

## Port B

Its pins in `../../fpga/board.txt` come from the same source as those of port A, but no frame has ever gone through them. The outputs among them were driven low by 0.2.0, so to switch them on changes the level at
pins that were outputs already. If B gets no address: `crcb` in `GET /d` counts when frames come but cannot be read (receive pins swapped, or the sampling phase); if it stays 0 with a cable in and traffic on the network, nothing
comes at all. If a computer in network B sees no frame of the box, the transmit pins are wrong. Go back to the gateware without port B then and send what you saw.

## MUTE ALL and the lamps

While the red button is held all 16 outputs are silent, and they open some 3 s after the release. The pin, PB11, comes from public documents. Please try: press, all silent; hold for 10 s; release, the audio comes back. If nothing happens, `g` on the console says
which pin moves. Three questions besides:

1. Does the original firmware do the same, or does it silence something else too, the inputs?
2. The lamp beside an input: does it light when 48 V is on for that input, with this firmware too? Does it show anything else with the original one?
3. The AES50 SYNC lamps: are they the four port LEDs that the firmware switches?

## To decide

- After the release of MUTE ALL the outputs wait 3 s, as after a pause of the stream. Is that too long on a stage?
- Should port B be on in the usual gateware, once it has passed?

## Send back

The test ids with right or wrong, the files of `s32_record.py`, the console output of `s` and `d` in each state, the SHA-256 of both images, and what you heard. The form is at the end of the
[test plan](agent-test-plan.md#result-form). No addresses, serial numbers or names.
