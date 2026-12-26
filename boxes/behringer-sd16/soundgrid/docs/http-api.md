# HTTP interface of the SD16

> [!IMPORTANT]
> In the released images of 1.3.0 and 1.4.0. What was tried on a real SD16, and with which version: [validation](validation.md).

Plain HTTP on port 80, one request for each connection, no login. For `curl`, Bitfocus Companion or a program of your own. Read the
[page about the web page](web-page.md) first: how to find the address, what happens next to LV1, and who can reach it.

## Requests

Everything is in the path. No request has a body; one that comes anyway is not looked at.

| Request | What it does |
|---|---|
| `GET /s` | the state, JSON |
| `GET /d` | network, ports, counters, clock and converters, JSON |
| `GET /e` | the [event log](#the-event-log-e), binary |
| `PUT /gain/<1-16>/<-3 to 60>` | gain in dB. 0 is line mode |
| `PATCH /gain/<1-16>/up`, `/down` | 1 dB more or less |
| `PUT /48v/<1-16>/off` | 48 V off, at once |
| `PUT /48v/<1-16>/on?confirm=yes` | 48 V on. Without the confirmation: error 428 |
| `PUT /out/<1-8>/18`, `/24` | full scale of an output in dBu |
| `PUT /ip/<address>/<8 to 30>` | IP address and length of its netmask, 24 for `255.255.255.0`, [until power-off](web-page.md#set-the-address-on-the-page). The answer comes before the change, about 4 s; ask for something at the new address within 60 s, or the old one comes back |
| `PUT /ip/auto` | IP address by DHCP again, without a way back |
| `PUT /identify` | the LEDs of the ports blink for 10 s |
| `PUT /clear` | empties the event log and starts the error counts of the page again |

`GET` changes nothing on the stagebox. Only `reserve` in `/s` starts again at each reading, so two programs that read it share it. **An accepted change is answered with the state as it is then**, the same as `GET /s`.

The steps use `PATCH` on purpose. Many clients repeat a `PUT` by themselves after a network error, which HTTP allows: setting 24 dB twice does no
harm, one step up twice does.

| Answer | Meaning |
|---|---|
| 200 | done |
| 400 | no such channel or value; also a step beyond the ends |
| 403 | the SD16 was asked for by a name instead of an address in digits |
| 404 | no such request |
| 423 | gain and 48 V on are locked, `locked` in the state says why. 48 V off is never refused |
| 428 | 48 V on without `?confirm=yes` |

Errors have no text. Nothing has changed then.

## Examples

```sh
curl http://169.254.x.y/s
curl -X PUT http://169.254.x.y/gain/3/24
curl -X PATCH http://169.254.x.y/gain/3/up
curl -X PUT 'http://169.254.x.y/48v/3/on?confirm=yes'
curl -X PUT http://169.254.x.y/48v/3/off
```

In Companion, the connection *Generic HTTP Requests* has actions for `GET`, `PUT` and `PATCH`; set the base URL to `http://<address>/`. Not tried yet.

## The state, `/s`

Numbers have a fixed width, with spaces in front. Lists begin with channel 1.

| Field | Content |
|---|---|
| `firmware` | build |
| `safe` | 1: safe mode |
| `locked` | whether gain and 48 V on are taken from the web: 0 yes; 1 no, the preamps are not driven; 2 no, LV1 uses the SD16 and gain and 48 V are [its own](web-page.md#together-with-lv1). Never 2 with the OUT switch on 9-16 |
| `lv1` | 1: LV1 uses the SD16: it has claimed it or works with it without a claim, and was heard in the last 10 s |
| `clock` | 0 no master, 1 locked, 2 synchronising, 3 the SD16 is the master |
| `rate` | Hz |
| `identify` | 1: running |
| `damaged`, `gaps` | audio packets damaged, gaps in the outputs, since the last clear |
| `silence` | longest silence in the source, in steps of 16 samples |
| `reserve` | samples to spare for each received stream, the least since the last reading; 255: no stream |
| `gain`, `p48` | of each input: dB; 1 when 48 V is commanded, 0 while locked. The voltage is not measured |
| `ref` | full scale of each output, dBu |
| `lv1gain`, `lv1p48` | what LV1 itself last sent; -4 and -1: nothing yet |
| `in`, `out`, `aes` | inputs, outputs 1 to 8, digital outputs 9 to 12: peaks in dBFS, right within 1.5 dB. 0 is a clip, -94 nothing. New values every 200 ms at most, the same for everybody |

## The details, `/d`

| Field | Content |
|---|---|
| `mac`, `ip`, `mask`, `router` | byte by byte. `ip` 0: none yet |
| `lease` | seconds left; 0: the address is the own choice of the SD16 |
| `link`, `speed` | of ports A and B: 1 there; speed 1 and 5 are 10 Mb/s half and full duplex, 2 and 6 100 Mb/s |
| `port`, `changes` | the port in use, 0 A, 1 B; changes of it since start-up, wraps at 256 |
| `crc` | Ethernet frames with a wrong check sequence, wraps at 256 |
| `ipset` | what became of an address set over the web: 0 none was set, 1 being tried, 2 in use, 3 another device has it, 4 nobody came within 60 s, so the one before is back |
| `switch` | OUT switch: 0 1-8, 1 9-16 with the [fixed address](web-page.md#open-it) 192.168.10.100, 2 17-24 |
| `preamps` | 1 released by the program, + 2 driven, + 4 locked until power-off |
| `pll` | rate of the audio PLL, Hz |
| `cell` | smallest and largest place of the samples in the converter frame since the outputs opened, about 128 |
| `adc` | converter frames misread, wraps at 65,536 |
| `phase`, `phases` | receive phase of the port in use; changes of it since start-up |
| `rx`, `tx` | audio packets received and sent, wrap at 65,536 |
| `lost` | audio packets lost, damaged or late since the last clear, counted only while LV1 asks for them |
| `control` | control frames received, and lost |
| `worst` | the least `reserve` since the last clear |
| `aes` | 1: the digital outputs are on their pins |

## The event log, `/e`

196 bytes, little-endian, sent with the type `application/json` although it is none. First the milliseconds since start-up, now (4 bytes), then 24 entries of 8 bytes, the oldest first, unused ones with kind 0 before them:

| Bytes | Content |
|---|---|
| 0 to 3 | milliseconds since start-up when it began |
| 4 | kind |
| 5 | detail |
| 6 | how many, stops at 255 |
| 7 | seconds from the first to the last of them, stops at 255 |

| Kind | Event | Detail |
|---:|---|---|
| 1 | start, the mode is known | 2 normal, 3 safe |
| 2 | link of a port | bit 0 there, bit 1 port B |
| 3 | clock | 0 no master, 1 locked, 2 synchronising, 3 the SD16 is the master |
| 4 | sample rate | kHz without the fraction |
| 5 | audio packets damaged | |
| 6 | an output ran out of samples | |
| 7 | audio packets lost or late. A long pause counts as one jump of the date | received stream, 0 to 3 |
| 8 | digital silence in good packets | one bit for each output, 1 to 8 |
| 9 | full scale | channel: 0 to 15 inputs, 16 to 27 outputs |
| 10 | 48 V commanded | bits 3:0 input from 0, bit 7 on |
| 11 | control frames lost, the queue was full | |
| 12 | as 8 | one bit for each output, 9 to 12 |
| 13 | change of the port in use | 0 A, 1 B |

## Limits

- One connection is served at a time; others wait and are answered a little later. Once or twice a second is enough for a program.
- Send the request within 4 s after opening the connection. After 8 s at the latest it is answered with a reset, and nothing is done.
- A request may be longer than 256 bytes, but a single TCP segment may not. The SD16 announces that; a system that does not respect it gets no
  answer.
- The first line counts up to its first 27 characters. All valid requests are shorter.

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
