/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Leader of the network clock. See lead.h. */
#include "lead.h"
#include "clock.h"
#include "device.h"
#include "net.h"
#include "util.h"

#ifndef SYNC_MS                          /* shorter in the simulation of the whole system (sim/system.mk.txt) */
#define SYNC_MS 250
#endif

static struct lead {
    uint32_t next;                       /* date of the next Sync, ms */
    uint32_t sec, ns;                    /* when the last one left */
    uint16_t seq;                        /* its number */
    uint8_t  follow_up;                  /* it has left, its Follow_Up has not */
} lead[NET_PORTS];                       /* each network has Syncs and departures of its own */

void lead_time(uint64_t pos, uint32_t *sec, uint32_t *ns)
{
    uint32_t n = (uint32_t)(pos >> 16) + clk.off - clk.sec_pos, s = clk.sec;
    for (; (int32_t)n < 0; n += dev.rate->hz) s--;        /* a frame that waited while the second went by */
    for (; n >= dev.rate->hz; n -= dev.rate->hz) s++;
    *sec = s;
    *ns = rate_ns((uint64_t)n << 16 | (pos & 0xffff));
}

static void lead_send(unsigned kind, uint32_t sec, uint32_t ns, const ptp1_msg_t *req)
{
    unsigned port = kind == PTP1_SYNC ? PORT_PTP_EVENT : PORT_PTP_GENERAL;
    uint8_t us[8], *d = udp_data();
    clock_us(us);
    unsigned len = ptp1_write(d, kind, us, lead[net.port].seq, sec, ns, req);
    const ptp1_order_t *of = clock_followed();
    if (kind == PTP1_SYNC) {
        d[PTP1_PREFERRED] = dev.preferred;
        if (of) {                        /* the time is not ours: whose it is, one step further, and from whom we have it */
            d[PTP1_PREFERRED] = !of->rank[0]; d[PTP1_ITS_STRATUM] = of->rank[1];
            memcpy(d + PTP1_LEADER, of->rank + 2, 6);
            memcpy(d + PTP1_STEPS, of->steps, 2);
            if (!++d[PTP1_STEPS + 1]) d[PTP1_STEPS]++;
            memcpy(d + PTP1_PARENT, of->source, 6);
        }
    }
    udp_group(GROUP_PTP, port, port, len);
}

void lead_start(uint32_t ms) { lead[net.port].next = ms; lead[net.port].follow_up = 0; }

int lead_tick(uint32_t ms, uint32_t st)
{
    struct lead *const l = &lead[net.port];
    uint32_t sec, ns;
    if (l->follow_up) {
        l->follow_up = 0;
        lead_send(PTP1_FOLLOW_UP, l->sec, l->ns, 0);
        return 1;
    }
    if ((int32_t)(ms - l->next) < 0) return 0;
    l->next = ms - l->next < SYNC_MS ? l->next + SYNC_MS : ms + SYNC_MS;
    l->seq++;
    lead_time((uint64_t)st << 16, &sec, &ns);            /* rough: the Follow_Up is exact */
    lead_send(PTP1_SYNC, sec, ns, 0);
    return 2;
}

void lead_departed(uint64_t pos) { lead_time(pos, &lead[net.port].sec, &lead[net.port].ns); lead[net.port].follow_up = 1; }

int lead_answer(const ptp1_msg_t *req, uint64_t pos)
{
    uint32_t sec, ns;
    lead_time(pos, &sec, &ns);
    lead_send(PTP1_DELAY_RESP, sec, ns, req);
    return 1;
}
