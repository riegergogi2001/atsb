# Bring-up of the S32: steps and what one unit showed

Copyright (c) 2026 S32 AoIP port contributors.

Note: this is the bring-up log of the port workspace. Paths such as
`s32-aoip/` and `../OpenStagebox/` are from that workspace and are not part
of this repository. Hardware addresses and host names are redacted. File
names are those of 0.2.0; what they became: [port-plan.md](port-plan.md). The
tests of 0.3.1: [hardware-test.md](hardware-test.md).

Status of 0.2.0: bring-up in progress. First flash done on 2026-12-25 with explicit
approval. P0 software checks (USB/console, cold boot) are done; physical P0
checks are deferred: the owner will not open the S32 for probes. The 32/16
audio pair was flashed on 2026-12-25 after fresh approval, and NetAudio
confirmed model `S32`, TX 32, RX 16 (section 3.5). The 32/16 web page flash
is section 3.6. Section 3.7 adds gain and 48 V controls for inputs 17-32.
Section 3.9 adds the 96 kHz converter clock fix and loopback test. Sections
3.10 and 3.11 add the cleanup build and the SoundGrid-style port LEDs; the
latest flash (section 3.11) was done with fresh explicit approval for the
exact gateware and firmware hashes. Do not run any flash or restore command
without fresh explicit approval for that session and the exact images.

## 1. Goal and boundaries

Bring up the first S32 AoIP gateware and firmware on a real S32,
stage by stage, with safe outputs and a known restore path.

- Port A only for audio/network. Port B stays inactive.
- 32 inputs (`AD_DATA0..3`), 16 analog outputs (`DA_DATA0..1`), no AES3 outputs.
- No 48 V, no microphone load, and no speaker/amplifier load until the
  analog stages are checked.
- `restore/soundgrid/` is read-only. Keep the working SoundGrid restore set.
- Do not mix S32 AoIP images with stock MCU or stock gateware. The pair must
  match the build under test.

## 2. Preconditions and entry gate

Complete these before the first flash.

### 2.1 Review fixes and decisions

From [review-0.2.0.md](review-0.2.0.md):

- F1 (fixed): `s32_board_preamp_write()` now writes both chains: bank 1 on
  PB0 and bank 0 on PC5, and clears the latches after each. Verify on a scope
  before connecting phantom-capable sources.
- F2 (fixed): the firmware now links as a standalone app at `0x08002000`
  (0x3E000 slot) and `make fw` packs `build/fw/fw_mcubin.bin` with tag `S32 `.
  It validates with `mcu_image.py verify` and `s32flash.py dump` (no device).
  The packed image is blocks 4..25; raw `fw.bin` is not directly flashable.
- F3 (fixed, with corrected converter order): start-up writes the MAC and
  `R_PRE`, releases converters only, waits 250 ms, configures converters while
  outputs stay muted, then releases the PHY. The converter reset must be high
  for CS5368/PCM1690 serial setup; the earlier proposal to configure while reset
  is low does not match the hardware. Confirm the sequence on a scope in P0.
- F4 (fixed): `startup_delay_ms()` polls `s32_usb_poll()` during both 250 ms
  start-up waits. Confirm enumeration on hardware; keep USART1 as fallback.
- F5 (accepted): 0 dB with 48 V off is the default after reset, matching SD16.
  Both preamp banks still get step 0 and 48 V off in `s32_board_init()` first.
- F6 (fixed in simulation): TX capture checks 60-byte, 37-byte padded,
  128-byte long and 4-byte single-word frames, including payload, padding and
  FCS. Keep an Ethernet capture at the PHY as a P2/P3 hardware check.
- F7 (host test fixed): `fw/sd16/web.c` now copies `PAGE_BESIDE 0` words
  correctly; `test_page.py` and the upstream web host suite pass. Do the
  browser and HTTP checks in P3.
- F8 (fixed in gateware and simulation): the abort tests found and fixed SPI
  write-abort handshake and `busy` bugs. The top bench checks aborted single/burst writes,
  aborted reads, mixed transfers and RX/TX window boundaries. Measure the
  9 MHz board timing and CS glitches in P2/P3.
- F9: inspect reset and power-cycle safety during P3; decide on a watchdog
  after bring-up.

### 2.2 Build and test gate

After the fixes:

```
cd s32-aoip
PATH="$PWD/../.tools/oss-cad-suite/bin:$PATH" make sim-top
PATH="$PWD/../.tools/oss-cad-suite/bin:$PATH" make synth
make fw
make test-fw
```

`make fw` now relinks at `0x08002000` and packs the standalone image. Check
the packed image without opening a device:

```
cd s32-aoip
../.venv/bin/python ../OpenStagebox/tools/mcu_image.py verify build/fw/fw_plain.bin
../.venv/bin/python ../OpenStagebox/tools/s32flash.py dump build/fw/fw_mcubin.bin | head -1
```

The expected header is tag `S32 `, Reset inside `0x08002000..`, CRC OK, and
blocks starting at 4. The stock `flash.sh` targets point to `s32flex` and
restore images, not to `s32-aoip`.

Record SHA256 hashes and sizes of:

- `s32-aoip/build/top.bit`
- `s32-aoip/build/fw/fw_mcubin.bin`
- every test log and synthesis seed/result

### 2.3 Bench and safety setup

- Open the S32 on a non-conductive bench. Disconnect all outputs or connect
  resistive dummy loads. Do not connect amplifiers, speakers, microphones, or
  phantom-powered loads.
- Keep 48 V off. Do not connect a phantom mic until P6.
- Use a current-limited supply if available. Check only labeled low-voltage
  rails. Do not probe mains.
- Tools: 4-channel scope (>= 100 MHz), logic analyzer (>= 16 channels), USB
  cable, Ethernet cable and a laptop with packet capture and a DHCP server
  (or direct link with link-local fallback), audio signal generator and
  analyzer/load, and a PTPv1/SoundGrid leader or test leader for P4 and P5.
- Serial fallback: USART1 on PB6/PB7, 38400 8N1. USB console: VID:PID
  `1209:0002`.
- Ready the restore set:

```
cd restore/soundgrid
sha256sum -c SHA256SUMS
```

- Enter bootloader mode only when ready: USB plugged in first, then power on.
  Check `./flash.sh list` shows `1397:00f7`.

## 3. Flash and first boot (requires explicit approval)

Only after the user approves the exact images and procedure:

1. Confirm the box is in bootloader mode (`./flash.sh list`).
2. Write the gateware (from the workspace root):

```
.venv/bin/python OpenStagebox/tools/s32flash.py fpga s32-aoip/build/top.bit --no-go
```

   The tool checks the ECP5 IDCODE and expected PID `0x00f7`.
3. Write the packed MCU image:

```
.venv/bin/python OpenStagebox/tools/s32flash.py flash s32-aoip/build/fw/fw_mcubin.bin
```

   The tool checks tag, extent, CRC, and that `Reset` is in the image.
4. Leave bootloader mode with the `flash` finish command (or
   `.venv/bin/python OpenStagebox/tools/s32flash.py start`), then power-cycle.
5. If the bootloader is not reachable, or a write fails, stop. Restore with
   `./flash.sh soundgrid-fpga`, `./flash.sh soundgrid-mcu`, `./flash.sh start`,
   then power-cycle.

The bootloader cannot be overwritten; recovery over USB is always available.

### 3.1 Executed first flash (2026-12-25)

Approved images:

- Gateware: `s32-aoip/build/top.bit`, 238,879 bytes, SHA256
  `d9854962b8e0fd840796b4c18140e591601d91356e1cc754c1cd7145d271852f`.
- MCU: `s32-aoip/build/fw/fw_mcubin.bin`, 45,056 bytes, SHA256
  `e5da6c22a47d44f14272e19b54fcdaa629b609da6b82df74aea4486cbf1f0054`.
- Restore check: `restore/soundgrid/SHA256SUMS` passed for both images.

Results:

- Gateware write (`s32flash.py fpga --no-go`): LFE5U-25F IDCODE
  `0x41111043` OK; 117 blocks `0x1000..0x1074` written, all OK.
- MCU write (`s32flash.py flash`): 22 blocks `4..25` written, all OK;
  tag `S32 `, `SP=0x2000c000`, `Reset=0x08002151`, CRC `0xec7931fa`. The
  finish command was sent.
- A power cycle with USB attached returned to bootloader `1397:00f7`.
  `./flash.sh start` then left the bootloader and started the app. For a cold
  boot test, remove USB before power-on, then attach USB and check enumeration.
- P0 software observation: USB device `1209:0002` "S32 AoIP console"
  enumerated as `/dev/cu.usbmodem14201`. Three `s` polls over about 3 seconds
  returned `aoip link=0 locked=0 mode=04 ip=00000000 rx=0000 lost=0000` with
  no network cable. A cold boot with USB removed before power-on also started
  the app; USB CDC enumerated when USB was attached and console `s` gave the
  same replies. This checks USB/console and idle status only, not analog
  safety.

### 3.2 Executed second flash: registers one off, SPI 4.5 MHz and CS delays (2026-12-25)

Approved image: `s32-aoip/build/fw/fw_mcubin.bin`, 47,104 bytes, SHA256
`a421c11172427e027689903f4b9e4eac618417d54339554029115079f055bac9`.
Gateware was unchanged (`d9854962...`). The box was already in bootloader
mode `1397:00f7`. The firmware write (`s32flash.py flash`) wrote 23 blocks
(`4..26`), all OK; tag `S32 `, CRC `0x556536bc`. After the flash the app
started and USB CDC re-enumerated as `/dev/cu.usbmodem14201`.

Changes in the image: SPI1 at 4.5 MHz (`SPI1_CR1 = 0x035C`), CS setup/hold
delays (`delay_cycles(18)` before/after CS edges and after BSY), and extra
`d` readbacks (`rate`, `mac`, `trim`, `rxph`, `led`).

Console result:

```
aoip link=0 locked=0 mode=04 ip=00000000 rx=0000 lost=0000
aoip2 clkctl=0001 pre=0000 status=003f0000 st=0000418c pll=a3640add rate=00000019 mac=0000d518:bb80 trim=00000000 rxph=0001 led=000e
```

- `rate=0x19` (25), `clkctl=0x0001`, `pre=0`, `mac_lo=0x0000d518`,
  `mac_hi=0xbb80`. These are the same shifted values seen before: the
  `MAC_HI` data landed in `MAC_LO`, the `R_ST` (48000) data landed in
  `MAC_HI`, the `R_CLKCTL` data landed in `R_ST`, `AUD_AES_RATE` data landed
  in `R_CLKCTL`, and `R_PRE` was not set. `status=0x003f0000` means the PHY
  is still in reset (all MDIO bits read ones); link is 0.
- `led=0x000e` stayed constant over 12 s, and `trim=0`, `rxph=1` are stable.
  These match the values the main loop writes, so the loop writes do not
  show the same one-write shift.
- The SPI rate change and CS delays did not fix the startup write mismatch.
  A simulation of the current RTL with the full startup sequence gives the
  correct values (`rate=48000`, `clkctl=0x19`, `pre=1`, `mac_lo` correct), so
  the next step is a controlled console write/read test to find why the
  board startup writes differ.

### 3.3 Executed later flashes and Port A network check (2026-12-25)

Pair on the box before the 32/16 flash (section 3.5):

- Gateware: `s32-aoip/build/top.bit`, 241,894 bytes, SHA256
  `bf0eda649800d4f952bf4770c4f186a5bd86d786701a640f7e16a1bbc3fa4ca1`,
  119 blocks (`0x1000..0x1076`) written, all OK. `make sim-top` passed.
  `make synth` passed at seed 6 (`au.clk` 120.93 MHz, PASS at 100 MHz).
- Firmware: `s32-aoip/build/fw/fw_mcubin.bin`, 47,104 bytes, SHA256
  `403a9c85597719b24c6d9432f5ee5f6c4cfb5877a2259de5b332cdc7099b7ce2`,
  tag `S32 `, CRC `0xef457451`, blocks `4..26`.

Firmware changes in this image: start-up register writes are repeated from
the main loop and checked by readback before the PHY is released;
`s32_reg_steady(R_ADDA)` and `s32_reg_steady(R_RXCHECK)` use single reads
to avoid hangs when the counters change; console `w` and `d ms=` test
commands stay in the image.

Gateware changes: `rtl/s32_mdio_init.v` waits 20 ms after PHY reset and
sends one MDIO write to PHY address 0, register `0x16`, value `0x0202`
(bit 9 B-CAST_OFF=1, bit 1 RMII override=1), so both KSZ8081 PHYs stop
answering address 0 as a broadcast address. `mdio_poll` then reads PHY 0
(Port A) and PHY 3 (Port B) without bus contention. Speed is read from
KSZ8081 register `0x1E` bits 2:0. Seed changed from 4 to 6 to close
timing after the added logic.

An earlier gateware build (`69529124fa1533084c3d80e9c7bd56fbbca3ca65b8b9adb5963e6c34d2364459`)
wrote `0x0200` instead. That cleared the RMII override bit 1. MDIO link
and speed read correct, but no Ethernet frames passed in either
direction. The corrected build writes `0x0202`.

Observed on the box with the current pair:

- Console `d`: `clkctl=0019 pre=0003 status=00060001 rate=0000bb80`
  `mac=cb2b5302:d518`; `clkctl=0x19`, 48 kHz, MAC correct. `status`
  bit 0 is Port A link, speed A is 100M full (6), Port B link 0.
- Console `s`: `aoip link=1 locked=1 mode=04 ip=<redacted> rx=003b lost=0000`.
  `ip=<redacted>` is <S32 link-local> in memory byte order. `locked=1` was
  seen after multicast frames passed; no PTP peer test is done.
- Mac `en5` (AX88179A), IP <host link-local>: ARP resolves
  <S32 link-local> to `02:53:xx:xx:xx:xx`; `ping` 3 of 3 replies,
  0.855 to 1.216 ms.
- HTTP over `en5`: `GET /` 200 (gzip, 5,209 bytes), `GET /d` 200
  (983 bytes JSON), `GET /s` 200 (490 bytes JSON), `GET /e` 200
  (195 bytes JSON).
- Port A data path is verified at Ethernet level. Audio, web page controls,
  and physical P0 probes are not done. PTP clock lock with a software test
  leader is recorded in section 3.4. Keep outputs disconnected and 48 V off.

### 3.4 PTP clock lock test over Port A (2026-12-25)

Pair used for this test: gateware `bf0eda64...` and firmware `403a9c85...`.

Test peer: a PTPv1 leader test program (`/tmp/ptp_leader`) on Mac `en5`
(AX88179A), IP <host link-local>, Ethernet MAC `xx:xx:xx:xx:xx:xx`. Its PTP
source and clock identity is `xx:xx:xx:xx:xx:xx`; multicast group
`224.0.1.129`, UDP ports 319/320; Sync every 20 ms, FollowUp after each
Sync, and one Delay_Resp for each S32 Delay_Req (about 1 Hz). Timestamps are
software timestamps from the Mac (not hardware timestamps). This is not a
SoundGrid/LV1 hardware leader and did not send audio.

The test used a leader time 400 s different from the S32 leader time so
that the S32 saw a new time and started acquisition again.

Observed on the box:

- Before the peer: `/s clock=3` (S32 leader), leader identity
  `[redacted UID bytes]` (`02:53:xx:xx:xx:xx`), offset 0, delay 0.
- Acquisition: `/s clock=2` (follower, not locked) from the first sample;
  the SPEED phase took about 75 s. At 75.6 s after peer start, delay became
  nonzero (167753 ns) and the follower entered TRACK. The first locked sample
  `/s clock=1` was at about 76.7 s, with offset 7007 ns. Lock stayed on for
  the rest of the sampled window.
- Locked web state: `/s clock=1 offset=1718 locked=0`; `/d leader=[248,228,59,72,90,110]`
  (`xx:xx:xx:xx:xx:xx`), `drift=6909`, `delay=159464` ns, `pll=48001`,
  `lost=0`, Port A speed 6 (100M full). Note: `/s locked=0` is the preamp/web
  lock field, not the PTP state; use `/s clock` or console `s locked=`.
- Locked console `s`: `aoip link=1 locked=1 mode=04 ip=<redacted> rx=bafd lost=0000`.
- Locked console `d`: `aoip2 clkctl=0019 pre=0003 status=00060201 st=04442add pll=4eacbb80 rate=0000bb80 mac=cb2b5302:d518 trim=000012f2 rxph=0001 led=000a ms=0016c1f9`.
  `pll` low 18 bits are 48000; `trim=0x12f2` (4850).
- Offset scatter: five 1 s samples after lock gave offset -4992 to +15403 ns
  and delay 167753 ns; the later locked query gave offset 1718 ns and delay
  159464 ns. The scatter is from software timestamps and the USB Ethernet
  adapter; it is not a hardware-timestamp accuracy measurement. The firmware
  lock threshold is +/-5 us for 8 Syncs and the unlock threshold is +/-167 us.
- After the peer stopped: within about 2.9 s of silence, `/s clock=3` again,
  leader identity `[redacted UID bytes]` (S32 itself), offset 0, delay 0,
  drift 5318, `pll=48000`, `lost=0`. Console `s` still showed `locked=1`
  because a leader holds its own clock; console `d` showed
  `pll=c2acbb80 trim=00001057`. Use `/s clock=3` to see leader takeover,
  not the console `locked` field.
- Result: PTPv1 follower lock to an external peer over Port A works at
  48 kHz, and lock loss returns the S32 to leader. This is a software test
  leader, not a commercial SoundGrid/LV1 peer. Audio flow, rate changes,
  physical output mute/relay checks, and P0 probes remain not done. Keep
  outputs disconnected and 48 V off.

### 3.5 Executed S32 32/16 flash and NetAudio check (2026-12-25)

The channel-count mismatch (model `SD16`, TX 16, RX 12) was resolved in the
S32 32-input / 16-output gateware and firmware pair. After fresh explicit
approval for the exact hashes, the pair was flashed from bootloader mode
`1397:00f7` with outputs disconnected and 48 V off:

- Gateware: `s32-aoip/build/top.bit`, 265,619 bytes, SHA256
  `f9ee3f976e3f18f9cfab79012faf0fcd98385f6243534c2c4a36ef5a47c5bf36`,
  LFE5U-25F IDCODE `0x41111043` OK; `s32flash.py fpga --no-go` wrote 130
  blocks `0x1000..0x1081`, all OK in 15.6 s.
- Firmware: `s32-aoip/build/fw/fw_mcubin.bin`, 47,104 bytes, SHA256
  `234e163981631dd0eb1ff00ffde10acfbf02ae27498bd83d63280e59f83493d3`,
  tag `S32 `, `SP=0x2000c000`, `Reset=0x08002151`, CRC `0x8d8e1268`.
  `s32flash.py flash --no-go` wrote 23 blocks `4..26`, all OK in 2.0 s.
- `s32flash.py start` sent the finish command. USB device `1209:0002`
  enumerated and the app started; Port A link came up at 100M full.

Observed with NetAudio CLI on Mac `en5` (IP <host link-local>; macOS
link-local IPv4 appeared after a short delay following the app start):

- ARP `<S32 link-local>` -> `02:53:xx:xx:xx:xx`; ping 3 of 3 replies,
  0.900 to 0.996 ms.
- `netaudio --interface en5 --timeout 8 --output table --verbose device list`
  showed `S32-<mac>`, status `online`, kind `hardware`, IP `<S32 link-local>`,
  MAC `02:53:XX:XX:XX:XX`, model `S32`, lock `unknown`, TX `32`, RX `16`,
  sample rate `48 kHz`, leader.
- JSON (`--output json`) showed `name=S32-<mac>`, `product_name=S32`,
  `platform_model_name=S32`, `tx_count=32`, `rx_count=16`, 32 transmitter
  channels and 16 receiver channels.
- The old warnings remain: `Invalid lock-reset status` and `CMC registration
  returned an invalid response` (protocol gaps, not channel counts).
- The firmware flashed in this section still has the old web page: `/s`
  shows 16 input values, 8 analog output values, and 4 legacy AES values.
  The 32/16 web page update is section 3.6. Inputs 17-32 preamps stay at safe
  step 0 with 48 V off.
- Audio data-path, analog output, and physical P0 checks are not done.

### 3.6 Web page update for 32 inputs / 16 analog outputs (flashed) (2026-12-25)

The S32 local web page (`fw/web/page.txt`, `script.txt`, `aoip.txt`) now shows
32 input strips and 16 analog output strips. There are no AES strips, and the
page header and footer say `S32`. Inputs 1-16 keep gain and 48 V controls.
Inputs 17-32 show meters with `Safe` gain and no 48 V control, because their
preamps stay at safe step 0 with 48 V off. All 16 analog outputs have the
+18/+24 dBu full-scale choice (`SG_NXLR=16`, `out_low` is 16 bits).

Host checks on 2026-12-25:

- `GET /`: 200, 11,448 bytes of HTML; title and header `S32`; footer `S32 port`;
  48 stereo sockets (`NI=32;NO=16;CN=NI+NO`); no AES label; JavaScript passes
  `node --check`.
- `GET /s`: 200, 594 bytes with matching `Content-Length`; `state[16]`,
  `gain[16]`, `p48[16]`, `ref[16]`, `in[32]`, `out[16]`; no `aes` field.
- `GET /d`: 200, 987 bytes with matching `Content-Length`; `from[16]`.
  `WEB_DETAILS_LEN` remains at or below 999 bytes.
- `GET /e`: 200, 195 bytes; flow table unchanged.
- `PUT /out/8/18`, `/out/9/18`, `/out/16/18` are accepted and shown in
  `ref`; `/out/17/18` returns 400. `PUT /gain/16/10` is accepted;
  `/gain/17/10` returns 400.
- `test_pack_page.py`, `test_page.py`, refreshed `test_web.py` (30 tests),
  `make -C fw test`, and `make -C fw fw` pass. The host web test file now
  expects S32 32/16 counts, and `webbench.c` has 48 peak slots.

Firmware and flash: `s32-aoip/build/fw/fw_mcubin.bin`, 47,104 bytes, SHA256
`0623b0324524624cfdd2e8adbd77202433376999f0f76f07f3a4e7490e7fd2b5`,
tag `S32 `, CRC `0x83594754`, `SP=0x2000c000`, `Reset=0x08002151`. Gateware
is unchanged (`f9ee3f97...`). After fresh explicit approval for this exact
hash, `s32flash.py flash --no-go` wrote 23 blocks `4..26`, all OK in 2.0 s,
and `s32flash.py start` launched the app. USB device `1209:0002` enumerated,
Port A link came up at 100M full, and `en5` got link-local IPv4
`<host link-local>` after a short wait.

Live checks with outputs disconnected and 48 V off:

- ARP `<S32 link-local>` -> `02:53:xx:xx:xx:xx`; ping 3 of 3 replies, 0.968 to
  1.109 ms.
- `GET /`: 200, `Content-Encoding: gzip`, 5,195 compressed bytes, 11,448
  bytes HTML; title and header `S32`; footer `S32 port`; `NI=32;NO=16;CN=NI+NO`;
  no AES label; no `SD16 port`.
- `GET /s`: 200, 594 bytes; `state[16]`, `gain[16]`, `p48[16]`, `ref[16]`,
  `in[32]`, `out[16]`; no `aes` field.
- `GET /d`: 200, 987 bytes; `from[16]`; `name=S32-<mac>`.
- `GET /e`: 200, 195 bytes.
- NetAudio table shows `S32-<mac>` online at `<S32 link-local>`, TX 32, RX 16.
- The page was not viewed in a browser. Audio data-path, analog output and
  physical P0 checks are not done.

### 3.7 Preamp controls for inputs 17-32 (flashed and live checked) (2026-12-25)

The local web page and APIs now cover all 32 preamp inputs. Inputs 1-16 keep
the 0 dB default with 48 V off. Inputs 17-32 have full gain and 48 V
controls, but their default is safe relay step 0 (-3 dB in the web scale,
trim -0.5 dB) with 48 V off until verified. Both preamp chains are driven:
bank 1 (PB0) inputs 1-16 and bank 0 (PC5) inputs 17-32 (`SG_NPRE=32`). Each
chain gets its own 16-channel image and latch clear, so 48 V on input 1 does
not mirror onto input 17. The level block already had 32 input trims.

Host checks on 2026-12-25:

- `GET /`: title and header `S32`; footer `S32 port`; 48 sockets
  (`NI=32;NO=16;CN=NI+NO`); no `Safe` strip; JavaScript passes `node --check`.
- `GET /s`: 674 bytes with `state[16]`, `gain[32]`, `p48[32]`, `ref[16]`,
  `in[32]`, `out[16]`, no `aes`. Defaults: `gain` 0 dB for 1-16 and -3 dB
  for 17-32; `p48` all 0; default relay steps [1]*16 + [0]*16 (safe step 0
  on 17-32).
- `PUT /gain/17..32/<-3..60>` and `PATCH /gain/17..32/up|down` accepted;
  `PUT /48v/17..32/off` and `/on?confirm=yes` accepted; channel 33 and
  out-of-range values rejected; locked state rejects gain and 48 V on all
  inputs; `/out/17/18` rejected.
- `test_page.py`, `test_pack_page.py`, refreshed `test_web.py` (31 tests,
  including `test_all_32_preamp_controls`), `make -C fw test`, and
  `make -C fw fw` pass.

Firmware: `s32-aoip/build/fw/fw_mcubin.bin`, 47,104 bytes, SHA256
`05dba52bb79af8d51c55371b67ae7ebefcddfc5b9acce4d4a26ad64253138b07`,
tag `S32 `, CRC `0x05aed1b0`, flash 46,556 bytes, static RAM 9,728 bytes.
Gateware is unchanged (`f9ee3f97...`). After fresh explicit approval for
this exact firmware hash, `s32flash.py flash --no-go` wrote 23 blocks
`4..26`, all OK, and `start` launched the app. The link came up at
100baseTX full duplex, `en5` got `<host link-local>`, ping passed 3/3, and USB
device `1209:0002` enumerated. Live checks: `/` returned 11,405 bytes
decoded HTML (5,166 bytes gzip); `/s` returned 674 bytes with `gain[32]`,
`p48[32]`, `state[16]`, `ref[16]`, `in[32]`, `out[16]`, no `aes`; `/d`
returned 987 bytes; `/e` returned 195 bytes. Initial live state: inputs 1-16
at 0 dB, inputs 17-32 at -3 dB, all 48 V off.

Live 48 V control test: with outputs disconnected, each input 1-32 was
switched on with `PUT /48v/<n>/on?confirm=yes`, checked in `/s` (only bit n
set), switched off, and checked again (all bits clear), from 06:06:25 to
06:07:07 local time. All 32 inputs passed. Final state: all 48 V off and
inputs 17-32 at -3 dB. This checks the live HTTP control and `/s` state; it
does not measure the XLR phantom voltage, relay sound, LEDs or audio.
Physical P0 checks and the page view in a browser are still not done.

## 4. Staged bring-up

Use the stop conditions in section 6 at every stage. Record measured values
and pass/fail for each gate.

### P0: Power and static safe state (outputs disconnected)

Software checks done on 2026-12-25: app started after `./flash.sh start`;
cold boot with USB removed before power-on also started the app; USB CDC
`1209:0002` enumerated; console `s` returned
`aoip link=0 locked=0 mode=04 ip=00000000 rx=0000 lost=0000` three times over
about 3 seconds with no network cable.

Deferred P0 checks (hardware): the owner will not open the S32 for physical
probes. These checks are not done. Keep outputs disconnected and 48 V off:

- Power on with current limit and no network cable. Check for abnormal heat,
  smell, or current.
- Measure the labeled low-voltage rails. Check the LED initial state and the
  USART1 console `s` output.
- Probe PA8 (soft mute) and PB10 (relay): expect PA8 high, PB10 low from early
  boot and while unlocked. Confirm no relay chatter.
- Probe preamp CS PB0 and PC5, latches PB1/PB9, and PLL/ADC/DAC CS lines.
  Confirm both chains get a safe image and latches clear. Confirm no 48 V.
- Confirm the staged start-up order (F3): MAC and `R_PRE` are written before
  release; `AD_nRESET`/`DA_nRESET` release with a valid clock, then wait about
  250 ms, then ADC/DAC serial config runs; `DA_nRESET`/`PHY` reset releases
  after converter config and MAC setup. Verify converter CS writes happen
  after `AD_nRESET`/`DA_nRESET` are high, and PHY reset releases after
  converter config and MAC setup.
- Confirm USB enumeration timing during the two 250 ms start-up waits. Cold
  boot itself now works: USB removed at power-on starts the app, and USB
  attaches afterward. The first power cycle with USB attached stayed in the
  bootloader (`1397:00f7`).
- Exit gate: no unexpected 48 V, outputs muted, no relay chatter, one console
  works, resets look safe. Not passed: the physical checks above are deferred
  and not done.

### P1: Clocks and CS2000 (no audio yet)

- Scope `PLL_nCS`, `PLL_CCLK`, `PLL_CDATA`: 12 commands, 24-bit writes,
  ratio 8.0 sequence. Verify CS2000 lock and no bus contention with the MCU.
- Measure `PLL_IN` (64 x Fs) and `PLL_OUT` (512 x Fs). At 48 kHz expect
  3.072 MHz and 24.576 MHz.
- Measure `AD_MCLK`, `AD_BCLK`, `AD_FSYNC`, `DA_MCLK`, `DA_BCLK`,
  `DA_FSYNC`. At 48 kHz expect MCLK/BCLK 12.288 MHz and FSYNC 48 kHz with
  about 50% duty (high for 128 BCLK, low for 128; rises one BCLK before
  channel 1 MSB).
- Check `R_PLL`/status via console/web if available. Confirm lock loss drops
  converter release (pull CS2000 reference or clock source safely).
- Expected clock table (confirm against `rtl/adda_s32.v` and record actual):

| Rate | PLL_IN | PLL_OUT | BCLK | MCLK | FSYNC |
|---|---|---|---|---|---|
| 44.1 kHz | 2.8224 MHz | 22.5792 MHz | 11.2896 MHz | 11.2896 MHz | 44.1 kHz |
| 48 kHz | 3.072 MHz | 24.576 MHz | 12.288 MHz | 12.288 MHz | 48 kHz |
| 88.2 kHz (double) | 5.6448 MHz | 45.1584 MHz | 22.5792 MHz | 11.2896 MHz | 88.2 kHz |
| 96 kHz (double) | 6.144 MHz | 49.152 MHz | 24.576 MHz | 24.576 MHz | 96 kHz |

- Exit gate: all clock ratios and duty cycles are correct, and converters
  stay in reset until the clock is valid.

### P2: SPI link and register bridge

- Measure SPI1 SCK: about 9 MHz, mode 0, MSB first, CS timing per
  `s32_board.c`.
- Read back known registers (`R_CLKCTL`, `R_ST`/rate, `R_MAC_LO/HI`,
  `R_TRIM`, `R_DBG`) and verify values via the console or a diagnostic build.
- Use the existing `s` stats and web state to confirm register traffic works.
- Stress the bridge:
  - single read/write, burst read/write;
  - short and long frames (for example 64, 256, 512, 1514 bytes within the
    2048-byte window);
  - back-to-back transactions;
  - CS rising early in a burst (abort) and recovery on the next transaction;
  - mixed single/burst reads and writes.
- Measure frame read/write time at 9 MHz and main-loop turn time. Verify that
  audio control and console stay responsive under web/control traffic.
- Exit gate: no lost/duplicated words, no stuck `busy`, no handshake stall,
  and measured throughput is enough for control, PTP, and web traffic.

### P3: PHY, MDIO, and network

- Scope MDC/MDIO. Confirm PHY reset release and reads at addresses 0 and 3.
  Record actual PHY IDs (KSZ8081 vs LAN8720A as listed in the notes).
- Connect Port A to the laptop/test switch. Confirm link, 100 Mbps/full
  duplex, and that Port B TX/MDC stays inactive.
- Verify the MAC loaded from UID (`02:53:xx:xx:xx:xx`) and `R_PRE` lock is
  released only at the expected point.
- Check DHCP address (expected behavior: DHCP on at boot) and link-local
  fallback. Ping the box; capture ARP/ICMP.
- Check `R_STATUS`, counters (`rx`, `lost`), and `R_RXCHECK`; confirm no
  unexpected error growth at idle.
- Check the web server: `GET /` returns the gzip page with correct headers
  and renders; `GET /s`, `/d`, `/e` return valid state/details/events.
  Exercise settings requests without enabling 48 V.
- Check console `s` updates link, lock, IP and counters; check LEDs
  PC9..PC6 match link/activity mapping.
- Exit gate: link stable, DHCP/ping/web work, no RX error growth, and Port B
  and unused outputs stay safe.

### P4: PTP clock and rate changes

- Connect to a PTPv1 leader (SoundGrid/LV1 partner or test leader). Confirm
  clock lock, role, trim behavior, and that audio is still muted until the
  settle timer (about 3 s) and lock are both good.
- Change rate through the normal control/web path and repeat the clock
  measurements at 44.1, 48, 88.2 and 96 kHz. Confirm mute on change and
  re-open after lock/settle.
- Pull the network cable or stop the leader. Confirm lock loss mutes the
  outputs, relay opens, and recovery works when the link returns.
- Check trim stays bounded and `R_PLL` does not run away. Check logs for
  repeated rate changes or settle resets.
- Exit gate: lock/mute/recovery behavior is correct at all four rates, and
  outputs stay muted during faults.
- Status (2026-12-25): clock lock and loss/leader fallback recorded in
  section 3.4 with a software PTPv1 test leader at 48 kHz. Rate changes,
  commercial SoundGrid/LV1 peer test, and physical mute/relay checks remain
  pending.

### P5: Converters and analog/digital audio

- Scope the auxiliary serial writes at boot: CS5368 ADC config and PCM1690 DAC
  config frames, correct CS and data on PC4/PB12. Confirm config completes
  before reset release.
- Verify ADC capture: feed a known low-level sine (or line-level source with
  48 V off) into inputs from all four ADC lanes (for example 1, 9, 17 and 25);
  check meters/web state and audio path levels. Confirm input mapping 1-32
  matches `AD_DATA0..3`. A full input-to-output audio test needs a PTPv1
  audio peer or test leader; if none is available, record that audio
  data-path verification is incomplete.
- Verify DAC output: route a known input or receive flow to outputs on both
  DAC lanes (for example 1 and 9); measure level and distortion on a dummy
  load. Confirm output mapping 1-16 on `DA_DATA0..1`; AES3 is not fitted on
  S32 and its pins stay low.
- Test mute sequence with a scope/analyzer: soft mute before relay open,
  relay close before soft mute release; check start-up, rate change, lock
  loss, cable pull and settle re-open for clicks/pops.
- Check `R_ADDA`/seat behavior during clock changes; confirm no endless seat
  requests and no "converter clock does not settle" on console.
- Exit gate: ADC/DAC paths and mapping work, outputs stay silent during
  faults, and no clicks or unexpected drive occur.

### P6: Preamps, gain, and 48 V (last, with explicit safety check)

- Scope PB0/PC5 shift clocks/data/latches and confirm both chains receive a
  valid 18-byte image. Confirm bank 0 (inputs 17-32) stays at safe step with
  48 V off even after MCU-only reset.
- Confirm the first image after boot: step 0/48 V off in `s32_board_init()`,
  then 0 dB/48 V off default on bank 1 (inputs 1-16) and safe step 0
  (-3 dB)/48 V off default on bank 0 (inputs 17-32), until controls change
  them. Move gain through several relay steps with a low-level source on
  inputs from both banks (1-16 and 17-32) and verify steps, trims, and
  `sg_gain` relay/trim order. Verify 48 V on inputs 17-32 only after safety
  checks pass, then turn it off.
- Check the mute window around phantom changes. Note: `MUTE_MS = 1000` is a
  guess; measure the real relay/48 V timing and adjust only after recording
  evidence.
- Only after all checks pass, enable 48 V on one unused input with a suitable
  dummy load/mic procedure, scope the phantom ramp and mute, then turn it off.
  Verify 48 V is off after reset, power-cycle, and link loss.
- Exit gate: gain steps and phantom work, both banks are safe on reset, and
  there is no unexpected 48 V.

### P7: Stability, reset, and recovery

- Run a soak (at least 1 hour, then 4 hours if possible) with PTP/audio, web
  and control traffic, USB console, and periodic stats reads. Record counters,
  trim range, seat count, reset count, and any errors.
- Test full power-cycle and MCU-only reset (if reachable) with outputs
  connected to dummy loads: verify mute, relay, preamp, and 48 V safety during
  reset and after boot.
- Repeat cable pull/restore, rate changes, burst network traffic, and web page
  fetch. Check stack high-water and RAM use; 4 KB stack must remain safe.
- Review whether a watchdog or fault handler is needed; implement only as a
  follow-up with tests.
- Exit gate: no hang, no unsafe state, no error counter growth, and recoverable
  behavior in every fault test.

### P8: Acceptance and sign-off

Record a table with each item, result, and evidence (scope screenshot/log,
capture file, hash, command output). Minimum acceptance:

- Gateware and MCU image hashes match the approved build.
- Safe state at power-up, MCU reset, clock loss and cable pull.
- Clocks correct at 48 kHz; rate changes work at all four rates.
- SPI bridge stable at 9 MHz; frame/X counter tests pass.
- DHCP, ping, web page, control path, and PTP lock work.
- ADC inputs 1-16, DAC outputs 1-8, AES3 9-12 work with correct mapping.
- Both preamp chains are safe; gain and 48 V work; 48 V is off at boot.
- LEDs and console match the documented mapping.
- Restore procedure verified on the same bench (restore images hash OK,
  SoundGrid boots again, then reflash AoIP only if approved).

## 5. Rollback

- If the box does not start or the network/console is unreachable: remove
  power, plug USB, apply power to enter bootloader `1397:00f7`, then run:

```
./flash.sh list
./flash.sh soundgrid-fpga
./flash.sh soundgrid-mcu
./flash.sh start
```

  Power-cycle after `start`. Verify the SoundGrid build (`d` should show
  `id=53333202`, `mode=0`).
- If only the AoIP gateware is bad, restore the SoundGrid pair as above.
- If only the AoIP MCU image is bad, restore `soundgrid-mcu` (and gateware if
  needed).
- Never modify or overwrite `restore/soundgrid/`.

## 6. Stop conditions

Stop immediately, remove power, and restore if any of these occur:

- Relay chatter, unexpected 48 V, smoke, odor, abnormal heat, or high current.
- Outputs drive audio when they should be muted, or mute/relay order is wrong.
- Start-up order is wrong (PHY release before MAC/config, converter config
  before reset high, or converter release before MAC), or PLL/clock is wrong.
- Bootloader or console is lost and cannot be recovered.
- Repeated SPI errors, stuck `busy`, or a firmware hang.
- Any unexplained behavior; record it before retrying.

## 7. Deferred items

- S32 32-input / 16-output pair (flashed 2026-12-25; NetAudio confirmed
  model `S32`, TX 32, RX 16 in section 3.5): gateware `build/top.bit`
  265,619 bytes SHA256
  `f9ee3f976e3f18f9cfab79012faf0fcd98385f6243534c2c4a36ef5a47c5bf36`;
  firmware `build/fw/fw_mcubin.bin` 47,104 bytes SHA256
  `234e163981631dd0eb1ff00ffde10acfbf02ae27498bd83d63280e59f83493d3`.
  Gateware carries 32 inputs and 16 analog outputs; firmware reports model
  `S32` with 32 TX / 16 RX. `make sim-top`, `make synth`, firmware host tests
  and focused audio/ADDA simulations passed. Audio data-path and physical
  P0 checks remain deferred.
- Web page 32/16 update (flashed 2026-12-25; section 3.6): firmware
  `0623b0324524624cfdd2e8adbd77202433376999f0f76f07f3a4e7490e7fd2b5`,
  CRC `0x83594754`. Gateware unchanged.
- Preamp controls for inputs 17-32 (flashed 2026-12-25; section 3.7):
  firmware `build/fw/fw_mcubin.bin` 47,104 bytes SHA256
  `05dba52bb79af8d51c55371b67ae7ebefcddfc5b9acce4d4a26ad64253138b07`,
  CRC `0x05aed1b0`. All 32 input strips have gain and 48 V controls; inputs
  17-32 default to safe step 0 (-3 dB) with 48 V off. All 32 inputs passed a
  live 48 V on/off state test, and all 48 V ended off. Hardware preamp and
  phantom voltage checks remain deferred.
- Final cleanup pair (flashed 2026-12-26; section 3.11): gateware
  `build/top.bit` 267,195 bytes SHA256
  `a5ddeda226a7c81e32eb2640a1ea2b65d03e118afb0e7d49403341b5fdb310c9`;
  firmware `build/fw/fw_mcubin.bin` 47,104 bytes SHA256
  `1b313bdabc346093dfdbd2690706f85e6b7c645914740867faba923ae6dc871f`,
  CRC `0xb189dea6`. 96 kHz, 48 kHz and return to 96 kHz loopback tests
  passed (section 3.11). Physical LED colour check remains deferred.
- Port B audio/network, P16 and ADAT (AES3 is not fitted on S32).
- Literal 12-18 MHz SPI target (currently 9 MHz plus bursts; measure the
  actual margin first).
- Loader support for the `0x0801D000` slot if the standalone app image is not
  the long-term boot path.
- Watchdog/fault handling.
- Dante testing after the AoIP port is stable (links are in `README.md`).

## 3.8 Gain, NetAudio and audio tests (2026-12-25)

- Live gain: all 32 inputs accepted `PUT /gain/<n>/<temp>` (HTTP 200); each
  readback in `/s` changed only that input. Safe defaults restored and
  verified: `gain=[0]*16+[-3]*16`, `p48=[0]*32`; all 48 V off.
- NetAudio: `netaudio 0.3.14` installed in the workspace `.venv` (with
  `sounddevice 0.5.6`, `numpy 2.0.2`); `/usr/local/bin/netaudio` symlinks to
  it. Dante Controller (pid holds UDP 224.0.0.231:8702) blocks NetAudio's
  multicast listener with `Errno 48`; NetAudio commands are slow and S32
  receiver status readback returns `result 0x0022`. Quit Dante Controller
  before using NetAudio, or close it with user approval.
- Audio: DVS control panel shows license active, unlocked, running, 32x32,
  4 ms, `AX88179A (en5)`; S32 is PTP leader and DVS follows. S32 RX01/RX02
  subscribe to `01@the DVS host`/`02@the DVS host` (state RUN). DVS CoreAudio
  TX sends valid 393-byte zero packets; `afplay`, direct `sounddevice` 32-ch
  output and DVS/daemon/coreaudiod restarts give no nonzero samples.
- Forged Dante sender: 4 slots x 32 samples, header `0x02 + sec BE + sample
  BE`, 1500 packets/s synchronized to S32 PTP Sync. S32 reports `rx` about
  1500 packets/s kept, `damaged=0`, `lost` not increasing, flow state RUN,
  but `/s out` stays `-94` except rare single short peaks (-11..-17) at
  settle open or isolated samples; `gaps`/conversions still show holes.
- Unit simulation of `rtl/audio_rx_s32.v` with the same packet cadence and
  format writes both output rings (flow 0 and flow 1), so the receive RTL
  accepts the format. The sustained-output failure is not explained by the
  tested packet format; no new firmware was flashed. Audio test for S32
  inputs (no analog source/loopback) and outputs 3-16 remains unverified.
- Leave DVS running and RX01/RX02 subscriptions in place for the next test.
- Follow-up probe (same day): DVS destination port changes between runs
  (`14336` or `14337`); the receiver place is the captured port minus 14336.
  A forged sender to the captured port with exact spin timing holds S32 flow
  state RUN at `age=-16.1` kept for the full run, but `/s out` still stays
  `-94`; only occasional `gaps` events from the last DVS packets appear. A
  sweep of exact packet ages from -30 to +15 samples shows `state` stays RUN
  while packets are in time and drops after the 3 s silent timeout; it does
  not produce sustained ring writes. A lead of +120 samples is rejected (state
  falls to search), so the Sync-derived time is within about +16 samples of
  the S32 time. So the block is after packet acceptance,
  not a packet format, port, or sender-timing error. Debugging the copy/write
  or output-ring path needs an instrumented gateware build; no new gateware
  or firmware was flashed.
- SoundGrid 96 kHz and ATSB stability study: see
  [soundgrid-study.md](soundgrid-study.md).

## 3.9 96 kHz converter clock and loopback test (2026-12-25)

- Converter clock fix: `adda_s32` changed MCLK from 128 x Fs to 256 x Fs
  in double speed, giving 24.576 MHz at 96 kHz. The PCM1690 register `0x41`
  is set to `0x88` in double speed (high-speed I2S TDM, SCKI = BCK =
  256 x Fs); `0x40` is set to `0xAE` (dual rate), against `0x86`/`0xAD` at
  48 kHz. The CS5368 register `0x01` is set to `0x9B` in double speed
  (MDIV divide by 2: external MCLK 24.576 MHz, internal 12.288 MHz,
  MCLK/FS ratio 128), against `0x8B` at 48 kHz. At a rate change the
  converters stay in reset across the CS2000 retune, release 500 ms later,
  and are configured 250 ms after that.
- Tested images: gateware `build/top.bit` 271,467 bytes SHA256
  `51901d20155dc086f7c04f866a31598e89a3c95e0bebf728bf178fb7efaab90a`;
  firmware `build/fw/fw_mcubin.bin` 47,104 bytes SHA256
  `5112776b17b4544d40a35f668763283acaab33729270dc9e86da7c934ae36382`.
  Both were flashed on 2026-12-25 after fresh explicit approval of the
  exact hashes. `make sim-top` passed (48 kHz MCLK 81.372 ns, 96 kHz MCLK
  40.688 ns) and all firmware host tests passed before flashing.
- Channel 2 loopback, 1 kHz tone at -12 dBFS, S32 and DVS at 96 kHz with
  RX01/RX02 routed: S32 input meter 2 = -11 dB, S32 output meter 2 =
  -11 dB, DVS input 2 = 1 kHz amplitude 0.268 (-11.4 dBFS), rms 0.187.
  With the tone off, input meter 2 and output meter 2 = -94 dB. State
  `[3,3]`, `damaged = 0`, PLL 96000, cell `[128,129]`.
- ADC spare counter at 96 kHz: moved from 56695 to 59616 during the
  48-to-96 kHz rate change, then stayed 59616 for 6 s idle (four readings),
  4 s of tone (one reading per second) and after the tone. It did not keep
  increasing.
- Regression at 48 kHz: S32 input meter 2 = -11 dB, output meter 2 =
  -11 dB, DVS input 2 = 1 kHz amplitude 0.268 (-11.4 dBFS), rms 0.184;
  tone off both S32 meters = -94 dB; state `[3,3]`, `damaged = 0`.
- After several rate changes, DVS input 2 stayed silent while S32 input 2
  and output meter 2 still showed the tone. DVS status was Locked and the
  S32 transmit counters increased. Stopping and starting DVS with its
  Stop/Start button (DVS sample rate remained 96 kHz) restored DVS input 2.
  The 96 kHz loopback test then passed again: S32 input/output meter 2 =
  -11 dB, DVS input 2 = 0.268 (-11.4 dBFS); tone off both S32 meters =
  -94 dB; ADC counter stayed 59616.

## 3.10 Cleanup pass before the final build (2026-12-26)

- Firmware console: removed debug commands `w`, `i` and `0..3`; only `d`
  and `s` remain.
- Gateware: removed the `R_ADCLINK` write path and ADC capture override
  (`adc_cap`/`cap`). Register 31 now returns `{16'b0, adc_spare}`. Removed
  the dead `d1`/`cf[4]` MCLK override; MCLK is now `~bc` / `mq <= ml`.
- Firmware: converter auxiliary commands moved to a pure table in
  `fw/s32_conv.c` and `fw/s32_conv.h`. `s32_board_converters_init()` loops
  over that table; the host test covers single-speed and dual-speed commands
  and the 500 ms reset and 250 ms config delays.
- Port LEDs follow S32Flex+ SoundGrid behavior: port A green when link is up
  and red when link is down; port B green 100 ms pulse on received traffic
  and red off; remote identify lights all four LEDs. `R_LED` now returns
  the non-interleaved pattern `(b << 2) | a`, matching
  `s32_led_pins_from_reg()`. Traffic detection uses the `R_RXCHECK`
  frame-start counter and the low 16 bits of `R_COUNTERS`, sampled by
  `slow_tick()`.
- Host test `test_leds()` added; `led.c` is linked into `test_platform`.
- Checks after cleanup: `make sim-top` PASS (48 kHz MCLK 81.372 ns, 96 kHz
  MCLK 40.688 ns), `make test-platform` PASS, `make fw` and `make synth`
  pass; full `make test-fw` passed before the LED-only firmware change.

## 3.11 Final cleanup pair, hardware retest and LEDs (2026-12-26)

- Final images after cleanup and SoundGrid-style LED change:
  gateware `build/top.bit` 267,195 bytes SHA256
  `a5ddeda226a7c81e32eb2640a1ea2b65d03e118afb0e7d49403341b5fdb310c9`;
  firmware `build/fw/fw_mcubin.bin` 47,104 bytes SHA256
  `1b313bdabc346093dfdbd2690706f85e6b7c645914740867faba923ae6dc871f`,
  tag `S32 `, CRC `0xb189dea6`, flash 46,304/253,952, RAM 9,752.
- Flashed with fresh explicit approval for the exact hashes:
  `s32flash.py fpga build/top.bit --no-go` (131 blocks OK), then
  `s32flash.py flash build/fw/fw_mcubin.bin --no-go` (23 blocks OK), then
  `s32flash.py start`. `.venv/bin/python` and `/dev/cu.usbmodem14201` at
  38400 baud were used.
- 96 kHz loopback: S32 input 2 and output 2 = -11 dB, state `[3,3]`,
  `damaged = 0`; DVS input 2 1 kHz tone amplitude 0.2679 (-11.4 dBFS), rms
  0.1895; tone off amplitude 0.00002 (-94 dBFS); PLL 96000, cell
  `[128,130]`; ADC spare counter 2911 constant over the idle run.
- 48 kHz regression: S32 input 2 and output 2 = -11 dB, state `[3,3]`,
  `damaged = 0`; DVS input 2 1 kHz tone amplitude 0.2681 (-11.4 dBFS), rms
  0.1895; tone off -94 dBFS; PLL 48000, cell `[128,129]`; ADC spare
  counter 37733 constant over the idle run.
- Return to 96 kHz: S32 rate 96000, `clkctl` `0x001d`, DVS CoreAudio 96000;
  ADC spare counter 59669 constant over 3 s.
- DVS test paths used DVS device 0 explicitly after the script default was
  found to select the SoundGrid device 16. After rate changes, DVS input 2
  was checked in Device View; S32 RX01/RX02 were re-subscribed to
  the DVS host 01/02 in Dante Controller and DVS Receive shows 01/02 connected
  to S32. DVS Device View was closed and reopened once.
- Serial LED register observations: idle `led=000c` (port A green, port B
  off); traffic `led=0000` (both green). Physical LED colours were not
  visually inspected.
- Inputs 17-32 stayed at safe step 0 (-3 dB) and 48 V stayed off. S32 and
  DVS were left at 96 kHz with RX01/RX02 routed and no tone running.

