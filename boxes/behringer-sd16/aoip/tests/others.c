/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What the parts beside discovery, transmit control and settings provide, for the tests of these alone: clock, address by itself, peaks,
 * outputs. */
#include "clock.h"
#include "net.h"
#include "net_arp.h"
#include "net_dhcp.h"
#include "net_linklocal.h"
#include "net_tcp.h"
#include "peaks.h"
#include "platform.h"
#include "rx.h"

clock_now_t clk;
uint8_t rx_changes;
/* By role: listens, follows, leads, the same on both networks. */
unsigned clock_state(unsigned side) { (void)side; return clk.role == CLOCK_SEARCH ? 4 : clk.role == CLOCK_FOLLOWER ? 9 : 6; }

/* The address by itself: always the same one, as long as there is a link. */
void net_set_ip(uint32_t ip) { our_ip(net.port, ip); }
void net_tick(uint32_t ms, int link) { (void)ms; net_set_ip(link ? OUR_IP : 0); }
void dhcp_second(int link) { if (!link) net_set_ip(0); }
void linklocal_second(int link) { (void)link; }
int tcp_tick(uint32_t ms) { (void)ms; return 0; }
/* On B nobody gives addresses: ours is of our own choice. */
uint32_t dhcp_lease(uint32_t *mask, uint32_t *router) { if (net.port) return 0; *mask = IPV4(255, 255, 255, 0); *router = IPV4(198, 51, 100, 1); return 1; }
/* As the gateware counts: inputs 3 and 6, and output 1, which is channel 16 on every box. */
uint32_t peaks_take(unsigned ch) { return ch == 2 ? 0x7fffff : ch == 5 ? 0x0fffff : ch == SG_NPRE ? 0x3fffff : 0; }

uint32_t rx_bytes(unsigned side) { return 801000 + side; }
void rx_clear(uint32_t ms) { (void)ms; rx_changes++; }

/* An answer that shows that the request came here. */
unsigned rx_arc(msg_t *m, unsigned op, const uint8_t *req, unsigned len, uint32_t ms)
{
    (void)req; (void)ms;
    msg_put(m, op, 2); msg_put(m, len, 2);
    return MSG_OK;
}
