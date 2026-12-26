# DL32 (old revision, Spartan-3A) – preamp gain and 48 V through the stock MCU

Copyright (c) 2026 Julian Ruppel. Written by him about his own SoundGrid port, and here with his permission. The words are his; nobody of
this project has checked them on a DL32 yet.

Notes from a working SoundGrid port of the **Midas DL32, old revision** (Xilinx XC3S1400A-FT256,
USB bootloader `26A0:0006`). This runs on real hardware: 32 in / 16 out, gain and 48 V controlled from
LV1, A/B front ports. Only the FPGA image is replaced. **The stock MCU application 3.1 and the bootloader
are never written.**

The key idea: **the FPGA does not drive the preamps at all.** The stock MCU already knows the preamp
chain, its length, which bit is which input, the 48 V timing and the converter set-up. Our FPGA
pretends to be the stock FPGA towards the MCU and hands it gain / 48 V in the same form the MCU gets
them from AES50. So there is no guessing about pins, chain length or which bit belongs to which input.

Addresses in `0x0800xxxx` are code addresses in the stock MCU application 3.1 (from the Midas updater
`Midas_DL32_Firmware_3.1-20250714.exe`, `_mcubin`, flash blocks 4..9).

Source of each statement:
- **H**: seen on hardware.
- **M**: seen in a co-simulation that runs the real stock MCU binary (unicorn) against our FPGA model.
- **R**: read from the disassembly.

---

## 1. MCU ↔ FPGA bus

This is the frame of the stock `fpga_write` 0x08002c28 / `fpga_read` 0x08002c9c (R, M). It is the same
33-bit frame protocol as normanalie's SD8 `mcu_bus.v`.

| MCU pin | FPGA ball | Signal |
|---|---|---|
| PC0 | R5 | /CS (low = frame) |
| PA7 | P10 | MOSI |
| PA5 | R14 | SCK |
| – | T14 | MISO |

- A frame is 33 bits, MSB first, taken on the **rising** edge of SCK.
- **Bit 0 of a frame:** 1 = address frame, 0 = data frame. **Address bit 31** = read.
- **Read:** the MCU samples MISO after rising edges 2..33 of the data frame, so put bit 31−k out on the falling
  edge after rising edge k+1.
- We sample the bus with the 50 MHz clock, as the stock design does with CLK50 input flip-flops.

## 2. Registers the MCU needs

Everything not listed reads 0 and ignores writes.

| Addr | Dir | What the stock MCU does with it |
|---|---|---|
| `0x10` | R | **Version.** Must read **`0x80010002`**, otherwise "Wrong FPGA version" (check at 0x08003dd6). The SD8 uses 0x80020000; the DL32 MCU wants 0x80010002. |
| `0x0F` | R | **Status**, polled every 100 ms (0x08003f72 → 0x08002dd0). See below. |
| `0x0E` | W | reg14 (stock shadow 0x200000d0): AES50 run/resets [31:29], converter/preamp enables [28:27], audio enable [25], unmuted [18], daisy [17], 44.1 kHz [16], clock [1:0]. Can be absorbed or watched. |
| `0x0B` | W | peripheral SPI select. **2 = CS2000.** While 2, the FPGA passes the MCU's SPI lines to the CS2000 (balls P9 nCS, T10 CCLK, T7 CDATA). Otherwise they stay at idle level. |
| `0x20098` | R | AES50 status, polled every 250 ms (0x08003ec2). **Bit 10 → "48 kHz"** (mode 2), any other non-zero value → 44.1 kHz (mode 3). The MCU needs 8 equal readings, then `clock_mode` rewrites the CS2000 and reg14. Start-up mode is 2. |
| `0x20090`, `0x30090` | W | rate words to the AES50 cores (0x461 = 48 k, 0x061 = 44.1). Just absorb. |
| `0x42000+i` | R | **mailbox word i (i = 0..14)**, aux port index 0, buffer 0 |
| `0x43002` | R/W | read bit0 = buffer 0 full; **write 1 = consumed** (the stock MCU writes a bit mask) |
| `0x41000`/`0x41003` | R | port-A aux TX busy: return 0. TX writes 0x40000..0x401FF and 0x41001.. can be absorbed. |
| `0x52000..`, `0x53002` | R | index-1 mailbox (port B): **return 0**, see section 3 |

### Status register 0x0F (R, M, H)

| Bit | Meaning | MCU reaction |
|---|---|---|
| 31 | run | 0 → LEDs off and mute |
| 0 | fault | 1 → mute; on 1→0 the MCU re-runs converter init (`port_init`) after 800 ms and unmutes after 900 ms |
| 2 | front port **B** no link | 1 → aux of index 0 is **not polled**, and reg14 bit 29 is pulsed every 8 s |
| 3 | front port **A** no link | 1 → aux of index 1 not polled, reg14 bit 30 pulsed every 8 s |
| 3:0 | – | also index the front LED table 0x080048ec, see section 5 |

- **Bit 2 must be 0** for gain / 48 V to work, because the MCU reads the mailbox only then (M, H).
- Stock idle value with nothing connected: 0x8000000F.

## 3. Gain / 48 V path (H, M)

1. The FPGA side (our soft CPU) writes a **type-1 aux message** into mailbox words 0..14 at `0x42000+i` and sets
   "full", so `0x43002` bit0 reads 1.
2. The MCU, on its port-A turn (about every 40 ms), reads `0x43002`, reads `0x42000..0x4200E` and writes 1 to
   `0x43002`.
3. `port_rx` checks the message and **drops it silently** if any check fails:
   - type ≤ 0x12
   - length byte = table[type] = **15** (table at 0x08004b58)
   - checksum, see below
4. **Type-1 handler 0x0800395c, port index 0 only:**
   - payload bytes 0..31 = inputs 1..32: `gain = b & 0x7F`, clipped to **19 (0x13)**; **bit 7 = 48 V**
   - payload bytes 32..47 are forwarded to the next box only if one is chained on port B
5. **Preamp task** (every 50 ms, 0x08004106):
   - gain and 48 V **off** take effect at once;
   - **48 V on: at most one input per 100 ms** (the MCU staggers by itself, flag 0x200009f0);
   - then `preamp_write` 0x080034bc bit-bangs both 18-byte chains: PB13/PB15, /CS PB0 = inputs 1–16,
     /CS PC5 = inputs 17–32.

**Important: use mailbox index 0 (`0x42000`) for both front ports.** The MCU polls the index-1 mailbox
(`0x52000`, port B) too, but a type-1 message from there is only forwarded to port 0 TX (0x080039ba) and
**never applied**. So if SoundGrid runs on port B (failover), the preamp message still goes through
`0x42000`, and status bit 2 must still be 0.

### Message format (15 words, little endian)

```
w0      = type (1) | length (15) << 8 | checksum << 16
w1      = 4-character chain name (bytes < 0x20 are shown as ' '); we use "LV1 "
w2..w14 = payload bytes: byte ch = gain step (0..19) | 0x80 if 48 V on; ch 0..31 = inputs 1..32
          (bytes 32..47 = the next chained box, 0 for us)

fold(w)  = (w ^ (w >> 16)) & 0xFFFF
s        = fold(w1); for i in 2..14: s = (s - fold(wi)) & 0xFFFF
checksum = ~s & 0xFFFF
```

C version (ours):

```c
static uint32_t fold(uint32_t w) { return (w ^ (w >> 16)) & 0xFFFFu; }
void preamp_mbox_build(const uint8_t set[32], uint32_t chain_id, uint32_t out[15])
{
    for (int i = 2; i < 15; i++) out[i] = 0;
    for (int ch = 0; ch < 32; ch++) {
        uint32_t g = set[ch] & 0x7F; if (g > 19) g = 19;
        out[2 + ch / 4] |= (g | (set[ch] & 0x80)) << (8 * (ch % 4));
    }
    out[1] = chain_id;
    uint32_t s = fold(chain_id);
    for (int i = 2; i < 15; i++) s = (s - fold(out[i])) & 0xFFFF;
    out[0] = 1 | 15u << 8 | ((~s) & 0xFFFF) << 16;
}
```

### Gain steps

Step 0..19 = **−2.5 dB … +45 dB in 2.5 dB steps** (step 1 = 0 dB). This is the mapping our LV1 panel uses,
and it matches on hardware (H).

### Measured timing (M, emulator)

- 48 V on for inputs 1, 6, 18, 32 in one message: they came on after 51 / 151 / 251 / 351 ms.
- 48 V off: 51 ms.
- A gain of 25 is applied as 19.

### No feedback

- The MCU has no register with the applied preamp state and sends none on aux. It sends only names and
  block types.
- Keep your own copy, clipped to 19.
- **After power-on the MCU starts with gain step 0 and 48 V off** on all inputs (memset 0x08003d64). The host
  must push its settings again.

### Practical points

- **Post only when the mailbox is free** (`0x43002` bit0 = 0). Merge changes made while a message is waiting
  into the next one, last state wins.
- **Do not set 48 V on many inputs yourself step by step.** Just send the full target. The MCU does the
  1-input-per-100-ms stagger.

## 4. Things the FPGA still has to do

The MCU drives the preamps and the converter SPI itself: PB13/PB15, /CS on PB0, PC5, PB12, PC4. So there
is no preamp latch in the FPGA. What is left for the FPGA:

- CS2000 SPI pass-through while reg `0x0B` = 2.
- Status bits: run, fault, link of the active port.
- The `0x20098` rate word.
- Absorbing the AES50 register writes.

## 5. Front port LEDs (M, H)

- The MCU shows table `0x080048ec[status & 15]` on PC9..PC6:
  - bit 0 = A green, bit 1 = A red, bit 2 = B green, bit 3 = B red;
  - red blinks: the mask alternates 15/5 every 100 ms.
- Status bit 3 belongs to front **A**, bit 2 to front **B**.
- Bit 2 must stay 0 for the mailbox, so the usable codes are (fault = 0):

| Link | Status [3:0] | LEDs |
|---|---|---|
| A and B | 0000 | A green, B green |
| A only | 1010 | A green, B off |
| B only | 1000 | A red (blinking), B green |
| none | 1100 | A red, B red (bit 2 = 1, the active port has no link) |

- Bit 1 has no other use in the MCU, so we use it for "A only".
- In RTL terms: bit3 = NOT(link A AND link B), bit2 = NOT link(active port), bit1 = link A AND NOT link B.

## 6. Flashing the old DL32

This is the s32flash `fpga --spartan` method, which we checked on hardware:

- Bootloader `26A0:0006`; the bootloader string must contain "FW".
- FPGA image = SPI `0x000000..` = blocks `0x1000..`.
- **At most 290 blocks** (593,920 bytes including the length word) are accepted. Our image is 593,372
  bytes, compressed by bitgen. One more MFWR frame missing means 291 blocks and it does not fit, so we re-run
  PAR with another cost table until it fits.
- The length word is capped at 510,716 (the FPGA ignores it). Block 0 is sent first, then the rest in
  descending ghost depth: 291 transfers.
- The MCU blocks (4..9) and the bootloader are never touched. Restoring stock = the Midas updater 3.1, which
  writes the FPGA **and** the MCU.
