# Test list for a real SD8 revision B

For the newer SD8 with the Lattice FPGA, and **ATSB Flasher 0.14.2 or newer**. 0.14.0 and 0.14.1 have the firmware with the faults below, and older ones refuse this box. Revision A has [a list of its own](test-list.md).

**What two owners have seen on real ones**, in the public issues [4](https://github.com/riegergogi2001/atsb/issues/4) and [6](https://github.com/riegergogi2001/atsb/issues/6). They used ATSB Flasher 0.14.0.

| Seen | With what | Who |
|---|---|---|
| The box is recognised: `1397:00f5`, `SD8  03.00`, revision B | ATSB Flasher | both |
| The original 3.1 is written, all 285 blocks, and works as before, with sound at a WING | Original Behringer | both |
| **The way back works:** the original 3.1 after a firmware of ours, with sound at a WING | after SoundGrid 1.7.0; after a build of an owner's own | issue 4; issue 6 |
| So an FPGA part that is written alone is kept, and the box starts one that is compressed and shorter than the original | the same | both |
| No 48 V at any of the 8 inputs with our lock on | SoundGrid 1.7.0, multimeter; own build, phantom tester | issue 4; issue 6 |
| LV1 finds the box, but port A blinks red as without a link and the page never opens | SoundGrid 1.7.0 | issue 4 |
| A microphone in input 1 shows up at input 9 | SoundGrid 1.7.0 | issue 4 |
| Sound from an input to an output at 48 kHz, after two changes of the owner: port B's network chip told to answer at its own address only, and the inputs read from the other line | own build from our revision B files | issue 6 |
| **Steps 6 to 9 passed:** link and page on port A and on port B, PLL 48,000 Hz, no packet lost or damaged, 0 V at all 8 inputs with the lock on, and the original 3.1 with a WING again. Line signals clipped, about 10 dB louder by ear than with the original: with the lock on the gain of LV1 does not reach the preamps | SoundGrid 1.7.1, multimeter | issue 4 |
| **Steps 6 to 9 passed with gain and 48 V unlocked:** the preamps are released, and 0 V at all 8 inputs after the start and a minute later. Network, clock and the way back as with 1.7.1. 48 V on, gain and sound (part D) not tried yet | SoundGrid 1.7.2, multimeter | issue 4 |

**Two faults of ours are behind the red port and the wrong input**, in SoundGrid 1.7.0 and AoIP 0.3.4, both closed since SoundGrid 1.7.1 and AoIP 0.3.5: the network chips, and the inputs. **SoundGrid 1.7.2 and AoIP 0.3.6** also have gain and 48 V. SoundGrid 1.7.2 has passed steps 6 to 9 on one box. **Part D and AoIP 0.3.6 are simulated only.** You may be the first.
Open: another owner heard nothing at the outputs with 1.7.0, saw no routes in LV1 with the box as clock master, and errors that kept rising with another device as master. It may come from the missing link, and only a real box can tell. So look at that in part D.
Use only a box that you can afford to lose.

> [!CAUTION]
> - **Nothing on the XLRs**, inputs and outputs, unless a step says so. No loudspeaker and no earphones in the whole list: outputs can jump to full level.
> - **Nothing in the ULTRANET sockets.** Do not open the box: there is mains voltage inside.
> - **Gain and 48 V are unlocked from SoundGrid 1.7.2 and AoIP 0.3.6 on.** 48 V is meant to be off until somebody asks for it. **That is simulated, not measured.** So measure (steps 7 and 10b) before anything touches an input. Whoever is on the network can switch 48 V on.
> - One step after the other. **At the first result that is not as written: stop, go no further, and tell us what you saw.**

**You need** for steps 1 to 5: a USB cable without a hub, the official `Behringer_SD8_SD16_Firmware_3_1.zip`, and **a Windows computer that you can get at**. The updater of Behringer in that file runs on Windows only. If
ATSB Flasher cannot write your box back, it is the only other way that we know. Without one, do steps 1 to 3 and stop there. An X32, M32 or WING shows most in steps 1 and 5.
Also a multimeter, and a plain router or network switch.

**The order:** A, nothing is written. B, the original firmware. C, a full firmware of ours, and back. D, sound. You can stop after each part, and each result helps.
Part T, a small test image of ours without audio, is for a box that shows no page in step 8, and for an SD16: nobody has reported one yet. Its two files are not in ATSB Flasher; ask for them in [issue 4](https://github.com/riegergogi2001/atsb/issues/4).

## A. Before anything is written

| | Do | Go on if | Stop if |
|---|---|---|---|
| 1 | USB out, power on. Write down what the LEDs of ports A and B do, with nothing in the ports. If you have an X32, M32 or WING: AES50 port A to it, one input and one output | you know how your box behaves today. Without a console you have only the LEDs, and step 5 says less | it does not work as it should already now |
| 2 | Power off, USB in, power on. Start ATSB Flasher | it shows an **SD8** and **Rev B** | it shows another box or revision, or refuses it |
| 2b | Still in this mode: no XLR and no network cable, the USB cable stays in. Multimeter on DC volts: at **all 8 inputs**, pin 2 to pin 1 and pin 3 to pin 1. Write the 16 values down | always. This is your box as its maker built it, with its FPGA not started as far as we know. So no value is wrong, and we have nothing to compare it with yet. It tells us what the inputs do before a firmware runs | |
| 3 | Command line, writes nothing: `ATSB-Flasher restore-factory --check-only <the official .zip or .exe>` | `Official Behringer 3.1`, `Revision B (Lattice FPGA)`, `Controller update: Not needed, already 03.00`, and `Checks passed. Nothing was modified.` A line with `[warn] Validation` and `Level: Simulated` are expected too | any line says `[STOP]` |

**One question, for your report:** was this box ever updated with the updater **3.1** of Behringer? Versions 3.0 and 3.1 both call themselves `03.00`, and ATSB Flasher cannot tell them apart. The FPGA part is the same in both, but the
program of the controller is not, and ATSB Flasher does not write that one if the box says 03.00. If you do not know: say so. The updater of Behringer on Windows makes it 3.1 for sure.

## B. The original firmware

This is the first write. It sends the FPGA part of the official update only, because the controller already says 03.00.

Two boxes took it and worked as before. It proves that a write goes through to its end on yours too.

| | Do | Go on if | Stop if |
|---|---|---|---|
| 4 | All XLRs out. Choose **Original Behringer**, select the official file, check, read, write. Leave power and USB alone until it is done | it says **written**; the command line says `the stagebox confirmed all 285 blocks` | it breaks off or reports an error. Power off, USB in, power on, and write the original **once** more. If that fails too: the updater of Behringer on Windows |
| 5 | Power off, **USB out**, power on. It does not restart by itself. Compare with step 1, then answer the question in the window, `Does the stagebox start normally?`, or press **Done** | LEDs as in step 1, and the console finds it and passes sound as before | anything is different. Write the original once more, then use the updater of Behringer on Windows |

**Please report here, before you go on.**

## C. One firmware of ours, and the way back

> [!IMPORTANT]
> **Not with AoIP 0.3.4 or SoundGrid 1.7.0, the ones in ATSB Flasher 0.14.0 and 0.14.1:** no page, a red port and wrong inputs are known there. Take **AoIP 0.3.6** or **SoundGrid 1.7.2**. If your ATSB Flasher shows older ones, take its update first: 0.14.4 has them.
> The sockets A and B are made for AES50. While a firmware of ours is in the box, connect them to a plain router or switch only: no PoE on that port, above all no passive PoE, and no console.

Take **AoIP** if you have Dante devices or none of both, **SoundGrid** if you have Waves LV1. One of them is enough.

| | Do | Go on if | Stop if |
|---|---|---|---|
| 6 | All XLRs out. Update mode as in step 2. Choose the row **AoIP 0.3.6** or **SoundGrid 1.7.2**, or a newer one, which a wide window calls **ATSB for AoIP** and **ATSB for SoundGrid**. Check, read, write. If the window still asks about the last write, answer it or press **Done** first: the rows come back then | it says **written** | the row shows 0.3.4 or 1.7.0: do not write it. It breaks off: as in step 4 |
| 7 | OUT switch on **17-24** for AoIP, on **9-16** for SoundGrid. Power off, USB out, power on, nothing plugged in. Multimeter on DC volts: measure **all 8 inputs**, pin 2 to pin 1 and pin 3 to pin 1 | **0 V on all 8**, now and after a minute | **about 48 V, or any other clear voltage, on any input: power off at once.** Go to step 9. This would be the most important result of all |
| 8 | **Port A** and the computer to the same plain router or switch, port B empty. Write down what the LED of port A does. Open `http://192.168.11.99` (AoIP) or `http://192.168.10.100` (SoundGrid). The computer needs a fixed address that begins with the same three numbers and ends with another one, such as 50, mask `255.255.255.0` | **the LED of port A no longer blinks red**, the page opens, says SD8, shows 8 inputs, 48 V off at all of them, `Port A` with `100M` and `in use`, `Port B` `down`, and `PLL` **48000 Hz**. Take a picture of the whole page | `PLL` says `no converter clock, no sound`, or another value: picture, power off, step 9. `Port A` and `Port B` both say `up` without a speed: the box did not find both of its network chips; picture, and tell us. No page after a minute: note whether the switch shows a link on that port and at which speed, and what the LEDs do. Then step 9, and part T if you like |
| 8b | The cable from A to **port B**, 10 seconds of patience, the same page again | the page comes back, and says that port B is in use (SoundGrid); with AoIP port B is a network of its own | no page: write it down, and go on with step 9 |
| 9 | **The way back.** Steps 4 and 5 again | the box works as in step 1 | as in steps 4 and 5 |

**Please report here.** Step 9 worked on two boxes of this type.

## D. Sound, only after step 9 was right

Write the firmware of step 6 again and repeat step 7. 44.1 and 48 kHz only. Only one such box on the network.

| | Do | Right if |
|---|---|---|
| 10 | OUT on **1-8**, power off and on, 48 kHz. Look for it in Dante Controller, or in LV1, where it is an IONIC 16 with inputs 9 to 16 silent | it appears. In LV1 write down the **temperature** that it shows for the box: 7.2 means that the preamp chain has the 72 bits that we expect and that the converters have their clock. 0.0: one of both is missing. Any other number: tell us |
| 10b | **48 V, nothing plugged in.** Switch it on for input 1 alone, on the page or in LV1, and measure all 8 inputs. Off again, measure again. Then inputs 2 to 8, one at a time | about 48 V at the input that you switched and **0 V at all others**; 0 V everywhere when it is off. **48 V at any other input: power off at once, and tell us** |
| 10c | A dynamic microphone at input 1, 48 V off, gain from low to high, watching the meter. Then 2 to 8 | the level follows the gain, at that input alone |
| 11 | A line signal, such as that of a mixer or an interface, to input 1, then 2 to 8 | each on its own channel, **input 1 on 1 and not on 9**, clean; the meters of the others stand still |
| 12 | A quiet sine to output 1, then 2 to 8, into a recorder or a meter, not a loudspeaker. The outputs open 3 seconds after the sound begins | each at its own XLR, clean. **Silent:** a picture of the page, and what the LEDs do. We need the rows `PLL`, `Rx phase` and `Wrong checks` |
| 12b | SoundGrid only. The box as clock master, then another device: look at the list of routes in LV1, and at its count of errors for five minutes. On the page, at the start and after the five minutes: `PLL`, `Rx phase` with its number of changes, `Wrong checks`, `Damaged` and `Lost or late` | the routes are there both times, `PLL` stays at 48000 Hz, and nothing counts up. Else write down every number, and the link speed that the switch shows. `Wrong checks` that rise mean that the box reads the network at a poor instant or that the wire is bad: try another cable, and tell us the `Rx phase` |
| 13 | SoundGrid only: the [test of a patch](../../behringer-sd16/soundgrid/docs/hardware-checklist.md#test-of-a-patch), at 48 kHz, on a recorder or a meter | no output and no meter ever jumps to full level |

## T. If step 8 shows no page: the test image without audio

A small firmware of ours with a network and one page, and nothing else. It has no way to the converters or to gain and 48 V, whatever goes wrong in it: those lines stand still at the level that the original firmware gives them at
the start. That level was read, not measured, so you measure here too. [What it does](../../shared/first-test/README.md).

It answers whether clock, PLL, network chips and controller of your box work with our gateware, and which network chips it found. Built in the same way as SoundGrid 1.7.2 and AoIP 0.3.6; **simulated only.** A passed 0 V here says nothing about gain and 48 V in our full firmware.

> [!CAUTION]
> The sockets A and B are made for AES50. While a firmware of ours is in the box, connect them to **a plain router or switch only**:
> - **no PoE on that port**, above all no passive PoE, which puts power on the cable without asking (common on MikroTik and similar equipment);
> - **no console**, neither at A nor at B: it would hear network data where it expects audio.

| | Do | Go on if | Stop if |
|---|---|---|---|
| T1 | Compare the SHA-256 of the `.bit` file with the one that we gave you: on a Mac `shasum -a 256 <file>` in Terminal, on Windows `certutil -hashfile <file> SHA256`. All XLRs out, update mode as in step 2. In ATSB Flasher menu **File**, **Add firmware...**, select the `.json` file, with the `.bit` file beside it. Then the row **Test image without audio**: check, read, write | it says **0.1.0 written** | the SHA-256 differs, or the program refuses the file for this box: do not write it. It breaks off: as in step 4 |
| T2 | **Nothing connected at all**, no XLR and no network cable. Power off, USB out, power on. Write down what the LEDs of A and B do; dark or red is expected. After a minute, multimeter on DC volts: **all 8 inputs**, pin 2 to pin 1 and pin 3 to pin 1 | **0 V on all 8**, that is less than 0.1 V. Write the values beside those of step 2b | **any clear voltage on any input: power off at once**, then T8. That would be a very important result |
| T3 | The same at two outputs, pin 2 to pin 1 and pin 3 to pin 1: first DC, then AC | less than 0.1 V | more: power off, then T8 |
| T4 | Port A to the router or switch, the computer to the same one, both with automatic addresses. Write down whether its lamp for that port shows a link, and the speed if it says one | there is a link | go on with T5 all the same |
| T5 | After half a minute open `http://sd8-b-test.local`. If the name is not found, look for `SD8-B-TEST` in the list of the router and open its address. **Take a picture of the whole page** | it says **Behringer SD8, revision B** and **TEST IMAGE WITHOUT AUDIO**, `PLL 48000 Hz`, and `Original controller` has more than 0 writes. For `Preamp chain` 72 bits are expected | it names another box: power off, T8. After a minute the PLL still has another value, or the controller 0 writes: take the picture, then T8, and tell us. No part C. No page: see below |
| T6 | Turn the OUT switch to each of its three positions, 10 seconds each. Each time write down the 8 characters behind `last word`, or take a picture | always; we expect one character to change | |
| T7 | Move the cable from A to **port B**. After half a minute open the page by its name again: at B it has another address, so a page still open from T5 only shows an error. If the name does not open, wait two minutes and try again, or open the second address that the list of the router has for `SD8-B-TEST`. Another picture | the page comes, and Port B says `cable in` or `link not known`. Write down which | no page at B after all three: note that you tried them, go on with T8 |
| T8 | **The way back.** Cable out, then steps 4 and 5 again. If the window still asks about the last write, `Does the stagebox start normally?`, press **Done** first: only then the rows come back. This time you can see that it was written: the page is gone, and the LEDs and the console are as in step 1 | the box works as in step 1 | as in steps 4 and 5 |

**No page in T5.** Do not write anything yet, it is worth two more minutes. Note whether the port of the router or switch shows a link, and at which speed; whether the LEDs of the box do anything; and whether the page comes with the cable
in port B. Then power off and on once, wait a minute, look again, and do T8. A link without a page and no link at all are two different faults, and we can only tell them apart by what you write down.

**Please report here, with the pictures, before you go on.** Leave out addresses of your own network if you like.

## What to send back

For each step: right, wrong or not done, and what you saw; the voltages of steps 2b and 7, and of T2 and T3 if you did them; the pictures of step 8 and of T5 to T7; and the answer to the question behind step 3. Say which file you wrote, and at which position the OUT switch stood. Leave out serial numbers and addresses of your own network.

<!-- Copyright (c) 2026 Rieger Gergő and the ATSB contributors -->
