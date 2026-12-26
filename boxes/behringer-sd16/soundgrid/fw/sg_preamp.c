/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* 48 V of the inputs, the message that carries it and the gain relays (sg_gain.c) to the original controller, the
 * IONIC 16 gateways that LV1 sends them through, and the meters. */
#include "sg_preamp.h"
#include "sg_gain.h"
#include "box.h"
#include "identity.h"
#include "util.h"

static uint16_t pre_phantom;                              /* the RAM starts at zero: 48 V off */
static uint16_t msg_48, read_48;                          /* 48 V in the last message, and in the one before, which has been read */
static uint8_t host_gain[SG_NPRE];                        /* see sg_host_gain() */
static uint16_t host_48, host_said48;                     /* 48 V as the host last sent it; channels it has sent one for */
static uint8_t out_low;                                   /* outputs at +18 dBu */

void sg_preamp_set(unsigned ch, unsigned step, int phantom)
{
    if (ch >= BOX_INPUTS) return;
    sg_gain_want(ch, SG_GAIN_OF_STEP(step > 19 ? 19 : step));
    sg_phantom_set(ch, phantom);
}

void sg_phantom_set(unsigned ch, int on)
{
    if (on) pre_phantom |= (uint16_t)(1u << ch); else pre_phantom &= (uint16_t)~(1u << ch);
    sg_preamp_changed();
}

unsigned sg_phantom(void) { return pre_phantom; }

unsigned sg_phantom_waits(void) { return sg_preamp_taken() ? 0 : (pre_phantom ^ msg_48) | (msg_48 ^ read_48); }

int sg_host_gain(unsigned ch) { return host_gain[ch] - 4; }
int sg_host_phantom(unsigned ch) { return host_said48 >> ch & 1 ? host_48 >> ch & 1 : -1; }

void sg_out_full(unsigned out, int high)
{
    if (high) out_low &= (uint8_t)~(1u << out); else out_low |= (uint8_t)(1u << out);
    sg_level(SG_NPRE + out, high ? SG_LEVEL_0DB : SG_LEVEL_0DB / 2);
}
unsigned sg_out_low(void) { return out_low; }

/* AES50 auxiliary message of type 1, as the MCU application 3.1 expects it on port A: word 0 = type 1, length 15,
 * check; word 1 = identifier (without a leading 'A' or 'G', which change a state of the MCU); words 2 to 14 = one byte
 * per channel, channel 1 in the least significant byte, bits 6:0 gain step, bit 7 48 V. The MCU replaces its whole
 * state at each message: all channels are always sent, and zeros for those that the box does not have. */
void sg_preamp_msg(uint32_t w[15])
{
    _Alignas(4) uint8_t v[52];
    read_48 = msg_48; msg_48 = pre_phantom;
    memset(v, 0, sizeof v);
    for (unsigned i = 0; i < BOX_INPUTS; i++) v[i] = (uint8_t)(sg_gain_relay(i) | (pre_phantom >> i & 1) << 7);
    w[1] = 0x57534720u;                                   /* "WSG " */
    uint32_t c = (w[1] ^ w[1] >> 16) & 0xffff;
    for (unsigned i = 0; i < 13; i++) {
        w[2 + i] = word(v + 4 * i);
        c = (c - (w[2 + i] ^ w[2 + i] >> 16)) & 0xffff;
    }
    w[0] = 1u | 15u << 8 | (~c & 0xffffu) << 16;
}

/* Meters: 16 bytes at zero, then one u32 per channel (absolute 24-bit peak since the previous read), announced inputs
 * from index 0; outputs at index `first_out` + the announced output of each DAC. */
void sg_meters(const sg_t *s, uint8_t *d, unsigned first_out)
{
    memset(d, 0, METER_LEN);
    for (unsigned i = 0; i < sg_id(s)->inputs && i < SG_NPRE; i++) put_word(d + 16 + 4 * i, sg_meter(i));
    for (unsigned i = 0; i < SG_NOUT; i++) put_word(d + 16 + 4 * (first_out + sg_id(s)->dac_out[i]), sg_meter(SG_NPRE + i));
}

/* The +18 / +24 dBu of the panel, all outputs in one command. The digital outputs have no dBu: whatever the panel says, they stay at
 * 0 dB, bit for bit what the console sends. */
static void output_levels(const sg_t *s, const uint8_t *d)
{
    for (unsigned i = 0; i < SG_NXLR; i++) sg_out_full(i, d[3 + 2 * sg_id(s)->dac_out[i]]);
}

/* Checksum of a controller frame: 8-bit sum of its command and data bytes. */
static uint8_t frame_sum(const uint8_t *d)
{
    unsigned sum = 0;
    for (unsigned i = 1; i < IONIC_FRAME - 1; i += 2) sum += d[i];
    return (uint8_t)sum;
}

/* Controller frame of the IONIC (identity.h), answered in place: `d` holds the request. Gain, 48 V and output levels
 * are applied only from a frame whose checksum is right and whose channel exists. */
void sg_tunnel_ionic(const sg_t *s, uint8_t *d)
{
    unsigned cmd = d[1], ch = d[3], v = d[5];
    if (d[0] != 0x03 || frame_sum(d) != d[IONIC_FRAME - 1]) return;
    if (cmd == IONIC_CMD_INFO || cmd == IONIC_CMD_TEMP) {
        if (cmd == IONIC_CMD_INFO) {
            d[3] = 1; d[11] = 1; d[13] = 1; d[15] = 1; d[17] = 1;    /* hardware 1; firmware 1.1, protocols 1 and 1 */
        } else {
            /* No sensor: the field shows the length of the preamp chain (14.4 = 144 bits, 7.2 on an SD8), the only way to read
             * it without opening the unit. Power supply: the mains one, which is the only one there is. */
            d[3] = (uint8_t)sg_chain_len(); d[7] = IONIC_PSU_INT;
        }
        d[IONIC_FRAME - 1] = frame_sum(d);
        return;
    }
    if (cmd == IONIC_CMD_LEVEL) { output_levels(s, d); return; }
    if (ch >= BOX_INPUTS) return;
    if (cmd == IONIC_CMD_GAIN) {                         /* sent by sg_gain_tick, relays and trim in order */
        if (2 * v > SG_GAIN_MAX) return;                 /* a byte that is no gain must not mean 60 dB */
        sg_gain_want(ch, 2 * v);
        host_gain[ch] = (uint8_t)(v + 1);
    }
    else if (cmd == IONIC_CMD_48V) {
        sg_phantom_set(ch, v == 1);
        host_said48 |= (uint16_t)(1u << ch);
        host_48 = (uint16_t)((host_48 & ~(1u << ch)) | (v == 1) << ch);
    }
}
