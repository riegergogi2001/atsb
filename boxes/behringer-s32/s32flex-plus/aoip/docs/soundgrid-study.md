# SoundGrid 96 kHz and ATSB stability notes (2026-12-25)

Copyright (c) 2026 S32 AoIP port contributors.

Read-only study of `atsb/boxes/behringer-sd16/soundgrid` and its SoundGrid
protocol documents. No firmware or gateware was flashed for this note.

## 1. What ATSB changes for SoundGrid stability

From `boxes/behringer-sd16/soundgrid/CHANGELOG.md` (1.2.0 and 1.3.0) and
`docs/protocols/soundgrid/index.md` and `ionic-16.md`:

- **Output settle:** outputs stay silent until a received stream runs 3 s with
  no fault, after start, clock change, or 500 ms of silence. Packet loss while
  playing never closes them. Faults restart the 3 s timer; outputs open after
  10 s at most.
- **Rate/clock changes:** outputs fade before a rate or clock-role change.
  Inputs are silent after a rate change until converters run at the new rate.
  Converter frame is seated at cell 128 at 44.1/48 kHz, and 128 or 129 at
  88.2/96 kHz (half as long). Frame seating is checked against receive phase.
- **Configuration switch:** `stream.set_config` keeps the running token until a
  512-aligned switch date, then switches all streams atomically. As slave it
  follows master beacon words 8 and 9; stale or wrong-token switches are
  ignored. `activate_config` token handling is reset after a master move.
- **Master handover:** beacons carry handover mute state in words 10/11
  (1 mute, 2 mute-at-date, 4 sound-at-date, 5 sound-back-at-date). The new
  master publishes this itself; the old build sent (0,1) and left LV1 muted.
  `set_master` with rate 0 means rate unchanged; pending master switch answers
  busy until done.
- **Clock timestamping:** gateware writes the master sample counter into
  beacon word 0 and time-reply t3 at frame departure. Firmware timestamps were
  up to 13 samples late, beyond the 8-sample slave restart threshold.
- **Receive checks:** SD16 target checks the packet checksum before storing,
  drops damaged packets, fades gaps out and fades restored audio in. Old SD8
  firmware stored first and could play corrupted audio.
- **Status/losses:** `stream.get_rx_status` reports lost packets, gaps and
  arrival offset; reading clears the counters. The SD16 target counts damaged,
  missing, or too-late packets as lost.
- **Preamp/48 V safety:** after a processor-only restart, 48 V and gains stay
  safe until the controller reads them. 48 V input is muted 1 s after switch
  (31 s maximum). Web changes are refused while LV1 controls the box; 48 V off
  stays allowed.
- **Network:** port B is a backup of port A with the same address until B loses
  link; DHCP asks for mask and router; link-local fallback, ping, HTTP page,
  event log; IPv4 only, no mDNS.
- **Known fault still open in ATSB 1.3.0:** a packet that arrives almost too
  late can give one loud output click. The fix is planned for 1.4.0. ATSB says
  not to use it on a large system until then.
- **96 kHz runtime evidence:** ATSB 1.2.0 ran one hour at 96 kHz as clock
  master without a counted error; first minutes showed clipping of unknown
  cause per the README.

## 2. What ATSB does for 96 kHz

- SoundGrid capabilities announce four rates in normal mode:
  `44100, 48000, 88200, 96000` (safe mode lists only the first two).
  `sg.c` `RATES[]` and `rate_ok()` gate `set_master`, `announce_master`, and
  beacon rate changes.
- Clock rate is set only by clock commands, never by `stream.set_config`.
  Pending dates and switch dates are rescaled when rate changes; stale clock
  frames around a change are ignored; handover lead is scaled from 48 kHz
  samples by `rate / 48000`.
- Master beacons and sync use the same sample counter at the new rate; the
  clock loop converts beacon time and handover dates to local samples.
- Gateware audio block (`rtl/audio/audio.v`) supports double speed and a rate
  switch: converter frame half length at 88.2/96 kHz, fade on switch, and
  hardware-timestamped beacons/time replies.
- ATSB's SD16 documentation records 96 kHz hardware/software checks in
  `boxes/behringer-sd16/soundgrid/docs/validation.md` and user guide.

## 3. Gap to the S32 projects

### `s32flex` (SoundGrid FPGA + Rust MCU)

- Currently fixed to 48 kHz: CS2000 ratio is 16.0 from a fixed 3.072 MHz NCO;
  `media_time` divides 49.152 MHz by 1024 (`div == 4799`, 10-bit phase);
  converter BCLK/MCLK = 12.288 MHz and FSYNC = 48 kHz; audio engine uses all
  64 x 16-cycle phases per sample.
- SoundGrid control plane has no rate list/capability handling for
  44.1/88.2/96 kHz in the inspected S32 core files; scheduler takes a rate
  argument but the clock/hardware path is fixed.
- To add 96 kHz safely it needs, at minimum:
  1. rate-aware clock source (CS2000 ratio or fractional NCO, or accepted
     49.152 MHz as 512 x Fs at 96 kHz) and sample tick divider;
  2. converter TDM framing compatible with 96 kHz (BCLK/MCLK 256 x Fs,
     FSYNC 96 kHz, seating check);
  3. audio engine that processes 32 inputs and 16 outputs within the 512
     PLL_OUT cycles of a 96 kHz sample (current schedule uses 1024);
  4. fade and settle around rate/role changes;
  5. SoundGrid caps/clock handshake announcing 96 kHz only after the above
     works. Announcing 96 kHz with fixed 48 kHz hardware would make LV1 send
     the wrong sample rate and is unsafe.

### The S32 AoIP port (new gateware/firmware)

- Gateware and converters already support double speed: 96 kHz fits the
  16 MHz c16 sample budget (112 of 166 cycles), and CS2000/clock code has
  double-speed and 96 kHz support. It currently speaks Dante/AoIP UDP, not
  SoundGrid.
- SoundGrid uses EtherType `0x8908`, its own header/stream format (32-bit
  float samples), clock/beacon protocol, and config-switch tables. Implementing
  it needs a separate SoundGrid receive/transmit path and the ATSB `sg.c`
  control plane on the GD32 (or a SoundGrid mode beside Dante), plus the
  stability items in section 1. The existing AoIP receiver cannot accept
  SoundGrid frames.

## 4. Recommended order

1. Keep the flashed Dante image for AoIP work; fix the Dante receive path
   first (see [bring-up.md](bring-up.md) section 3.8).
2. For SoundGrid 96 kHz, start from the ATSB SD16 SoundGrid RTL/control-plane
   design (known 96 kHz behavior) and port to the S32 hardware. Do not simply
   advertise 96 kHz in `s32flex` while its clock and audio schedule remain
   48 kHz.
3. Bring stability items in this order: checksum-before-store and gap fade;
   settle/pop-free rate and role change; 512-aligned config switch and master
   handover mute state; hardware beacon timestamps; 48 V/preamp safe restore;
   then port B backup and status counters.
4. Add host tests for rate changes and config switching; only then flash with
   fresh explicit approval for the exact image hash.

## 5. Implementation status in `s32flex` (2026-12-25)

Implemented in the local `s32flex` tree:

- MCU (`s32-core`): `REG_RATE` bit 0 selects double rate. The S32 identity
  advertises only 48 and 96 kHz. The clock servo scales its sample period
  (1024 or 512 ticks), and a rate change mutes outputs, restarts the unmute
  delay, switches the FPGA rate, and reloads the hardware sample time.
- FPGA clock (`media_time`): keeps PLL_OUT at 49.152 MHz. In double mode the
  sample counter wraps at 512 periods and the 100 ms beat divides by 9600.
- FPGA audio: input TDM capture supports 2-cycle BCLK at 96 kHz. The engine
  uses two staggered 16-cycle lanes so all 60 logical channels fit in 512
  cycles. The 48 kHz single-lane path is unchanged.
- FPGA converters: at 96 kHz BCLK is 24.576 MHz, MCLK stays 12.288 MHz, and
  FSYNC is 96 kHz with 50% duty. The DAC output path uses 2-cycle bit slots.
- AES3 timing switches to the 96 kHz bit cell. ADAT is held low in double mode.

Verification in simulation:

- `fpga/run.py sim`: 10 integrated tests pass, including 48 kHz regression and
  a 96 kHz test of clocks, sample counter, loopback audio, input/output
  meters, DAC capture, and RX packet acceptance.
- `fpga/run.py synth`: passes timing at 49.152/50/100 MHz; bitstream generated.
- `cargo test -p s32-core --offline`: 9 tests pass, including 96 kHz servo,
  identity caps, and master-announce rate switch.
- `cargo build -p s32-fw --target thumbv7m-none-eabi --release`: builds.

Still open:

- Hardware test of 96 kHz audio, converters, and SoundGrid master/slave
  clock lock on the S32.
- 44.1 kHz and 88.2 kHz support (NCO/CS2000 clock path).
- ADAT S/MUX2 at 96 kHz.
- AES3 channel-status sample-rate bits for 96 kHz.
- Packing and flashing new images needs fresh explicit approval of the exact
  image hashes.
