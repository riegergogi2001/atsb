# Midas DL32

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.

**Level Test.** For both revisions there are an AoIP and a [SoundGrid](soundgrid/README.md) firmware of ours. **One real DL32 of the old revision ran an earlier SoundGrid, 1.6.2, with LV1. What is offered now, SoundGrid 1.7.0 and AoIP 0.3.4 for revision A, 1.7.2 and 0.3.6 for revision B, is simulated only.** Which of them this version of ATSB Flasher has: [table](../README.md). ATSB Flasher writes them and the original firmware of Midas, and says before every write what is not tested. Write the original once first, and check that the box works. The box exists in two revisions with
different FPGAs, and an image for the one must never go into the other, nor into an SD16 or SD8: there one of the outputs of this board switches 48 V on.

| | Old revision | New revision |
|---|---|---|
| FPGA | Xilinx XC3S1400A, as in the SD8 and SD16 of revision A | Lattice LFE5U-25F, as in the S32 |
| USB identifiers | bootloader `26a0:0006` | `26a0:000d`, from the official updater |
| What is known | Julian Ruppel has a SoundGrid port of his own running on one: 32 inputs, 16 outputs, gain and 48 V from LV1. [His notes](docs/preamps-of-the-old-revision.md) | the official update gives it the FPGA image of the S32, but its [controller has another program](../../docs/original-updates.md) |
| Gain and 48 V | the original controller switches them, on a message from the FPGA, as in the SD16 | likely the same: the FPGA image has no line to the preamps, and answers the controller at the same addresses. The S32 firmware here replaces the program of the controller, and must not be written to a DL32 |

## New revision: what the AoIP image does

The gateware and program are those of the SD16 with the audio block of the S32, on a [board](../shared/lattice/boards/dl32.v) of its own: [one source for the lineup](../../docs/lineup.md). Only the FPGA image is
ours; bootloader and controller program stay.

- 32 inputs, 16 outputs, two networks, web page. **44.1 and 48 kHz only:** above that the converters need another setting, and the controller, which alone reaches them, knows no higher rate.
- **Gain and 48 V are not locked here.** The controller switches them when our message asks for it, off at every start. This follows the notes on the old revision, seen there on a real box; on the new one nobody has.
- **The FPGA sets the clock chip of the converters up** ([clock_chip.v](../shared/lattice/rtl/clock_chip.v)), from AoIP 0.3.6 and SoundGrid 1.7.2 on. With the settings of the controller a real one had no clock and no sound
  (AoIP 0.3.5, [issue 8](https://github.com/riegergogi2001/atsb/issues/8)): **do not use 0.3.5 or 1.7.1 on this revision.** Row PLL of the web page: 48,000 or 44,100 Hz is right.
- Two kinds of output board exist, and the original image drives both: two lines of 8 channels and eight of 2. So does ours. Which one a box has is not known.
- **The order of the eight lines, T19, T20, R20, R18, P20, P19, N19, N20 for outputs 1/2 to 15/16, was measured on a real S32 with that kind of board, not on a DL32**
  ([issue 3](https://github.com/riegergogi2001/atsb/issues/3)). The manufacturer gives both boxes the same FPGA image, byte for byte, so the same ball carries the same outputs. The images are built that way from SoundGrid 1.7.0 and AoIP 0.3.4 on. **Those of 1.6.0 and 0.3.2, never released, were
  built before that:** with them outputs 1/2 very likely come out of sockets 7/8, 3/4 out of 1/2, 5/6 out of 3/4, 7/8 out of 5/6, and 9 to 16 the same way.
- LEDs: A green, B green when both networks are in use; A red while there is no clock on it. The other codes of the controller would mute the box or keep it from our messages.
- AES3, ADAT, the ULTRANET sockets and the clock pairs of AES50 are left alone. D2, E2, F2 and E19 are held high, as in the original image and in the images that ran on that S32; what they switch is not known.

```sh
make image BOX=dl32 KIND=aoip                               # built and checked here
make -C boxes/shared/lattice test-box BOX=dl32              # the whole box behind its pads, with a model of its controller. Hours
make -C boxes/shared/lattice test-box BOX=dl32 BOX_TESTS="test-system test-pull" SIMULATOR=verilator       # faster
```

What was read from the official image of the new revision by simulating its netlist, and not measured: register `0x10` answers `0x80010002`; 2 in register `0x0B` passes the bus on to the PLL, which our image does not do any more; bit 28 of `0x0E` releases the input
converters, bit 27 the output converters; the frame clock is one bit long. For the eight lines this method said R18, T19, T20, R20, N20, P20, P19, N19, which is wrong by one
place in each half: it does not see where the counters start. The same method gives the known version of the SD16, `0x80020000`.

**Before the first image goes to a real one**, the [steps](../../docs/midas-dl-plan.md#steps), and look first at: the way back; the ratio of the PLL on the web page (512); whether both ports show their link rightly, because the network
chips of a DL32 are not known and [looked for at every start](../../docs/lineup.md#the-network-chips-of-the-lattice-boards) (`up` without a speed at both, with a cable in one only: two were not found, and with SoundGrid a cable in B
alone gives no network). If there is no network with a cable in one socket only, plug in both: which network chip is port A is not known on this box. Then: which input is which; 0 V on all inputs.

## Old revision: what the images do

The same gateware, programs and [board](../shared/lattice/boards/dl32.v) as for the new revision, on [other balls](../shared/xilinx/boards/dl32.ucf), with these [settings](../shared/xilinx/boards/dl32.mk.txt). Everything said above
about inputs, outputs, gain, 48 V, LEDs and rates holds here too. AoIP and SoundGrid with all 32 inputs, 16 outputs and both sockets.

```sh
make -C boxes/shared/xilinx stage BOX=dl32 KIND=aoip        # program and gateware, a folder for ISE 14.7; KIND=soundgrid the same
make image BOX=dl32 REVISION=a KIND=aoip                    # the image, through the ISE computer (toolchains/xilinx-ise)
make -C boxes/shared/xilinx test-board BOX=dl32 KIND=aoip   # the pads from the first moment on, and what the controller finds on its bus
make -C boxes/shared/xilinx test-box test-box-locked BOX=dl32 KIND=aoip SIMULATOR=verilator   # the whole box with a model of its controller, with every rate and as built
```

Versions: [SoundGrid](soundgrid/CHANGELOG.md) 1.7.2 (this revision 1.7.0) and [AoIP](aoip/CHANGELOG.md) 0.3.6 (this revision 0.3.4). **Images of earlier builds, SoundGrid 1.6.0 and AoIP 0.3.2 of this revision, must not be used:** the compiler had built a memory of the processor wrongly, and a real DL32 stayed dark with
that SoundGrid. No released ATSB Flasher ever had them. Since then the block RAMs are [named one by one](../shared/xilinx/rtl/byte_ram.v).

**How it fits.** This FPGA has 32 block RAMs, all in use on the SD16 with half of the inputs. As built for the new revision AoIP would need 45 and SoundGrid 53. Nothing was taken away for it, neither a function nor time in a buffer:

| Block RAMs | AoIP: SD16 | new DL32 | here | SoundGrid: SD16 | new DL32 | here |
|---|---|---|---|---|---|---|
| Program | 19 | 24 | 19 | 14 | 24 | 14 |
| RAM of the processor, the frame to send | 4 | 8 | 2, and 6 KB in LUTs | 4 + 1 | 8 + 1 | 3, and 6 KB in LUTs |
| Frames received | 2 | 2 | 2 | 2 | 2 | 2 |
| Audio packets until their check | 1 | 2 | 1: both networks share it, as on the SD16 | 1 | 1 | 1 |
| Outputs, 256 samples each | 5 | 6 | 6 | 6 | 8 | 6: 24 bits and not a float |
| Inputs, and what is sent beside them | 1 | 3 | 2: single bytes are written | 4 | 8 + 1 | 6: 24 bits and not a float; headers in LUTs |
| | **32** | **45** | **32** | **32** | **53** | **32** |

What is not here: the state that a JTAG adapter reads on an SD16 (`NO_JTAG`). **No room is left for more:** AoIP has 22 bytes of program memory free, SoundGrid 20.

### Guesses, each in one line of the [balls](../shared/xilinx/boards/dl32.ucf)

| What | Taken | If it is wrong |
|---|---|---|
| Lines of the inputs, E4, E1, D1, C1 | 1 to 8, 9 to 16, 17 to 24, 25 to 32 | **Measured on a real DL32 (2026-12-28), no guess any more:** with the lines the other way round sockets 1, 9 and 17 arrived at inputs 25, 17 and 9. Gain and 48 V are not concerned: the controller has them, and 48 V was at the right sockets |
| Eight lines of 2 outputs, H1, H3, J2, J1, K3, K1, L1, L2 | outputs 1/2 to 15/16 | **Measured on a real DL32 (2026-12-28):** with J1 before J2 and K1 before K3, 5/6 and 9/10 came out of 7/8 and 11/12, 7 out of 5, the others in place. 8, 11 and 12 follow from that. Such pairs speak for this kind of output board in that box |
| G1 the bit clock and G2 the frame clock of these lines | G1 is made in the original as its other bit clocks are, G2 as its frame clocks | no sound, or noise at full level, from that kind of output board |
| Order of the 8 inputs on a line, instant at which they are read | those of the S32 with the Lattice FPGA, on a real one | inputs exchanged within a line, or noise |
| Network chips | asked as on the SD16, addresses 0 and 1 | port B shows no link and is not used |
| T12 | an input with a pull-up. The original drives it high for good; it is INIT_B of the FPGA too | not known what reads it |

### Before the first image goes to a real one

Done on one DL32 on 2026-12-28 with SoundGrid. For AoIP, and for every other unit, it still holds.

1. The [steps](../../docs/midas-dl-plan.md#steps), the way back first: the official updater 3.1 in update mode.
2. **Its size.** The official image has 250 pages of the update mode, ours up to 290 (AoIP) and about 271 (SoundGrid): the program lies in the memories of the FPGA. Julian Ruppel's [notes](docs/preamps-of-the-old-revision.md) say that a real
   DL32 takes up to 290, in the order that `sdx_protocol.py` has for the SD8 and SD16. One owner of a DL32 wrote 290 blocks and then the original 3.1 again, and the box started normally; not tried with a console yet, and it was not an image of ours. **From ours, SoundGrid 1.6.2 with 271 pages, one owner went back on 2026-12-28 with ATSB Flasher: the box works and a Midas console sees it. From the 290 of our AoIP nobody has.** The official image ends with the DESYNC command in its last page, so the FPGA does not read what a larger image left behind it.
   What lies behind the official image in the flash is not known, so the check of an image
   (`tools/firmware/image_size.py`) still stops at both and leaves the decision to whoever builds: a smaller one first, on a box that may be lost.
3. The [test image without audio](../../docs/midas-dl-plan.md#steps) goes first. 0 V on all inputs and silence at all outputs before anything is connected.

Planned: both in one box, as for the [S32](../behringer-s32/s32flex-plus/README.md). Order, rules and steps: [plan for the DL boxes](../../docs/midas-dl-plan.md).
