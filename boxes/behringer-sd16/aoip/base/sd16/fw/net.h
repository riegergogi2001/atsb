/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* IPv4 beside SoundGrid on the port in use (left out by NET=0): frames, addresses, echo. The parts:
 *   net_arp.c        who has our address
 *   net_dhcp.c       address from a DHCP server
 *   net_linklocal.c  address that we choose ourselves as long as no server answers (RFC 3927)
 *   net_tcp.c        the one TCP connection, for the web page (web.c)
 *
 * No I/O here: the platform gives the frames and the time, and provides net_send(). Everything obeys one rule, so that a
 * SoundGrid control frame never waits for the web page: a call handles one frame, sends one frame at most and never waits.
 * The caller only calls when the transmitter is free. What gets lost that way is sent again by the other side, or by a
 * timer here.
 *
 * No address table and no gateway: every answer goes back to the Ethernet address that the question came from, which is
 * the router for a question from another network. No fragments, no IP options.
 *
 * Addresses and ports are kept as they lie in the frame, read with get32() and get16(): they are only compared. */
#ifndef NET_H
#define NET_H
#include "msg.h"
#include "sg.h"
#include <stdint.h>

/* Longest frame handled, without the FCS: 576 bytes of IPv4, what every host must accept, so what a DHCP server sends at
 * most. It bounds the work per frame.
 * NET_MSS: data in one TCP segment that comes, also our window, so nobody has a reason to send more. Smaller than the frame
 * would allow, because every byte of a request is looked at. */
#define NET_FRAME_MAX   590
#define NET_MSS         256
#define NET_BUF         400                       /* bytes of net.buf that are used */

#ifndef NET_SECOND_MS                             /* shorter in the full-system simulation */
#define NET_SECOND_MS   1000
#endif

/* Offsets in a frame without IP options. */
enum { ETH_SRC = 6, ETH_TYPE = 12, IP = 14, IP_SRC = 26, IP_DST = 30, L4 = 34 };
enum { PROTO_ICMP = 1, PROTO_TCP = 6, PROTO_UDP = 17 };

/* Two ports, each with a network of its own: 0 is A, 1 is B. `port`, `ip` and `mac` are those of the one that is spoken of; whoever handles a received frame runs with
 * those of its port, so every answer goes back the way the question came. There is no routing. */
enum { NET_PORTS = 2 };
struct net {
    sg_t *dev;                                    /* SoundGrid side: our Ethernet address, the state shown */
    uint32_t *buf;                                /* the frame being built, NET_BUF bytes; free between two calls */
    uint32_t ms;                                  /* time of the current call */
    uint32_t port, ip;                            /* our address there, 0: none */
    uint32_t talks;                               /* 0: on this port only ARP and DHCP are answered (side.h) */
    uint32_t secret;                              /* start of the TCP sequence numbers, see net_tcp.c */
    uint32_t ips[NET_PORTS];                      /* our address on each */
    uint8_t mac[6];                               /* our Ethernet address there */
};
extern struct net net;
/* From now on `net` speaks of `port`. In side.c, which knows what each port may do. */
void net_use(unsigned port);

/* Starts with no address, on port 0. `buf`: used during a call only. `secret`: something other hosts do not know. */
void net_init(sg_t *dev, uint32_t *buf, uint32_t secret);
/* A received IPv4 or ARP frame of `len` bytes, without the FCS. It must stay where it is until the return. */
void net_frame(const uint8_t *frame, unsigned len, uint32_t ms);
/* Periodic work of the port in `net`, on every turn of the main loop. `link`: it has a link. */
void net_tick(uint32_t ms, int link);

/* For the parts. */
static inline uint32_t be16(const uint8_t *p) { return (uint32_t)p[0] << 8 | p[1]; }
static inline uint32_t be32(const uint8_t *p) { return be16(p) << 16 | be16(p + 2); }
static inline uint32_t swap16(uint32_t v) { return (v >> 8 & 0xff) | (v & 0xff) << 8; }
/* One's complement sum of `n` bytes from the even address `p`, added to `sum` and folded to 16 bits; to be stored with
 * put16(), inverted. The order of the bytes does not matter to it. */
unsigned net_sum(const uint8_t *p, unsigned n, uint32_t sum);
/* A frame begins: `msg` (msg.h) builds it from the first byte of net.buf on. */
static inline void net_begin(void) { msg.p = (uint8_t *)net.buf; msg.n = 0; }
/* Begins one with the Ethernet and IPv4 headers for `l4` bytes behind the first 20 of IPv4, which whoever calls puts there, with `msg` too. `mac` = 0: to
 * the multicast group `dst`, whose Ethernet address follows from it, with 1 hop, or 255 for mDNS; else 64. `start`: the first two bytes of the IPv4 header,
 * 0x4500 as a rule; 0x46c0 with the option that makes routers and switches look at the packet: its 4 bytes are the first of the `l4`. */
void net_ip_head(const uint8_t *mac, uint32_t dst, unsigned proto, unsigned l4, unsigned start);
/* Changes our address on this port. An open connection there is forgotten; a new address is announced. */
void net_set_ip(uint32_t ip);

/* Provided by the platform: sends `len` bytes. The first `n` words come from `head`, the others from `rest`, both read by
 * whole words: a page in program memory or an echo goes from there to the transmitter without a copy in between. */
void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len);

#endif
