# Test list for a real SD8

For **ATSB for SoundGrid 1.4.0** and **ATSB for AoIP** (Dante compatible). Neither has ever run on an SD8: both come from the SD16, where they run, and were
only simulated with 8 inputs. This list finds out whether they are right on a real one. Part A is needed for both. Stop at the first result that is wrong, and write down what you saw.

> [!CAUTION]
> - **Nothing on the XLRs** unless a step says so. No microphone, no earphones, no loudspeaker: outputs can jump to full scale. Use a meter or a recorder.
> - **48 V could reach the wrong input.** Until step A6 is passed, connect nothing to any input.
> - **Nothing in the ULTRANET sockets.**
> - Only an **SD8 revision A**, and only a file with `sd8` in its name. An SD16 file fits the same FPGA and is wrong here.
> - Have the official Behringer update 3.1 at hand before you start: it is the way back.

You need: a multimeter, a sine generator or a second interface, an XLR cable, a network switch, a recorder. For SoundGrid an LV1 with a server; for AoIP a Dante device or
Dante Virtual Soundcard, and Dante Controller. For the backup network of AoIP a second, separate switch, and a device with two network ports.

Note first: controller version, FPGA revision as ATSB Flasher shows it, name and version of the image, OUT switch.

## A. Both firmwares: is it safe?

Do this part again for each of the two, all of it: no simulation proves the order of the inputs.

| | Do | Right if |
|---|---|---|
| A1 | Write the image with ATSB Flasher, XLRs out | 0 errors |
| A2 | OUT switch on **17-24**. USB out, power on. The network cable in port A | it starts, the LED of port A shows a link |
| A3 | Open the web page. SoundGrid: the address that your router lists as `SD-8`. AoIP: `http://192.168.11.99`; the computer needs an address that begins the same and ends with another number, mask 255.255.255.0 | the title says SD8, and there are 8 inputs, not 16 |
| A4 | **SoundGrid only**, still on 17-24: ask for gain and for 48 V on input 1 | refused, no relay clicks, 0 V on all 8 inputs |
| A5 | OUT on **1-8**, power off and on. For AoIP the address now comes from your router: see below the table. Nothing touched yet | **0 V on all 8 inputs** |
| A6 | 48 V on for input 1 alone. Measure **all 8 inputs**, pin 2 to 1 and pin 3 to 1. Off again. The same for inputs 2 to 8 | about 48 V on that input and on no other; gone after off (it may take some seconds) |
| A7 | 48 V on for input 1, then power off and on | 48 V is off after the start |
| A8 | A sine of about -40 dBu on input 1, gain 0, 20, 40, 60 dB. The same on inputs 2 to 8 | only that channel moves, in the right place, by 20 dB each time |
| A9 | One input: every gain from 0 to 60 in steps of 1 dB | steps of about 1 dB, no jump |
| A10 | A sine at -40 dBFS to output 1, then 2 to 8 | it comes out of that XLR and of no other, clean |

The page of AoIP from A5 on: with OUT on 1-8 the stagebox gets its address from the router (DHCP). Set the computer back to an automatic address, and look for `SD8` in the list of the router. Without a
router the stagebox chooses one itself, 169.254.x.y. Dante Controller shows the address too, under the name `SD8-xxxxxx`. The page answers to the address only, not to a name.

**If A5 or A6 is wrong: power off, and do not go on.** That is the most important result of the whole list.

## B. SoundGrid

| | Do | Right if |
|---|---|---|
| B1 | OUT on 1-8, LV1 at 48 kHz, no driver installed | it appears as an **IONIC 16**. Inputs 9 to 16 are there and silent |
| B2 | The temperature that LV1 shows for it | **7.2**: that is the length of the preamp chain, 72 bits. Any other number: tell us |
| B3 | Gain and 48 V from LV1, on inputs 1, 4 and 8 | the right input, as in A6 and A8 |
| B4 | 44.1, 48, 88.2 and 96 kHz, a minute each, with a sine through one input and one output | clean, silence of a few seconds at each change, no bang |
| B5 | Port A and port B in the network of LV1. Pull A, put it back, pull B, 10 times | it goes on over the other port after a short gap, gain still works |
| B6 | OUT on 9-16, power off and on | page at `192.168.10.100` |
| B7 | One hour at 96 kHz, recorded | "Lost", "Damaged" and "Output gaps" on the page do not move, no click in the recording |

## C. AoIP (Dante compatible)

48 V off at the start. Gain and 48 V are set on the web page only, and there is **no safe mode**: every position of the OUT switch allows them.

| | Do | Right if |
|---|---|---|
| C1 | OUT on 1-8, port A in the network, Dante Controller open | it appears, with 8 inputs |
| C2 | Patch its 8 inputs to a receiver, a sine on each in turn | the right channel, clean |
| C3 | Patch 8 channels to its outputs, one at a time | the right XLR, clean |
| C4 | 44.1, 48, 88.2 and 96 kHz, set in Dante Controller | audio both ways after each change. Patch again only if the page says "A only" |
| C5 | It leads the clock; then another device leads | no click after it has settled, and Dante Controller shows both in sync |
| C6 | **Backup.** Two separate switches, never linked: port A in the first, port B in the second. Wait until the page says "in use" for both, which takes some 11 s on B without a DHCP server, **then** patch | the page says "A and B" for the outputs |
| C7 | The sender must have **two real network ports**: Dante Virtual Soundcard has one, and falls silent when A is pulled. A sine both ways, recorded. Pull A. Put it back and wait until "in use" returns. Pull B. 10 times | not a single gap in the recording |
| C8 | One hour at 96 kHz, recorded. From a hardware sender: a busy computer makes gaps by itself | the counters on the page stand still, no gap |

Every version for the SD8 has two networks.

## D. The way back

| | Do | Right if |
|---|---|---|
| D1 | Write **Original Behringer** 3.1 with ATSB Flasher | 0 errors |
| D2 | USB out, power off and on, AES50 port A to an X32 or M32 | it works as before |

## What to send back

For each step: right, wrong or not done. For everything wrong: what you saw, a photo or the recording. Of the web page a picture at the end of B7 and C8. Which image exactly, by the name of its file, and the time of each test.
Please open an issue in this repository. Leave out serial numbers and network addresses of your own.

<!-- Copyright (c) 2026 Rieger Gergő and the ATSB contributors -->
