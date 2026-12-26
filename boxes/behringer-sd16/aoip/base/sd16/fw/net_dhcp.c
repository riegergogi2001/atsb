/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* DHCP client. See net_dhcp.h.
 *
 * The age of a lease is kept in seconds, because it can be longer than the milliseconds count, and follows the clock: calls
 * can be missing for a while (net_turn() in main.c). The pauses between questions count calls: they only get longer then.
 * A server is believed as it is, like everywhere: DHCP has no protection. */
#include "box.h"
#include "net_dhcp.h"
#include "crc32.h"
#include "net.h"
#include "stencil.h"
#include "util.h"

enum { D_OFF = 0, D_DISCOVER, D_REQUEST, D_BOUND };
enum { M_DISCOVER = 1, M_OFFER = 2, M_REQUEST = 3, M_ACK = 5, M_NAK = 6 };
/* Places in a message. */
enum { B_XID = 4, B_CIADDR = 12, B_YIADDR = 16, B_CHADDR = 28, B_MAGIC = 236, B_OPT = 240, B_LEN = 300 };
#define DHCP_MAGIC     0x63538263u
#define RENEW_MIN_S    60                /* between two questions while the lease runs */

/* Once for each port. 32 bits for the small ones too: the processor has short codes for words. */
static struct lease {
    uint32_t state, tries, wait;
    uint32_t asked, silent;              /* a renewal is on its way; no server has answered since the link came */
    uint32_t xid, server, offer;
    uint32_t age, lease, t2, next;       /* seconds since the lease began */
    uint32_t ms;                         /* the moment that `age` stands for */
    uint32_t mask, router;               /* for the web page only: every answer goes back the way the question came */
    uint8_t mac[6];                      /* where the server's answer came from: the renewal goes there */
} leases[NET_PORTS];

int dhcp_unanswered(void) { return leases[net.port].silent != 0; }

uint32_t dhcp_lease(uint32_t *mask, uint32_t *router)
{
    struct lease *const d = &leases[net.port];
    if (d->state != D_BOUND) return 0;
    *mask = d->mask; *router = d->router;
    return d->lease - d->age;
}

/* Looks for a server, with the first question at the next second. */
static void d_start(void)
{
    struct lease *const d = &leases[net.port];
    d->state = D_DISCOVER; d->tries = 0; d->wait = 0; d->asked = 0;
    /* Unlike those of other stageboxes, and new each time. */
    d->xid = (d->xid ? d->xid : crc32_eth(net.mac, 6)) + 1;
}

static void d_send(unsigned type)
{
    struct lease *const d = &leases[net.port];
    static const uint8_t all[6] = { 255, 255, 255, 255, 255, 255 }, none[4];
    /* Ports 68 to 67, length, no checksum, as IPv4 allows; a request over Ethernet; its number, our address while a lease runs, our Ethernet address, zeros up to the
     * mark of DHCP; options: 53 the kind of message, 55 asks for netmask and router: some servers send them only then, 12 the name of the box, for the list of
     * the router. */
    static const uint8_t message[] = { 8, 0, 68, 0, 67, STENCIL_16(8 + B_LEN), 0, 0, 4, 1, 1, 6, 0, STENCIL_BYTES(4), STENCIL_ZEROS(4), STENCIL_BYTES(4), STENCIL_ZEROS(12), STENCIL_BYTES(6),
                                       STENCIL_ZEROS(63), STENCIL_ZEROS(63), STENCIL_ZEROS(63), STENCIL_ZEROS(13), 6, 0x63, 0x82, 0x53, 0x63, 53, 1, STENCIL_NUMBER(1),
                                       6 + BOX_NAME_LEN, 55, 2, 1, 3, 12, BOX_NAME_LEN, BOX_HOST_NAME, 0 };
    static const uint8_t offered[] = { 2, 50, 4, STENCIL_BYTES(4), 2, 54, 4, STENCIL_BYTES(4), 0 };       /* the address, the server */
    _Static_assert(B_CHADDR + 6 + 3 * 63 + 13 == B_MAGIC, "the zeros");
    int renew = d->state == D_BOUND, direct = renew && d->age < d->t2;
    uint32_t ip = net.ip;
    if (!renew) net.ip = 0;                              /* source 0.0.0.0, even with an address of our own choice */
    net_ip_head(direct ? d->mac : all, direct ? d->server : 0xffffffff, PROTO_UDP, 8 + B_LEN, 0x4500);
    net.ip = ip;
    stencil_put(message, &d->xid, renew ? (const uint8_t *)&ip : none, net.mac, type);
    if (d->state == D_REQUEST) stencil_put(offered, &d->offer, &d->server);
    msg_put(&msg, 255, 1);
    msg_bytes(&msg, 0, L4 + 8 + B_LEN - msg.n);
    net_send(net.buf, 0, net.buf, L4 + 8 + B_LEN);
}

void dhcp_second(int link)
{
    struct lease *const d = &leases[net.port];
    if (!link) {
        if (net.ip) net_set_ip(0);
        d->state = D_OFF; d->asked = 0; d->silent = 0;
        return;
    }
    if (d->state == D_OFF) d_start();
    if (d->state == D_BOUND) {
        uint32_t passed = (net.ms - d->ms) / NET_SECOND_MS;
        d->age += passed; d->ms += passed * NET_SECOND_MS;
        if (d->age >= d->lease) { net_set_ip(0); d_start(); return; }
        if (d->age < d->next) return;
        uint32_t half = ((d->age < d->t2 ? d->t2 : d->lease) - d->age) / 2;
        d->next = d->age + (half < RENEW_MIN_S ? RENEW_MIN_S : half);
        if (d->age < d->t2 && d->next > d->t2) d->next = d->t2;
        d->asked = 1;
        d_send(M_REQUEST);
        return;
    }
    if (d->wait && --d->wait) return;
    if (d->state == D_REQUEST && d->tries == 3) d_start();
    d->wait = 2u << d->tries;                    /* 2, 4, 8, 16, then every 32 s */
    if (d->tries < 4) d->tries++;
    if (d->tries == 3 && d->state == D_DISCOVER) d->silent = 1;
    d_send(d->state == D_REQUEST ? M_REQUEST : M_DISCOVER);
}

void dhcp_reply(const uint8_t *f, unsigned n)
{
    struct lease *const d = &leases[net.port];
    const uint8_t *m = f + L4 + 8;
    unsigned type = 0;
    uint32_t server = 0, lease = 0, t1 = 0, t2 = 0, mask = 0, router = 0;
    if (n < B_OPT || m[0] != 2 || get32(m + B_XID) != d->xid || memcmp(m + B_CHADDR, net.mac, 6) || get32(m + B_MAGIC) != DHCP_MAGIC)
        return;
    for (unsigned i = B_OPT; i < n && m[i] != 255; ) {
        if (!m[i]) { i++; continue; }                    /* padding */
        if (i + 2 > n || i + 2 + m[i + 1] > n) return;
        const uint8_t *v = m + i + 2;
        if (m[i] == 53 && m[i + 1] == 1) type = v[0];
        if (m[i] == 3 && m[i + 1] >= 4) router = get32(v);       /* the first of a list */
        if (m[i + 1] == 4) switch (m[i]) {
            case 1: mask = get32(v); break;
            case 54: server = get32(v); break;
            case 51: lease = be32(v); break;
            case 58: t1 = be32(v); break;
            case 59: t2 = be32(v); break;
            default: break;
        }
        i += 2 + m[i + 1];
    }
    uint32_t ip = get32(m + B_YIADDR);
    unsigned first = ip & 255;
    int usable = first && first != 127 && first < 224;
    if (d->state == D_DISCOVER && type == M_OFFER && server && usable) {
        d->offer = ip; d->server = server;
        d->state = D_REQUEST; d->tries = 0; d->wait = 0;    /* asked for at the next second */
    } else if (d->state == D_REQUEST ? server == d->server : d->asked) {
        if (type == M_NAK) {
            if (d->state == D_BOUND) net_set_ip(0);       /* else it is that of net_linklocal.c, or none */
            d_start();
        }
        else if (type == M_ACK && lease && usable) {
            d->state = D_BOUND; d->asked = 0; d->silent = 0; d->age = 0; d->ms = net.ms;
            if (server) d->server = server;
            memcpy(d->mac, f + ETH_SRC, 6);
            if (!t2 || t2 > lease) t2 = lease - lease / 8;
            if (!t1 || t1 > t2) t1 = lease / 2 < t2 ? lease / 2 : t2;
            d->mask = mask; d->router = router;
            d->lease = lease; d->t2 = t2; d->next = t1;
            if (ip != net.ip) net_set_ip(ip);
        }
    }
}
