# ULTRANET sockets of the SD16: what to measure before anything is plugged in

For the owner of the unit. The SD16 image gives two AES3 signals to the balls that are thought to lead to these sockets. **Nothing goes
into a socket before these tables are filled**, whatever the image. Needs a multimeter; a scope for the last two parts. The unit stays closed.

**Why.** The sockets are made for personal mixers and [feed them their supply](https://www.behringer.com/en/products/0606-ACO)
through the same cable; the manufacturer calls it phantom power. On which contacts and with which voltage is **Unknown**
here. An AES3 input plugged in with an ordinary network cable could get that voltage on its input and be destroyed. The four
balls of the FPGA are outputs of the official image too (**Verified**). That they lead to these sockets is **Inferred**: nobody has
measured it.

Parts A to C are for an image that leaves the balls alone: an earlier one, or one built with `AES_PINS=0`. Part D is for the normal one.

**Never plug a mixing console, a computer or a network switch into these sockets, with any image.**

## What you need

- A multimeter: DC volts (200 V range), AC volts, ohms, continuity.
- A short network cable that you can sacrifice: cut it, strip the 8 wires, put each in its own terminal of a terminal block.
  Never touch the contacts inside a socket with the probes: they slip and short two of them.
- Check the cable with the continuity test before use. Plug with the contacts up, the clip below, the cable towards you:
  contact 1 is on the left. Do not trust the colours.
- Contact S is the metal shell of the socket. If the cable has no shield, use the metal shell of an XLR input (chassis).
- For parts C and D: a scope of 50 MHz or more with two probes, and a resistor of 110 ohm, 1/4 W.

In all parts: **nothing connected to any ULTRANET socket but your cable, no microphone, 48 V off, outputs unplugged.** Fill in
the tables for each of the four sockets.

## A. Mains unplugged, multimeter in ohms

Take the mains plug out and wait 5 minutes. Hold each reading for 5 seconds: it may climb while a capacitor charges. Note the
value where it stops. Then swap the probes and note it again if it differs.

| Order | Between | Socket 1 | 2 | 3 | 4 |
|---:|---|---|---|---|---|
| 1 | 1 and 2 | | | | |
| 2 | 3 and 6 | | | | |
| 3 | 4 and 5 | | | | |
| 4 | 7 and 8 | | | | |
| 5 | 1 and 3 | | | | |
| 6 | 1 and 4 | | | | |
| 7 | 1 and 7 | | | | |
| 8 | 4 and 7 | | | | |
| 9 | each of 1 to 8 and S | | | | |
| 10 | contact 1 of this socket and contact 1 of the next; the same for 3, 4, 7 | | | | |

| Reading | Means |
|---|---|
| under about 10 ohm inside a pair | winding of a transformer, or two contacts joined: both are normal |
| over 1 Mohm inside a pair | capacitors, or a contact that is not used |
| tens to hundreds of ohm inside a pair | resistors: the pair is probably driven directly, without a transformer |
| near 0 ohm to S | that contact is the return of the supply, or it is grounded |
| near 0 ohm between two sockets | they are fed in parallel: a fault or a load on one is on all |

## B. Power on, multimeter in volts

Leave the image that runs today in the unit. Plug the cable in **first**, with the 8 wires apart, then switch on.

1. DC, 200 V range, black probe on S: each contact, 1 to 8. Write down the sign.
2. DC between 1 and 2, 3 and 6, 4 and 5, 7 and 8, then between the pairs that showed a voltage.
3. The same in AC. A reading under 0.1 V counts as zero.
4. The three other sockets. The manufacturer speaks of fewer powered sockets than there are sockets: expect differences.
5. Switch off, unplug the cable.

| Contact to S, DC | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Socket 1 | | | | | | | | |
| Socket 2 | | | | | | | | |
| Socket 3 | | | | | | | | |
| Socket 4 | | | | | | | | |

The contacts with a voltage, and those that read near 0 ohm to S in part A, are the **supply contacts**. A pair whose two
contacts have **the same** voltage carries the supply on the signal wires, as phantom power does.

Do not measure amperes: that shorts the supply.

## C. Scope, with an image that leaves the balls alone

Both probe grounds on S, one probe on each contact of a pair, and the difference A - B on the screen. Never clip a probe ground
to a contact: it is connected to the earth of the mains.

1. Probes at x10, AC coupling, 1 V and 200 ns per division. Look at 1-2, 3-6, 4-5 and 7-8.
2. Expected: no signal, a few tens of millivolts of noise. The FPGA does not drive those balls in this image.
3. Only if the original firmware of the manufacturer is in the unit for another reason: the same measurement. A steady signal on
   two pairs says which pairs carry audio and how strong it is. This is the best evidence there can be. Do not change the
   firmware just for it.

## Do the balls and the sockets agree with what is thought?

All of these should be true:

- [ ] A: no signal pair is shorted to S or to another pair. (A pair with near 0 ohm between its own two contacts is not a fault.)
- [ ] A: the four sockets read alike, within 20 %, on the pairs that have no supply.
- [ ] B: between the two contacts of each pair that is not a supply pair, 0 V DC, 0.1 V at most.
- [ ] C: no signal with that image.

Any "no": go back to an image with `AES_PINS=0`, keep the notes, ask. If a pair already carries a signal in C, something else
drives it, and the FPGA must not.

## D. The normal image, still nothing connected

1. OUT switch on **17-24** (safe mode: preamps locked). Power up. The inputs and the 8 XLR outputs must work as before.
2. Scope as in C, on one socket. Two of the four pairs should now carry the stream. Silence at 48 kHz is a square wave of about
   1.5 MHz with a wider pulse every 10 us. The flat parts are 326 ns long, those of the wide pulses 488 ns.
3. No stream on any pair: the balls are not the ones we think. Go back to an image with `AES_PINS=0`.
4. Note for each pair: peak-to-peak voltage of A - B without load, then with the 110 ohm resistor across the pair on the terminal
   block. **Never put the resistor across contacts that have a voltage in part B.**
5. Patch a sine to line 9 only in LV1: the pair that changes is pair 1 (lines 9 and 10). Then line 11: pair 2.
6. Repeat B.1 and B.2: the direct voltages must be the same as with the other image.
7. After 10 minutes, look again: same level.

| | Pair 1: contacts | Pair 2: contacts | Without load | With 110 ohm |
|---|---|---|---|---|
| Socket 1 | | | V | V |

## May a device be connected?

| Result | Decision |
|---|---|
| Both contacts of the pair at 0 V to S and to each other, 2 to 7 V peak to peak with 110 ohm | yes, see below |
| The same, but 0.2 to 2 V peak to peak | an AES3 receiver should still lock, over a short cable. Outside the standard: for a test only |
| Under 0.2 V, or over 7 V | no |
| Both contacts at the same voltage to S (supply on the signal pair) | **no.** An adapter that blocks it has to be designed for the measured voltage first |
| A direct voltage between the two contacts, more than 0.1 V | **no** |
| Edges that are not clear, or a level that sinks when a second socket is loaded | no more than one receiver, and ask |

**The cable**: made for this purpose, with **only the two wires of one pair** connected, to contacts 2 and 3 of a male XLR. The
supply contacts are cut off on the SD16 side, not just left open at the far end. Contact 1 of the XLR stays open at first. An
ordinary network cable or a stock RJ45 to XLR adapter connects the supply too: do not use one.

**The first device**: something cheap with an AES3 input that has a transformer. Its level control down, its output into a meter.
It must lock at 48 kHz, professional, 24 bits, without CRC or validity errors. Then a sine at -40 dBFS, then a change to 44.1
kHz and back.

Send the filled tables back to the project: they are what turns **Inferred** into **Verified** in the
[pinout](../../behringer-sd8/docs/fpga-pinout.md).

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
