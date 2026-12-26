/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* IPv4 on the port in use: received frames checked and handed out, headers, ICMP echo, periodic work. See net.h. */
#include "net.h"
#include "net_arp.h"
#include "net_dhcp.h"
#include "net_linklocal.h"
#include "net_tcp.h"
#include "stencil.h"
#include "util.h"

struct net net;
static struct { uint32_t next, half; } pace[NET_PORTS];      /* date of the next half second, and which of the two */

void net_init(sg_t *dev, uint32_t *buf, uint32_t secret)
{
    net.dev = dev; net.buf = buf; net.secret = secret;
    net_use(0);
}

unsigned net_sum(const uint8_t *p, unsigned n, uint32_t sum)
{
    typedef uint16_t __attribute__((may_alias)) half;
    /* Two at a time: this loop runs over every byte that is sent. */
    for (const uint8_t *end = p + (n & ~3u); p < end; p += 4) sum += (uint32_t)*(const half *)p + *(const half *)(p + 2);
    if (n & 2) { sum += *(const half *)p; p += 2; }
    if (n & 1) sum += *p;
    sum = (sum & 0xffff) + (sum >> 16);
    return (sum + (sum >> 16)) & 0xffff;
}

void net_ip_head(const uint8_t *mac, uint32_t dst, unsigned proto, unsigned l4, unsigned start)
{
    /* Addresses, type; the first two bytes of IPv4, length; never cut on the way, so no number is needed; hops, protocol; sum: below; addresses. */
    static const uint8_t head[] = { STENCIL_BYTES(6), STENCIL_BYTES(6), 2, 8, 0, STENCIL_NUMBER(2), STENCIL_NUMBER(2), 4, 0, 0, 0x40, 0, STENCIL_NUMBER(1), STENCIL_NUMBER(1), STENCIL_ZEROS(2),
                                    STENCIL_BYTES(4), STENCIL_BYTES(4), 0 };
    static const uint8_t alert[] = { 4, 0x94, 4, 0, 0, 0 };
    const uint8_t group[6] = { 0x01, 0x00, 0x5e, dst >> 8 & 0x7f, (uint8_t)(dst >> 16), (uint8_t)(dst >> 24) };
    net_begin();
    stencil_put(head, mac ? mac : group, net.mac, start, 20 + l4, mac ? 64 : dst == GROUP_MDNS ? 255 : 1, proto, &net.ip, &dst);
    if (start & 0x200) stencil_put(alert);
    uint8_t *ip = (uint8_t *)net.buf + IP;
    put16(ip + 10, ~net_sum(ip, (start >> 8 & 15) * 4, 0));
}

void net_set_ip(uint32_t ip)
{
    net.ip = net.ips[net.port] = ip;
    tcp_forget();
    if (ip) arp_ask(ip, ip);
}

/* Sum of a UDP datagram or TCP segment with its pseudo-header: 0xffff if it is right. */
static unsigned l4_sum(const uint8_t *f, unsigned proto, unsigned l4)
{
    return net_sum(f + IP_SRC, 8 + l4, (proto << 8) + swap16(l4));
}

/* Echo: the received frame goes back with new headers, its data straight out of the receive queue. */
static void echo(const uint8_t *f, unsigned l4)
{
    uint8_t *b = (uint8_t *)net.buf;
    if (l4 < 8 || get16(f + L4) != 8) return;            /* request, code 0 */
    net_ip_head(f + ETH_SRC, get32(f + IP_SRC), PROTO_ICMP, l4, 0x4500);
    uint32_t c = get16(f + L4 + 2) + 8u;                 /* type 8 becomes 0: the checksum follows, right or wrong */
    put16(b + L4, 0); put16(b + L4 + 2, c + (c >> 16)); put16(b + L4 + 4, get16(f + L4 + 4));
    net_send(net.buf, 10, (const uint32_t *)(const void *)f + 10, L4 + l4);
}

ONE_COPY void net_frame(const uint8_t *f, unsigned len, uint32_t ms)
{
    /* A source that is a group would send our answer to all of it. */
    if (len < ETH_TYPE + 2 || len > NET_FRAME_MAX || (f[ETH_SRC] & 1) || memcmp(f + ETH_SRC, net.mac, 6) == 0) return;
    net.ms = ms;
    unsigned type = get16(f + ETH_TYPE);
    if (type == 0x0608) { arp_frame(f, len); return; }
    if (type != 0x0008 || len < L4) return;
    unsigned total = be16(f + IP + 2), proto = f[IP + 9], first = f[IP_SRC];
    if (f[IP] != 0x45 || total < 20 || total > len - IP || (be16(f + IP + 6) & 0x3fff) || net_sum(f + IP, 20, 0) != 0xffff) return;
    const uint8_t *p = f + L4;
    unsigned l4 = total - 20;
    if (proto == PROTO_UDP) {
        /* From a DHCP server to its client, whatever the address: we have none yet. A checksum of 0 means none. */
        if (l4 >= 8 && get32(p) == 0x44004300 && be16(p + 4) == l4 && (!get16(p + 6) || l4_sum(f, proto, l4) == 0xffff)) dhcp_reply(f, l4 - 8);
        return;
    }
    /* From one host to us alone: no answer to a broadcast or to a source that cannot be one. */
    if ((f[0] & 1) || !net.ip || !net.talks || get32(f + IP_DST) != net.ip || !first || first == 127 || first >= 224) return;
    if (proto == PROTO_ICMP) echo(f, l4);
    else if (proto == PROTO_TCP && l4 >= 20 && l4_sum(f, proto, l4) == 0xffff) tcp_segment(f, l4, ms);
}

void net_tick(uint32_t ms, int link)
{
    net.ms = ms;
    if (tcp_tick(ms) || (int32_t)(ms - pace[net.port].next) < 0) return;
    pace[net.port].next = ms + NET_SECOND_MS / 2;
    /* In turns, so that a call never has two frames to send. */
    if (pace[net.port].half ^= 1) dhcp_second(link); else linklocal_second(link);
}
