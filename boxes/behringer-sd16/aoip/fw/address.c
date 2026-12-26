/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Address and restart. See address.h. */
#include "address.h"
#include "device.h"
#include "net.h"
#include "net_arp.h"
#include "net_dhcp.h"
#include "net_linklocal.h"
#include "net_tcp.h"
#include "side.h"
#include "util.h"

/* The fixed address for the OUT switch on 17-24, without a router: the owner's network for shows. It stands here and nowhere else, the page
 * does not spell it. The same in every unit with this firmware, so only one of them can have it: address_heard(). */
#define SWITCH_IP    IPV4(192, 168, 11, 99)
#define SWITCH_MASK  IPV4(255, 255, 255, 0)
#define PROBES       3                   /* questions whether somebody has it, a second apart (RFC 5227), */
#define TAKE         (PROBES + 2)        /* and two seconds for the answer to the last */

#define RESTART_IN   300                 /* ms until the restart begins, and until it is over */
#define RESTART_OVER 2300

static struct { uint32_t ip, mask, router; enum address_by by; } fixed[NET_PORTS];       /* ip 0: the address is found by itself */
static uint8_t tries, refused;           /* steps on the way to the address of the switch; somebody else has it */
static uint32_t taken[NET_PORTS];        /* the fixed address that net.c has got, 0: none */
static uint32_t asked;                   /* when the restart was asked for, ms */
static uint8_t restarts;

/* The fixed address that is to be used on the port in `net`, 0: it is found by itself. */
static uint32_t wanted(void) { return !net.port && refused ? 0 : fixed[net.port].ip; }

void address_now(address_t *a)
{
    int fix = wanted() != 0;
    a->mask = IPV4(255, 255, 0, 0); a->router = 0;       /* 169.254.x.y, on B 172.31.x.y */
    a->lease = fix ? 0 : dhcp_lease(&a->mask, &a->router);
    a->by = a->lease ? ADDRESS_DHCP : ADDRESS_ITSELF;
    if (fix) { a->mask = fixed[net.port].mask; a->router = fixed[net.port].router; a->by = fixed[net.port].by; }
    a->refused = !net.port && refused;
}

static uint32_t swapped(uint32_t v) { return swap16(v) << 16 | swap16(v >> 16); }

int address_fix(unsigned side, uint32_t ip, uint32_t mask, uint32_t router)
{
    unsigned first = ip & 255;
    uint32_t hosts = ~swapped(mask), host = swapped(ip) & hosts;
    if (!first || first == 127 || first > 223 || (hosts & (hosts + 1)) || hosts > 0xffffff || hosts < 3) return 0;
    if (!host || host == hosts || (router && ((router ^ ip) & mask)) || ip == net.ips[!side]) return 0;
    fixed[side].ip = ip; fixed[side].mask = mask; fixed[side].router = router; fixed[side].by = ADDRESS_FIXED;
    if (!side) refused = 0;
    return 1;
}

void address_free(unsigned side) { fixed[side].ip = 0; if (!side) refused = 0; }

void address_default(void)
{
    address_free(SIDE_A); address_free(SIDE_B);
    if (dev.position != OUT_17_24) return;
    fixed[SIDE_A].ip = SWITCH_IP; fixed[SIDE_A].mask = SWITCH_MASK; fixed[SIDE_A].router = 0; fixed[SIDE_A].by = ADDRESS_SWITCH;
    tries = 0;
}

void address_heard(const uint8_t *f, unsigned len)
{
    enum { SENDER_MAC = 22, SENDER = 28, TARGET = 38, ARP_LEN = 42 };
    if (net.port || !fixed[SIDE_A].ip || fixed[SIDE_A].by != ADDRESS_SWITCH || len < ARP_LEN || get32(f + ETH_TYPE) != 0x01000608 || !memcmp(f + SENDER_MAC, dev.mac, 6)) return;
    uint32_t sender = get32(f + SENDER);
    /* Without a sender's address it only asks, as we do: once we have the address net_arp.c answers, before that neither of us gets it. */
    if (sender ? sender == fixed[SIDE_A].ip : !taken[SIDE_A] && get32(f + TARGET) == fixed[SIDE_A].ip) refused = 1;
}

void address_restart(uint32_t ms) { asked = ms; restarts = 1; }

ONE_COPY int address_link(int link, uint32_t ms)
{
    if (restarts && ms - asked >= RESTART_OVER) restarts = 0;
    return link && !(restarts && ms - asked >= RESTART_IN);
}

void address_tick(uint32_t ms, int link)
{
    static uint32_t tried;
    uint32_t *const has = &taken[net.port];
    if (!link && !net.port) tries = refused = 0;      /* the cable may come back in another network: the address of the switch is tried again */
    uint32_t want = link ? wanted() : 0;
    if (!wanted() && !*has) { net_tick(ms, link); return; }
    net.ms = ms;
    /* Before a restart nothing changes any more: the last answers still need an address. Nothing wanted, but an address: one that was found
     * by itself while that of the switch was refused. */
    if ((want == *has && (want || !net.ip)) || (restarts && link)) { tcp_tick(ms); return; }
    /* Both are told that there is no link: they let go of what they have, and neither answers nor acts until it is their turn again. In
     * one call with the new address, so that the clock never sees us without one. */
    dhcp_second(0); linklocal_second(0);
    if (want && fixed[net.port].by == ADDRESS_SWITCH && tries < TAKE) {
        if (tries && ms - tried < NET_SECOND_MS) return;
        *has = 0; tried = ms;
        if (tries++ < PROBES) arp_ask(0, want);
        if (tries < TAKE) return;
    }
    net_set_ip(*has = want);
}
