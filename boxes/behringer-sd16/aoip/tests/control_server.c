/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Discovery, transmit control and the settings of a controller as a program, for clients written by others: reads lines, writes lines, touches no network.
 *
 * In:  <ms> <our port> <sender's address> <sender's port> <datagram in hexadecimal, - for none>
 * Out: <target address> <port> <our port> <datagram> <port that it left through, 0 A, 1 B> for each one sent, the periodic ones of this moment included, then a line with a dot.
 * A line "packets <flow> <delay> <late>": packets of a receive flow have come, the largest delay of them in samples, and how many were too late.
 * A line "switch <position>" starts again with the OUT switch there (device.h). Lines "clock <role> <locked>" set the clock (clock.h). A rate asked for is
 * "cable <port> <in>" plugs or pulls a cable: port B has none at the start, and is used at once. "over <port>": the datagrams come in there from now on. A rate asked for is
 * taken at once, as main.c does it, without its clock. After a restart asked for there is no link for a while, as in main.c. */
#include "address.h"
#include "arc.h"
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "info.h"
#include "mdns.h"
#include "net.h"
#include "platform.h"
#include "rx.h"
#include "side.h"
#include "txflow.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint32_t delays[RX_FLOWS];        /* what flow_delay.v holds of each flow: largest delay, late packets */
static void hw_look(unsigned n, uint32_t v)
{
    if (n != AUD_LOOK || !(v & AUD_LOOK_DELAY)) return;
    aud_reads[AUD_SEC] = delays[v & 7];
    delays[v & 7] = 0;
}

static void report(void)
{
    for (unsigned i = 0; i < sent_n; i++) {
        const sent_t *s = &sent[i];
        printf("%u.%u.%u.%u %u %u ", s->ip & 255, s->ip >> 8 & 255, s->ip >> 16 & 255, s->ip >> 24, s->port, s->from);
        for (unsigned k = 0; k < s->len; k++) printf("%02x", s->data[k]);
        printf(" %u\n", s->side);
    }
    puts(".");
    fflush(stdout);
    sent_n = 0;
}

int main(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff }, leader[8] = { 0, 0x1d, 0xc1, 0xa1, 0x72, 0x3c, 0, 1 };
    static char line[8192], hex[8000];
    unsigned ms, at, a, b, c, d, port, role, locked, over = SIDE_A, cable_a = 1;
    aud_hook = hw_look;
    device_init(mac, OUT_1_8);
    mdns_announce();
    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "clock %u %u", &role, &locked) == 2) {
            assert(role <= CLOCK_LEADER);
            clk = (clock_now_t){ .role = (uint8_t)role, .locked = (uint8_t)locked, .trim = -786, .err = 65536, .delay = 32768 };
            if (role == CLOCK_LEADER) memcpy(clk.leader, mac, 6);
            else if (role == CLOCK_FOLLOWER) memcpy(clk.leader, leader, 8);
            report();
            continue;
        }
        if (sscanf(line, "packets %u %u %u", &at, &a, &b) == 3) {
            assert(at < RX_FLOWS && a < 256);
            uint32_t most = delays[at] >> 16;
            delays[at] = (a > most ? a : most) << 16 | ((delays[at] & 0xffff) + b);
            report();
            continue;
        }
        if (sscanf(line, "over %u", &at) == 1) { assert(at < NET_PORTS); over = at; report(); continue; }
        if (sscanf(line, "cable %u %u", &at, &a) == 2) {
            assert(at < NET_PORTS);
            if (at) { our_ip(SIDE_B, a ? OUR_IP_B : 0); if (a && !side_told) side_told = OUR_IP_B; txflow_side_b(); } else cable_a = a;
            report();
            continue;
        }
        if (sscanf(line, "switch %u", &at) == 1) { device_init(mac, at); address_default(); report(); continue; }
        int right = sscanf(line, "%u %u %u.%u.%u.%u %u %7999s", &ms, &at, &a, &b, &c, &d, &port, hex) == 8;
        assert(right);
        static uint8_t data[4000];
        unsigned n = 0;
        for (unsigned v; hex[0] != '-' && sscanf(hex + 2 * n, "%2x", &v) == 1; n++) data[n] = (uint8_t)v;
        udp_in_t in = from(IPV4(a, b, c, d), port, at, data, n);
        net_use(over);
        in.to = net.ip;
        if (n && net.ip) switch (at) {
        case PORT_ARC: case PORT_CMC: arc_request(&in, ms); break;
        case PORT_FLOW: txflow_request(&in, ms); break;
        case PORT_MDNS: mdns_query(&in, ms); break;
        case PORT_INFO: info_request(&in, ms); break;
        default: assert(at >= PORT_TX_MEDIA); txflow_alive(at - PORT_TX_MEDIA, &in, ms);
        }
        net_use(SIDE_A);
        if (dev.next_rate) {
            dev.rate = dev.next_rate; dev.next_rate = 0;
            if (dev.rate->dbl && dev.latency_ns > LATENCY_MOST_DBL) dev.latency_ns = LATENCY_MOST_DBL;
            mdns_announce_all();
        }
        address_tick(ms, address_link((int)cable_a, ms));
        for (unsigned side = 0; side < NET_PORTS; side++) if (side_used(side)) {
            net_use(side);
            while (mdns_tick(ms)) { }
            while (info_tick(ms)) { }
            net_use(SIDE_A);
        }
        txflow_tick(ms);
        report();
    }
    return 0;
}
