# ATSB for AoIP: firmware for the Behringer SD8

> [!CAUTION]
> **Never run on a real SD8. Not for live use.** An image is built. Everything below was seen in simulations and in tests on a computer only.
>
> 1. **48 V can reach the wrong input.** Which physical input gets it is proven only by measuring a real SD8. OpenStagebox measured input 1; the order of inputs 3 to 6 is
>    inferred. Do part A of the [test list](../docs/test-list.md) before anything is connected to an input.
> 2. **Only an SD8 revision A, and only an image with `sd8` in its name.** An SD16 has the same FPGA with the same identifier, and a bare image does not say which stagebox it is
>    for. With the image of the other one no word of the preamp chain is latched.
> 3. **Any input can put out 48 V.** Connect no ribbon microphone, no line output and no output of the SD8 to an input while you test.
> 4. **There is no password and no safe mode.** Whoever is on the network can switch on 48 V with a browser, in every position of the OUT switch. It is off at every start and needs a
>    second, confirmed step.
> 5. **Plug nothing into the ULTRANET sockets.** They carry a supply that nobody has [measured](../../behringer-sd16/docs/ultranet-measurements.md). That the firmware does not use them
>    does not take it away.
> 6. **Outputs can jump to full scale** when a clock or a bit goes wrong. No loudspeaker and no earphones during tests.

The [AoIP firmware of the SD16](../../behringer-sd16/aoip/README.md) 0.3.1, compatible with Dante, built for the SD8. Both stageboxes have the same main board, so everything but
the numbers below is the same: two networks, clock, latency, OUT switch, what a controller can set, and the limits.

| | |
|---|---|
| Inputs | 8, gain and 48 V over the web page |
| Outputs | 8 analogue |
| Name on the network | `SD8-` and the last six digits of its Ethernet address; model `SD8` |

## What differs from the SD16

| | SD16 | SD8 | Where |
|---|---|---|---|
| Preamp chain | 144 bits | 72 bits. A word of any other length switches nothing | `CHAIN` in `rtl/top.v` |
| Transmit channels, gain, 48 V | 16 | 8. A request for a higher one is refused; the message to the original controller carries zeros for 9 to 16 | `fw/box.h` |
| Receive channels | 12 | 8 | `fw/box.h` |
| Balls T13, R13, P12, P13 | AES3 outputs 9 to 12 | not offered: they lead to the ULTRANET sockets, which nobody has measured on an SD8. The balls are left alone, as inputs with a pull-down | `AES_PINS_OFF` in `rtl/top.v` |
| Web page | 16 inputs, 12 outputs | 8 and 8 | [`web.txt`](web.txt) |

## Known fault of 0.3.1

A sender that **refuses to change a flow that already runs** (request 0x0102) can make every output of that sender play for about 260 ms and fall silent for about 470 ms, again and again:
two or three flows end each other. The edges are faded, so there is no click at full level, but the audio is unusable. Other senders are not disturbed. A first patch of 16 channels never did it in the tests; a
later change of one or two outputs did in up to 11 of 20 runs with 6 channels, and in up to 6 of 20 with 16. Inferno-FPGA is known to refuse; whether genuine devices or Dante Virtual Soundcard do is not known.
**Way out:** take all patches of that sender away and patch it anew in one go, or pull the cable for a moment. It is to be mended in 0.3.2 for all three boxes.

## What was tested

On commit ebd166b, from which the image is built. What came after it changes comments, documents, tests and build scripts: the same program and gateware.

| | |
|---|---|
| Software | every quick test with the numbers of the SD8: discovery, requests, flows, settings, web page, gain, 48 V, two networks, clock, damaged datagrams. The packed page, run in a stand-in for a browser: 8 inputs, 8 outputs, and requests for gain and 48 V of 1 to 8 only |
| Simulated | `test-mcu`, the preamp chain: 72 bits are latched bit for bit, 71, 73 and 144 are not. `test-top`, the gateware at its pins. `test-audio-rx-two`, 8 outputs from two networks. `test-system`, one run of gateware and program together. Audio with 8 inputs and 8 outputs over one network (`test-audio-tx`, `test-audio-rx`): on c308814, whose gateware is the same |
| Image | built, every check of the build passed, 0.497 ns to spare at 100 MHz, the four balls of the digital outputs unused |
| **Not run for the SD8** | `test-flood`, `test-setup`, `test-switch`, `test-pull`: questions without end, settings while audio plays, the OUT switch, cables pulled while audio plays, all with gateware and program together. Nor `test-audio-tx-two` |
| **Not done** | anything on a real SD8 |

## Build and test

The sources are those of the SD16. In this folder:

```sh
make fw          # the program, with its size
make test        # the tests with the numbers of the SD8; hours, one after the other
make stage       # ../../behringer-sd16/aoip/build/sd8/gateware/stage/ise: what ISE 14.7 needs
```

A single test: `make -C ../../behringer-sd16/aoip <test> BOX=sd8`. The folder for ISE is made for the stagebox that its program was built for. ISE calls every image `top.bit`;
`image_name.txt` in that folder has the name that it must get, with `sd8` in it.

Licence: `PolyForm-Noncommercial-1.0.0 AND Apache-2.0`, as [the sources](../../behringer-sd16/aoip/README.md).

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
