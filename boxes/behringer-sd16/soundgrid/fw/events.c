/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The event log. See events.h. */
#include "events.h"
#include "util.h"

#define JOIN_MS 3000     /* from the last event, which `secs` gives cut to a whole second: 2 to 3 s in truth */

/* As it lies in the answer to the page (events.h). */
static struct event { uint32_t ms; uint8_t kind, detail, count, secs; } ev_log[EVENTS_N];
_Static_assert(sizeof(struct event) == 8, "events_record() copies it as it is");
static uint8_t ev_next;                  /* the place of the next one: the oldest */

void event_note(unsigned kind, unsigned detail, unsigned n, uint32_t ms)
{
    if (!n) return;
    struct event *e = ev_log;
    /* One that has gone on for longer than `secs` can say is closed. */
    while (e < ev_log + EVENTS_N && !(e->kind == kind && e->detail == detail && e->secs < 255 && ms - e->ms - 1000u * e->secs < JOIN_MS)) e++;
    if (e == ev_log + EVENTS_N) {
        e = ev_log + ev_next;
        ev_next = (uint8_t)(ev_next + 1 == EVENTS_N ? 0 : ev_next + 1);
        e->ms = ms; e->kind = (uint8_t)kind; e->detail = (uint8_t)detail; e->count = 0; e->secs = 0;
    }
    /* Up to 3 steps. The last one can pass 255 s, where `secs` stops: this bound also ends the loop. */
    while (e->secs < 255 && ms - e->ms - 1000u * e->secs >= 1000) e->secs++;
    e->count = (uint8_t)(n > 255u - e->count ? 255 : e->count + n);
}

void events_clear(void) { memset(ev_log, 0, sizeof ev_log); }

void events_record(uint8_t *d, uint32_t ms)
{
    memcpy(d, &ms, 4);
    for (unsigned i = 0, k = ev_next; i < EVENTS_N; i++) {
        const struct event *e = ev_log + k;
        d += i ? 8 : 4;
        memcpy(d, e, sizeof *e);
        k = k + 1 == EVENTS_N ? 0 : k + 1;
    }
}
