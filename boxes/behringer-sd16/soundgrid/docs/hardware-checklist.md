# Hardware checklist of the SD16

What to do with a unit after a new image, in this order. The [status table](validation.md) says what has been done, and with which image.

> [!CAUTION]
> **Any input can put out 48 V, and a wrong clock or a misread bit is full-scale noise.** Unplug every microphone. No earphones and no loudspeaker on the outputs: a meter or
> a recorder. Nothing in the ULTRANET sockets.

## Image, start-up and audio

Nothing here needs 48 V.

"The record" below is the [status record](../../../../docs/protocols/soundgrid/ionic-16.md#status-record-of-the-sd16): the tool asks
for it over the port in use, without a JTAG adapter, from macOS or Linux, and clears no counter:

```sh
sudo python3 tools/diagnostics/sd16_status.py read <interface> <address of the SD16> <address of the interface>
```

It sends one frame to that address, at most three. The address of the SD16 is not printed on it: the web page and `GET /d` show it, `sd8_read.py` over
JTAG, and a capture of what LV1 exchanges with the unit. The third byte is `3b`, but `3a` in safe mode; the others
stay. Take two records a few seconds apart, the counters run on.

**Ask for a record before the new image is written.** Images up to 43cc5f4 have none: "the unit answers, its image has no status record". "No answer" means that the tool, the
interface or an address is wrong; put that right first. The image of 2d51dfb answers with a record.

1. Build with ISE and check the timing report: every constraint met, `TS_pll` included. The build script does it, and checks
   the pads. The program sits in one column of block RAMs (`constraints/sd16.ucf`), a layout that has run with 13 of them: `top_map.mrp` must show 14 block RAMs in the area group `program` (the build refuses fewer), and `image_size.py` about 270 pages (1.4.0: 271).
2. Keep a copy of the image that works and know how to put it back.
3. OUT on **17-24** (safe mode), power up: 3 flashes. If the LED of port A then stays red with a short green flash, the unit
   hears nothing: give it 6 s, during which it tries the other receive phases.
4. The record, first of all **receive phase**: 1 with 0 changes means that the phase of the data sheet works; 3 with 1 change that
   this unit needs the other one. The count of wrong check sequences must stand still. Note both.
5. LV1 at 48 kHz: the 16 inputs and 8 analogue outputs work as before. **Nothing in the ULTRANET sockets.** Ask for a gain change and, with **nothing connected**, for 48 V
   on one channel: no relay clicks and a multimeter reads 0 V on that input. The record: preamps not released, off.
6. OUT on **1-8**, power-cycle: 2 flashes. The unit must behave exactly as the previous image on 9-16. LV1 finds the stagebox of
   the sessions made there. At 48 kHz, the record:
   preamps released and driven, not locked. **ADC link at 48 kHz: the count of misread frames must stand still.** If it runs,
   the ADC sends something else in the spare bits and this counter means nothing at any rate.
7. OUT on **9-16**, power-cycle: the same, 2 flashes, and LV1 sees the same stagebox. The page opens at `http://192.168.10.100` after 10 s, from a computer in
   the same network. Then back to 1-8 while it runs: the audio goes on, the page is gone there and comes back at the address given by DHCP.
8. At **44.1, 48, 88.2 and 96 kHz**, a minute each, write down from the record: PLL rate, which must be that of LV1, and its edge
   difference, constant between two records; the cell of the converter frame and its range; the ADC link count. The cell must
   stay within 96 to 159. The range is the first measure of how far the real PLL wanders: one cell is 81 ns at 48 kHz, 41 ns at
   96 kHz. "Frame seated" should go up by 1 or 2 at each change of rate, not more, and since 1.4.0 not at all when only the clock role changes.
   **Read the smallest and the largest cell after every single change of rate, about 5 s after it and again a minute later, above
   all from 48 to 44.1 kHz and back.** They start afresh when the outputs open. The frame is seated before that and never after: a PLL
   that still moves then takes the frame along, and only these two numbers show it. In a simulation with a slowly settling PLL
   it went from cell 114 to 128 at 44.1 kHz. A range clearly wider after a change than after a power-up at the same rate means that
   the real one does it too, although the audio may sound right: then the frame has to be seated again while the outputs are open,
   which this program does not do. These numbers decide it.
9. Inputs with nothing connected and gain at 0 dB: the meters must show the same floor at 96 as at 48 kHz, within a few dB, on
   all 16. A floor near full scale or jumping means misread bits: with a JTAG adapter, try `07`, `01`, `05` in JTAG register 0
   and note which ones give a clean floor.
10. A 1 kHz sine at -20 dBu on one input, then on one of inputs 9 to 16: record it and look at the spectrum for
    isolated clicks.
11. Outputs, on a meter or a recorder input: a sine at -40 dBFS first, then louder.
12. Change 96, 48, 96, 44.1, 88.2 kHz several times, with a sine running: silence for 3 to 5 s each time, no
    bang. Then one hour at 96 kHz watching the LED of port A, which shows any damaged packet or gap.

## Test of port B

After the tests at 48 kHz above. Outputs on a recorder, no loudspeaker, 48 V off. The record is asked for over the port in use.

1. **Only B**, in a separate small switch with a computer, OUT on 17-24: after about 4 s and the start-up the LED of B shows the state of
   the unit, A blinks red. `ping` and the page answer: "Port B, linked: B". The record: receive phase of B 1 with 0 changes, wrong check sequences
   standing still for 10 minutes.
2. The same on 1-8 with LV1 on that switch: audio both ways, then gain, and 48 V on one empty input with a multimeter.
3. **Both cables in the switch of LV1**, plugged in before power-on. For 10 minutes: A in use, B green with a short red flash, no address
   conflict, no more errors in LV1 than with one cable.
4. Pull A with a sine running on one input and one output, recorded: the length of the gap, what LV1 shows, gain still works. Put A back:
   it stays on B. Pull B: back on A. 20 times at 48 and at 96 kHz.
5. The cables in two switches that are linked: pull A, then switch off the switch of A instead.
6. **B in another network** without SoundGrid, with a capture running there: nothing with the address of the unit may appear, with A
   plugged in, after A is pulled, and after a power cycle with both plugged in.

## Test of the panel features

After the tests at 48 kHz above, outputs on a meter, no microphone, 48 V off:

1. Gain, one input fed with a steady sine at -40 dBu: step the gain by 1 dB from 0 to 60. Each step must read 1.0 dB. The
   steps where a relay moves (3, 5, 8, 10 dB...) show the accuracy of the relays; in between only the trim moves.
2. Same sine, headphones off, a recorder on: turn the gain quickly both ways. Clicks of the relays are expected, no burst
   above the higher of the two levels.
3. Line mode: the level of 0 dB.
4. Output 1 with a sine at -20 dBFS: +18 reads 6.0 dB less than +24. The others must not move.
5. PSU lamps: INT green, EXT dark.
6. Errors: unplug the network cable for a second while audio plays to the outputs. The outputs stay silent until 3 s after the stream
   is back, then fade in without a click or a distorted start. The row from the server to the IONIC goes up when it is back, once. It must stay at 0 for an hour of normal use.
7. OUT to 17-24 for 2 s while running: every gain and 48 V go off at once, and stay off back on 1-8. Safe mode after a power cycle: another stagebox to LV1, and the gain does nothing.
8. Then 48 V on one empty input with a multimeter, and off again. The 48 V must come as fast as before.
9. The outputs on a recorder only, gain at 0, then at 30 and 60 dB: 48 V on and off with a microphone cable in the input. Note how
   much of the thump is left, and when it is over: it must be well within the second. No other input may drop.

## Test of the web page and its counters

With the outputs on a recorder, no loudspeaker, 48 V off:

1. The page opens from a phone at the address that the router lists as `SD16`, and `ping` answers. LV1 shows no more errors with the
   page open than without it.
2. Meters: a sine on each input in turn, then on each output: the right channel moves in LV1 and on the page.
3. Network reserve: note it with the network buffer of LV1 at 112 and at 224 samples. It must grow with the buffer, and be the
   same for an hour.
4. Events: pull the cable for 1 s, drive one input to full scale, change the rate. Each must be in the list with the right time. The
   pull gives one "lost" entry when the stream is back, `255+` after a long one: the whole pause counts as missing packets.
5. Silence of the source: play music from a computer, without a microphone in the mix, next to a recording. Every silence of the
   recording that is longer than 32 samples should be counted, and nothing else.
6. Change the rate from 48 to 96 and back to 48 kHz with a sine running, recorded: no click, with and without this image if the
   former one is at hand. It was never noted whether the change clicked before.

## Test of the web control

**Nothing connected to any input**, outputs on a recorder. The requests: [HTTP interface](http-api.md).

1. OUT on 17-24: `PUT /gain/1/20` and `PUT /48v/1/on?confirm=yes` answer 423, no relay clicks, a multimeter reads 0 V on input 1.
2. OUT on 1-8: the whole page loads, from Windows, macOS, iOS and Android (they must respect our segment size of 256 bytes).
3. `PUT /48v/1/on` answers 428 and nothing happens. With the confirmation: 48 V on input 1 and on no other. Off is at once.
4. A sine on input 2: gain steps from the page read as in *Test of the panel features*.
5. With LV1 attached: change a gain on the page, wait 10 minutes. Does LV1 send its own value by itself? Then one step up in LV1: which value comes?
   Which commands come when a session is loaded, and after the cable was out? The page shows them as LV1's values.
6. One hour at 96 kHz with a sine through one input and one output, recorded, first without a page, then with three pages open and a script that
   changes the gain of an unused input 5 times a second. Lost, damaged, gaps and the errors of LV1 stay at 0, and no step is in the recording.

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
