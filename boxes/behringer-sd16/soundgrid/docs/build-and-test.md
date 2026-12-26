# Building and testing the SoundGrid firmware

Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors.
Partly from OpenStagebox, Copyright (c) 2026 Norman Alié and the OpenStagebox contributors.

The tests need no hardware and no Xilinx software. Only the FPGA image needs ISE 14.7.

## Tools

| Tool | Needed for | Where to get it |
|---|---|---|
| `make`, a C compiler | everything | system packages |
| Python 3.11 or later | tests and tools | python.org or system packages |
| Icarus Verilog | simulation | `brew install icarus-verilog`, `apt install iverilog` |
| RISC-V GCC with `rv32ic` / `ilp32`, 16.2.0 used | processor program, and the tests that need it: without one `make test` stops there | `brew install riscv64-elf-gcc`. The 13.2.0 of Ubuntu 24.04 (`apt install gcc-riscv64-unknown-elf`) made a program of 1.3.0 that was 396 bytes too large, not tried with 1.4.0; it does for `NET=0` |
| ISE 14.7 | FPGA image | AMD/Xilinx, with **your own** account and licence |
| OpenOCD 0.12 | JTAG diagnostics | `brew install open-ocd`, `apt install openocd` |

ATSB distributes neither ISE nor a licence file. The compiler is found by its usual names
(`riscv32-unknown-elf-`, `riscv64-elf-`, `riscv64-unknown-elf-`, `riscv-none-elf-`). Another prefix goes into `CROSS`, trailing hyphen included.

## Tests

From the repository root:

```sh
make -C boxes/behringer-sd16/soundgrid test     # everything, an hour or more. `make test` at the root does not run it
make -C boxes/behringer-sd16/soundgrid help     # list of the single tests, most of them take seconds
```

| Target | What it checks |
|---|---|
| `test-sg` | control plane in C against the reference model, random scenarios, every identity |
| `test-tunnel` | IONIC 16 gain, 48 V, output levels and meters against the model in `tests/host/test_tunnel.py` |
| `test-mode` | selector, MAC address, LED patterns |
| `test-preamp`, `test-audioprog`, `test-servo` | gain mapping and messages, audio configuration, clock tracking |
| `test-audioswitch` | configuration switch: every audio register write with its sample time, nothing cut before the switch |
| `test-mac`, `test-audio`, `test-adda`, `test-mcu`, `test-dna` | one test bench per gateware block |
| `test-cpu` | same program on the host and on the simulated processor |
| `test-rvc` | the 49,152 compressed codes against the disassembler of the compiler, then every form of them on the simulated processor, at every place in a word |
| `test-top` | complete gateware and firmware against a simulated network and controller; `config-switch`: packets on the wire across two configuration switches; `phases`: Ethernet reception at each sampling instant, against the times of the PHY data sheet (`PHY_NS=6.5`: another delay of the clock), and `hears-nothing`: the program finds the phase that receives by itself; `drift`: an audio PLL that never settles; `clock-stream`: clock stream of a clock master with nothing patched; `rates`: 44.1, 96, 48 kHz with 16 inputs and 8 outputs running |
| `test-settle` | what makes the outputs wait for the received stream to settle, what does not, and that the wait ends |
| `test-outputs` | no output gets a level before the converter frame sits right, at power-up and after a change of the clocks |
| `test-mute` | the same commands with and without the silence around a switch of the 48 V: nothing that is sent differs, no input stays silent |
| `test-sg`, `test_rate_change.py` | the clock stays right although the outputs fade before the rate changes |
| `test-meter`, `test-cuts` | no peak lost whatever the cycle of a read; what counts as a cut to silence and what does not |
| `test-level`, `test-gain`, `test-rxstat`, `test-tables` | digital level of inputs and outputs, order of relays and trim, losses of the received streams and how they are reported |
| `test-fuzz` | 900,000 random frames through the control plane and the audio programming, under the address and undefined behaviour sanitizers |
| `test-rom` | program and web page read out of the memory that holds both |
| `test-net` | address, `ping`, web page, its requests and event log, next to the commands of LV1, with cut and wrong frames, DHCP refusals and expiry, losses, repetitions and 800,000 random frames, under the address and undefined behaviour sanitizers |
| `test-top`, `web` | the page is fetched, and gain, 48 V and an output are changed over the web, while the audio runs and its configuration is switched, with the cycles that each frame takes; `web-far`: it still answers while a master puts a configuration off for hours |
| `test-ports` | when the unit changes over to its other port and when not, with the loss of the link at every point of a frame: none cut, none on both ports |
| `test-top`, `setup` | OUT on 9-16, a browser at the fixed address sets gain and 48 V next to a host and gives the unit another address; the host releases the unit and claims it again |
| `test-top`, `ports*` | cables pulled and put back while the audio runs, as clock master and slave, in safe mode, with B in a foreign network, with only B; `ports-settle`: a change of ports keeps the outputs open, 13 ms without any cable closes them until the stream has settled |
| `test-rxphase` | change of the Ethernet sampling phase when nothing is heard |
| `test-adda-seat` | part of `test-adda`: hand-over of the samples to the converter link for every phase of the audio PLL; about 6 minutes |
| `test-aes3`, `test-aes-lines` | outputs 9 to 12: AES3 transmitter against a receiver written from the standard; the four outputs in the audio block, 1 to 8 beside them |
| `test-conflict` | a packet that comes just when its sample is due: with a jitter buffer that gives any value at such a moment, no wrong sample is played |
| `test-tx-switch` | a transmitted stream switched off, and on again, in the very cycle in which a packet starts: every packet whole and of the right length |
| `test-top`, `role` | the clock role changes while the audio runs: no input loses a sample |
| `test-top`, `aes` | 12 outputs at the four rates, 9 to 12 followed to the wires of the two AES3 pairs |

`make -C boxes/behringer-sd16/soundgrid loop-time` is not a test: it prints the cycles that the main loop and the answers take, to
compare two versions of the program or of the processor. `test-same` is not part of `make test` either: it runs the Ethernet and audio modules beside those of
an earlier commit, `REF`, and has to fail after an intended change.

A passing simulation is not a hardware result. Label it **Simulated** in documents and change descriptions.

## Processor program only

```sh
make -C boxes/behringer-sd16/soundgrid fw
```

This produces `fw.hex` to `fw3.hex`, which the FPGA build embeds. It also checks that the program fits in 28 KB of ROM and
leaves 2 KB of stack. Most of the web page lies beside the program
([`prog_rom.v`](../rtl/cpu/prog_rom.v)).

## FPGA image through a remote ISE host

ISE 14.7 usually runs on a separate Linux machine. The script
[`build_remote.sh`](../../../../toolchains/xilinx-ise/build_remote.sh) builds the program, copies the sources over SSH, runs
ISE there and brings back the image and the reports.

```sh
ISE_HOST=user@build-host ISE_KEY=/path/to/private_key make firmware BOX=behringer-sd16 FIRMWARE=soundgrid
```

| Variable | Meaning |
|---|---|
| `ISE_HOST` | SSH account and host of the ISE machine, **required** |
| `ISE_KEY` | private key, if not your SSH default; password authentication is not used |
| `ISE_DIR` | working directory on the ISE machine, by default `atsb` in the home folder. **Its sub-folder `behringer-sd16-soundgrid` is deleted and recreated at each build** |
| `ISE_LICENSE`, `ISE_SETTINGS` | optional: licence file and ISE settings script on the ISE machine |
| `OUT` | local result directory, `build/behringer-sd16/soundgrid/ise` by default. The image is `behringer-sd16-soundgrid.bit`, or `behringer-sd16-soundgrid-<variant>.bit`. **It is deleted and recreated at each build** |
| `PAR_SEED` | cost table of place and route, 1 to 100: [why](../../../../toolchains/xilinx-ise/README.md) |
| `NET` | 1 (default), or 0 for an image without the web page, DHCP and `ping`, variant `no-net` |
| `AES_PINS` | 1 (default), or 0 for an image that does not drive the four balls of the digital outputs and is the same otherwise, variant `aes-pins-off` |
| `VARIANT` | empty for the normal image; `no-preamps` keeps gain relays and 48 V disabled in logic |
| `CROSS` | prefix of the RISC-V compiler, if it is not found by itself |

The `ISE_*` values can also be kept in `toolchains/xilinx-ise/local.env`, copied from
[`local.env.example`](../../../../toolchains/xilinx-ise/local.env.example). The environment wins over the file. Never commit
`local.env`. Building twice at once needs another `ISE_DIR` and `OUT`. A build takes a few
minutes, or most of an hour in an emulated machine. The account needs a writable working directory and `bash`.

## FPGA image on a local Linux machine

[`ise/build.sh`](../ise/build.sh) runs the whole flow on one flat directory.

1. Build the program to get `fw.hex` to `fw3.hex`.
2. Copy into one empty directory: every `.v` file of `rtl/`, `rtl/cpu/`, `rtl/eth/`, `rtl/mcu/` and `rtl/audio/`,
   `ise/top.prj`, `ise/top.xst`, `ise/check_reports.sh`, `ise/pads.txt`, `constraints/sd16.ucf` **renamed to** `top.ucf`,
   and the four `.hex` files.
3. Run the script:

```sh
ISE_SETTINGS=/opt/Xilinx/14.7/ISE_DS/settings64.sh sh build.sh /path/to/flat-directory
```

It stops with `BUILD_FAILED` and the reason, before it makes an image, when one of these gates of
[`check_reports.sh`](../ise/check_reports.sh) refuses the reports:

| Gate | Refused when |
|---|---|
| `map` | the program is not in the 14 block RAMs of its column (12 when nothing reaches the last two); a flip-flop marked for a pad is outside it (`Pack:1542`), or a pad of `pads.txt` has another register or input delay |
| `par` | a timing constraint is not met. They ask for 9.6 ns at 100 MHz; the slack printed is the one to 10 ns |
| `pins` | the clock-to-pad delay, set-up or hold time of a pad is more than 0.3 ns from `pads.txt` |

No constraint covers the last one. An image whose Ethernet clock left 3 ns later than in the working ones met its timing
and never answered a packet. `pads.txt` holds the values of commit 43cc5f4, whose image
answers on the unit (**Verified**); change them only with a hardware test.

## Checks before using an image

1. Timing: the build fails and leaves no image unless `top.par` states that all constraints were met. Then
   try another cost table with `PAR_SEED`.
2. Size: [`image_size.py`](../../../../tools/firmware/image_size.py) prints bytes and pages. The remote script runs it.
   Status 3 means larger than any image proven on hardware (290 pages): do not program it without reading
   [Flash memory](../../../behringer-sd8/docs/flash-memory.md).
3. Run the tests again for the commit that was built.

## First run on hardware

- Read the [safety notes](../../../behringer-sd8/docs/hardware.md#safety) and keep a known good image ready.
- For an unproven preamplifier change, start with the disabled-preamplifier variant and nothing on the inputs.
- Program over USB, remove the USB cable, power-cycle, then connect port A to an isolated network.
- Read the status over JTAG:

```sh
python3 tools/diagnostics/sd8_read.py
```

Expect the signature to be recognised, the DCM locked, the processor running, 48,000 or 44,100 Hz from the PLL, and no
error from the controller. If the signature is missing, first check that the USB cable was unplugged at power-up.

The box also answers over port A, without an adapter: [status
record](../../../../docs/protocols/soundgrid/ionic-16.md#status-record-of-the-sd16), read with `sd16_status.py read`.

The script assumes an FT232R adapter wired as shown in [JTAG
header](../../../behringer-sd8/docs/hardware.md#jtag-header-x4).
