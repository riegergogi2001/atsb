# Behringer S16

**From SoundGrid 1.7.2 and AoIP 0.3.6 on, gain and 48 V are unlocked on this box. Simulated only, never measured: test with caution**, by the [three steps](../behringer-sd16/soundgrid/CHANGELOG.md) before anything is connected.

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**Level Test: simulated only, no real S16 has run it.** ATSB Flasher writes it, and the original firmware of Midas or Behringer too, and says before every write that it is not tested. Write the original once first, and check that the box works. For both revisions there is firmware of ours, ATSB for SoundGrid and ATSB for AoIP, 1.7.2 and 0.3.6 for both, simulated only. Which image is ready stands in the [table](../README.md).
**Not tested on a real one, at your own risk. Flashing is always a risk: in the worst case the box no longer works.** Whether the original firmware comes back after one of ours: nobody has tried.

The manufacturer gives the S16 both FPGA images of the DL16, byte for byte, and [another program for its controller](../../docs/original-updates.md). So ours are those of the
[DL16](../midas-dl16/README.md) with another name: 16 inputs, 8 outputs, both network sockets, 44.1 and 48 kHz only. **Gain and 48 V: we ask the original controller for them**, and assume that it takes the message of the SD16; what it switches on by itself stays on.
**If there is no network with a cable in one socket only, plug in both: which network chip is port A is not known.** Everything on that page holds here too: what is only likely, what to look at first, and that an image for the old revision is larger than the official one.

| | Old revision | New revision |
|---|---|---|
| FPGA | Xilinx XC3S1400A | Lattice LFE5U-25F |
| USB in update mode, from the official updater | `1397:00d2` | `1397:00f6` |
| Update mode, by the text of the official updater | CONFIG held while switching on | the same |
| Original controller program | stays | stays |

An image for one revision must never go into the other, nor into another model: on an SD8 or SD16 one of its outputs switches 48 V on.

```sh
make image BOX=s16 REVISION=b KIND=aoip      # a: old, on the ISE computer; b: new, here; aoip or soundgrid
make -C boxes/shared/xilinx test-board BOX=s16 KIND=aoip      # its pads, with its program; the same in boxes/shared/lattice for the new one
```

Rules and steps before anything is written: [plan for the DL boxes](../../docs/midas-dl-plan.md).
