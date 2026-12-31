# Midas DL16

**From SoundGrid 1.7.2 and AoIP 0.3.6 on, gain and 48 V are unlocked on this box. Simulated only, never measured: test with caution**, by the [three steps](../behringer-sd16/soundgrid/CHANGELOG.md) before anything is connected.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**Level Test: simulated only, no real DL16 has run it.** ATSB Flasher writes it, and the original firmware of Midas or Behringer too, and says before every write that it is not tested. Write the original once first, and check that the box works. For both revisions there is firmware of ours, ATSB for SoundGrid and ATSB for AoIP, 1.7.2 and 0.3.6 for both: **simulated only, no DL16 has run them.** The old revision has it for the first time in ATSB Flasher 0.14.0. Which image is ready stands in the [table](../README.md). The box exists in two revisions with
different FPGAs, and an image for the one must never go into the other.

| | Old revision | New revision | How known |
|---|---|---|---|
| FPGA | Xilinx XC3S1400A, as in the SD8 and SD16 of revision A | Lattice LFE5U-25F, as in the S32 with the Lattice FPGA | [official update](../../docs/original-updates.md) |
| USB in update mode | `26a0:0005` | `26a0:000c` | from the official updater |
| Pins, registers, pull resistors | [below](#old-revision-the-balls) | [below](#new-revision-the-balls) | Inferred from the wiring in the official image. Never measured |
| Gain and 48 V | made on the input boards, at the command of the original controller; the FPGA only passes its serial line on | the same | Inferred |
| Way back to the original firmware | the official update of Midas, with the box in update mode: hold CONFIG while switching on. Not tried here | the same | the updater says so |

The Behringer S16 is related to it. Order, rules and steps before anything is written to one: [plan for the DL boxes](../../docs/midas-dl-plan.md).

## Old revision: what the image does

The gateware and programs are those of the SD16, with a [board](../shared/xilinx/boards/dl16.v) and [balls](../shared/xilinx/boards/dl16.ucf) of its own: [one source for the lineup](../../docs/lineup.md).

- 16 inputs, 8 outputs, both network sockets, web page. **44.1 and 48 kHz only:** above that the DACs need a setting for which the FPGA has no line here.
- **We ask for no gain and no 48 V.** The program never does, and the gateware lets no such message through to the controller. Both locks go away in [one file](../shared/xilinx/boards/dl16.mk.txt).
- **48 V all the same:** the serial line of the controller to the boards passes through the FPGA unchanged, as in the original. The FPGA cannot make 48 V and cannot stop it. Whatever the original controller
  switches on by itself, at power-on or by its own buttons, is on with our image too. Measure 0 V on all inputs before anything is connected.
- **The output setting of the box takes the place of the OUT switch of an SD16:** the controller writes it into the same two bits, 15:14 of register `0x0E`. The programs read it at the start as they do there:
  AoIP chooses its address and first sample rate by it, SoundGrid goes to its safe mode with the third and the fourth choice. Which setting on the box gives which number: open.
- Headphones, ADAT, AES50 and ULTRANET are not used; their balls are inputs with a pull-down.
- Outputs are silent until the clock of the network is locked, and the converters stay in reset until the controller releases them.

```sh
make -C boxes/shared/xilinx stage BOX=dl16 KIND=aoip        # program and gateware, a folder for ISE 14.7; KIND=soundgrid the same
make image BOX=dl16 REVISION=a KIND=aoip                    # the image, through the ISE computer (toolchains/xilinx-ise)
make -C boxes/shared/xilinx test-board test-box test-box-locked      # the board with its locks; the whole box through its pads, with the locks open and as built. An hour or more
```

## Before the first image goes to a real one

1. **Its size.** The official image has 510,008 bytes, 250 pages of the update mode. Ours are larger, AoIP up to 290 pages and SoundGrid about 271, because the program lies in the memories of the FPGA. On the SD8 and SD16 up to 290 pages are proven, in a
   [certain order](../behringer-sd8/docs/flash-memory.md#safe-order); on a DL16 nobody has tried, and whether something else lies behind the official image in its flash is not known. So the check of an image (`tools/firmware/image_size.py`)
   stops at both, and ATSB Flasher says before the write that you may not be able to go back. Only for a box that may be lost.
2. **The ratio of the PLL.** The controller sets it, likely to 512 as on the SD16. The web page shows what comes out. With another one there is no sound, and nothing worse.
3. Ball E4: while it is high the original keeps the management line of the network chips silent, and so do we. Then no link can be asked for, and both sockets count as plugged in.

## Old revision: the balls

Ethernet, the bus of the controller, the PLL and both converter inputs lie on the balls of the [SD16](../behringer-sd8/docs/fpga-pinout.md). **Not the same:** K1, K3, L1, L2, L3, M1 and N3 have other functions, so an
image for an SD16 or SD8 must never go into a DL16. **Nor an image for a DL16 into an SD16 or SD8:** its L2 passes a line of the controller on, and there L2 switches the 48 V on.

| Balls | Function |
|---|---|
| C4, A5; C5; C7 | input board: 256 x Fs twice; frame clock; reset, bit 28 of register `0x0E` |
| K3, K1; L3; M3; N3 | output board: 256 x Fs twice; frame clock; data of 8 channels; reset, bit 27 |
| P11 to C6 and L2 | serial line of the controller to both boards, a plain copy |
| L1 and A7 to T12 | the answers of the boards, low if one is low; both inputs with a pull-up. T12 is INIT_B of the FPGA too, and the original drives it once it runs |
| E4 | input with a pull-up, high: MDC and MDIO stay low |
| not driven by us: B10, A10, C9, A11; F3, G3; A3, A4, B4, M1, N4, R2 | headphones; ADAT; open |

## New revision: what the image does

The module of the board, the settings and the locks are those of the old revision, in the same files; its own are the [balls](../shared/lattice/boards/dl16.lpf.txt) and
[what differs](../shared/lattice/boards/dl16.mk.txt).

- 16 inputs, both network sockets, web page, 44.1 and 48 kHz. **The ball of the eight outputs is only likely,** see below: they may stay silent, or play something else than expected. Nothing connected at the first start.
- **We ask for no gain and no 48 V, and 48 V is not ours to stop:** what is said above holds here too. R1 goes to L1 and N19, and K2 and N20 come back to W1, by plain logic without a clock, as in the original.
  In the original nothing else hangs on these balls either: no lock, no register, no lamp. So the FPGA cannot tell the controller when to speak there, and **the controller alone decides about 48 V.**
- What the controller gets from the FPGA: the version, `0x80030002`; the state in register `0x0F`; the PLL behind 2 in register `0x0B`; and messages, in memories at `0x42000` and `0x52000` that only the
  AES50 receivers of the original fill. A DL32 sets gain and 48 V by such a message and starts with all of it off; a DL16 likely does the same. Our program sends one that asks for nothing, and the gateware
  puts zeros in the place of every word that could ask for something.
- Headphones (with the reset of their converter) and ADAT are held low. AES50 and ULTRANET are not used; their balls are inputs.
- Which socket is port A is only likely. The network chips are not known; the image [looks for them at every start](../../docs/lineup.md#the-network-chips-of-the-lattice-boards).
  If the page says `up` without a speed at both ports, with a cable in one only, it has not found two: then use port A, because with SoundGrid a cable in B alone gives no network.
  If there is no network with a cable in one socket only, plug in both: which network chip is port A is not known on this box.

```sh
make image BOX=dl16 REVISION=b KIND=aoip                                 # program, gateware, image, and the check of the finished image; KIND=soundgrid the same
make -C boxes/shared/lattice test-board BOX=dl16 KIND=aoip               # the board as it is built, with its locks and its program. Either KIND
make -C boxes/shared/lattice test-box test-box-locked BOX=dl16 KIND=aoip # the whole box through its pads, with its locks open and as built. An hour or more
```

**The ball of the outputs.** It was taken for P20 at first. The original image, run as a simulation of its registers, says something else: P20 has a
serial stream in some code, where a stored bit that stays 1 looks like one that stays 0, and not the plain words that a converter takes. On **M19** eight channels of 32 bits come out, with frame and bit clock at the same cycles as on the data ball of an SD8 or SD16 of revision B, and with two sources to choose from, as on ball M3 of the old DL16. So M19 is likely the
data of the output converters. Nobody has measured it. The image plays there; P20 is open and not driven. `dl16.mk.txt` says how the outputs are made silent again.

## New revision: the balls

| Balls | Function |
|---|---|
| J20; J19; H20, L20, K20, L19 | 16 MHz; output of the PLL; its word clock, select, clock, data |
| T3, W2, V2, U1, U2 | bus of the controller: clock, data in and out, select of the registers, select of the peripherals |
| B15, B18, R3 | copies of T3, U1, U2, passed on as they are; purpose open |
| R1 to L1 and N19; K2 and N20 to W1 | serial line of the controller to both boards; their answers, low if one is low |
| B6, A8, A7 | reset of the network chips, MDC, MDIO |
| A16, A17, A18, B13, A13, B12, A14; A4, B4, A5, A3, B2, A2, B3 | Ethernet, likely port A; port B |
| A6, B5 | 50 MHz to the PHYs |
| L2, K1; J1 | inputs 1 to 8, inputs 9 to 16: read, not measured. For the headphones the original image picks one of 14 groups of 8 channels by a number, and L2 is number 0, K1 number 1, before the twelve groups of the two AES50 ports. Up to 1.7.0 and 0.3.4 our images had the two the other way round. Reset of their converters, bit 28 |
| N2, R20; M1, N1, T20, U20, F2 | frame clocks; five times 256 x Fs, one signal, so which one is a master clock cannot be told: 48 kHz at most |
| M20 | bit 27, likely the reset of the output converters |
| held low: E1, G1, F1, H1; P1, P2 | headphones; ADAT |
| M19 | data of the outputs, 8 channels: likely |
| not driven by us: P20, E2, D1; C2, B1, D2, C1; A9 to A12, B8 to B11, A19, B19, B20, C20, D20, E20, F20, G20 | open; ULTRANET pairs; AES50 |

W1, R3, V2, W2, T3, U1, U2 and R1 have a part in the configuration of this FPGA too. We use them as the original does and no other; V2 less than it, only while the controller asks. Every driver has the strength that it has in the original, 4 mA and 8 on M19.

## Registers of both revisions

The controller finds the version `0x80030002` in register `0x10`, and selects the PLL with 2 in register `0x0B`. No line of the controller or of the flash has a pull resistor, as in the original.
