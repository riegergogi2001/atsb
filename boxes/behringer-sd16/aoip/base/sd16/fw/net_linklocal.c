/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Link-local address. See net_linklocal.h. */
#include "net_linklocal.h"
#include "crc32.h"
#include "net.h"
#include "net_arp.h"
#include "net_dhcp.h"
#include "util.h"

/* `step` counts seconds: 1 to 3 the address is tried, 5 nobody has claimed it: taken and announced, 7 announced again. */
enum { LL_IDLE = 0, LL_TRIED = 3, LL_TAKE = 5, LL_AGAIN = 7, LL_HELD = 8 };
#define LL_DEFEND_S    10                /* a second conflict within this time: the address is given up */
#define LL_CONFLICTS   10                /* after so many, one new try a minute only */

static struct own { uint32_t ip, step, conflicts, pause, quiet; } own[NET_PORTS];

/* The next address to try, 169.254.1.0 to 169.254.254.255, on port B 172.31.x.y with the same x and y: that is where units with two networks look for each
 * other on the second one (docs/protocol-notes.md). The first one follows from our Ethernet address, so that it is the same at each start: 169.254.<byte 5>.<byte 6>. */
static void ll_choose(struct own *l)
{
    uint32_t r = l->ip ? crc32_eth((const uint8_t *)&l->ip, 4) : get16(net.mac + 4);
    unsigned c = r & 255;
    l->ip = (net.port ? 0x1facu : 0xfea9u) | (c == 0 ? 1 : c == 255 ? 254 : c) << 16 | (r >> 8 & 255) << 24;
}

void linklocal_second(int link)
{
    struct own *const l = &own[net.port];
    if (!link || !dhcp_unanswered()) { l->step = LL_IDLE; return; }
    if (l->quiet) l->quiet--;
    if (l->pause) { l->pause--; return; }
    if (l->step == LL_HELD) return;
    if (!l->ip) ll_choose(l);
    l->step++;
    if (l->step <= LL_TRIED) arp_ask(0, l->ip);
    else if (l->step == LL_TAKE) net_set_ip(l->ip);
    else if (l->step == LL_AGAIN) arp_ask(l->ip, l->ip);
}

int linklocal_conflict(uint32_t sender, uint32_t asked)
{
    struct own *const l = &own[net.port];
    if (!dhcp_unanswered()) return 0;                    /* the address in use is a server's: not ours to defend or give up */
    int taken = l->step >= LL_TAKE;
    if (!l->step || (sender != l->ip && (taken || sender || asked != l->ip))) return 0;
    if (taken && !l->quiet) {
        l->quiet = LL_DEFEND_S;
        arp_ask(l->ip, l->ip);
        return 1;
    }
    if (taken) net_set_ip(0);
    if (l->conflicts < LL_CONFLICTS) l->conflicts++; else l->pause = 60;
    ll_choose(l);
    l->step = LL_IDLE;
    return 1;
}
