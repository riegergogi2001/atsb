# Using the SD16

> [!IMPORTANT]
> Not released. Read the [box at the top of the firmware page](../README.md) and the [validation status](validation.md)
> first: parts of this have only been simulated.

With this firmware an SD16 appears in LV1 as a Waves IONIC 16: 16 inputs with gain and 48 V, 8 analogue outputs, and line outputs 9 to 12 as digital ones. LV1 needs no
driver for it. Gain and 48 V start at 0 dB and off, until LV1 or the [web page](web-page.md) says something else.

## Operating modes

One image. The OUT switch on the rear chooses, at power-up, between the normal mode and the safe one. At any time it also chooses the IP address and
what the [web page](web-page.md) may do:

| OUT switch | Mode | IP address | Gain and 48 V on over the web | Sample rates announced | Gain and 48 V | Flashes at start-up | Third byte of the Ethernet address |
|---|---|---|---|---|---|---|---|
| 1-8 | normal | from the network (DHCP) | not while LV1 uses the unit | 44.1, 48, 88.2 and 96 kHz, LV1 chooses | yes | 2 | `3b` |
| 9-16 | normal, for setting up | **fixed: 192.168.10.100** | also while LV1 uses the unit | the same | yes | 2 | `3b` |
| 17-24 | safe | from the network (DHCP) | no | 44.1 and 48 kHz | **locked off by the gateware** | 3 | `3a` |

- **Turned while the unit runs**, a new position counts after 1 s. The IP address and the rights of the web follow it: the old address is given up at once, an
  open page has to be opened again at the new one, and audio, SoundGrid, gain, 48 V and the port in use go on untouched. Mode, sample rates and
  Ethernet address stay as they were at power-up. The exception is 17-24, below.
- **The fixed address is for one box in a network.** Two boxes on 9-16 in the same rack want the same address: the second one finds it taken and
  uses an address of its own choice, `169.254.x.y`, which is hard to find; when both start together, both may do so. Put one box at a time on 9-16, set it up, and turn it back.
- An address can also be [set on the page](web-page.md#set-the-address-on-the-page), in every position, until the switch is turned or the power is off.

- The mode is taken once the switch has not moved for 1 s. Until then nothing goes on the network, no IP address either, and the preamps are
  locked. Moving the switch later does not change the mode, only a power cycle does, but **on 17-24 the preamps are off at
  once, and after 1 s there they stay off until the next power cycle**: the gateware looks at the position last reported
  by the controller. A bump shorter than that only mutes them: they come back as they were, 48 V included. After a longer
  stay, gain and 48 V need a power cycle; moving the switch back is not enough.
- The LEDs of both ports flash the number of the mode, one flash a second, for the first 4 s. The same number ends the
  firmware build string sent to the host, `(sd16-soundgrid 2)`. The version numbers are the same in every mode, because
  the host compares those; whether LV1 shows the build string is not known.
- Each mode has an address of its own: LV1 keeps the capabilities of a device under its address, and a session made with all
  rates must not meet other capabilities there. So to LV1 the unit in safe mode is **another stagebox**: a session made in normal
  mode does not find it there, it has to be assigned.
- 1-8 had 44.1 and 48 kHz only, one flash and the address of safe mode, in earlier images. What 9-16 did then is now on both. A
  session made on 9-16 opens as before; one made on 1-8 needs the stagebox assigned once.
- The lock is the state of the FPGA after configuration. The firmware releases it with one explicit write, in normal
  mode only. While locked, the output enable of the 74HCT595 stays inactive and no word is sent to them.
  In safe mode the host still shows its gain and 48 V settings; they have no effect.

## Port B, the backup of port A

Plug a second cable from the same network into B. When A loses its link, the unit goes on over B: SoundGrid, control, DHCP, `ping` and
the page, with the same address, in every position of the OUT switch. Seen on a unit with version 1.2.0 ([validation](validation.md)); the details below are mostly **Simulated**.

- **Not seamless.** All inputs and outputs drop for a moment, see the times below; the outputs fade, as in any gap.
- **It stays on B.** It goes back only when B loses its link and A has one, by the same rule. So a loose cable makes one change, not many.
- **Only the port in use ever sends.** Both cables in one switch are no loop and never show the same address twice.
- **B must be in the SoundGrid network.** A change needs a SoundGrid frame heard on the other port in the last 2 s. Without one the unit
  stays where it is and sends nothing there, so B in the house network does no harm. The beacons of the clock master, our own too, come 10
  times a second and are enough. A second, separate SoundGrid network on B is not told from the right one.
- **Only B plugged in** at power-on: B is used once it has had a link for 4 s and A none. Then nothing is asked of its network, as for A.
  If A comes up later than that, because its switch starts slowly, the unit stays on B. So with B in a foreign network, let the switch of A
  start first.
- **The cable of A moved to B**, with nothing in A: it goes on when a SoundGrid frame arrives there, from LV1 for example.
- **Gain and 48 V** go on: the controller is told "port A linked" for the port in use, whichever it is (`rtl/mcu/mcu_bus.v`). A change of
  ports touches neither the preamp word nor the lock of safe mode.

It covers a dead cable, socket or switch port, **not a switch that hangs with its lights on**: the link is all that is looked at.

| Part of the gap | Time | |
|---|---|---|
| The PHY notices that the link is gone | not known | only the unit can tell |
| The gateware reads it | 0.23 ms at most, 0.08 to 0.18 ms seen | calculated and Simulated: each link is read every 0.18 ms (`rtl/eth/mdio_poll.v`) |
| Change of ports, once the frame under way has left | 0.12 ms at most | calculated and Simulated |
| Next audio packet | 0.33 ms at most with 16 samples at 48 kHz, 0.67 ms with 32 | calculated |
| The network switch sends to the new port | from our first frame on | Inferred |

In the simulation at 48 kHz with 16 samples per packet, 0 or 1 packet of each stream was lost at a change, from the pull of the cable on. On the unit,
at 96 kHz: 2 packets in one change, 325 ms in another, where the other cable had been in for only 4 s.

## LEDs of ports A and B

The first line that applies wins. A steady red is not possible: the original controller blinks it. The port in use shows the state of the
unit, the other one only its link.

| State | Port in use | The other port |
|---|---|---|
| Device in error: controller silent for 15 s, or Device DNA unreadable | three red bursts, pause | same |
| Identify, from LV1, 10 s | green blinking, alternating with the other one | the same |
| No Ethernet link | red blinking | B: off. A: red blinking, because with "off" the controller would stop reading gain and 48 V |
| **Hears nothing**: link present, but not one intact frame for 5 s. Nothing is sent there, or the reception does not work | red, short green flash every 2 s | - |
| Fault | green and red alternating | - |
| Linked, not in use by a host | green, short red flash every 2 s | the same, always while linked |
| In use by a host, clock valid | steady green | - |

Faults shown at any time: no clock from the converters for 2 s (the original controller is known to turn every LED off then,
so this one may never be seen); a configuration that runs at 88.2 or 96 kHz in safe mode, where the audio is cut;
preamps locked until power-off by a stay on 17-24; clock slave without a beacon of its master for 3 s. Faults shown only
while a host uses the unit: clock not locked for 5 s, frames or audio packets lost (3 s), address conflict (10 s).

Seen on the unit, with earlier images: the flashes at start-up, steady green in use, red without a cable. The rest is
Software (`make test-mode`) and Simulated.

## The IONIC panel of LV1

| Control | What it does here |
|---|---|
| Gain | 1 dB steps from -3 to 60 dB. The relays give the last step of 2.5 dB at or below the request, up to 45 dB; a digital trim adds the rest: 0 to 2 dB, up to 15 dB for 60 dB |
| Line mode | gain 0 dB, no trim |
| 48 V | relay of the channel. That input is silent for 1 s after each switch, on or off |
| Outputs +18 / +24 dBu | +24, the default, is the level of the converters; +18 is 6.02 dB lower, digital. The meters show the level below the full scale chosen, so they do not move |
| Input and output meters | peaks after the trim, so what LV1 receives |
| PSU | INT on, EXT off, always |
| Temperature | no sensor: a tenth of the length of the preamp chain, 14.4 |
| Errors, in the routing view | row from the server to the IONIC: packets lost, damaged or late. The other row is counted by the server. With several LV1 systems, each one sees only a part: every poll clears the counters |
| HMX, 2 kohm impedance | accepted, **no effect**: analog circuits that the SD16 does not have |

- Meaning of the commands and of the reply that carries the errors: [IONIC 16 panel](../../../../docs/protocols/soundgrid/ionic-16.md).
- **Clipping.** The trim is never negative (except at -3 dB), so the digital side reaches full scale before the converter
  does. It saturates and never wraps, and the meters show it. Above 45 dB the trim adds no resolution, only level.
- **Changes.** The trim moves along a ramp, 3 ms for 2 dB. The relays move later, when the original controller has read
  its message; until then the level stays at or below the higher of the two gains, at most 2 dB under the lower one.
  The clicks of the relays themselves remain. A gain going down is complete after up to 150 ms (`fw/sg_gain.c`; the
  100 ms allowed for the relays are not measured).
- **Locked preamps** (safe mode, or an image built with `NO_PREAMPS = 1`): the gateware keeps the trims at 0 dB, so the
  gain does nothing at all. The output level still works.
- **48 V.** When the 48 V of an input is really switched, that input alone goes silent for 1 s, so that the thump does not reach the
  PA, then comes back at the gain it has by then (`fw/sg_mute.c`). Switching again meanwhile starts the second again. The command
  to the relay leaves at once, as before: the silence only watches. So the first ms of a thump may pass when the trim is high: the
  ramp to zero takes 11 ms at 0 dB, up to 65 ms at 60 dB of gain, the relay moves up to 40 ms or more after the command. The 1 s
  is a guess, no thump has been measured. The meters of the input show the silence. In safe mode nothing changes.
- **A change of rate** fades the outputs to silence before the clocks move (`fw/outputs.c`): the original controller mutes them only
  up to 100 ms later. The program waits 192 samples for it, 4.4 ms at 44.1 kHz and 2 ms at 96 kHz, once per change. At a change of
  the clock role the streams are cut first and the outputs fade as in a gap; nothing waits.
  The inputs are silent from the change until the converters run at the new rate, for as long as the analogue outputs are muted.
- **Silence until the stream has settled** (`fw/settle.c`). The outputs give digital silence until what LV1 sends has run for **3 s
  without a fault**: no gap in an output, no damaged packet, no 5 ms without a packet, the clock locked. Then they fade in over 128
  samples, 1.3 ms at 96 kHz. A fault starts the 3 s again, but 10 s after the first packet they open in any case.
  - The wait begins with a change of the clocks (power-up, rate, clock role, lock lost and found) and when the stream **stops: not
    one audio packet for 500 ms**. So it covers a cable put back, LV1 connecting, and all outputs unpatched and patched again.
  - Nothing else begins it. A lost or damaged packet, a gap under 500 ms or a source that plays silence costs only itself, however
    often it happens. A host that connects while the stream runs on changes nothing either.
  - The packets of all received streams are counted together: a second sender that joins while the first one plays is heard at once.
  - Not seen by any counter, and so no fault: a sender that sets its clock back a little and sends dates again. That clicks, and
    ends within the 3 s only if the sender has settled by then.
  - The output meters in LV1 and on the page show the stream during the wait: they sit before the level.
- **Gaps in playback** fade out over the missing samples and fade in over 128 samples, 2.7 ms at 48 kHz. The start of a
  stream fades in too.

On the unit, with an image from before the 1 dB steps: gain and 48 V work (Hardware, reported by the
owner). The 1 dB trim, the output levels and the error counts are Simulated.

Inputs 15 and 16 are marked Hi-Z on the unit (Hardware). With nothing connected they read some 10 dB louder than most others.

## Digital outputs

Lines 9 to 12 of the IONIC panel are two AES3 (AES/EBU) outputs, meant for the ULTRANET sockets: 9-10 is pair 1, 11-12 is pair 2, the
same two pairs on all four sockets. The AES pair and the headphones of the panel stay unconnected. The personal mixers made for
those sockets do not understand AES3.

**Plug nothing into an ULTRANET socket before the [measurements](../../docs/ultranet-measurements.md).** The
sockets carry a supply for the mixers, on contacts and with a voltage that nobody has measured: a wrong cable can destroy what is
plugged in.

What is known of the four balls, T13, R13, P12 and P13:

- **Verified**: the official image drives all four, single-ended, with the standard, drive and slew used here. So driving them is what
  the board was made for.
- **Inferred**: that they lead to the ULTRANET sockets, which two make a pair, and which wire is plus.

`AES_PINS=0` builds an image that leaves the four balls alone, as inputs with a pull-down: the way back if the measurements say no. It
differs in the four pads and in nothing else, and the build refuses an image whose balls are not as asked for (`ise/check_reports.sh
aes`). The web page and the status record say which of the two runs.

| | |
|---|---|
| Format | professional, linear PCM, 24 bits, two independent channels, no emphasis, sample rate, CRC, validity and user bits 0 |
| Rates | those of the converters: 44.1 and 48 kHz, in normal mode 88.2 and 96 kHz |
| Nothing patched | a valid stream of silence, from the start of the unit on, also in safe mode |
| Level | always 0 dB, bit for bit what LV1 sends. **The +18 / +24 dBu button has no effect on these lines**: it is answered, and LV1 shows it moved |
| Meters, clip, silence in the source, gaps | as for the other outputs, in LV1, on the page and in the event log |
| Missing packets | fade out and fade in, as on the other outputs |
| Start, stream back, change of rate or of clock master | silent as long as the analogue outputs, by the same rule (`fw/outputs.c`, `fw/settle.c`). The stream goes on while the PLL settles: a receiver loses its lock for that time, but never gets a malformed frame. What the channel status says of the rate changes between two blocks. One sample of the fade may be lost |
| No clock from the PLL for 100 us | both wires of both pairs low: no direct voltage across a transformer |
| Delay | the same date as the XLR outputs, then 0.1 to 1.5 samples before the AES3 frame starts |

- An existing session finds the same device: the unit has always announced 12 lines and accepted patches to 9 to 12, and all its
  answers are the same byte for byte. **What a session has patched there is now sent out.**

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
