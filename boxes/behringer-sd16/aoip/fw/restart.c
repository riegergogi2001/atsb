/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* See restart.h. */
#include "restart.h"
#include "clock.h"
#include "device.h"
#include "igmp.h"
#include "mdns.h"
#include "rx.h"
#include "side.h"
#include "txflow.h"

void restart_all(void) { txflow_reset(); rx_reset(); mdns_announce_all(); }

/* The groups are announced again on `side`. */
static void groups(unsigned side)
{
    igmp_restart(side);
    igmp_want(side * IGMP_PLACES + IGMP_CLOCK, GROUP_PTP);
}

void restart_step(uint32_t ms)
{
    static uint32_t a, had, b;           /* the addresses in use when last looked at; the last one of A that was one */
    static int told;
    uint32_t now_a = net.ips[SIDE_A], now_b = side_b_used ? net.ips[SIDE_B] : 0;
    if (b != now_b) {
        if (!b || !now_b) clock_net(SIDE_B, now_b != 0, ms);
        b = now_b;
        groups(SIDE_B);
        net_use(SIDE_B); mdns_announce(); net_use(SIDE_A);
        if (!a && !b) restart_all();     /* the last network has gone */
        else txflow_side_b();
    }
    if (a != now_a) {                    /* also when the cable was out: net_dhcp.c starts again then */
        if (!a || !now_a) clock_net(SIDE_A, now_a != 0, ms);     /* the clock keeps its time; another address is nothing to it */
        a = now_a;
        if (!b) restart_all();
        else if (a) {                    /* everything has gone on over B meanwhile */
            mdns_announce();
            txflow_side_a(a != had);
        }
        if (a) had = a;
        groups(SIDE_A);
    }
    if (told != (side_told != 0)) { told ^= 1; mdns_announce_all(); }      /* our records speak of two networks from now on, or no more */
}
