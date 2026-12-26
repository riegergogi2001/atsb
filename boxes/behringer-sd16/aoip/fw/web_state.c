/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The JSON of the web page. See web_state.h. Built like ../base/sd16/fw/web_state.c, whose place it takes: a table of the fields, and
 * most values cut out of the words that main.c has read from the hardware. */
#include "web_state.h"
#include "address.h"
#include "box.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "net.h"
#include "peaks.h"
#include "rx.h"
#include "sg_gain.h"
#include "side.h"
#include "txflow.h"
#include "util.h"
#include "version.h"

/* Characters of a source that are shown. Channel, @ and unit can have 63: what is more is cut here, never in what a
 * controller is told: more would not fit the parts that the details go out in (web_state.h). */
#define FROM_LEN WEB_FROM_LEN

/* Words that a part is made of: those of web_hw(), then ours. */
enum { W_AUDIO = WEB_HW, W_AUDIO_B, W_SPARE, W_IP_B, W_IP, W_MASK, W_ROUTER, WORDS };
struct view { uint32_t w[WORDS], ms; address_t address; };

/* At the last clear: damaged, gaps, late, early. `least`: 255 minus the least reserve since then, so that the RAM starts right. */
static struct { uint16_t count[4]; uint8_t least; } ws;

static uint8_t *put_text(uint8_t *d, const char *s) { while (*s) *d++ = (uint8_t)*s++; return d; }

/* A name from the network and what goes between or behind. Nothing in it can end the string. */
static unsigned put_name(uint8_t *d, unsigned n, const char *s)
{
    for (; *s && n < FROM_LEN; s++) d[n++] = (uint8_t)(*s < ' ' || *s > '~' || *s == '"' || *s == '\\' ? '?' : *s);
    return n;
}

/* The fields: how many values and how many places for each, as characters from '0' on ('<' is 12, '@' 16, 'P' 32), then the name. An empty one
 * ends a part. In the order of enum field. */
#ifdef BOX_MUTE_ALL
#define FIELD_MUTE_ALL "11muteall\0"
#else
#define FIELD_MUTE_ALL ""
#endif
static const char ws_fields[] =
    "11locked\0" "11clock\0" "15rate\0" "11preferred\0" "11address\0" "11identify\0" "15damaged\0" "15gaps\0" "17offset\0" "13behind\0" BOX_PER_OUTPUT "1state\0" "21nets\0" BOX_PER_OUTPUT "1ways\0" "\0"
    BOX_PER_INPUT "2gain\0" BOX_PER_INPUT "1p48\0" BOX_PER_ANALOGUE "2ref\0" "\0"
    BOX_PER_INPUT "3in\0" BOX_PER_ANALOGUE "3out\0" BOX_DIGITAL "3aes\0" FIELD_MUTE_ALL "\0"
    "63mac\0" "17lease\0" "13reserve\0" "13worst\0" "15lost\0" "15early\0" "63leader\0" "17drift\0" "17delay\0" "11latency\0" "11switch\0" "\0"
    "43ip\0" "43mask\0" "43router\0" "21link\0" "21speed\0" "11port\0" "13crc\0"
    "16pll\0" "23cell\0" "15adc\0" "11phase\0" "13phases\0" "15tx\0" "15rx\0" "25control\0"
    "43ipb\0" "13reserveb\0" "15lostb\0" "15rxb\0" "13crcb\0" "\0"
    "P3to\0" "81slots\0" "82size\0" "81ways\0" "\0";
enum field { LOCKED, CLOCK, RATE, PREFERRED, GIVEN, IDENTIFY, DAMAGED, GAPS, OFFSET, BEHIND, STATE, NETS, WAYS,
             GAIN, P48, REF,
             IN, OUT, AES,
#ifdef BOX_MUTE_ALL
             MUTE_ALL,
#endif
             MAC, LEASE, RESERVE, WORST, LOST, EARLY, LEADER, DRIFT, DELAY, LATENCY, SWITCH,
             ADDRESS, MASK, ROUTER, LINK, SPEED, PORT, CRC, PLL, CELL, ADC, PHASE, PHASES, TX, RX, CONTROL,
             IP_B, RESERVE_B, LOST_B, RX_B, CRC_B,
             TO, SLOTS, SIZE, FLOW_WAYS };
/* The digital outputs of a box without any are an empty list. Where there is none, one comparison is the shorter one. */
#define IS_LIST(n) (RX_CHANNELS > SG_NXLR ? (n) > 1 : (n) != 1)
/* From ADDRESS to CRC_B a value is `bits` bits of a word, the next one the bits above them. */
static const struct { uint8_t word, shift, bits; } ws_bits[TO - ADDRESS] = {
    { W_IP, 0, 8 }, { W_MASK, 0, 8 }, { W_ROUTER, 0, 8 }, { HW_PORTS, 0, 1 }, { HW_PORTS, 16, 3 }, { HW_PORTS, 2, 1 }, { HW_CHECK, 16, 8 },
    { HW_PLL, 0, 18 }, { HW_CELL, 0, 8 }, { HW_ADC, 0, 16 }, { HW_PHASE, 0, 2 }, { HW_PHASE, 8, 8 },
    { W_AUDIO, 0, 16 }, { W_AUDIO, 16, 16 }, { HW_CONTROL, 0, 16 },
    { W_IP_B, 0, 8 }, { W_SPARE, 24, 8 }, { W_AUDIO_B, 16, 16 }, { W_AUDIO_B, 0, 16 }, { HW_CHECK_B, 16, 8 } };

int web_locked(void)
{
    uint32_t hw[WEB_HW];
    web_hw(hw);
    return !(hw[HW_PRE] & 2);
}

int web_gain(unsigned ch) { return (int)(sg_gain_asked(ch) >> 1) - 3; }

/* The counters that web_clear() starts again: damaged, gaps, late, and early, which lies above the gaps. */
static unsigned ws_count(unsigned i) { return i == 3 ? aud_read(AUD_LATENCY) >> 16 : (uint16_t)aud_read(AUD_OFF + i); }

void web_clear(void)
{
    for (unsigned i = 0; i < 4; i++) ws.count[i] = (uint16_t)ws_count(i);
    ws.least = 0;
}

/* A position in ns, as much of it as 7 places can show. */
static int ws_ns(int32_t v)
{
    v = rate_diff(v);
    return v > 999999 ? 999999 : v < -999999 ? -999999 : v;
}

/* Value `i` of a field. */
ONE_COPY static int ws_value(const struct view *v, unsigned field, unsigned i)
{
    if (field >= ADDRESS && field < TO) {
        field -= ADDRESS;
        unsigned bits = ws_bits[field].bits, at = ws_bits[field].shift;
        while (i--) at += bits;
        return (int)(v->w[ws_bits[field].word] >> at & ((1u << bits) - 1));
    }
    switch (field) {
    case LOCKED: return !(v->w[HW_PRE] & 2);
    case CLOCK: return clk.role == CLOCK_LEADER ? 3 : clk.role == CLOCK_SEARCH ? 0 : 2 - clk.locked;
    case RATE: return (int)dev.rate->hz;
    case PREFERRED: return dev.preferred;
    case GIVEN: return (int)v->address.by | v->address.refused << 2;
    case IDENTIFY: return dev.identify_until && (int32_t)(dev.identify_until - v->ms) > 0;
    case DAMAGED: case GAPS: return (uint16_t)(ws_count(field - DAMAGED) - ws.count[field - DAMAGED]);
    case OFFSET: return ws_ns(clk.err);
    case BEHIND: return (int)rx_latency;
    case STATE: return rx_out[i].state;
    case NETS: return (int)side_state(i);
    case WAYS: return (int)rx_ways(i);
    case GAIN: return web_gain(i);
    case P48: return v->w[HW_PRE] & 2 && sg_phantom() >> i & 1;
    case REF: return sg_out_low() >> i & 1 ? 18 : 24;
    case AES: i += SG_NXLR;              /* fall through */
    case OUT: i += SG_NPRE;              /* fall through */
    case IN: return -(int)peaks_db(i, v->ms);
#ifdef BOX_MUTE_ALL
    case MUTE_ALL: return web_mute_all();
#endif
    case MAC: return dev.mac[i];
    case LEASE: return v->address.lease > 9999999 ? 9999999 : (int)v->address.lease;
    case RESERVE: {
        uint8_t spare = (uint8_t)(v->w[W_SPARE] >> 16), used = (uint8_t)~spare;
        if (used > ws.least) ws.least = used;
        return spare;
    }
    case WORST: return 255 - ws.least;
    case LOST: return (uint16_t)(v->w[W_SPARE] - ws.count[2]);
    case EARLY: return (uint16_t)(ws_count(3) - ws.count[3]);
    case LEADER: return clk.leader[i];
    case DRIFT: return ws_ns(4 * clk.trim);              /* parts in 10^9: see rate_diff() */
    case DELAY: return ws_ns(clk.delay);
    case LATENCY: return (int)(dev.latency_ns / 1000000);
    case SWITCH: return dev.position;
    case TO: { const txflow_t *f = &txflow[i >> 2]; return f->slots ? f->to[!f->ip].ip >> 8 * (i & 3) & 255 : 0; }
    case SLOTS: return txflow[i].slots;
    case FLOW_WAYS: return txflow[i].slots ? txflow[i].plays : 0;
    default: return txflow[i].samples;
    }
}

/* Half of the sources, from output `out` on. */
static uint8_t *put_sources(uint8_t *d, unsigned out)
{
    d = put_text(d, out ? "," : ",\"from\":[");
    for (unsigned end = out + RX_CHANNELS / 2; out < end; out++, d += FROM_LEN) {
        const rx_out_t *o = &rx_out[out];
        if (out % (RX_CHANNELS / 2)) *d++ = ',';
        *d++ = '"';
        unsigned n = 0;
        if (*o->channel) { n = put_name(d, 0, o->channel); n = put_name(d, n, "@"); n = put_name(d, n, o->unit); }
        d[n] = '"';
        memset(d + n + 1, ' ', FROM_LEN - n);            /* outside the text: JSON does not mind */
        d++;
    }
    return d;
}

unsigned web_state(unsigned part, uint8_t *d, uint32_t ms)
{
    enum { DETAILS = WEB_STATE_PARTS, SOURCES = DETAILS + 2 };
    struct view v;
    uint8_t *const begin = d;
    const char *p = ws_fields;
    unsigned field = 0;
    if (part >= SOURCES && part < WEB_FLOWS_PART) {
        d = put_sources(d, part == SOURCES ? 0 : RX_CHANNELS / 2);
        if (part == SOURCES + 1) d = put_text(d, "]}");
        return (unsigned)(d - begin);
    }
    if (part > SOURCES) part = SOURCES;                  /* the flows: the part of the table behind the details */
    v.ms = ms;
    web_hw(v.w);
    if (!part) d = put_text(d, "{\"firmware\":\"" FW_BUILD "\",\"label\":\"" FW_LABEL "\"");
    if (part == DETAILS) {
        unsigned pad = NAME_MAX_LEN - 1 - (unsigned)strlen(dev.name);
        d = put_text(d, "{\"name\":\""); d = put_text(d, dev.name); *d++ = '"';
        memset(d, ' ', pad); d += pad;                   /* outside the text, as in put_sources() */
        d = put_text(d, ",\"label\":\"" FW_LABEL "\",\"version\":\"" FW_VERSION "\",\"built\":\"" FW_DATE "\",\"commit\":\"" FW_COMMIT "\"");
        v.w[W_SPARE] = aud_read(AUD_SEC_POS);            /* one reading for both of its fields: it begins the reserve anew */
    }
    v.w[W_AUDIO_B] = side_used(SIDE_B) ? aud_read(AUD_COUNT_B) : 0;
    v.w[W_AUDIO] = aud_read(AUD_CTL) + (v.w[W_AUDIO_B] << 16);   /* the packets of both */
    unsigned here = net.port;            /* asked over B the page says the same */
    net_use(SIDE_A);
    address_now(&v.address);
    net_use(here);
    v.w[W_IP] = net.ips[SIDE_A]; v.w[W_IP_B] = net.ips[SIDE_B]; v.w[W_MASK] = v.address.mask; v.w[W_ROUTER] = v.address.router;
    for (unsigned skip = part; skip; p++) if (!*p) {
        field++;
        if (!p[1]) { p++; skip--; }
    }
    for (; *p; field++) {
        unsigned n = (unsigned)*p++ - '0', width = (unsigned)*p++ - '0';
        d = put_text(d, ",\""); d = put_text(d, p); d = put_text(d, IS_LIST(n) ? "\":[" : "\":");
        p += strlen(p) + 1;
        for (unsigned i = 0; i < n; i++) {
            if (i) *d++ = ',';
            web_number(d, ws_value(&v, field, i), width);
            d += width;
        }
        if (IS_LIST(n)) *d++ = ']';
    }
    if (part == SOURCES) *begin = '{';                   /* in place of the first comma */
    if (field == MAC || field > FLOW_WAYS) *d++ = '}';
    return (unsigned)(d - begin);
}
