# Planned: settings that survive power-off

Copyright (c) 2026 Rieger Gergő and the ATSB contributors.

**An idea, nothing is built.** Today a box forgets everything at power-off. With SoundGrid, LV1 brings gain back from its session; with AoIP nothing does. In future the box keeps **everything
that somebody set**:

| What | SoundGrid | AoIP |
|---|---|---|
| Address of each port: **automatic (DHCP) or fixed**, with mask and gateway | yes | yes, for both networks |
| Name of the box, names of the channels | name of the box | yes |
| Gain and digital trim of each input | until LV1 sets its own | yes |
| Patches: which sender feeds which output | LV1 does this | yes, as other devices on such a network do |
| Sample rate, clock leader or follower, latency | LV1 does this | yes |
| Mute and level of the outputs | yes | yes |
| **48 V** | **never** | **never** |

All of it together takes less than 4 KB.

**48 V never comes back by itself.** It stays off after every start, whatever was saved.

## What must still work with a wrong setting

- **A wrong fixed address must not lock anybody out.** One position of the OUT switch at power-on ignores what is saved and starts as today, as 9-16 does now for SoundGrid with its known address. The web page and
  ATSB Flasher say which one.
- **Clear everything** is one button on the web page, and writing a firmware or the original one clears it too.
- **Outputs stay muted** until the clock is locked and the audio has settled, also with saved patches: nothing starts by surprise.
- Settings of another version are used only as far as they are understood. A damaged copy is ignored, and the box starts as today.
- The web page shows what is saved and what is only set until power-off.

## Two ways, for the SD8 and SD16 of revision A

| | A. The flash memory that is there | B. A small processor on the connector X4 |
|---|---|---|
| Who can use it | everybody, as a normal firmware | only somebody who may open the box: there is mains voltage inside |
| Hardware | none | for example an RP2040, 3.3 V, with its own supply. No radio beside the microphone inputs |
| Room | the flash has 1 MB, the largest image takes about 0.6 MB (**Verified**). Settings need less than 4 KB | plenty |
| Also possible | nothing else | logs, and the web page outside the FPGA, whose program memory is nearly full. Too slow for audio |
| Difficulty | the original controller drives the same bus while the box runs. Two drivers at once can spoil a write, or the image | JTAG is slow, and what it writes needs the same checks as the web page |

**A comes first.** B only if A cannot be made safe. How the memory and the bus are wired: [flash memory](../boxes/behringer-sd8/docs/flash-memory.md), [balls of the controller](../boxes/behringer-sd8/docs/fpga-pinout.md#controller).

## Steps for A

Each one ends with a result that is written down. Without it the next one does not begin.

1. **Only listen.** Count on a real SD16 when the controller uses the bus: at the start, in quiet, when gain and 48 V change. Nothing is driven.
2. **Read** the identifier of the flash in a gap, and compare. Still nothing is written.
3. **Simulate** the bus with both drivers, and power lost at every moment of a write.
4. **Write one page** far behind the image, on a unit whose owner agrees, with the original firmware at hand. The update mode over USB is separate, so a spoiled image can be written again.
5. **Two copies with a number and a check sum**, written in turns, so that a power loss never loses both. A page is written only some seconds after the last change, because flash wears out.

Before step 4: does a write of ATSB Flasher touch these pages? The update mode of revision A also writes to [a second page](../boxes/behringer-sd8/docs/flash-memory.md#2-the-second-write).

The S32 has a processor with flash of its own, so it can be done there more simply; not looked at yet.
