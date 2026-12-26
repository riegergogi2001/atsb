# Test plan for an AI agent beside an S32

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors, S32 AoIP port contributors.

You are an AI agent. Beside you is a person with a Behringer S32 that runs, or is about to run, the firmware of this folder: S32Flex+ AoIP 0.3.1, which makes the box a unit of a Dante-compatible audio network on two
networks at once. You have this repository, a computer in the network, and the USB console of the box. Nothing of 0.3.1 has ever run on a real S32: it was simulated and tested on a computer. Your work is to
find out what is true on the hardware, in the order below, and to write it down so that others can go on.

Read first: [README](../README.md), above all "Known gaps". Words: *network A* and *B* are two separate networks, on the sockets A and B of the box. *Sender*: a unit that sends audio to the box.

## Rules that stand above every test

1. **A person confirms every flash and every 48 V step, each time, in words.** You never write an image without that. You **never switch 48 V on by yourself**: no `PUT /48v/.../on` from you, in no form, unless the person beside the box has said yes to exactly this input just
   now. Off is always allowed.
2. Inputs are **empty** until test 8. No microphone, no line output, no output of the box goes to an input unless the test says so and 48 V is off for it.
3. Outputs go to a recorder, a meter or nothing. No loudspeaker, no headphones: a fault can jump to full scale.
4. The box is a Behringer S32. Nothing of this goes into a Midas DL32 or any other box: its outputs may hang on other lines, and its controller has another program.
5. You do not open the box and you do not ask anybody to. You do not probe mains.
6. You change nothing in the sources while a test runs. A fault is written down first.
7. Both test networks carry nothing but the test: no show, no other audio. The box may become the leader of their clock.
8. Addresses, serial numbers, Ethernet addresses, host names and names of people stay out of everything that you hand over.

**Stop, and tell the person to pull the power, when:** 48 V is on that nobody asked for; an output is loud when it should be silent; a relay chatters; smell, smoke or heat; the box starts again and again by itself; anything about 48 V is not as this plan says; or the box answers neither the page nor the console: then nobody knows what 48 V and the outputs do.
**Stop testing and go back to the last working images when** test 1 or 2 is wrong: everything else rests on them.

## What there is to ask

**The page**, plain HTTP, by address only (a host name gives 403). `BOX_A` is the address of the box on network A, `BOX_B` that on network B; the console says both.

```sh
curl -s http://$BOX_A/s | python3 -m json.tool        # state
curl -s http://$BOX_A/d | python3 -m json.tool        # details: once in 5 seconds at most
curl -s http://$BOX_A/e | python3 -m json.tool        # where our inputs go
```

| Field of `/s` | Means |
|---|---|
| `firmware` | version, date and commit of the build |
| `clock` | 0 nobody leads, 1 follows and is locked, 2 follows and is not locked yet, 3 leads |
| `rate` | sample rate, Hz |
| `nets` | networks A and B: 0 no cable, 1 looks for an address, 2 in use, 3 in use but its clock has another time, 4 the same network as A, not used |
| `state` | outputs 1 to 16: 0 free, 1 sender not found, 2 asking, 3 plays, 4 refused |
| `ways` | outputs 1 to 16: where the audio comes from now: 0 nothing, 1 A only, 2 B only, 3 A and B |
| `gaps`, `damaged` | gaps in the outputs, damaged packets, since the last "Clear"; they wrap at 65,536 |
| `gain`, `p48`, `ref` | dB of inputs 1 to 32; 48 V asked for, 0 or 1; full scale of the outputs, dBu |
| `in`, `out` | peaks, dB below full scale: -94 is nothing, 0 a clip |
| `locked` | 1: preamps not released yet. Not the same as `locked` on the console, which is the clock |
| `muteall` | 1: the button MUTE ALL is held, all outputs are silent |

| Field of `/d` | Means |
|---|---|
| `link`, `speed` | of ports A and B. Speed 6 is 100 Mbit/s full duplex, 1 and 5 are 10 |
| `ip`, `ipb` | addresses on A and B |
| `crc`, `crcb` | frames with a wrong check sequence on A and B, wrap at 256 |
| `lost`, `lostb`, `reserve`, `reserveb` | packets that came too late, and samples to spare since the last reading, A and B. 255: none came |
| `rxb`, `rx`, `tx` | audio packets kept from B, from both, and sent |
| `phase`, `phases` | sampling instant of the receiver of A, and how often it had to be changed |
| `pll`, `cell`, `adc` | converter clock in Hz; place of the converter frame, 128 is right, 96 to 159 good; frames misread |

**The console**: USB serial `1209:0002`, 38400 baud, one character, no Enter. It only reads.

```sh
ls /dev/cu.usbmodem*                                  # macOS; Linux: /dev/ttyACM*
PORT=/dev/cu.usbmodemXXXX
exec 3<>$PORT; stty 38400 raw -echo <&3; printf s >&3; head -1 <&3      # s: state; d: registers; g: pins
```

| | Example | Means |
|---|---|---|
| `s` | `aoip link=1 locked=1 mode=04 ip=... rx=003b lost=0000 linkb=1 b=2 ipb=... reset=08 faults=00 muteall=0 ms=0001d4c0` | `ip` and `ipb`: hexadecimal, the last number of the address first. `b`: network B as in `nets`. `reset`: why the box started, 04 reset pin, 08 power, 10 its own program or the bootloader, 20 or 40 a watchdog, sums are right. `locked`: the clock. `faults`: crashes since power came; any but 00 is a result to send, with what happened before it. `ms`: milliseconds since the start: smaller than before means **it has started again** |
| `d` | `aoip2 clkctl=0019 pre=0003 status=00360003 st=... pll=... rate=0000bb80 mac=... trim=... rxph=0001 led=... ms=...` | `clkctl` 0019 at 48 kHz, 001d at 96. `status`: bit 0 link A, bit 1 link B, bits 18 to 16 speed of A, bits 21 to 19 speed of B |
| `g` | `pins A=.... B=.... C=.... D=.... changed A=.... ...` | levels at the pins of the processor, and which have changed since the last `g` |

**The recorder**, [`tools/s32_record.py`](../tools/s32_record.py): reads `/s` and `/d` twice a second at most, writes a line for each answer into `<test>-<time>.jsonl`, and gives a verdict. 48 V on at any input is wrong for it, so it is not used in test 8. It never writes to the box. Its files hold no address and no name.

```sh
cd boxes/behringer-s32/s32flex-plus/aoip
python3 tools/s32_record.py --test 1.5 --a $BOX_A --seconds 600
```

`REC` below stands for `python3 tools/s32_record.py --a $BOX_A --b $BOX_B`. Its exit status is 0 when all is right.

**A sender with two networks.** Dante Virtual Soundcard has **one network only**: its outputs say "A only" and fall silent when A is pulled, and that is right. For tests 4 and 5:
- a genuine device with two networks, set to "redundant". **Nobody has tried one with this firmware: it would be the most valuable result of all.** Capture both networks if you can (Wireshark), from before the first patch;
- or [ATSB VSC](../../../../../mac-aoip/README.md) of this repository, on a Mac with two Ethernet ports: `cd mac-aoip && cargo build --release && target/release/atsb-aoip --interfaces en7 en21`, with the names of your two interfaces. A controller lists it as
  `ATSB-MAC` with four outputs. `tone 1 on` starts a tone at -40 dBFS. Over USB Ethernet adapters it can follow the clock but must not lead it.

## If there is one hour only

0, 1.1 to 1.4, 2.1, 2.2, 2.3, 7.1, then 1.6 and 3.1. What the first ones say decides whether anything else is worth the time; 3.1 is the largest open question of the hardware. "Needed by" in each test says what rests on it.

## 0. Safety and the way back

| Id | Do | Right if | Needed by |
|---|---|---|---|
| 0.1 | Ask the person: all inputs empty? Outputs on a recorder or a meter? Nothing in the P16 sockets? | three times yes | all |
| 0.2 | Find the last images that worked, with their SHA-256. The last pair of 0.2.0: gateware `a5ddeda2...`, packed program `1b313bda...` ([bring-up](bring-up.md), section 3.11). And the SoundGrid restore set, `sha256sum -c SHA256SUMS` in its folder | both files are there and the sums are right | all |
| 0.3 | Read `GET /s` of the firmware that runs now, if it answers: `p48` | all 0. Else the person switches 48 V off first | all |

**The way back**, the same as the way in: gateware first, then program, always both of one pair. The bootloader answers over USB when USB is plugged in first and the power comes then (`1397:00f7`). It cannot be overwritten. The commands are those
of the person's own flash tool; those of [bring-up](bring-up.md), section 3:

To the last AoIP pair:

```sh
python3 s32flash.py fpga <gateware>.bit --no-go
python3 s32flash.py flash <packed program>.bin --no-go
python3 s32flash.py start            # then the power off, USB out, the power on
```

To the original (SoundGrid) firmware, with the person's restore set: `soundgrid-fpga` is its gateware, `soundgrid-mcu` its program ([bring-up](bring-up.md), sections 3 and 5). ATSB Flasher does not do this for an S32.

```sh
./flash.sh list && ./flash.sh soundgrid-fpga && ./flash.sh soundgrid-mcu && ./flash.sh start
```

**USB and power, in every test:** with USB plugged in when the power comes, the box **stays in its bootloader**: `1397:00f7`, no console, no page, no audio. That is no fault. To start the program: pull USB, power on, plug USB in 5 s later.

## 1. After flashing

**1.1 The images.** *A person confirms.* Either the files that were given to you, or `make images VERSION=aoip PORT_B=0` and `make images VERSION=aoip` in the folder above this one. Compare the sums with those you were given:

```sh
shasum -a 256 aoip.bit aoip-program.bin
```

The program is raw and has to be packed with the person's own tool and key: `make pack VERSION=aoip KEY=<key>`, with `PORT_B=0` for the images without port B. Never ask for the key, never print or save it. Right if: the tag is `S32 `, the start address `0x08002000`, the check sum good. **Write the gateware without port B first.**
Save: all sums, that of the packed file too: it is the one that is written. **The program cannot tell which gateware it runs with**: write down which of the two is in the box.

**1.2 It starts.** Power off, **USB out**, cable in A only, power on, 5 s later USB in. Is `1397:00f7` there, it is in the bootloader: once more without USB. Wait 20 s, console, `s`, `d`.
Right if: the console has said `aoip regs ok` or `d` shows `clkctl=0019 pre=0003 rate=0000bb80`; `s` shows `link=1 mode=04 linkb=0`, `reset` with bit 08. Wrong if: `aoip regs fail` again and again, `FPGA load failed`, no console. Then stop, go back. Needed by: all.

**1.3 The version.** `curl -s http://$BOX_A/s`. Right if: `firmware` begins with `0.3.1` and has the commit that you were told, without a `+`; `p48` is 32 zeros; `gain` is 16 times 0 and 16 times -3; `ref` 16 times 24; `locked` 0. Any 1 in `p48`: **stop**. Needed by: all.

**1.3a No 48 V, measured.** *The person measures with a voltmeter, pins 2 and 3 against 1, at inputs 1, 16, 17 and 32.* `p48` only says what was ordered; the voltage has never been measured on this box. Right if: under 1 V at all four. More: **stop, power off.** Needed by: every test that connects something to an input.

**1.4 The network.** `ping -c 100 -i 0.2 $BOX_A`. Right if: no loss. Save the times. Needed by: 2.

**1.5 Idle for 10 minutes**, nothing patched. `python3 tools/s32_record.py --test 1.5 --a $BOX_A --seconds 600 --rate 48000 --nets 2,0 --damaged 0`; the console `s` before and after.
Right if: the verdict is right, `crc` and `adc` do not grow, `phases` stays, `ms` has gone on by 600,000. Wrong if: `ms` is smaller than before. Needed by: 6.

**1.6 The PHY of port B**, still with the gateware without port B. *By hand: a cable of network B into socket B.* `d` on the console after 5 s.
Right if: bits 21 to 19 of `status` are 6 (`status=0036....`), and `s` still says `linkb=0 b=0`: the gateware keeps port B off. Wrong if: the bits stay as without the cable: then test 3 cannot work. Needed by: 3.

## 2. Port A alone: what worked before

With the gateware without port B. Everything here ran with 0.2.0 or was meant to; something that is worse now is the most important thing to report.

**2.1 Audio at 48 kHz.** *By hand: patch in Dante Controller channels 1 and 2 of a sender to outputs 1 and 2, and input 2 of the box back to the sender; after 1.3a the loopback cable of section 3.9 of the bring-up from output 2 to input 2.* A tone of 1 kHz at -12 dBFS.
`python3 tools/s32_record.py --test 2.1 --a $BOX_A --seconds 120 --plays 1-2 --rate 48000`.
Right if: right, `out` of output 2 and `in` of input 2 are -11 to -12 and the tone arrives at the sender; with the tone off both are -94. Needed by: all of 4 to 6.

**2.2 96 kHz and back.** *By hand: the rate of box and sender in Dante Controller to 96 kHz, two minutes, back to 48.* Record with `--rate 96000 --plays 1-2`, begun 20 s after the change. `d` on the console: `clkctl=001d` at 96.
Right if: sound within 20 s of each change, `pll` 96000, `cell` between 96 and 159, `adc` stands still afterwards. **Listen to the recording at the change: a click?** Write it down either way: soft mute and relay close before the converters go into reset; what the relay itself does to a recorder is not known. Needed by: 4 at 96 kHz.

**2.3 All 16 outputs.** *By hand: patch outputs 1 to 16, any channels; the recorder on each in turn, or eight at a time.* A tone in one sender channel at a time.
Right if: each output plays what is patched to it and nothing else; `--plays 1-16` is right for 10 minutes. Note any output that is swapped, silent or distorted, by number. Needed by: 4.

**2.4 All 32 inputs.** *By hand, after 1.3a: a line source of -20 dBu into input 1, then 2, up to 32.* `GET /s`, field `in`.
Right if: only the input with the source moves, at the right number. At 48 kHz patch them to a receiver too and listen. Needed by: 6.1.

**2.5 Gain.** With the source in input 1, then 17: `curl -s -X PUT http://$BOX_A/gain/1/20` and so on: 0, 10, 20, 30, 0. Right if: `in` follows within 1 dB, no jump louder than the end value. `-3` is the lowest. Inputs 17 to 32 begin at -3. This moves relays and is allowed without asking; **do not touch `/48v/`**.

**2.6 The LEDs.** *A person looks.* Port A: green with the cable, red without. Port B: flashes green with what A receives. `curl -s -X PUT http://$BOX_A/identify`: all four on for 10 s. Right if: as said. Write down the colours.

**2.7 The page** in a browser at `http://$BOX_A/`: 48 sockets, rows Network A and B. Right if: it says "S32", the meters move, and nothing says "SD16".

**2.8 The cable of A out for 1 minute and back.** Right if: silence without a noise, and sound again by itself within 20 s after the cable is back.

## 3. Port B

*A person confirms:* write the gateware **with** port B (`build/aoip/aoip.bit`); the program stays. Do 1.2, 1.3 and 2.1 once more, short. Two networks with **no connection** between them: two switches, or two VLANs with untagged ports. Look with a computer first: nothing of A may be seen in B.

**3.1 B alone.** *By hand: cable in B only, power off, USB out, power on, USB in 5 s later.* Wait 40 s. Console `s`.
Right if: `linkb=1 b=2`, `ipb` is an address (from a server there, or 172.31.x.y), `ping` to it works from a computer in network B, `curl http://$BOX_B/s` answers with `nets` `[0,2]`, LED A red, B green.
Wrong: write down `s`, `d`, and after a cable in A as well `crcb` and `linkb`. `linkb=0`: the PHY. `b=1` for minutes with `crcb` that counts: frames come and cannot be read, the receive pins or the phase. `b=1`, `crcb` 0: nothing comes, or nothing leaves. A capture in network B tells: ARP questions of the box seen or not.
Then go back to the gateware without port B, and send this: it is a result. Needed by: all that follows.

**3.2 Both, 10 minutes, nothing patched.** `REC --test 3.2 --seconds 600 --nets 2,2 --damaged 0`. Right if: right, `crc` and `crcb` stay. Ping both all the time. Needed by: 4.

**3.3 Dante Controller**, set to both networks. *A person looks.* Right if: one device, "Redundant" or both networks shown; both addresses; 100 Mbps on both; the page "Network Status" shows bandwidth for both once audio runs. **What it shows is not proven: save pictures without names and addresses.**

**3.4 The Latency tab.** With audio patched, some minutes. Right if: a curve for the flows of the box, no late packets, and the largest value is below the latency chosen.

**3.5 The page over B while A is out.** *By hand: A out.* `curl http://$BOX_B/s`. Right if: it answers, `nets` `[0,2]`, and `curl -s -X PUT http://$BOX_B/gain/1/10` works. Put A back, gain back to 0.

## 4. Audio over both networks

A sender with two networks. Wait until `nets` is `[2,2]`, **then** patch: a tone to outputs 1 to 16, recorded, and inputs 1 to 4 of the box to the sender if it receives.

**4.1 Both copies.** `REC --test 4.1 --seconds 120 --plays 1-16 --both`. Right if: every output says "A and B". One that says "A only": wait 70 s, the box asks again by itself, then write down which sender it was. Watch `gaps` when `ways` goes from 1 to 3, at 96 kHz above all: the outputs go over then. Needed by: 4.2 to 4.9.

**4.2 A pulled ten times at 48 kHz.** *By hand: A out for 5 s, in, wait until `ways` is 3 again for all outputs (3 to 12 s), and 5 s more. Ten times.* `REC --test 4.2 --seconds 300 --plays 1-16 --both --pulls A=10`.
Right if: right, so no gap, and the recording has no mark at any pull: look at the wave, a jump between two samples larger than the tone can make. Each pull may cost one frame in `crc`. Needed by: everything that this firmware is for.

**4.3 B pulled ten times at 48 kHz.** The same with `--pulls B=10`.

**4.4, 4.5 The same at 96 kHz**, `--rate 96000`.

**4.6 Pulled too early.** *By hand: A out, in, and B out within 1 s.* This is both networks away: silence is right. Right if: it is silence and no noise, and sound comes back by itself. How long it takes: write it down.

**4.7 Both cables in one switch.** *By hand: B into the switch of A, while audio plays.* `REC --test 4.7 --seconds 60 --nets 2,4 --plays 1-16`. Right if: within some seconds `nets` `[2,4]`, LED B red, the audio goes on over A. Then B back into its network: `[2,2]` within some 15 s. Pull B at once if the switch floods.

**4.8 A break behind the switch.** *By hand: the cable between the switch of A and the sender out, that of the box stays.* Right if: `ways` 2 at once, no gap, `nets` stays `[2,2]` or says 3 for a moment. Back: 3 again.

**4.9 The sender starts again.** *By hand.* Right if: silence, then sound, perhaps "A only" at first and "A and B" by itself after 10 s or a minute. Never a loud noise.

**4.10 Long pull.** A out for 5 minutes. Right if: "B only" to the end. If the sound stops some seconds after the pull, the sender has given the box up: with a genuine device keep the capture of network B, it answers an open question of the protocol.

**4.11 Our inputs over both.** The receiver plays input 1; pull A, then B, as in 4.2 but three times each. Right if: the receiver counts no loss. `GET /e`: `ways` 3 for its flow.

## 5. The clock

**5.1 The box leads.** Nobody else prefers to lead. Right if: `clock` 3, the other units are locked, and stay locked while A is pulled for 1 minute, then B. `REC --test 5.1 --seconds 300 --leads --pulls A=1 --pulls B=1 --plays 1-2`.

**5.2 A genuine device or a computer leads**, on both networks. Right if: `clock` 1 within 2 minutes, `offset` between -5000 and 5000 (nanoseconds; a computer as leader is worse, up to 20000), and it stays 1 while A is pulled for 1 minute, then B. `--follows`.

**5.3 The leader goes.** *By hand: its power.* Right if: another leads within some seconds, or the box itself; the outputs of other senders go on or mute without a noise.

## 6. Load and time

**6.1 All 32 inputs at 48 kHz** to one receiver, with 16 outputs playing, 10 minutes. Right if: `GET /e` has 32 slots in all, no gap at the receiver, `--plays 1-16` right.

**6.2 The most at 96 kHz.** Patch inputs until the box refuses ("no room" in the controller). Right if: 16 inputs in two multicast flows of 8 fit with 6 more channels, a third flow of 8 is refused, and what runs has no gap. 32 inputs at 96 kHz do not fit on 100 Mbit/s: that is no fault.

**6.3 Multicast.** *By hand: make a multicast flow of inputs 1 to 8 in the controller, patch two receivers to it; a multicast flow of a sender to outputs 1 to 4.* Right if: both play, `ways` 3 with two networks. The switches need IGMP snooping with a querier in both networks, or none at all.

**6.4 Questions at once.** Dante Controller refreshed ten times, two browsers with the page, `ping -i 0.2` on both networks, 5 minutes, audio running. Right if: no gap, no loss of the lock, the page answers.

**6.5 One hour, then a night.** `REC --test 6.5 --seconds 3600 --plays 1-16 --both`, then `--seconds 36000`. The console `s` before and after. Right if: right, `crc` and `crcb` stay, `ms` has gone on. Every gap: the time in the file, and what else happened in the network then.

## 7. MUTE ALL and the lamps

**7.1 The button.** *By hand: audio on all 16 outputs, a recorder on two of them. The person presses the red button MUTE ALL, holds it for 10 s, releases it. Three times.* `curl -s http://$BOX_A/s`, field `muteall`, while it is held and after.
Right if: within 0.1 s all outputs are silent, without a click; `muteall` is 1, the page says "MUTE ALL held, outputs silent"; it stays so for as long as the button is held, also when somebody changes the sample rate or a patch meanwhile; about 3 s after the
release the audio is back by itself. The inputs go on to the network all the time. Wrong if: nothing happens: `g` on the console twice, press and hold, `g`: bit `0800` of port B must change (PB11). If the outputs never open and `muteall` is 1 without a hand on the button: the pin is another one, a result too.
**7.2** Ask the person how the box behaves with the original firmware: what goes silent, outputs or inputs; only while pressed, or from press to press.
**7.3** *The person looks:* do the lamps beside the inputs light in test 8? Are the AES50 SYNC lamps the port LEDs of 2.6?

## 7b. The combined version

Only after tests 1 to 4 with the AoIP version alone. *A person confirms* the write: all five images of one `make images VERSION=combined`, with `tools/multiboot_install.py`, `--dry-run` first ([how](../../README.md#build-and-install)).

**7b.1 The choice.** *By hand: USB out, power on with MUTE ALL held until port A is red, release; then power off and on without the button.* Three times each. Right if: AoIP (`firmware` 0.3.1 on the page) with the button, SoundGrid without. Write down how long each change takes; a start without a change is
quick. **Never cut the power while the box changes**: both gatewares may be lost, and it must be written again over USB. All LEDs blinking: the loader has refused an image; its console says why.
**7b.2 Both play.** In AoIP 2.1, 2.2 and 4.2 once more; in SoundGrid the person's own loopback at 48 and 96 kHz. Right if: as when they were alone.
**7b.3 It stays AoIP after a crash.** Nobody can make it crash on purpose with this firmware. If `faults` on the console is ever above 00: is the box still AoIP? Write it down.

## 8. Last, with a meter: 48 V

**First: all inputs empty again?** Ask the person, for every one of the 32: source, loopback cable, everything out. Then:

*The person measures and says yes to each input, one after the other.* Nothing but a voltmeter or a phantom tester on the input, pins 2 and 3 against 1. You send the order only after that yes, for that input only.

**8.1** For input N from 1 to 32: before: 0 V. `curl -s -X PUT "http://$BOX_A/48v/N/on"` must answer 428 and do nothing. Then `curl -s -X PUT "http://$BOX_A/48v/N/on?confirm=yes"`. Right if: 44 to 52 V on N within 2 s, `p48` has a 1 at N alone, and the inputs beside it stay at 0 V (N-1, N+1, and the one 16 further: two chains). Then
`curl -s -X PUT "http://$BOX_A/48v/N/off"`: 0 V within some seconds. Wrong in any way: **off, power off, stop.**
**8.2** Off while A is out: on for input 1 as above, *A pulled*, `curl -s -X PUT "http://$BOX_B/48v/1/off"`. Right if: the meter goes to 0.
**8.2a The step.** With a recorder at the receiver of input 1, gain 0: 48 V on, off, three times. How loud is the step in the recording? The preamps switch within 1 ms of the order, and the digital mute takes 11 ms.
**8.3** On for input 1, then power off, USB out, power on, USB in 5 s later; `s` must answer, or the program has not started and the test says nothing. Right if: 0 V after the start, and at no moment of it more than a fading rest.
At the end `GET /s`: `p48` is 32 zeros.

## Result form

Fill it in and bring it back as an issue or a pull request of this repository, with the `.jsonl` files. Not in it: addresses, Ethernet addresses, serial numbers, host names, names of people or of a show. The files of the recorder are clean; pictures and captures are not: look at them, and offer a capture in words instead.

```text
S32 test report, firmware <text of the field `firmware`>, date <YYYY-MM-DD>
Images: gateware without port B  sha256 <...>
        gateware with port B     sha256 <...>
        program, raw             sha256 <...>
        program, packed          sha256 <...>
Networks: <two switches | VLANs>, rate(s) tested, sender <kind, e.g. "genuine device with two networks", "ATSB VSC", "Dante Virtual Soundcard">

| Test | Pass, fail, not done | Values (numbers, not words) | File | Remark |
|---|---|---|---|---|
| 1.2 | | reset=.. clkctl=.... status=........ | | |
| 1.5 | | gaps, crc, adc | 1.5-....jsonl | |
| ... | | | | |

What was heard, and when:
Anything that was not as the plan says, also when the test passed:
MUTE ALL: silent while held (yes/no), back after s; what the original firmware does:
State of the box at the end: images on it, 48 V off (yes/no), rate:
```

A test that was not done is as good to know as one that failed: leave no line out.
