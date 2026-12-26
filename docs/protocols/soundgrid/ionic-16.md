# IONIC 16 panel

The SD16 target presents itself as a Waves IONIC 16, vendor 21, device 0. LV1 then opens its own IONIC panel and sends
every control of it. This page gives the meaning of those commands and what the SD16 does with them.

The meanings were taken from the behaviour of LV1 16.5 and its IONIC module, and are described in our own words.
**Verified** below means seen in traffic between LV1 and an SD16. **From LV1** means that this is how LV1 or its panel
builds or reads the field, not tried with this firmware. The other marks are those of the [index](index.md).

## Transport

Everything uses the device property request (service 2, operation `16`). The property number selects a gateway and the
flags field is a sub-command.

- **Property `0x45`, sub-command 1**: a 68-byte frame for the controller of the stagebox. It is made of pairs (marker,
  byte): `03` command, `02` d0 to `02` d31, `02` checksum, the 8-bit sum of the command and data bytes. The reply repeats the
  request, with a checksum of its own; in commands 5 and 6 the device fills in the data.
- **Property `0x46`**: sub-command 1 returns the protocol version, which must be 1. 4 returns the meters: 512 bytes, one
  `u32` per channel from byte 16, inputs then outputs. 6 and 7 are settings that must come back unchanged.

## Controller commands

| Command | Data | SD16 |
|---:|---|---|
| 3 | d0 to d11: full scale of line outputs 1 to 12, 1 = +24 dBu, 0 = +18 dBu. All 12 in each frame | lines 1 to 8: +18 is 6.02 dB lower, digital. Lines 9 to 12: no effect |
| 5 | reply: d0 to d3 hardware version, d4, d5 firmware version, d6, d7 protocol versions, both 1 or LV1 refuses the device (**Verified**) | fixed values |
| 6 | reply: d0, d1 temperature in tenths of a degree, d2 power supplies, see below | no sensor: length of the preamp chain. INT on, EXT off |
| 7 | d0 channel from 0, d1 gain in dB + 3 (0 to 63), d2 = 1 on the change out of line mode. Line mode sends d1 = 3 | relay step and digital trim; d2 ignored |
| 8 | d0 channel, d1 = 1: 48 V on | relay |
| 9 | d0 channel, d1 = 1 or 0: HMX, the harmonic enhancer | none, returned unchanged |
| 10 | d0 channel, d1 = 1 or 0: input impedance, 2 or 7 kohm | none, returned unchanged |

Commands 3, 7, 8, 9 and 10 were seen in traffic (**Verified**); their meaning is **From LV1**. Which of the two impedances
is 1 is **Unknown**. HMX and the impedance are analog circuits that the SD16 does not have.

**Line outputs 9 to 12.** The SD16 has 8 converters. 9-10 and 11-12 are two AES3 pairs, always at 0 dB: a digital signal has no dBu. The button of the
panel moves and is answered, and changes nothing. Their meters are in the same block as the others, after line 8. The AES pair
and the headphones that the panel also shows stay unconnected. **Simulated.** Earlier images
announced and accepted these lines too, with the same answers byte for byte, and played them nowhere: a session finds the same device.

**Power supplies.** The panel has two lamps. For the first, bit 0 of d2 says that the supply exists and bit 2 that it works;
for the second, bits 1 and 3 (**From LV1**). The SD16 answers 5. That the first lamp is INT and the
second EXT is **Inferred** from their order.

## Losses: `stream.get_rx_status`

LV1 polls every device about 5 times per second. Each received stream has a record of seven `u32`. The meaning comes from a
real SoundGrid server (16.5) and LV1 16, recorded while the network cable of the other end was out for 4.46 s: 6,688 packets
of 32 samples at 48 kHz.

| Word | Content | Status | SD16 |
|---:|---|---|---|
| 0 | number of the stream in the table | **Verified** | same |
| 1 | packets lost since the previous read; the server said 6,687 | **Verified** | packets missing, damaged or too late to be played |
| 2 | 0 in every reply seen | **Unknown** | 0 |
| 3 | gaps since the previous read; the server said 1 | **Verified** | gaps |
| 4, 5 | 0 in every reply seen | **Unknown** | 0 |
| 6 | arrival offset, signed; the server says 0, the WavesProtocol reference 8 | **External** | 8 |

- **Reading clears.** The 34 replies after the event were all zero, while LV1 kept its sum: LV1 adds word 1 of each reply to
  its *Errors* column (**Verified**). A device that sent a running total would make that column grow without end.
- **The receiver counts.** What the SD16 reports shows in the row from the server to the IONIC. The row from the IONIC to the
  server is counted by the server.
- **Several hosts.** Every host that polls clears the counters, so each sees only a part of the losses. A stagebox cannot
  tell which of them shows the numbers.
- **Not a loss**: the silence at a switch of configuration or a change of rate, everything while the stagebox is not locked to
  its clock master, and lateness in a stream without channels, which has nothing to play.
- Lost packets are counted when the next good one arrives. As long as a cable is out, the count stays 0.

The counters of the SD16 are **Simulated**.

## Status record of the SD16

Not a part of the IONIC protocol: an addition of this firmware for ATSB Flasher and for diagnosis, without JTAG. A read of
property `0x53443136` ("SD16") **without data** is answered by a record of 21 little-endian `u32`, 84 bytes, after the usual
status, property number, length and flags. It has no write path. With data, the property is an ordinary one that comes back
unchanged.

**It clears nothing.** The counters that a read clears, losses and meters, belong to LV1 and are not in it. Every counter here
runs on and wraps: compare two records.

| Word | Content |
|---:|---|
| 0, 1 | version of the record, 1; number of words, 21; 20 in the first images. Later versions add words at the end |
| 2 | sample rate |
| 3, 4 | token of the last configuration received; of the one that runs |
| 5, 6 | requests not known; firmware updates refused |
| 7 | state: bit 0 link A, 1 link B, 2 port B is in use (always 0 in earlier images), 4 claimed by a host, 6:5 receive phase, 9:8 clock (0 no master, 1 locked, 2 synchronising), 12 clock master, 13 the last configuration runs, 16:14 mode (4 normal, 5 safe, 2 and 3 errors; 1 in earlier images: up to 48 kHz), 31:17 word 5 |
| 8 | audio PLL: 17:0 rate in Hz, 25:18 edge difference, constant when locked, 31:26 number of the measurement |
| 9 | 15:0 control frames received, 31:16 lost because the queue was full or the frame too long |
| 10 | every frame on the wire of the port in use: 15:0 right check sequence, 23:16 wrong, 31:24 starts |
| 11 | 7:0 receive phase of the port in use, 31:8 changes of it since start-up |
| 12 | 15:0 converter frames, 23:16 cell of the converter frame in which the samples for the DAC arrive, about 128 |
| 13 | smallest (7:0) and largest (15:8) cell since the outputs were allowed to open; 23:16 times the frame was seated, wraps at 256 |
| 14 | 15:0 converter frames misread, 17:16 capture instant |
| 15 | preamps: bit 0 released by the firmware, 1 driven, 2 locked until power-off |
| 16 | audio packets: 31:16 received, 15:0 sent |
| 17, 18 | audio packets damaged; gaps in the outputs |
| 19 | milliseconds since start-up |
| 20 | digital outputs 9 to 12: bit 0 on their pads (0: built with `AES_PINS=0`), 2:1 the two lines at that moment |

[`sd16_status.py`](../../../tools/diagnostics/sd16_status.py) asks a unit for it (`read`, macOS and Linux, administrator rights),
prints the request, or decodes a reply or a capture file. **Simulated**: LV1 has never been seen to ask for this number, and has not been tried next to a second reader.
