/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* The port LEDs: state of the ports from the control plane and the counters of the gateware, pattern of each state,
 * and its bits at a given moment. See led.h. */
#include "led.h"
#include "hal.h"
#include "mode.h"
#include "util.h"

/* Last frame whose source address was ours. */
static uint32_t coll_ms, coll_log_ms;
static uint8_t has_coll;

void led_collision(const uint8_t *f, unsigned len, const uint8_t mac[6], uint32_t ms)
{
    if (len < 12 || !mac_same(f + 6, mac)) return;
    coll_ms = ms; has_coll = 1;
    if (ms - coll_log_ms >= 1000 || !coll_log_ms) {
        coll_log_ms = ms | 1;
        con_puts("COLLISION: our address "); con_mac(mac); con_putc('\n');
    }
}

/* Shorter in the full-system simulation. */
#ifndef DEAF_MS
#define DEAF_MS 5000
#endif
#define TDM_MS    2000
#define BEACON_MS 3000

/* A value that should move, and when it last did. */
struct moves { uint32_t v, ms; };
/* Milliseconds since `v` last moved, or since `idle`, while it does not have to, was last true. */
static uint32_t still(struct moves *m, uint32_t v, int idle, uint32_t ms)
{
    if (idle || v != m->v) { m->v = v; m->ms = ms; }
    return ms - m->ms;
}

void led_state(struct led_in *in, const sg_t *s, const struct led_src *r, uint32_t ms)
{
    static uint32_t lost, lost_ms, unlock_ms, aud_err, aerr_ms;
    static uint8_t has_aerr, has_lost, unlocked, tdm_ok, tdm_said, pre_said;
    static struct moves tdm, good, beacon;
    int network = mode_network(r->mode);
    uint8_t ok = r->tdm != tdm.v;                        /* about 2,200 to 4,800 frames in 50 ms */
    int silent = still(&tdm, r->tdm, !network, ms) >= TDM_MS;
    if (ok != tdm_ok || !tdm_said) {
        tdm_said = 1; tdm_ok = ok;
        if (!ok) con_puts("converters: no TDM clock (0x0F bit 31)\n");
        else con_puts("converters: TDM clock present\n");
    }

    memset(in, 0, sizeof *in);
    in->error = !network && r->mode != MODE_WAIT;
    in->used = !!(r->links & LINK_ON_B);
    in->port.link = !!(r->links & LINK_USED); in->other_link = r->links >> !in->used & 1;
    in->port.deaf = still(&good, r->good, !in->port.link, ms) >= DEAF_MS;
    if (!network) return;
    in->identify = (uint8_t)sg_identifying(s, ms);
    int heard = (s->has_ctrl && ms - s->ctrl_ms < 3000) || (s->has_beacon && ms - s->beacon_ms < 3000);
    int attached = s->has_owner && heard;
    int st = sg_clock_state(s);
    /* slave not locked for more than 5 s */
    int slave = s->has_master && !s->is_master;
    if (slave && st != 1) { if (!unlocked) { unlocked = 1; unlock_ms = ms; } }
    else unlocked = 0;
    /* frames lost (receive queue full): at least 2 at once = burst, 3 s in error */
    if (r->lost - lost >= 2) { has_lost = 1; lost_ms = ms; }
    lost = r->lost;
    /* audio lost (damaged packets, gaps in an output), counted by the audio block, shown for 3 s */
    if (r->audio_errors != aud_err) { has_aerr = 1; aerr_ms = ms; }
    aud_err = r->audio_errors;
    /* Preamps locked by the gateware until power-off. Never set in safe mode, where they were not released. */
    int locked = r->pre >> 2 & 1;
    if (locked && !pre_said) { pre_said = 1; con_puts("preamps locked until power-off (OUT was on 17-24)\n"); }
    /* Faults of the unit itself, shown whether a controller has claimed it or not (LV1 does not always): converters
     * without a clock, a configuration that runs at 88.2 or 96 kHz without its audio (sg_audio_program), locked preamps, a
     * master whose beacons do not come. */
    int broken = silent || (s->token && s->running == s->token && sg_hi(s) && s->mode != SG_NORMAL) || locked ||
                 still(&beacon, s->beacon_ms, !slave, ms) >= BEACON_MS;
    in->port.attached = (uint8_t)attached;
    in->port.in_net = attached && (s->is_master || st == 1);
    in->port.conn_err = broken || (attached && ((unlocked && ms - unlock_ms > 5000) || (has_lost && ms - lost_ms < 3000) ||
                                  (has_aerr && ms - aerr_ms < 3000) || (has_coll && ms - coll_ms < 10000)));
}

int led_pattern(const struct led_in *in, int port)
{
    const struct led_port *p = &in->port;
    if (in->error) return LED_ERROR;
    if (in->identify) return LED_IDENTIFY;
    if (port != in->used && in->other_link) return LED_LINKED_IDLE;
    if (port != in->used || !p->link) return port && !in->used ? LED_OFF : LED_NO_LINK;
    if (p->deaf) return LED_HEARS_NOTHING;
    if (p->conn_err) return LED_FAULT;
    if (!p->in_net) return LED_LINKED_IDLE;
    return LED_IN_USE;
}

enum { CODE_GREEN = 0, CODE_OFF = 3 };

unsigned led_code(int pattern, int link, uint32_t ms)
{
    /* Red: only one of the two bits. Without a link on the port in use, the gateware forces "no link" on A: 10 is used so that
     * the red stays visible; with one, 01 leaves the "no link" bit at 0 and the MCU goes on reading the gains. */
    unsigned red = link ? 1 : 2;
    switch (pattern) {
    case LED_ERROR: { uint32_t t = ms % 2500; return t < 1500 && t % 500 < 250 ? red : CODE_OFF; }
    case LED_IDENTIFY: return ms % 500 < 250 ? CODE_GREEN : CODE_OFF;
    case LED_NO_LINK: return red;
    case LED_OFF: return CODE_OFF;
    case LED_FAULT: return ms % 1000 < 500 ? CODE_GREEN : red;
    case LED_HEARS_NOTHING: return ms % 2000 < 250 ? CODE_GREEN : red;
    case LED_LINKED_IDLE: return ms % 2000 < 250 ? red : CODE_GREEN;
    default: return CODE_GREEN;
    }
}

unsigned led_reg(const struct led_in *in, uint32_t ms)
{
    unsigned a = led_code(led_pattern(in, 0), in->port.link, ms);
    int pb = led_pattern(in, 1);
    /* Identification: B in opposite phase to A (green A, green B, alternately). */
    unsigned b = led_code(pb, in->port.link, pb == LED_IDENTIFY ? ms + 250 : ms);
    return (b >> 1) << 3 | (a >> 1) << 2 | (b & 1) << 1 | (a & 1);
}

unsigned led_mode(unsigned n, uint32_t t)
{
    return t < n * MODE_FLASH_MS && t % MODE_FLASH_MS < MODE_FLASH_MS / 2 ? 0 : 15;
}

const char *led_name(int pattern)
{
    switch (pattern) {
    case LED_ERROR: return "error";
    case LED_IDENTIFY: return "identification";
    case LED_NO_LINK: return "no link";
    case LED_OFF: return "off (no link)";
    case LED_FAULT: return "connected, in error";
    case LED_HEARS_NOTHING: return "hears nothing";
    case LED_LINKED_IDLE: return "out of the network";
    default: return "in the network";
    }
}
