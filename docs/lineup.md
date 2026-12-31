# One source for the whole lineup

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

A box is a **description**, not a copy. Everything else is one set of sources, used where it lies, so a bug that is fixed once is fixed in every box.
In all of these boxes but the new S32 the original controller stays in, with its own program, and only the FPGA image is ours.

```sh
make image BOX=sd8 REVISION=b KIND=aoip     # any box: sd16, sd8, dl32 ...; a: the older revision with the Xilinx FPGA, on the ISE computer; b: Lattice, here; aoip or soundgrid
make test-lineup                            # the programs, tested for every box that has a board
make -C boxes/shared/lineup                 # more commands
```

## Which boxes

| Box | Description | Board, Xilinx (a) | Board, Lattice (b) | Kinds |
|---|---|---|---|---|
| SD16, SD8 | `sd16.h`, `sd8.h` | `boxes/behringer-sd16/*/rtl/top.v` itself. In use | `sd_rev_b`, one for both. Earlier builds ran on real SD8, [with faults](../boxes/behringer-sd8/docs/test-list-rev-b.md); what is here now is **simulated only** | AoIP, SoundGrid |
| DL8 | `dl8.h` | does not exist | `dl8`. **Simulated only** | AoIP, SoundGrid |
| DL16 | `dl16.h` | [`dl16`](../boxes/midas-dl16/README.md). **Simulated only** | [`dl16`](../boxes/midas-dl16/README.md#new-revision-what-the-image-does), the same module at other balls. **Simulated only** | AoIP, SoundGrid |
| DL32 | `dl32.h` | [`dl32`](../boxes/midas-dl32/README.md#old-revision-what-the-images-do), the same board file on other balls. SoundGrid 1.6.2 ran on one real DL32, all else **simulated only** | [`dl32`](../boxes/midas-dl32/README.md). **Simulated only** | AoIP, [SoundGrid](../boxes/midas-dl32/soundgrid/README.md) |
| S16 | `s16.h` | that of the DL16: the manufacturer gives both boxes the same FPGA images. **Simulated only** | that of the DL16. **Simulated only** | AoIP, SoundGrid |
| S32, old revision | `s32a.h` | that of the DL32, for the same reason. **Simulated only** | | AoIP, SoundGrid |
| S32, new revision | `s32.h` | | its own: [S32Flex+](../boxes/behringer-s32/s32flex-plus/README.md), where our program replaces that of the controller | AoIP shares the network program |

A description without a board builds and tests nothing on its own.

## Which file holds what

| File | Holds | How many |
|---|---|---|
| `boxes/shared/lineup/<box>.h` | what the box is: names, inputs, outputs, how its preamps are reached, stereo converter lines, its part of the web page | one a box, for both revisions and both kinds. Two for the S32, whose new revision runs another program in its controller: `BOX_REVISION` |
| `boxes/shared/lineup/box.mk.txt`, `lineup.py`, `fw/box.h` of each firmware | read it: for make, for the scripts, for the program | one a reader. No number of a box stands anywhere else |
| `boxes/behringer-sd16/aoip/tests/box.py` | the same numbers a second time, on purpose: a wrong one in a description must fail a test | one |
| `boxes/shared/lattice/boards/<board>.v`, `.lpf.txt` | the pads of a board, and its balls. AoIP and SoundGrid use the same two | one a board |
| `.../main_board.lpf.txt` | the balls that SD8, SD16 and DL8 have in common; a board names it with `BOARD_MAIN` | one |
| `.../<box>.mk.txt` | which board, whose module where the older one has the same (`BOARD_V`), and what is locked there because nobody has measured it | one a box, a line when the board is shared |
| `.../<board>.original.txt` | which balls the original image uses, and how | one a board |
| `boxes/shared/xilinx/boards/<box>.v`, `.ucf`, `.pads.txt`, `.mk.txt` | the same for an older board that is not that of the SD16: pads, balls, pads with a checked delay, settings and locks. `on_board.py` beside them puts them around the gateware of either firmware. No `.v` where the new revision has the same lines: `BOARD_FILE` names that one. `BOARD`: the box whose board this one has; then the `.mk.txt` is all | one a box |
| `boxes/behringer-sd16/aoip`, `soundgrid` | program and gateware of every box, and their tests | one a kind |
| `.../lattice_board.mk.txt` | what all of these boards have: the search for the network chips, and the number of the box in its Ethernet address | one |
| `boxes/shared/lattice/rtl` | what the ECP5 does in another way than the Spartan-3A, each file tested against the one it replaces; and the [search for the network chips](#the-network-chips-of-the-lattice-boards) | one a chip |
| `boxes/shared/xilinx/rtl` | memories of the Spartan-3A for `FEW_BLOCK_RAMS`: single bytes written in a block RAM, and the RAM of the processor half in LUTs | one a chip |
| `boxes/shared/bench/<board>_lines.v` | the board in the simulation of the whole box: its module around `top`, and what is watched at its lines. Both kinds and both revisions use the same; `main_board.v` has what SD8, SD16 and DL8 share, `phy_model.v` is the network chip of every bench | one a board |
| `boxes/shared/audio/stereo_out.v` | lines to stereo converters, for the boxes that have them; both chips | one |

### The lines of a description

`BOX_PREAMPS` says how gain and 48 V are reached, `BOX_CHAIN` how long a chain at the FPGA is:

| Value | Means | Boxes |
|---|---|---|
| `chain` | the controller hands the word to the FPGA, which shifts it to the preamps: `BOX_CHAIN` bits, any other length switches nothing | SD16, SD8, DL8 |
| `controller` | the controller drives them itself when our message asks for it | DL32, old S32 |
| `line` | the controller drives them over a serial line that the FPGA passes on unchanged | DL16, S16 |
| `own` | our own program in the controller | new S32 |

`BOX_STEREO_LINES`: lines to stereo converters, 0 if the outputs are on lines of 8 channels only. `BOX_STEREO_ORDER`: which outputs share a line, if not 1 and 2, 3 and 4 ... (`stereo_out.v`).
`BOX_BUS_VERSION`: register 0x10, by which the controller knows its gateware, if it is not that of the SD8 and SD16. `BOX_PAGE_AOIP`, `BOX_PAGE_SOUNDGRID`: a file with what only this box shows on its web page; two boxes may name
the same one. `BOX_NO_SWITCH`: no OUT switch at the front, so the box begins like an SD16 on 1-8 and its page does not speak of one. `BOX_FAULT_MUTES`: the status word of a controller like that of the DL32,
where bit 0 mutes the box and bit 2 keeps it from our messages. `BOX_FOLDER`: its folder in `boxes/`, and the first part of the name of its image. The others say what they are in the file.

`BOX_NO_ANSWER_MS`, `BOX_LIFE_ON_BOTH`, `BOX_RENAME`: what the AoIP program of a box has before the others. Today the new S32 alone: the old boxes with 32 inputs have no room for it. `BOX_KEEPS` (settings over power-off), `BOX_JOINS_PORTS` (one network on both ports, with a
switch between them) and `BOX_COUNTS_ANSWERS` are of the same kind; the first two need a processor and a gateware of our own. `BOX_AOIP_MINOR` and `BOX_AOIP_PATCH`: the version of a box that has more than the others; `lattice_board.mk.txt` gives them to the boards of revision B. They go away when
the program of all boxes has it: [what each does](../boxes/shared/lineup/s32.h).

32 inputs (`BOX_INPUTS`) make the wide gateware: `WIDE_AUDIO` and `LARGE_MEMORY` for Verilog, `BOX_WIDE` for the SoundGrid program. SoundGrid has one audio block for both sizes, AoIP two.
One value a line and no expressions, because three languages read it.

### What a board locks

What nobody has measured is locked by the board, not by the box, and goes away in one place. `BOARD_FWDEFS` in its file of settings tells the program of either kind:

| Setting | Effect | Now |
|---|---|---|
| `-DBOX_RATES=2` | 44.1 and 48 kHz only: no other rate is announced or taken, and the page says so. On a SoundGrid network at 88.2 or 96 kHz the box follows the clock and stays silent | SD8 and SD16 revision B, DL8: which of three or four balls is the master clock is not known. Old DL16: the FPGA has no line to the control port of the DACs. New DL16: both. DL32: the converters need another setting above 48 kHz, and only the controller reaches them |
| `-DBOX_PREAMPS_OFF=1` | no message to the controller ever asks for gain or 48 V. The gateware of the board has a lock of its own beside it (`NO_PREAMPS`, the enable ball at a fixed level) | none since AoIP 0.3.6 and SoundGrid 1.7.2: gain and 48 V are open on every box, and simulated only on most ([caution](../boxes/behringer-sd16/soundgrid/CHANGELOG.md)) |
| `-DBOX_SAYS_NO_CLOCK=1` | locks nothing: a box whose converters have no clock says so, on its page in the row PLL, and to LV1 by a temperature of 0.0 (IONIC 16 only; a DL32 has no such field that LV1 shows). To the network such a box looks healthy | every Lattice board. Older revisions do not have it: their programs stay as they are |
| `OUTPUTS_OFF`, in `BOARD_DEFINES` | the data of the output converters has no ball: the outputs are silent, whatever the network plays | no box. The new DL16 plays on M19, which is likely and not measured |
| `DAC_SINGLE`, in `BOARD_DEFINES` | zeros above 48 kHz on the lines to converters that only the controller can set up | DL32 |

## How a fix reaches every box

1. Fix it in the shared file. Never in a copy, never for one box with a condition on its name: if boxes differ there, the difference is a line of the description.
2. `make test-lineup`: every box, not only the one that showed the bug.
   The whole box, hours, minutes with `SIMULATOR=verilator`: `make -C boxes/shared/lattice test-box BOX=sd8 KIND=soundgrid`, and `test-box-locked` for the box as its image has it.
   The old DL16 and DL32: the same two in `boxes/shared/xilinx`. See [below](#the-whole-box-in-simulation).
3. `make -C boxes/shared/lineup images`, and the older revisions with `REVISION=a`: each image is built again from the same files, and each needs its own word on what was tested.

The sources of SD16 and SD8 revision A are in use on real units. A change that is meant for another box only must leave their preprocessed text as it was: put it behind a definition that they do not have, as
`STEREO_LINES` and `BUS_VERSION` are. The gateware knows these: `BUS_VERSION` and `MCU_PLL` (what the controller expects in register 0x10, and with what it selects the PLL), `FPGA_SETS_PLL` (the clock chip gets settings and reference from the FPGA and not from the controller: DL32 of the new revision),
`PREAMP_WORD_LINE` (the latch of the preamps rests high and is low during a word: SD8 and SD16 revision B, DL8), `DAC_CARD` (a second board of converters with clocks and a reset of its own), `SMI_OFF`, `STEREO_LINES`, `AES_PINS_OFF`, `WIDE_AUDIO` (32 inputs, 16 outputs), `LARGE_MEMORY`, `FAULT_MUTES`, `KSZ_PHYS` (network chips that may be KSZ8081: every Lattice board).
For the old DL32: `FEW_BLOCK_RAMS` (32 inputs with 32 block RAMs; the program knows it too), `SPARTAN_PADS` (`adda_s32.v` with the pads of Xilinx), `NO_JTAG`.

Two pairs of files are not one, and a fix has to go into both: `boxes/behringer-sd16/aoip/base` is a snapshot of the SoundGrid sources that the AoIP firmware was built on, with
[its own list of differences](../boxes/behringer-sd16/aoip/README.md), and `audio_s32.v` and its memories are the 32 x 16 version of the AoIP audio block. `adda_s32.v`, the converter link of the S32 and the DL32, serves both kinds.

## A new box or board

1. Its description, `boxes/shared/lineup/<box>.h`, and its line in `tests/box.py`.
2. Lattice: `boards/<box>.mk.txt`, `<board>.v`, `.lpf.txt`, `.original.txt`. The last one comes from the official image, which stays outside of the repository:
   `python3 boxes/shared/lattice/check/ecp5_image.py <image>`. What each setting means is at the head of the Makefile there.
   Xilinx: the four files in `boxes/shared/xilinx/boards`, and a bench of the board as `sim/dl16_tb.v`, with what all boards must do from `sim/controller_bus.v`. `make -C boxes/shared/xilinx stage`, `test-board`, `test-box`,
   `test-box-locked`.
   Either: `boxes/shared/bench/<board>_lines.v`, named after the file of the board.
3. Only what exists in this box or chip alone may be a new file, and its header says why it cannot be shared.
4. `make image`, `make test-lineup`, then the [steps for a real unit](midas-dl-plan.md#steps).

## The whole box in simulation

The bench of a firmware, `sim/tb_top.v`, is the same for every box: controller, network, PLL and converters around `top`. With `BOARD_FILE` the board stands between them, and
`boxes/shared/bench/<board>_lines.v` connects it. The Makefiles of the two FPGAs hand it on; nothing else puts a board there. A wrong line ends the run with `BOARD at ... ns` and an error.

| Board | Watched all the time |
|---|---|
| SD8 and SD16 revision B, DL8 | `preamp_off` and `preamp_latch` high from the first ps, on the DL8 `held_low` (T1) low; all copies of the bit clock and of the frame clock alike; no rate above 48 kHz |
| DL16 | the serial lines of the controller come out at once; both boards of converters have the same clocks. New revision: the bus copies, five equal fast clocks, six balls low |
| DL32 | both boards of converters have the same bit and frame clock, and up to 48 kHz the same master clock |

| Command | Board | Locks |
|---|---|---|
| `test-box` | DL16 and DL32: yes. SD8, SD16 revision B and DL8: `top` alone, because more than 48 kHz has no balls there | open |
| `test-box-locked` | every one | as in the image: `BOARD_FWDEFS` and all of `BOARD_DEFINES`. Audio both ways at 48 kHz; gain and 48 V asked for, which arrive at the pins of the board, and at no other input |

SD8 and SD16 revision A are tested by the Makefiles of the firmware, without a board file.

## The network chips of the Lattice boards

Two chips (PHYs) share one management bus. Which ones a box has is known for the SD8 of revision B only: a photo shows two KSZ8081, and its owner found on another one that the chip of port B answers at address 0 beside an address of its own
([issue 6](https://github.com/riegergogi2001/atsb/issues/6)). The older boxes have two LAN8720A at the
addresses 0 and 1. The original images never read, and send one frame, simulated from all four: `0x2100` into register 0 of address 0, which is 100 Mbit/s, full duplex, no auto-negotiation, without the 32 ones that
usually come first. That one address is enough for both chips, and that the ones may be missing, stands in the data sheet of the KSZ8081 and not in that of the LAN8720A: a hint, no proof. The frame begins within
a microsecond after the end of the reset, and the KSZ8081 wants 100 of them before it is spoken to, so whether the chips take it is not known. `boxes/shared/lattice/rtl/mdio_poll.v` looks for them at every start:

1. 20 ms after their reset it reads who is at address 0. Two KSZ8081 both answer there, with the same number.
2. Only if that is a KSZ8081 it writes the one bit that ends this (register `0x16`, B-CAST_OFF). With two LAN8720A there is no write at all. No box with one of each is known; there, a LAN8720A at address 0 would hear this write too.
3. It asks the addresses 0 to 7. The first chip is port A, the second port B; so it is on the S32, and it fits what was found on the SD8. On the other boxes nobody has looked. If it is the other way round there, the box sends to the socket without a cable: **no network with one cable in A or B: plug in both.**
   Then it writes that bit once more, and again after every round of reading, 1.5 ms: a chip that wakes late or starts again by itself answers at address 0 as well, and would speak against the other one for as long as the box runs.
4. If there are not two answers, it searches seven times more, 7 ms in all. Then both ports count as plugged in, so that the box goes on the network at port A all the same.

**The price of step 4.** SoundGrid stays on port A for good, because it changes only when A has no link: a cable in B alone gives no network. AoIP has a network of its own on each port and goes on using both, but takes a missing
cable for one without anybody on it (read from the program, not simulated). How it shows: the web page says `up` without a speed for both ports, with or without a cable; slot 6 of port B, its address, is `FFFF`, which only the
test image and the simulation show. One chip that answers may be two at the same address, so it is asked for nothing but its identity: two answers that differ would make both drive the line against each other.

**Open, for the first real box: how the chips are strapped.** Our gateware never writes register 0, so they run as their straps say, and it needs auto-negotiation or the same fixed setting at the other end. The originals
ask for a fixed 100 Mbit/s, so a board may have auto-negotiation off without anybody noticing. In a KSZ8081RNA or RND that strap means 10 Mbit/s too, which our gateware does not speak; in any chip a switch then takes half
duplex. It was the same up to 0.14.0. To read with a cable to a switch, for both ports: register 0, bit 12 (slot 0 of `mdio_poll.v`), and the speed (slot 7). The web page shows the speed; register 0 no image shows yet.
No other write is added before that is known.

Up to SoundGrid 1.7.0 and AoIP 0.3.4 all of them but the DL32 asked the addresses 0 and 1 for ever. With two KSZ8081 that gives port B no link, and port A one that depends on both cables. **Seen on two real SD8** by their owners: a build of these files had no link with a cable in A alone, and with SoundGrid 1.7.0 the LED
of port A blinked red and the web page never came, while LV1 worked with the box ([issue 4](https://github.com/riegergogi2001/atsb/issues/4)). **What a missing link does:** IPv4 never starts; the LED says so; the program never tries another
instant at which the network inputs are taken (`fw/rxphase.c`), so 1.7.0 stayed on the first one, right or not; and the original controller hears "no link" (`mcu_bus.v`). In the simulation audio goes on both ways all the same. That
settles nothing for a real box: the simulated network chip suits the first instant, and the simulated controller opens the outputs whatever it hears of the link. So silent outputs, rising errors and missing routes, which another owner of an SD8
saw with 1.7.0, **may come from the missing link, and the simulation cannot answer it.** One good frame is enough to stay on an instant for good, so a poor one shows by the wrong checks on the page, not by a change. The search as it is now is **simulated only**, with models of both chips at the
addresses 0/3, 0/1 and 1/3, one chip alone, none, two at the same address, a chip that wakes late, at three moments of the search, falls silent or starts again alone, and a line without a strong pull-up: `make -C boxes/shared/lattice test-phys`. **Not covered:** two chips at 1 and 3, of which
one wakes during the last of the eight tries. The ports would then be mapped wrongly until power-off. With a chip at address 0 this cannot happen. What a KSZ8081
does was compared with its data sheet (Microchip DS00002199A, the RNA and RND, which have 0 or 3); which letter stands on the chips of an SD8 is not known.

**The clock of the network** is made from the 16 MHz crystal, and every reset of the box waits until that PLL has locked. Up to those versions its phase detector ran at 4 MHz, and the data sheet of the ECP5 (FPGA-DS-02012-3.4, table 3.23) asks for
at least 10. Now it has the numbers of the original images: 16 MHz there, 800 in the oscillator. The old numbers ran on real S32 boxes, by the word of others, and the S32 keeps them; they ran on two real SD8 too, one with SoundGrid 1.7.0. The new ones
have run on no box with our gateware: a box that stays dark with 1.7.1 or 0.3.5 or newer and did not with the version before points here.
The first test of a type of box that nobody has run yet is a [small image without audio](../boxes/shared/first-test/README.md) (`KIND=first-test`), not one of the full ones.

## The way back

The original firmware must always be restorable over USB, whatever our image does. The update mode belongs to the controller, which writes the flash of the FPGA by itself. So an image of ours is an FPGA image in the place
of the original one, no more. `boxes/shared/lattice/check/image_check.py` reads every finished Lattice image back and refuses it, and it gets no name, unless

- every ball has the direction of its board file, all others do nothing, and none is driven that the original only reads or does not use;
- the balls that keep 48 V off stand at a fixed level, that of the original at rest;
- nothing is in it that reaches the flash, the configuration or JTAG or starts another image, and the settings of the flash ports are those of the original;
- the pull resistors are those of the original: none on a ball in use, pull-down on all others;
- every bank of balls is set to 3.3 V, as in the original; the tools leave one out, and the Makefile puts it back;
- no memory of less than 9 bits is in a mode that the chip has for wider ones only;
- it is not larger than the original, 582,690 bytes, with the same start.

It is compressed, which the original is not: the FPGA reads both, and with the program in its memories a plain one would be larger than the original.
That the controller takes and starts such an image, and the way back afterwards, was seen on two real SD8 of revision B by their owners. With the Xilinx FPGA both were done on one real DL32, with SoundGrid 1.6.2. **Not tried** on the other boxes with a Lattice FPGA.

## Whose image is it

The FPGA of every box is the same, and the SD8 and SD16 share their USB numbers and their board, so nothing in the hardware stops the image of another box. `boxes/shared/lattice/check/whose_image.py` reads it from
the finished file, and no image gets its name unless both agree: a mark in the text at the start of the file, where the originals have their design name (`ATSB midas-dl8 revision B aoip unit 1`), and the name that the
program in the block RAMs gives itself (`DL8-...` on an AoIP network, `dl8-soundgrid`). With a manifest it compares `device`, `revisions`, `id` and `path` too:

```sh
python3 boxes/shared/lattice/check/whose_image.py <image>                     # what it says
python3 boxes/shared/lattice/check/whose_image.py <image> <manifest>.json     # refused for another box, revision or kind
```

The controller has a mark of its own, register 0x10: `80020000` in the original images of SD8 and SD16, `80020002` in that of the DL8. What a controller does with a wrong one is not known.

## The network address

The Ethernet address comes from the number of the Spartan-3A in the older boxes. The ECP5 has none that its gateware can read, and the other places for one are no use: the flash is part of the way back and stays
untouched, the controller never says its number, and an address drawn at every start would make the box a stranger to the controller each time. So **the address is made when the image is built**, from the box, the kind of firmware
(`BOX_NUMBER` in `boards/<box>.mk.txt`) and the number of the unit. Boxes of different models, and AoIP beside SoundGrid, never have the same one. Two of the same model with the same file do, unless one is built with a number:

```sh
make -C boxes/shared/lattice image BOX=sd16 KIND=aoip UNIT=2     # 1 to 255. 1 without it. The name of the image says it
```

Two such boxes in one network need two images. With the same number they disturb each other. `test-numbers`, beside `test-phys`, works out all 3,060 addresses with the program's own code and compares them.
Up to SoundGrid 1.7.0 and AoIP 0.3.4 the box had no part in it: there any two of these boxes with the same kind of firmware have the same address, whatever the model, and a DL32 with SoundGrid has that of every AoIP box.
