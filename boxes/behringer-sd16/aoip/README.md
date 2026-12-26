# ATSB for AoIP: firmware for the Behringer SD16

> [!CAUTION]
> **Still in development and being optimized. Not for live use. Two networks (redundancy) are in the sources, version 0.3.1. Test images of 0.3.0 and of 0.3.1 ran on one SD16 on 2026-12-26, for some hours. 0.3.1 is out as a test release; 0.2.0 has one network only.**
>
> 1. **Only an SD16 revision A.** Never write an image of it to another box: not to an SD8, which has [an image of its own](../../behringer-sd8/aoip/README.md), not to an S32 or DL32, not to an SD16 revision B. Their wiring is another one, and a wrong
>    image can damage a box or put out 48 V.
> 2. **Any input can put out 48 V.** Connect no ribbon microphone, no line output and no output of the SD16 to an input while you test.
> 3. **There is no password.** Whoever is on the network can switch on 48 V with a browser, in every position of the OUT switch. It is off at every start and needs a second,
>    confirmed step.
> 4. **Outputs can jump to full scale** when a clock or a bit goes wrong. No loudspeaker and no earphones during tests.
> 5. **Plug nothing into the ULTRANET sockets.** They carry a supply that nobody has [measured](../docs/ultranet-measurements.md).

It makes an SD16 a unit of an audio network that is compatible with Dante: found, named and patched with Dante Controller. This project has nothing to do with Audinate,
Behringer or Waves, and none of them has approved it. "Dante" is a trademark of Audinate and stands here only for what the firmware works with.

| | |
|---|---|
| Inputs | 16, gain and 48 V over the web page |
| Outputs | 8 analogue, 9 to 12 as two AES3 pairs |
| Sample rates | 44.1, 48, 88.2 and 96 kHz |
| Clock | follows a PTPv1 leader, or leads |
| Flows | unicast, and multicast when a controller asks for it |
| Latency | 1 ms at every start, changed with the controller while it runs |
| Ports | A primary, B secondary: two separate networks, the same audio both ways on both, either cable may go. In 0.2.0 A only |

| OUT switch at power-up | Address | Sample rate |
|---|---|---|
| 1-8 | by itself (DHCP) | 48 kHz |
| 9-16 | by itself (DHCP) | 96 kHz |
| 17-24 | 192.168.11.99, mask 255.255.255.0 | 96 kHz |

What a controller sets wins until power-off. Nothing is stored in the box.

## Two networks

Put a cable of each network into A and B, wait until the page says "in use" for both, **then** patch. What it does not do:

- No "switched" mode: the second port is no switch, and two boxes cannot be chained.
- An output can come from A alone for a while: when it was patched before the cable of B was in, or when its sender refused two networks or was slow with its first audio. The box asks for both again by itself, 10 s
  later and then once a minute, without a gap in what plays. One that was patched while A was out stays on B alone until it is patched again. Look at the page before a show: every output that is to be safe says "A and B".
- After a cable is back wait until the page says "in use" before the other one is pulled, some 3 to 12 s. Before that both networks are away, and the audio stops.
- Port B needs 100 Mbit/s. At 10 it is not used.
- Port B finds its address by itself: from a server, else 172.31.x.y. A controller can fix it, until power-off.
- Both networks need the same clock leader. If B has another time, the box says so and its audio is safe on A only.
- A device with one network is heard and served over A, and falls silent with it.
- Both cables in one network: B stays silent, and page and LED say so.

## Known fault of 0.3.1

A sender that **refuses to change a flow that already runs** (request 0x0102) can make every output of that sender play for about 260 ms and fall silent for about 470 ms, again and again:
two or three flows end each other. The edges are faded, so there is no click at full level, but the audio is unusable. Other senders are not disturbed. A first patch of 16 channels never did it in the tests; a
later change of one or two outputs did in up to 11 of 20 runs with 6 channels, and in up to 6 of 20 with 16. Inferno-FPGA is known to refuse; whether genuine devices or Dante Virtual Soundcard do is not known.
**Way out:** take all patches of that sender away and patch it anew in one go, or pull the cable for a moment. It is to be mended in 0.3.2 for all three boxes. `make known-fault-refused BOX=s32` shows it.

## State

| | |
|---|---|
| 0.1.0 | on one SD16: found and patched, audio to the outputs without a click. Inputs, gain, 48 V and following another leader: not tried |
| 0.2.0, the released image | on one SD16 since 2026-12-25, the first hours: clock leader at 96 kHz, all 12 outputs play, with short gaps in bursts in the first hour (2,268 counted; cause by the word of the owner: high load on the computer that sent the audio), 16 inputs sent, multicast both ways. Not tried: sound at the inputs, gain, 48 V, the OUT switch on 9-16 and 17-24, another leader, a long run: [state](docs/state.md) |
| 0.3.1, the sources here | as 0.3.0, and the delay of each receive flow for the Latency tab of Dante Controller, and what the first run of 0.3.0 showed. On one SD16 since 2026-12-26: 12 outputs from both networks at 96 kHz, either cable pulled without a counted gap and without a click heard; an output on A alone gets the second network back by itself. The sender was our own software, not a genuine redundant device. What is open: [state](docs/state.md#version-031-the-latency-tab-and-what-030-showed-on-the-box) |
| 0.3.0 | two networks. On one SD16 on 2026-12-26, for the first time. Before that simulated, gateware and program together, with either cable pulled at 48 and 96 kHz without a sample lost. The way to the first try: [test of two networks](docs/redundancy-test.md) |

The image of 0.2.0 is not in the repository but beside its [release](https://github.com/riegergogi2001/atsb/releases/tag/behringer-sd16-aoip-0.2.0). Its manifest: [0.2.0.json](0.2.0.json). That of 0.3.1: [0.3.1.json](0.3.1.json), its image beside the [test release](https://github.com/riegergogi2001/atsb/releases/tag/behringer-sd16-aoip-0.3.1).

## Read next

| You want to | Read |
|---|---|
| know what was tested, and how | [state](docs/state.md) |
| understand it | [interfaces and design](docs/interfaces.md) |
| know what two networks do, and what not | [the contract](docs/redundancy.md), [how it was built](docs/interfaces.md#two-networks) |
| try two networks on a box | [the first hardware test](docs/redundancy-test.md) |
| move it to another FPGA or another box | [porting](docs/porting.md), and the [S32](../../behringer-s32/s32flex-plus/aoip/README.md), where it was done |
| know the protocol, with the source of each fact | [protocol notes](docs/protocol-notes.md) |

## Folders

| Folder | Content |
|---|---|
| `fw/` | program of the processor inside the FPGA. `fw/web/aoip.txt`: what only this firmware shows on the web page |
| `rtl/`, `ise/` | gateware, and what the build with ISE 14.7 needs |
| `sim/`, `tests/` | simulations of the whole box, tests on the computer. Files that end in `.mk.txt` are parts of the Makefile |
| `base/` | files of the SoundGrid firmware and of the web page in the state that this firmware was tested with: only those that are built, run or read here, so it is no firmware of its own |

`base/` is a copy on purpose. [`../soundgrid`](../soundgrid/README.md) and [`../web`](../web/README.md) have gone on since, and whether their network code fits here has not been
tried since room was made. It goes when both firmwares can use the same files with the tests of both. Until then a fix there has to be looked at here too, and `base/` is changed only for a reason that stands here:

| Changed in `base/` | Why |
|---|---|
| `sd16/rtl/eth/eth_txq.v`: parameter `EXT` | the frame to send lies in the RAM of the processor, which frees a block RAM. With 0 the file does what it did |
| `sd16/rtl/cpu/rv32i.v`: parameters `ZCMP` and `ZMMUL`, `sd16/rtl/cpu/rvc_expand.v`: `ZMMUL` | push and pop of registers in one code, and multiplication, which make the program smaller. Their logic is in `rtl/cpu/` of this firmware. With 0 it is the processor of before |
| `sd16/fw/net.c`, `net.h`, `net_arp.c`, `net_arp.h`, `net_dhcp.c`, `net_linklocal.c`, `net_tcp.c` | two networks: address, lease and connection once for each port, answers to our own ARP questions handed on (`fw/side.h`) |
| the same without `net_linklocal.c` | their headers and messages are rows of steps for the packet builder of this firmware (`fw/stencil.h`), and `net_ip_head()` makes those to a multicast group too, which had a second function here. Every frame is the same byte for byte |
| `sd16/fw/sg_gain.c`, `web.c`, `web_api.c`, and `net.c`, `net_tcp.c` too: `ONE_COPY` at one function each | the compiler leaves it alone instead of putting it into its caller, which is smaller (`fw/shadow.h`) |
| `sd16/fw/web.c`: length with four digits | the details of the page have more than 999 bytes with the second network |
| `sd16/fw/crc32.c` | bit by bit, without a table of 64 bytes: a connection of the web page takes 0.3 ms more |
| `sd16/fw/outputs.c`: registers through `hal_read()` and `hal_write()`; `net_dhcp.c`, `sg_gain.c`, `sg_mute.c`, `peaks.c`, `util.c`, `web_api.c`: counts and names of the box from `fw/box.h` and `fw/sg.h` | the S32 compiles them too, with 32 inputs and its registers behind SPI. The program of the SD16 is the same byte for byte |
| `sd16/rtl/audio/level.v`, `meter.v`: parameters `CW` and `CHANNELS` | 48 channels of the S32. Without them they are meant to be the logic of before; no test here compares the two |
| `web/script.txt`, `web/pack_page.py`: numbers and name of the box | the page of the S32 is packed from the same source. That of the SD16 is the same byte for byte |
| `web/pack_page.py` | packs the page with [`../web/deflate.py`](../web/deflate.py), the better one of the common page, which has its test there |
| `sd16/fw/sg_gain.c`, `web_api.c`, `net_dhcp.c` | the SD8: number of preamps and name of the stagebox from `fw/box.h` |
| `web/pack_page.py`: `--box`, `--also`; `web/script.txt`: `{{levels}}`, `{{channels}}` | the page of the SD8. That of the SD16 is the same byte for byte |
| `sd16/sim/tb_mcu.v`, `sd16/tests/host/gaintest.c` | the bench of the preamp chain, for 144 and for 72 bits; the test of the gain for the inputs of the box |

## Build and test

Needed: a C compiler, Python 3, Icarus Verilog, a RISC-V GCC 16 (`brew install riscv64-elf-gcc`).

```sh
sh tests/captures/fetch.sh     # once: packets of real units that the tests read, published by Inferno-FPGA
make fw                        # the program, with its size
make test                      # everything, many hours one after the other; `make help` lists the parts
make test-same OLD=<commit>    # the program of a commit and the one of now do the same, byte for byte
make test-stage                # build/gateware/stage/ise: everything that ISE 14.7 needs, in one folder
```

`BOX=sd8` behind any of these makes or tests the [firmware of the SD8](../../behringer-sd8/aoip/README.md), in `build/sd8`. What differs is in `fw/box.h`; the tests have the numbers a second time, in
`tests/box.py`.

`make firmware` of ATSB builds only the SoundGrid firmware today; for this one run `bash build.sh <folder>` of the folder above on the ISE computer.

## Authors and licence

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors. What comes from the SD8 firmware: Copyright (c) 2026 Norman Alié and the OpenStagebox contributors.
`PolyForm-Noncommercial-1.0.0`.

`fw/arc.c`, `fw/info.c` and `fw/mdns.c` are adapted from [Inferno-FPGA](https://github.com/Nickster90s/Inferno-FPGA) by Nick, commit a9b541b, files `firmware/dante_arc.c`,
`dante_cmc.c`, `dante_info.c` and `mdns.c`, and are changed: `PolyForm-Noncommercial-1.0.0 AND Apache-2.0`, [text](../../../LICENSES/Apache-2.0.txt),
[notice](../../../LICENSES/Inferno-FPGA-NOTICE.txt). netaudio (public domain) and Statime were read, Inferno (GPL) only for facts, never its code.
