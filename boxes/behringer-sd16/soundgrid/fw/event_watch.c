/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What goes into the event log. See event_watch.h. */
#include "event_watch.h"
#include "events.h"
#include "hal.h"
#include "peaks.h"
#include "sg_gain.h"

static struct { uint16_t damaged, gaps, queue, cuts, longest, v48, lost; uint8_t on, link_a, link_b, port, clock, rate, ch; } ew;

/* Counter differences: 16 bits, or 10 for the cuts. */
static void ew_count(unsigned kind, unsigned detail, uint16_t *was, unsigned now, unsigned mask, uint32_t ms)
{
    event_note(kind, detail, (now - *was) & mask, ms);
    *was = (uint16_t)now;
}

static void ew_state(unsigned kind, uint8_t *was, unsigned now, uint32_t ms)
{
    if (*was != now) event_note(kind, now, 1, ms);
    *was = (uint8_t)now;
}

void event_watch(const sg_t *s, const struct ev_seen *now, uint32_t ms)
{
    if (!ew.on) {                        /* the counters may have run before: only what comes from now on is new */
        ew.on = 1; ew.damaged = now->damaged; ew.gaps = now->gaps; ew.queue = now->queue; ew.cuts = now->cuts & 0x3ff;
        ew.link_b = 2;
        event_note(EV_START, s->mode, 1, ms);
    }
    ew_state(EV_LINK, &ew.link_a, now->links & LINK_A, ms);
    /* Port B is numbered from 2, and starts as gone like A. LINK_B and LINK_ON_B, bits 1 and 2, as numbers. */
    ew_state(EV_LINK, &ew.link_b, 2 | (now->links >> 1 & 1), ms);
    ew_state(EV_PORT, &ew.port, now->links >> 2 & 1, ms);
    ew_state(EV_CLOCK, &ew.clock, s->is_master ? 3 : (unsigned)sg_clock_state(s), ms);
    ew_state(EV_RATE, &ew.rate, s->rate / 1000, ms);
    ew_count(EV_DAMAGED, 0, &ew.damaged, now->damaged, 0xffff, ms);
    ew_count(EV_GAP, 0, &ew.gaps, now->gaps, 0xffff, ms);
    ew_count(EV_QUEUE, 0, &ew.queue, now->queue, 0xffff, ms);
    /* Cuts in both groups of outputs within one call are noted where the first group is. */
    unsigned xlr = now->cuts >> 20 & 0xff;
    ew_count(xlr ? EV_SILENCE : EV_SILENCE_AES, xlr ? xlr : now->cuts >> 28, &ew.cuts, now->cuts & 0x3ff, 0x3ff, ms);
    unsigned longest = now->cuts >> 10 & 0x3ff, v48 = sg_phantom();
    if (longest > ew.longest) ew.longest = (uint16_t)longest;
    for (unsigned i = 0; i < SG_NPRE; i++)
        if ((v48 ^ ew.v48) >> i & 1) event_note(EV_48V, i | (v48 >> i & 1) << 7, 1, ms);
    ew.v48 = (uint16_t)v48;
    /* Clips are seen when a peak is read (peaks.c). LV1 and the page may both be away: one channel a call, all in 1.2 s. */
    peaks_look(ew.ch);
    uint32_t clipped = peaks_clipped();
    for (unsigned i = 0; clipped; i++, clipped >>= 1) event_note(EV_CLIP, i, clipped & 1, ms);
    ew.ch = (uint8_t)(ew.ch + 1 == SG_NPRE + SG_NOUT ? 0 : ew.ch + 1);
}

void event_lost(unsigned slot, unsigned n, uint32_t ms)
{
    event_note(EV_LOST, slot, n, ms);
    ew.lost = (uint16_t)(ew.lost + n);
}

unsigned event_lost_sum(void) { return ew.lost; }
unsigned event_longest_cut(void) { return ew.longest; }
