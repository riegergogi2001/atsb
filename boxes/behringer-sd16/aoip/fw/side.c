/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* When port B is used, and what `net` says while something happens there. See side.h.
 *
 * Two cables in one network: nothing goes round, because we pass nothing on, and no address is there twice, because B has its own. But we would speak twice, and lead the
 * clock twice. A heartbeat of ours leaves A every second to a group that every switch passes on, so B hears it within a second, and goes on hearing it. */
#include "side.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "util.h"

#ifndef CLEAR_MS                         /* shorter in the simulation of the whole system (sim/system.mk.txt), like the next one */
#define CLEAR_MS 3000                    /* B has a link for so long, and nothing of ours was heard: another network. Three heartbeats */
#endif
#ifndef SAME_MS
#define SAME_MS  10000                   /* after the last frame of ours at the other port the networks are apart again */
#endif

uint8_t side_b_used;
uint32_t side_told;
static uint8_t link_a, state_b;

void net_use(unsigned port)
{
    net.port = port; net.ip = net.ips[port];
    net.talks = !port || side_b_used;
    __builtin_memcpy(net.mac, dev.mac, 6);       /* in place, a word and a half: this is called in every turn */
    if (port) net.mac[2] ^= MAC_B_XOR;
}

unsigned side_state(unsigned side)
{
    unsigned state = side ? state_b : net.ips[SIDE_A] ? SIDE_USED : link_a;      /* a link alone: SIDE_LOOKS */
    return state == SIDE_USED && clk.other >> side & 1 ? SIDE_OTHER_TIME : state;
}

void side_step(unsigned links, unsigned own, uint32_t ms)
{
    static uint32_t since, heard, empty; /* when the link of B came; the last frame of ours at the other port; the last look before somebody was heard on B, ms */
    static uint8_t seen, count, once, somebody;
    link_a = links & 1;
    if (!(links & 2)) { since = ms; seen = 0; state_b = SIDE_OFF; }
    else {
        /* The gateware counts since power-up, and with no link nobody looks: what it has counted before is no news. */
        if (state_b != SIDE_OFF && count != own) { heard = ms; seen = 1; }
        if (seen && ms - heard >= SAME_MS) seen = 0;
        state_b = seen ? SIDE_SAME_NET : net.ips[SIDE_B] && ms - since >= CLEAR_MS ? SIDE_USED : SIDE_LOOKS;
        count = (uint8_t)own;
        if (ms - since >= CLEAR_MS) since = ms - CLEAR_MS;       /* long enough is enough: in 49.7 days the difference would be 0 again */
    }
    side_b_used = state_b == SIDE_USED;
    if (state_b == SIDE_OFF || seen) somebody = 0;
    else if (links & ST_RX_B) somebody = 1;
    if (!somebody) empty = ms;
    if (side_b_used && (side_told || (!once && ms - empty >= CLEAR_MS))) { side_told = net.ips[SIDE_B]; once = 1; }
}

uint32_t side_address_b(void)
{
    if (state_b == SIDE_SAME_NET || !(side_b_used || side_told)) return 0;
    return net.ips[SIDE_B] ? net.ips[SIDE_B] : side_told;
}
