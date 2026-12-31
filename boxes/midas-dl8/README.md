# Midas DL8

**From SoundGrid 1.7.2 and AoIP 0.3.6 on, gain and 48 V are unlocked on this box. Simulated only, never measured: test with caution**, by the [three steps](../behringer-sd16/soundgrid/CHANGELOG.md) before anything is connected.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**Level Test: simulated only, no real DL8 has run it.** ATSB Flasher writes it, and the original firmware of Midas or Behringer too, and says before every write that it is not tested. Write the original once first, and check that the box works. There are ATSB for SoundGrid 1.7.2 and ATSB for AoIP 0.3.6, 8 inputs and 8 outputs, 44.1 and 48 kHz, with gain and 48 V: simulated only, no DL8 was ever seen
or measured. They are the sources of the SD16 with [a description](../shared/lineup/dl8.h) and [a board](../shared/lattice/boards/dl8.v): [lineup](../../docs/lineup.md).

```sh
make image BOX=dl8 KIND=aoip          # or soundgrid
make -C boxes/shared/lattice test-box-locked BOX=dl8 KIND=aoip     # the whole box as the image has it, simulated
```

**Simulated** with a model of stereo converters at the four lines: both programs with the locks of the board, audio both ways at 48 kHz, gain and 48 V at the balls of the preamps, 96 kHz asked for and refused; the AoIP gateware at its pins and the
SoundGrid box at all rates.

> **The DL8 is not an SD8 in another colour. Never write an SD8 or SD16 firmware to it, by no tool:** it can damage the box.

| | | How known |
|---|---|---|
| FPGA | Lattice LFE5U-25F only | [official update](../../docs/original-updates.md) |
| USB in update mode | `26a0:df02` | from the update |
| Main board | network, controller bus and PLL on the balls of the SD8 revision B | read from the original image |
| Converters | **not** those of the SD8: one ADC of 8 channels, and stereo converters on four lines, with outputs 1 and 3, 2 and 4, 5 and 7, 6 and 8 | read from the original image. Which chips: Unknown |
| Register 0x10 | `80020002`, an SD8 has `80020000` | read from the original image |
| Gain and 48 V | ball D1, low = on; latch of the chain D2, low during a word | likely, as on the SD8 revision B. D1 is high from the first moment until a whole word has been latched |
| Network chips, type and addresses | Unknown | our image [looks for them](../../docs/lineup.md#the-network-chips-of-the-lattice-boards) at every start |
| Clock from the PLL, 512 times the sample rate | Unknown | taken over from the SD8 revision A. The original runs it at 1024 times; what its controller sets with our image nobody has seen |
| Preamp chain: length, which bit is which input | Unknown | 72 bits taken over from the SD8. A word of another length is never passed on: then there is no gain and no 48 V |
| Ball T1 | held low by the original, a clock on the SD8. Ours holds it low in the same way | what it is for: Unknown |
| Way back to the original firmware | the official update of Midas, not tried here | |

**Never write the image of an SD8 to a DL8, or the other way round**: on ball K1 one of them listens and the other one sends.

**Look at the page first:** at 48 kHz it must show 48000 Hz for the PLL. If not, stop there and report the number. Then at the ports: `up` without a speed at both, with a cable in one only, means that our image has not found two
network chips. Then use port A: with SoundGrid a cable in B alone gives [no network](../../docs/lineup.md#the-network-chips-of-the-lattice-boards).
**If there is no network with a cable in one socket only, plug in both:** which network chip is port A is not known on this box.

**Hear every output once before anything is connected.** Which outputs share a line was read from the original image by simulation, and on the [DL32](../midas-dl32/README.md) such a reading was wrong by one line, as a real
S32 showed. Here the same mistake would put outputs 7 and 1 on one converter, which nobody builds, so it is unlikely; that 1 to 4 and 5 to 8 have changed places cannot be ruled out.

## Power over the network cable

The box runs from the mains or over the cable of **AES50 port A**, the port that our firmware uses for the network. Dealers name some 35 W and a Midas hub or a supply that is strong enough (External, not measured).
The ULTRANET sockets give power to monitors; our firmware sends nothing there.

**What the original FPGA image has to do with it: nothing that can be seen.** Every ball that it reads has another function (clocks, network, AES50, controller bus, one ADC), so the FPGA is not told where the power comes
from. Of the balls that it drives, only T1 has no known function, and that one never changes; ours holds it low too. So the supply looks after itself, or the controller does, whose program stays as it is. Its image is encrypted and was not looked at.

To check on a real box, in this order, before anything of ours runs on it over PoE:

1. Mains only for every write and for the first start. That the update mode works over PoE is not known.
2. With the original firmware: which standard port A takes (class, voltage, pairs), how much it draws at rest and with 48 V on all inputs, and whether port B takes power.
3. T1 with the original firmware running, on mains and on PoE: its level, and where it leads. Images up to SoundGrid 1.7.0 and AoIP 0.3.4 leave it to a weak pull-down, which may not be enough if something of the supply hangs on it. Later ones hold it low as the original does.
4. A standard network switch **with** PoE that asks the box first (802.3af, at or bt) on port A, **never passive PoE**, which can damage the box: does it give power, enough of it, and does the link stay up at 100 Mbit/s? One **without** PoE while the box is on mains.
5. Mains pulled while PoE is there, and back: does the box restart, and are the outputs silent then?
6. 48 V later, one input after the other: the original firmware switches it on with a delay to spare the supply, and over PoE there is less of it.

Order, rules and steps for the first unit: [plan for the DL boxes](../../docs/midas-dl-plan.md).
