/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What single calls cost the processor: the program of sim/tb_cost.v, which runs it on the processor and its memories alone and
 * measures the time between the marks in R_DBG(0). The calls are those that set the longest turns of the main loop
 * (docs/interfaces.md, rule 5): the largest discovery packet that we build, and the discovery traffic of other units, which is
 * most of what a network with many units brings us. No network and no audio block: what the modules send ends here. */
#include "clock.h"
#include "device.h"
#include "dns.h"
#include "hal.h"
#include "igmp.h"
#include "info.h"
#include "mdns.h"
#include "net.h"
#include "net_arp.h"
#include "rx_parts.h"
#include "util.h"

struct net net;
clock_now_t clk;
static uint32_t frame[(42 + PKT_MAX + 3) / 4 + 1];
static uint8_t q[PKT_MAX];
static unsigned sent_len;

/* One measured call: the bench times what lies between the mark of a step and the 0 behind it. */
#define STEP(n, call) do { R_DBG(0) = (n); call; R_DBG(0) = 0; } while (0)

uint8_t *udp_data(void) { return (uint8_t *)frame + 42; }
void udp_group(uint32_t group, unsigned port, unsigned from, unsigned len) { (void)group; (void)port; (void)from; sent_len = len; }
void udp_send(const uint8_t *mac, uint32_t ip, unsigned port, unsigned from, unsigned len) { (void)mac; (void)ip; (void)port; (void)from; (void)len; }
void con_putc(char c) { R_CONSOLE = (uint8_t)c; }
void aud_write(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t aud_read(unsigned n) { (void)n; return 0; }
void arp_ask(uint32_t sender, uint32_t target) { (void)sender; (void)target; }
void igmp_want(unsigned place, uint32_t group) { (void)place; (void)group; }
void udp_reply(const udp_in_t *in, unsigned len) { (void)in; (void)len; }
void info_changed(unsigned type) { (void)type; }

/* A query with `n` questions for the records of channels of `unit`, the service written once, as real queries have it. Returns its
 * length. */
static unsigned others(unsigned n, const char *unit)
{
    unsigned at = DNS_HEAD, service = 0, l = (unsigned)strlen(unit);
    memset(q, 0, sizeof q);
    q[5] = (uint8_t)n;
    for (unsigned i = 0; i < n; i++) {
        q[at] = (uint8_t)(3 + l); channel_name(i % 16 + 1, (char *)q + at + 1); q[at + 3] = '@';
        memcpy(q + at + 4, unit, l); at += 4 + l;
        if (!service) { service = at; at += dns_put(q + at, "_netaudio-chan._udp.local"); }
        else { q[at++] = 0xc0; q[at++] = (uint8_t)service; }
        q[at + 1] = DNS_TXT; q[at + 3] = 1; at += 4;
    }
    return at;
}

int main(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0x12, 0x34, 0x56 }, peer[6] = { 2, 0, 0, 0, 0, 9 };
    udp_in_t in = { peer, IPV4(169, 254, 7, 20), GROUP_MDNS, PORT_MDNS, PORT_MDNS, q, 0, 0 };
    char unit[NAME_MAX_LEN], channel[3];
    unsigned wrong = 0;
    device_init(mac, OUT_1_8);
    net.dev = &dev;
    net.ips[0] = IPV4(169, 254, 7, 9);
    net_use(0);

    /* 1: the list of our 16 channels, the largest packet of the discovery. */
    in.len = DNS_HEAD + dns_put(q + DNS_HEAD, "_netaudio-chan._udp.local") + 4;
    q[5] = 1; q[in.len - 3] = DNS_PTR; q[in.len - 1] = 1;
    mdns_query(&in, 0);
    STEP(1, wrong |= !mdns_tick(0));
    wrong |= sent_len < 500;

    /* 2, 3: 32 questions in a packet for channels of another unit; of one whose name differs from ours in its last letter only. */
    in.len = others(32, "RedNetA16R");
    STEP(2, mdns_query(&in, 0));
    memcpy(unit, dev.name, NAME_MAX_LEN); unit[strlen(unit) - 1] ^= 1;
    in.len = others(32, unit);
    STEP(3, mdns_query(&in, 0));
    wrong |= (unsigned)mdns_tick(0) << 1;                                /* nothing of them was for us */

    /* 4, 5: a response of another unit, the packet of step 1 where it lies, while our 8 outputs search for one sender that is away;
     * for 8 of them. */
    in.data = udp_data(); in.len = sent_len;
    for (unsigned o = 0; o < RX_CHANNELS; o++) { channel_name(o + 1, channel); rx_set(o, channel, "Absent", 0); }
    STEP(4, rx_mdns(&in, 0));
    for (unsigned o = 0; o < RX_CHANNELS; o++) { memcpy(unit, "Absent-0", 9); unit[7] += (char)o; rx_set(o, "01", unit, 0); }
    STEP(5, rx_mdns(&in, 0));
    for (unsigned o = 0; o < RX_CHANNELS; o++) wrong |= (unsigned)(rx_out[o].state != RX_SEARCH) << 2;
    R_DBG(1) = wrong;
    R_DBG(0) = 6;
    for (;;) { }
}
