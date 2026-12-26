# Review before the first flash: firmware and gateware of 0.2.0

Copyright (c) 2026 S32 AoIP port contributors.

Kept for its facts about the board and the reasons of the start-up order. File names are those of 0.2.0; what they became: [port-plan.md](port-plan.md).

Date: 2026-12-25. Scope: static review of the first S32 AoIP gateware and
firmware with fresh eyes. No code was changed. No hardware was used.
Host tests and simulations recorded in first firmware were read as results, not rerun
for this review.

Implementation update: F1-F6 and F8 are fixed in firmware, gateware or
simulation. F3 uses the corrected
converter order: CS5368 and PCM1690 need reset high before serial setup, so
start-up writes the MAC/`R_PRE`, releases the converters, waits 250 ms,
configures the converters while outputs are muted, then releases the PHY.
This matches the stock S32 sequence. F7 is fixed and its page and HTTP host
tests pass after fixing a `PAGE_BESIDE 0` word-copy bug in `fw/sd16/web.c`;
the hardware browser check remains in the bring-up. F9 and F10 remain open. The new SPI abort tests also
found and fixed a write-abort handshake bug in `s32_spi.v`/`s32_regs.v`: an
aborted write now closes cleanly and toggles `ack_tgl`, and a single write
aborted before the word commits toggles `end_tgl`.

## Files reviewed

- Gateware: `rtl/s32_top.v`, `rtl/s32_regs.v`, `rtl/s32_spi.v`,
  `rtl/s32_clock.v`, `rtl/adda_s32.v`, `rtl/eth_txq.v` (diff against
  `third_party/atsb-aoip/base/sd16/rtl/eth/eth_txq.v`), `s32.lpf`.
- Firmware: `fw/s32_board.c/.h`, `fw/s32_usb.c`, `fw/s32_main.c`,
  `fw/s32_preamp.c/.h`, `fw/s32_hal.c`, `fw/hal.h`, `fw/s32_startup.S`,
  `fw/s32_vectors.c`, `fw/s32.ld`, `fw/s32_libc.c`, `fw/Makefile`,
  `fw/tests/test_platform.c`, `fw/sd16/outputs.c`, `fw/sd16/web.c`,
  `fw/sd16/sg_gain.c`, `fw/sd16/sg_mute.c`, `fw/sd16/settle.c`.
- Simulation and tests: `sim/tb_s32.v`, `sim/s32_top_test.py`,
  `third_party/atsb-aoip/tests/web.mk.txt`, `webbench.c`.
- Hardware facts and flash tools: `s32flex/mcu/s32-fw/src/board.rs`,
  `usbcdc.rs`, `regs.rs`, `s32flex/mcu/s32-core/src/preamp.rs`,
  `s32flex/mcu/s32-boot/src/layout.rs`, `s32flex/docs/multiboot.md`,
  `flash.sh`, `OpenStagebox/tools/s32flash.py`, `mcu_image.py`.

## Findings

Severity is for the first hardware bring-up. "High" means fix or get an
explicit risk decision before the first flash.

| ID | Sev | Location | Finding |
|---|---|---|---|
| F1 | High | `fw/s32_board.c:160-175`, `:63` | Preamp bank 0 (inputs 17-32) is never driven safe. `s32_board_preamp_safe()` calls `s32_board_preamp_write()`, which writes only `PB0_PREAMP_CS` bank 1 and clears `PB1`/`PB9` latches. `PC5_PREAMP_B0` is defined but never used. An MCU-only reset can leave gain and 48 V on the unused bank 0 channels. |
| F2 | High | `fw/s32.ld`, `fw/Makefile`, `OpenStagebox/tools/s32flash.py` | No flashable firmware image or boot path. `fw` links at `0x0801D000`, but that is the future multiboot/Dante slot in `s32flex/mcu/s32-boot/src/layout.rs`; the current loader boots `0x08002000` (stock and SoundGrid slots only). `fw.bin` is raw, has no Behringer header or XOR mask, and `s32flash.py flash` does not accept it. The first firmware Makefile has no packing target. |
| F3 | High | `fw/s32_main.c:269-284`, `rtl/s32_top.v:154-172` | Converters and PHY are requested out of reset too early. `set_rate()` writes `R_CLKCTL` with `S32_CLK_CONV` and `S32_CLK_PHY` at start-up. Gateware releases `AD_nRESET`/`DA_nRESET` when `clkctl[3] & locked & pll_ok`. `pll_ok` starts as soon as `PLL_OUT` toggles after CS2000 setup, about milliseconds after FPGA lock, so the converters leave reset during the 250 ms delay that precedes `s32_board_converters_init()`. PHY reset also releases before `net_start()` sets `R_PRE` and the MAC. Analog outputs are muted by PA8/PB10 from early `init_gpio()`, but the converters run unconfigured for about 250 ms. |
| F4 | Medium | `fw/s32_usb.c:301-334`, `fw/s32_main.c:275-282` | USB CDC enumeration is not polled during the 250 ms start-up delay. `s32_usb_init()` releases D+ and returns. `main()` then blocks in `s32_board_delay_ms(250)`. `usb_poll()` runs only from `s32_usb_putc()`/`s32_usb_getc()` in the main loop, and the USB interrupt is not enabled. A host can time out or delay enumeration. USB CDC is not hardware-tested. |
| F5 | Medium | `fw/s32_main.c:267-284`, `:80-104`, `fw/sd16/sg_gain.c` | The "minimum gain" safe state is not kept. `s32_board_init()` writes preamp step 0, but `pre_dirty` is set and the first `preamp_send()` sends `sg_gain_relay(ch)`. Static `stepm1` starts at 0, so `sg_gain_relay()` returns 1: relay step 1 (0 dB) with 48 V off. Decide whether 0 dB is an accepted default after reset or initialize the state to step 0 (and correct the comment). |
| F6 | Medium | `rtl/eth_txq.v:2`, `sim/tb_s32.v:315-325` | TX frame contents are not checked in simulation. `tb_s32` writes 64 bytes, starts `R_TX`, and checks only that `rmii_a_txen` starts and `tx_busy` clears. It does not check preamble, payload, padding, FCS/CRC, inter-frame gap, or other frame lengths. The local `eth_txq.v` changed the read path (prefetch, `dd_r`, `no_rw_check`), so this is the main unverified gateware path. Its line 2 comment says "only no_rw_check added", which is stale: prefetch and `dd_r` were also added. |
| F7 | Medium | `fw/sd16/web.c:74-90`, `fw/shadow.h`, `fw/Makefile` | The web path was changed for `PAGE_BESIDE 0`, but no web host test runs. `fw/Makefile` has no `test-page`, `test-web`, `test-gain` or `test-led`; upstream `web.mk.txt` defines them. Upstream `webbench.c` expects a beside-memory page array (`PAGE_BESIDE`), so it does not model the flash-only page directly. HTTP serving is currently untested on host and hardware. |
| F8 | Medium | `rtl/s32_spi.v`, `rtl/s32_regs.v:3`, `sim/tb_s32.v` | SPI bridge corner cases are not covered. The top bench tests basic single and burst reads/writes and RX burst. It does not test CS rising mid-burst with a prefetch in flight, mixed single and burst sequences, burst close after an early CS rise, address boundaries (`0x0800..0x09FF`, `0x1000..0x11FF`), or the board rate of 9 MHz (simulation runs at 12.5 MHz). The bridge has no timeout or error recovery. Also `s32_regs.v:3` says "SPI front end in the 50 MHz domain"; actual clocking is 100 MHz `clk_spi` and 16 MHz `clk16` (`s32_top.v:128,306`). |
| F9 | Medium | `fw/s32_main.c`, `fw/s32_board.c`, `fw/s32_vectors.c` | No watchdog and no fault recovery. A firmware hang leaves the last mute/relay/48 V state, and default fault handlers spin. `init_clocks()` loops forever if HSE or PLL fails, before safe GPIO is set. Check reset and power-cycle behavior on hardware before deciding whether to add an IWDG or fault handler. |
| F10 | Low | `rtl/s32_top.v:60-86`, `:196-199`, `fw/tests/test_platform.c` | Unused inputs `PLL_AUX` and the unused AES50 clock inputs are not in `unused_in`; only eight inputs are sampled. This is not a functional bug. `test_platform.c` models the SPI slave simply: it does not model prefetch/end timing or aborts, and its preamp check compares images for differences, not against a stored known-good 18-byte vector. |

## Notes on the findings

### F1: Preamp bank 0

The S32 has two preamp chains and 32 preamp channels in the hardware facts.
The first gateware subset uses 16 inputs, but unused channels still need a safe image.
After an MCU-only reset, bank 0 can keep the previous gain and 48 V. Inputs
17-32 must be written with step 0 and 48 V off, and both latches must be
cleared. This is the first fix to make before any flash.

### F2: Firmware boot path

`fw/s32.ld` places the app at `0x0801D000`, size `0x22800`. In the current
`s32flex` multiboot layout that region is the future Dante MCU slot. The
loader at `0x08002000` does not switch to it, and it expects a packed image
with tag, extent, CRC and XOR mask. Also `s32flash.py` checks `Reset` against
`0x08002000` unless the tool and block numbering are changed.

For first bring-up, the simplest path is to build a standalone app image at
`0x08002000` and pack it with `OpenStagebox/tools/mcu_image.py pack --tag "S32 "`.
The bootloader already starts that slot. A loader path for `0x0801D000` is a
larger option and should be a separate decision. Do not flash raw `fw.bin`.

### F3: Start-up order

The external mute pins are set in `init_gpio()`: PA8 is high (soft mute) and
PB10 is low (relay open). That limits the output risk. The original code
requested converter and PHY release before converter setup and MAC setup.

Correction: the first proposal here (configure converters while their reset is
low) does not match the converter hardware. The CS5368 selects SPI mode only
after RST rises, and the PCM1690 clears its registers while RST is low. The
stock S32 sequence therefore releases converter reset, waits 250 ms, then runs
`converters_init()`. The fixed start-up order is:

1. `s32_board_init()` (GPIO safe, both preamp chains safe).
2. `startup_delay_ms(250)` polls USB while converters and PHY stay in reset.
3. `net_start()` writes `R_PRE` and the MAC while PHY is still in reset.
4. `set_rate_ctl(dev.rate, 0)` releases converters only; poll USB for 250 ms.
5. `s32_board_converters_init()` configures ADC/DAC while outputs stay muted.
6. `set_rate_ctl(dev.rate, 1)` releases the PHY after MAC and converter setup.

`set_rate()` keeps releasing both converters and PHY for later rate changes.
The converter reset must still be high for serial setup; this hardware
constraint is checked in the bring-up P0.

### F4: USB polling

Fixed: `s32_usb_poll()` is now exported and `startup_delay_ms()` calls it
during both 250 ms start-up waits, so the host can enumerate the CDC console
while the FPGA, converters and PHY settle. Host enumeration remains a check of the
bring-up. If USB fails there, USART1 at 38400 baud on PB6/PB7 is the fallback
console. Confirm the host sees VID:PID `1209:0002` and the CDC device appears
without a 250 ms stall.

### F5: Initial preamp step

Accepted: the default after reset is 0 dB with 48 V off, as on the SD16 and
in the existing `sg_gain` state. `s32_board_init()` first writes step 0 and
48 V off to both preamp banks as the hardware-safe state; the first
`preamp_send()` then applies the accepted 0 dB default. The comment in
`s32_main.c` now says this. Confirm the first image and 48 V stay off on a
scope in the bring-up P6.

### F6: TX verification

Fixed in simulation: `sim/tb_s32.v` captures port A RMII frames through the
upstream `rmii_writer` and `sim/s32_top_test.py` compares them byte for byte,
including payload, zero padding and FCS. The bench now sends four frames:
60 bytes, 37 bytes padded to 60, 128 bytes with no padding, and a 4-byte frame
written with one single-word SPI TX write and padded to 60. SFD framing is
checked by the capture. Exact preamble bytes, the 48-dibit inter-frame gap,
and a bus capture at the PHY remain hardware checks of the bring-up. The stale
`rtl/eth_txq.v` header comment is corrected.

### F7: Web test

Fixed on host: the `PAGE_BESIDE 0` page loop in `fw/sd16/web.c` copied each
page word through a `uint8_t` cast, so every fourth byte was wrong. It now
copies the packed word directly. `test_page.py` passes, and the upstream
`webbench`/`test_web.py` suite passes on the S32 sources (page, state,
details, flows, fixed address, switch address, 48 V, settings API, TCP and
addresses; the workspace has no git metadata, so the test's source-stamp check
was stubbed for that run). Check `/`, `/s`, `/d`, `/e`, gzip decoding,
Content-Length and browser loading on hardware in the bring-up.

### F8: SPI bridge

Fixed and simulated: the abort tests found a real handshake bug. An aborted
write toggled `req_tgl` without a matching `ack_tgl`, so later reads used stale
data, and a single write aborted before 32 bits never signalled `end_tgl` and
left `busy` set. `s32_spi.v` now signals end for a burst or an incomplete
write, and `s32_regs.v` toggles `ack_tgl` when a burst/aborted write closes.
`sim/tb_s32.v` now covers header-only read abort, burst read abort, aborted
single and burst writes, mixed single/burst reads and writes, and RX/TX window
boundaries; the top simulation passes. The stale domain comment is corrected.
The 9 MHz board rate, timing margin and CS glitches still need hardware checks;
the bridge still has no timeout or error recovery.

### F9: Reset and faults

Test MCU-only reset and full power-cycle with a relay/soft-mute probe and a
scope. The MCU starts in reset with GPIO inputs; the state of PA8, PB10 and
the preamp latches during that time must be safe. Decide on a watchdog after
bring-up, not before first flash.

## Verified by inspection

- Pin and clock facts match the hardware facts: 12 MHz HSE x6 = 72 MHz,
  SPI1 `/8` = 9 MHz mode 0 (`SPI1_CR1 = 0x0354`), USART1 BRR `0x0753` =
  38400 baud, PA8 soft mute high, PB10 relay enable high, LEDs PC9..PC6
  active high, preamp CS/latches, USB D+ PA10 active high, USB IRQ 20.
- Preamp bit map and gain codes in `fw/s32_preamp.c` match
  `s32flex/mcu/s32-core/src/preamp.rs` (18-byte image, 20 gain steps,
  phantom bit in bit 7).
- Gateware reset values hold `clkctl = 0`, `mcu_run = 0`, converters and PHY
  in reset, DA data low, AES3/P16/ADAT/Port B TX low. `tb_s32` safe-state
  checks pass as recorded.
- `s32_regs` burst read/write and end handling are structurally consistent
  with `s32_spi` for the tested cases. `s32_hal.c` emits the matching header,
  dummy bits and byte order.
- `outputs.c` startup/fade logic matches upstream; PA8/PB10 mute sequence
  sends soft mute before opening/closing the relay.
- The first firmware build fits; after the fixes the build is flash 44,540 /
  253,952 bytes, static RAM 8,456 bytes, 4 KB stack, 36,600 bytes free above
  stack. The packed image is blocks 4..25, tag `S32 `, CRC `0xec7931fa` OK.
- Host tests pass, including the upstream web host suite and page test (with
the source-stamp check stubbed because the workspace is not a git repository).
- Synthesis closes `au.clk` at 111.84 MHz at seed 4 and writes `build/top.bit`
  (238,879 bytes). The top simulation passes safe state, registers, clocks, RX,
  TX frame/FCS checks and SPI abort/boundary checks.

## Not checked

- Any real hardware behavior: CS2000 ratio and PLL lock, FSYNC/BCLK/MCLK,
  PHY IDs and link, USB CDC, USART1, preamp chains, converter setup, mute
  relay, LEDs, SPI timing at 9 MHz.
- Exact TX preamble bytes, the 48-dibit inter-frame gap, and SPI timing at
  9 MHz on the board; preamp full-image vector comparison.
- Browser HTTP checks on hardware and hardware boot from the stock bootloader.
  The packed image passes the host checks (`mcu_image.py verify` and
  `s32flash.py dump`), but no flash was done.
