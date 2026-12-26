/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The JSON of the web page. See web_state.h. */
#include "web_state.h"
#include "event_watch.h"
#include "events.h"
#include "net.h"
#include "net_choice.h"
#include "net_dhcp.h"
#include "peaks.h"
#include "sg_gain.h"
#include "sg_status.h"
#include "util.h"

/* Words that a part is made of: those of sg_hw_status(), then ours. */
enum { W_SPARE = SG_STATUS_HW, W_PORTS, W_IP, W_MASK, W_ROUTER, WORDS };
struct view { uint32_t w[WORDS], ms, lease; };

/* At the last clear. `least`: 255 minus the least reserve since then, so that the RAM starts right. */
static struct { uint16_t damaged, gaps, cut, lost; uint8_t least; } ws;

static uint8_t *put_text(uint8_t *d, const char *s) { while (*s) *d++ = (uint8_t)*s++; return d; }

/* The fields: how many values and how many places for each, as characters from '0' on ('@' is 16), then the name. An empty one ends a
 * part. In the order of enum field. */
static const char ws_fields[] =
    "11safe\0" "11locked\0" "11lv1\0" "11clock\0" "15rate\0" "11identify\0" "\0" "15damaged\0" "15gaps\0" "14silence\0" "43reserve\0"
    "@2gain\0" "@1p48\0" "\0" "82ref\0" "@2lv1gain\0" "@2lv1p48\0" "\0"
    "@3in\0" "\0" "83out\0" "43aes\0" "\0"
    "63mac\0" "11ipset\0" "17lease\0" "15lost\0" "13worst\0" "\0" "43ip\0" "43mask\0" "43router\0" "21link\0" "21speed\0" "11port\0" "13changes\0" "13crc\0" "11switch\0" "11preamps\0" "11aes\0" "\0"
    "16pll\0" "23cell\0" "15adc\0" "11phase\0" "13phases\0" "15tx\0" "15rx\0" "25control\0" "\0";
enum field { SAFE, LOCKED, LV1, CLOCK, RATE, IDENTIFY, DAMAGED, GAPS, SILENCE, RESERVE,
             GAIN, P48, REF, LV1GAIN, LV1P48,
             IN, OUT, AES,
             MAC, IPSET, LEASE, LOST, WORST, ADDRESS, MASK, ROUTER, LINK, SPEED, PORT, CHANGES, CRC, SWITCH, PREAMPS, AES_ON,
             PLL, CELL, ADC, PHASE, PHASES, TX, RX, CONTROL, FIELDS };
/* From ADDRESS on a value is `bits` bits of a word, the next one the bits above them. */
static const struct { uint8_t word, shift, bits; } ws_bits[FIELDS - ADDRESS] = {
    { W_IP, 0, 8 }, { W_MASK, 0, 8 }, { W_ROUTER, 0, 8 }, { W_PORTS, 0, 1 }, { W_PORTS, 24, 3 }, { W_PORTS, 2, 1 }, { W_PORTS, 8, 8 },
    { W_PORTS, 16, 8 }, { W_PORTS, 30, 2 }, { HW_PRE, 0, 3 }, { W_PORTS, 3, 1 },
    { HW_PLL, 0, 18 }, { HW_CELL, 0, 8 }, { HW_ADC, 0, 16 }, { HW_PHASE, 0, 2 }, { HW_PHASE, 8, 8 }, { HW_PACKETS, 0, 16 }, { HW_PACKETS, 16, 16 },
    { HW_ETHERNET, 0, 16 } };

int web_locked(void)
{
    uint32_t hw[SG_STATUS_HW];
    sg_hw_status(hw);
    return hw[HW_PRE] & 2 ? 2 * (sg_hosted(net.dev) && !choice_setup()) : 1;
}

int web_gain(unsigned ch) { return (int)(sg_gain_asked(ch) >> 1) - 3; }

/* Value `i` of a field. */
static int ws_value(const struct view *v, unsigned field, unsigned i)
{
    const sg_t *s = net.dev;
    if (field >= ADDRESS) {
        field -= ADDRESS;
        unsigned bits = ws_bits[field].bits, at = ws_bits[field].shift;
        while (i--) at += bits;
        return (int)(v->w[ws_bits[field].word] >> at & ((1u << bits) - 1));
    }
    switch (field) {
    case SAFE: return s->mode == SG_SAFE;
    case LOCKED: return web_locked();
    case LV1: return sg_hosted(s);
    case CLOCK: return s->is_master ? 3 : sg_clock_state(s);
    case RATE: return (int)s->rate;
    case IDENTIFY: return sg_identifying(s, v->ms);
    case DAMAGED: return (uint16_t)(v->w[HW_DAMAGED] - ws.damaged);
    case GAPS: return (uint16_t)(v->w[HW_GAPS] - ws.gaps);
    case SILENCE: { unsigned cut = event_longest_cut(); return cut == ws.cut ? 0 : (int)cut; }
    case RESERVE: {
        uint8_t spare = (uint8_t)(v->w[W_SPARE] >> 8 * i), used = (uint8_t)~spare;
        if (used > ws.least) ws.least = used;
        return spare;
    }
    case GAIN: return web_gain(i);
    case P48: return v->w[HW_PRE] & 2 && sg_phantom() >> i & 1;
    case REF: return sg_out_low() >> i & 1 ? 18 : 24;
    case LV1GAIN: return sg_host_gain(i);
    case LV1P48: return sg_host_phantom(i);
    case AES: i += SG_NXLR;              /* fall through */
    case OUT: i += SG_NPRE;              /* fall through */
    case IN: return -(int)peaks_db(i, v->ms);
    case MAC: return s->mac[i];
    case IPSET: return choice_state();
    case LEASE: return v->lease > 9999999 ? 9999999 : (int)v->lease;
    case LOST: return (uint16_t)(event_lost_sum() - ws.lost);
    default: return 255 - ws.least;
    }
}

void web_clear(void)
{
    uint32_t hw[SG_STATUS_HW];
    sg_hw_status(hw);
    ws.damaged = (uint16_t)hw[HW_DAMAGED]; ws.gaps = (uint16_t)hw[HW_GAPS];
    ws.cut = (uint16_t)event_longest_cut(); ws.lost = (uint16_t)event_lost_sum(); ws.least = 0;
    events_clear();
}

APART unsigned web_state(unsigned part, uint8_t *d, uint32_t ms)
{
    struct view v;
    uint8_t *const begin = d;
    const char *p = ws_fields;
    unsigned field = 0, part_left = part;
    v.ms = ms;
    sg_hw_status(v.w);
    if (!part) {
        d = put_text(d, "{\"firmware\":\""); d = put_text(d, sg_id(net.dev)->build);
        d[-2] = (uint8_t)('0' + net.dev->mode);          /* as LV1 gets it (sg.c) */
        *d++ = '"';
    }
    if (part == 1) v.w[W_SPARE] = rx_spare();            /* once for each answer: a read begins a new least value */
    if (part >= WEB_STATE_PARTS) {
        v.w[W_PORTS] = port_status();
        v.w[W_IP] = net.ip; v.w[W_MASK] = net.ip && net.ip == net.fixed ? choice_mask() : 0xffff; v.w[W_ROUTER] = 0;     /* else 169.254.x.y */
        v.lease = dhcp_lease(&v.w[W_MASK], &v.w[W_ROUTER]);
    }
    for (; part_left; p++) if (!*p) {
        field++;
        if (!p[1]) { p++; part_left--; }
    }
    for (; *p; field++) {
        unsigned n = (unsigned)*p++ - '0', width = (unsigned)*p++ - '0';
        d = put_text(d, ",\""); d = put_text(d, p); d = put_text(d, n > 1 ? "\":[" : "\":");
        p += strlen(p) + 1;
        for (unsigned i = 0; i < n; i++) {
            if (i) *d++ = ',';
            web_number(d, ws_value(&v, field, i), width);
            d += width;
        }
        if (n > 1) *d++ = ']';
    }
    if (part == WEB_STATE_PARTS) *begin = '{';           /* in place of the first comma */
    if (field == MAC || field == FIELDS) *d++ = '}';
    return (unsigned)(d - begin);
}
