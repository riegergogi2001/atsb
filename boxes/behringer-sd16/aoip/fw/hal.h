/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Access to the hardware of the SoC (rtl/soc.v), in place of ../base/sd16/fw/hal.h (shadow.h). Keep this file in agreement with
 * docs/interfaces.md, which has the reasons. What the sd16 target has too is at the same address and means the same.
 * W: write, R: read. */
/* Moving it to another FPGA or processor: this is the whole border between program and gateware, 32 bits a register, no interrupts. Only main.c, web_state.c, rx_flow.c, txflow.c, info.c and
 * outputs.c of the sd16 target go through it. With a processor outside of the FPGA put a bus transfer behind REG(), RX_FRAME and TX_FRAME, or better read and write whole
 * frames in one transfer in main.c. No access has to be quick: every time stamp is taken by the gateware. But one place counts accesses in place of a
 * clock: behind_a_packet() in rx_flow.c. A box whose reads take another time defines hal_us(), a count of microseconds, and it uses that (the S32). docs/porting.md has the list of what the network needs. */
#ifndef HAL_H
#define HAL_H
#include "box.h"
#include <stdint.h>

/* The registers lie in the last 2 KB of the addresses: an access is one instruction, with x0 as its base (rtl/soc.v). */
#ifndef REG                       /* a box with the registers behind a bus has said before what an offset is there, and how it is read and written (boxes/behringer-s32, hal.h) */
#define REG(off)      (*(volatile uint32_t *)(0xFFFFF800u + (off)))
#endif
#define R_CONSOLE     REG(0x00)   /* W: one character to the console (read back over JTAG) */
#define R_MS          REG(0x04)   /* R: milliseconds since the reset */
#define R_ST          REG(0x08)   /* R: sample counter. W: sample rate in Hz: 44100, 48000 (after the configuration), 88200 or
                                     96000. The counter goes on from where it is. Only as docs/interfaces.md says: rate.h */
#define R_STATUS      REG(0x0C)   /* R: bit 0 link of port A, bit 1 link of port B, bit 8 transmission in progress, bit 9 frame received,
                                     18:16 and 21:19 speed of ports A and B */
#define R_RX          REG(0x10)   /* R: bit 31 frame available, bits 10:0 length; W: next frame */
#define R_RX_TS       REG(0x14)   /* R: sample counter when the first byte of this frame came */
#define R_TX          REG(0x18)   /* W: length, starts the transmission; R: bit 0 transmission in progress */
#define R_MAC_LO      REG(0x1C)   /* bytes 0 to 3 of our address (byte 0 = first on the wire) */
#define R_MAC_HI      REG(0x20)   /* bytes 4 and 5 */
#define R_DBG(n)      REG(0x24 + 4 * (n))  /* W: 4 state words read back over JTAG */
#define R_RX_CYC      REG(0x24)   /* R: with R_RX_TS: cycles of 16 MHz since that sample began, up to 363 at 44.1 kHz */
#define R_TX_TS       REG(0x28)   /* R: sample counter when the last frame of the processor began to leave */
#define R_TX_CYC      REG(0x2C)   /* R: with R_TX_TS, the same */
#define R_COUNTERS    REG(0x34)   /* R: frames lost (high 16 bits), frames received (low 16 bits) */
#define R_MCU_CTRL    REG(0x38)   /* R: last word written by the MCU into its register 0x0E */
#define R_RATE        REG(0x3C)   /* R: current sample rate */
#define R_TRIM        REG(0x40)   /* W/R: fine adjustment of the sample rate, in 1/16384 Hz, signed (24 bits) */
#define R_CLKCTL      REG(0x44)   /* W/R: bit 0 word clock to the PLL, bit 2 converters in double speed. Bit 1 is of the sd16 target only */
#define R_PLL         REG(0x48)   /* R: bits 17:0 rate recovered by the PLL (Hz), 25:18 edge difference, 31:26 number of the measurement */
#define R_MB_CTL      REG(0x50)   /* W: bit 0 = auxiliary mailbox of the MCU full; R: acknowledgements [31:16], full [0] */
#define R_ADDA        REG(0x54)   /* R: 15:0 frames received from the converters; 23:16 cell in which the DAC samples arrive. W: seats the
                                     converter frame (outputs.c) */
#define R_MCU_RUN     REG(0x58)   /* W/R: bit 0 = "normal operation" reported to the MCU (if the ADDA clock runs) */
#define R_MCU_CTRL_N  REG(0x5C)   /* R: writes of register 0x0E by the MCU since the configuration (16 bits) */
#define R_LED         REG(0x60)   /* W/R: bits 3:0 of register 0x0F read by the MCU: 3 B without a link, 2 A without a link,
                                     1 B faulty, 0 A faulty (the gateware forces 2 on a real loss of link, never 3) */
#define R_DNA_LO      REG(0x64)   /* R: bits 31:0 of the Device DNA */
#define R_DNA_HI      REG(0x68)   /* R: bit 31 read finished, bits 24:0 = bits 56:32 of the Device DNA */
#define R_PRE         REG(0x70)   /* W: PRE_KEY lets gains and 48 V reach the preamps, until the processor starts again;
                                     R: bit 0 key given, bit 1 preamps driven */
#define R_RXPHASE     REG(0x74)   /* W/R: bits 1:0, instant when the RMII inputs are taken (rxphase.c) */
#define R_RXCHECK     REG(0x78)   /* R: counters that wrap: 15:0 frames with a right CRC, any address; 23:16 frames with a wrong one;
                                     31:24 frame starts. From another clock: steady() */
#define R_ADCLINK     REG(0x7C)   /* R: 15:0 converter frames misread, wraps; 17:16 as written. W: bits 1:0, capture instant */
#define PRE_KEY       0x50524531u
#define MB_WORD(i)    (*(volatile uint32_t *)(0x80030000u + 4 * (i)))   /* auxiliary mailbox, 16 words */

/* Audio block, AUD(n). Written through aud_write() and read through aud_read() by the modules that are tested on the computer. */
#define AUD(n)        REG(0x80 + 4 * (n))
enum {
    AUD_CTL = 0,                         /* W: AUD_RECEIVE | AUD_SEND. R: audio packets received and kept [31:16], sent [15:0] */
    AUD_OFF = 1,                         /* W: network sample number minus R_ST. R: packets damaged */
    AUD_LATENCY = 2,                     /* W: the outputs play that many samples behind the network, 24 to 240. R: 15:0 gaps heard, 31:16 packets of both ports that came
                                            too early: their last samples were more than 255 ahead of the outputs, and dropped */
    AUD_SEC_POS = 3,                     /* W: network sample number at the start of a second. R: 15:0 packets late or of another time,
                                            23:16 least time to spare since the last read, in samples, 255: none came */
    AUD_SEC = 4,                         /* W: number of that second; takes effect together with AUD_SEC_POS. R: AUD_LOOK_* of the flow
                                            chosen with AUD_LOOK */
    AUD_LOOK = 5,                        /* W: receive flow to look at, 0 to 7. R: samples in its last packet, all slots together, 512 at most */
    AUD_OUTPUT = 6,                      /* W: aud_output() */
    AUD_RX_FLOW = 7,                     /* W: aud_rx_flow() */
    AUD_TX_FLOW = 8,                     /* W: aud_tx_flow() */
    AUD_TX_SLOT = 9,                     /* W: aud_tx_slot() */
    AUD_TX_HEAD = 10,                    /* W: aud_tx_head() */
    AUD_LEVEL = 27,                      /* W: digital level {channel[20:16], gain[15:0]}, 8192 is 0 dB, as in the sd16 target: 0 to 15 inputs,
                                            16 to 27 outputs 1 to 12 */
    AUD_AES_RATE = 28,                   /* W: {double, 48 kHz family}, what the digital outputs say about their rate: 0 44.1, 1 48 (after
                                            the configuration), 2 88.2, 3 96 kHz */
    /* R: AUD(8) to AUD(31), peaks since the last read: 16 to 23 inputs 1 to 8, 8 to 15 inputs 9 to 16, 24 to 31 outputs 1 to 8, as in the sd16 target. */
    AUD_PEAK_SEL = 29                    /* W: bit 0: reads of AUD(24) to AUD(27) give the peaks of outputs 9 to 12, not of 1 to 4 */
};
#define AUD_RECEIVE   1u                 /* the outputs play; at 0 they fade to silence at once */
#define AUD_SEND      2u                 /* the transmit flows send */
#define AUD_LOOK_PORT(v)  ((v) >> 16)    /* UDP port that the last packet of the flow came from */
#define AUD_LOOK_COUNT(v) ((v) & 0xffff) /* its packets, wraps */

/* Output `out` (0 to 11) plays slot `slot` (0 to 7) of receive flow `flow`; `on` = 0: nothing. */
static inline uint32_t aud_output(unsigned out, unsigned on, unsigned flow, unsigned slot) { return out << 8 | on << 7 | flow << 4 | slot; }
/* Receive flow `flow` has `slots` channels in a packet, 1 to 8; 0: off. `group` = 0: unicast to PORT_RX_MEDIA + flow; else the multicast
 * group 239.255.x.y (IPV4() in device.h), port PORT_MEDIA_GROUP. */
static inline uint32_t aud_rx_flow(unsigned flow, unsigned slots, uint32_t group)
{
    return flow << 24 | (group ? 1u << 20 : 0) | slots << 16 | (group >> 8 & 0xff00) | group >> 24;
}
/* Transmit flow `flow` sends `slots` channels, 1 to 8, in packets of 8 or 16 samples; `slots` = 0: off. Written last. */
static inline uint32_t aud_tx_flow(unsigned flow, unsigned slots, unsigned samples) { return flow << 8 | (samples == 16 ? 1u << 4 : 0) | slots; }
/* Slot `slot` of it carries input `input` (1 to 16, or 32), 0: silence. The bit that says that there is one lies above the number: with 32 inputs beyond the slot and the flow. */
static inline uint32_t aud_tx_slot(unsigned flow, unsigned slot, unsigned input) { return flow << 8 | slot << 5 | (input ? (BOX_INPUTS > 16 ? 1u << 11 : 16) | (input - 1) : 0); }
/* Byte `at` (0 to 42) of its packets: Ethernet, IPv4 and UDP header, then 0x02. */
static inline uint32_t aud_tx_head(unsigned flow, unsigned at, unsigned byte) { return flow << 14 | at << 8 | byte; }
#define AUD_HEAD_LEN  43

/* Two networks: docs/redundancy.md. */
#define R_PORT        REG(0x4C)   /* W/R: bit 0 PORT_B, bit 1 PORT_MDNS_B. R: 15:8 frames with an address of ours as sender that came in at the other port, wraps: steady() */
#define PORT_B        1u          /* R_RX, R_RX_TS, R_RX_CYC, RX_FRAME, R_COUNTERS, R_RXPHASE and R_RXCHECK are those of port B; in force for the next access */
#define PORT_MDNS_B   2u          /* port B takes discovery (224.0.0.251) for the processor too */
#define ST_RX_A       0x200u      /* R_STATUS: a frame waits in the queue of port A, */
#define ST_RX_B       0x400u      /* of port B, whatever R_PORT says */
#define TX_ON_B       0x10000u    /* R_TX, beside the length: the frame leaves through port B */
#define MAC_B_XOR     0x03        /* our address on port B: byte 2 of R_MAC_LO's with these bits changed, 0x3d becomes 0x3e. The gateware does the same */

#define AUD_SEND_B    4u          /* AUD_CTL: audio leaves on port B too; at 0 that line is silent. May change at any time, in force from the next packet on */
#define AUD_RX_FLOW_B 11          /* W: aud_rx_flow() for port B; there bit 21 = the second byte of the group is 254, not 255 */
#define AUD_RX_254    (1u << 21)
#define AUD_TX_HEAD_B 12          /* W: aud_tx_head(): the bytes of the packets on port B that differ: `at` 0 to 5, 24 to 33, 36, 37. Others are ignored */
#define AUD_TX_B      0x20u       /* beside aud_tx_flow(): the flow leaves on port B too, */
#define AUD_TX_NOT_A  0x40u       /* and not on port A */
#define AUD_LOOK_B    8u          /* beside the flow in AUD_LOOK: AUD(4) and AUD(5) speak of port B */
#define AUD_LOOK_DELAY 16u        /* beside the flow in AUD_LOOK, only by info.c: AUD(4) gives its packets since the last such write, of whichever network brought them first: 23:16 largest delay
                                     from the first sample to the end of the packet in samples, 0 none came, 15:0 how many came too late */
/* Read:  AUD(0) 31:16 packets kept from port A.  AUD(1) 15:0 damaged on A, 31:16 on B.  AUD(3) 15:0 late on A, 23:16 least time to spare on A, 31:24 on B.
 *        AUD(6) IPv4 address, as it lies in the frame, of the sender of the last packet of the chosen flow kept from B.
 *        AUD(7) 15:0 kept from B, 31:16 late on B. */
#define AUD_FROM_B    6
#define AUD_COUNT_B   7

/* Provided by main.c on the unit, by tests/platform.c on the computer. */
void aud_write(unsigned n, uint32_t v);
uint32_t aud_read(unsigned n);

/* The web page beside the program (rtl/cpu/prog_rom.v): half a byte in bits 31:28 of each word, the lower half first. */
#define PAGE_NIBBLES  ((const volatile uint32_t *)0x80040000u)
#define RX_FRAME      ((const volatile uint32_t *)0x80010000u)        /* 1,514 bytes at most, without the FCS */
/* The frame to send: the last KB of the RAM (link.ld leaves it free), which the transmitter reads where it lies (rtl/soc.v). The gateware
 * drops what is written there while a frame leaves, R_TX & 1, and never sends anything from outside of it. */
#define TX_FRAME      ((volatile uint32_t *)0x00011C00u)
#define TX_FRAME_MAX  1024               /* bytes: the longest frame that can leave, without the FCS */

/* Corrections from the instants that the gateware takes to the first bit after the start delimiter at the pins of the PHY, 1/65536
 * sample at 48 kHz (3146 are 1 us; they are times, so they grow with the rate). Simulated at the pins of the FPGA (sim/test_top.py),
 * 40 ns either way are left; the PHY itself delays a frame by some 100 ns more in each direction, which nobody has measured here. */
#define POS_RX_LATE   340                /* a received frame is noted that much too late */
#define POS_TX_EARLY  1800               /* a sent one that much too early */

/* Local position (clock.h) of a sample counter and the cycles since. `factor`: what one cycle is at the rate in use, in 1/65536 sample
 * x 256: 50332 at 48 kHz, where a sample has 333.33 cycles. */
static inline uint64_t hal_pos(uint32_t st, uint32_t cycles, uint32_t factor)
{
    uint32_t part = cycles * factor >> 8;
    return (uint64_t)st << 16 | (part > 65535 ? 65535 : part);
}

/* A register that another clock changes: read until two reads agree. */
static inline uint32_t steady(volatile uint32_t *r)
{
    uint32_t a, b = *r;
    do { a = b; b = *r; } while (a != b);
    return a;
}

/* The registers for the files that such a box compiles too. */
#ifndef hal_read
#define hal_read(r)      (r)
#define hal_write(r, v)  ((r) = (v))
#define hal_steady(r)    steady(&(r))
#define hal_ms()         R_MS
#define hal_frame()      ((const uint8_t *)(uintptr_t)RX_FRAME)        /* the received frame, read where it lies until R_RX is written */
#define hal_fetch(len)   ((void)0)       /* `len` bytes of it are wanted now: for a box that has to copy them */
#endif

#endif
