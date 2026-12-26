/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/udp.c and igmp.c: frames of a real unit from the capture are taken and handed to the clock, ours have the same headers; whatever is
 * damaged or not for us is dropped; who gets which port; the groups that switches hear of. Argument: the capture. Nothing goes on a
 * network: net_send() keeps the frame. */
#include "arc.h"
#include "clock.h"
#include "igmp.h"
#include "info.h"
#include "mdns.h"
#include "net.h"
#include "net_arp.h"
#include "net_dhcp.h"
#include "net_linklocal.h"
#include "net_tcp.h"
#include "rx.h"
#include "side.h"
#include "txflow.h"
#include "util.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FRAME_ROOM (42 + PKT_MAX + 4)

/* The frame sent last. */
static uint8_t out[FRAME_ROOM]; static unsigned out_len, out_n;
void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len)
{
    (void)rest;
    assert(len <= sizeof out && n * 4 >= len);
    memcpy(out, head, len); out_len = len; out_n++;
}
void con_putc(char c) { (void)c; }
void arp_frame(const uint8_t *f, unsigned len) { (void)f; (void)len; }
void arp_ask(uint32_t ip, uint32_t from) { (void)ip; (void)from; }
void dhcp_reply(const uint8_t *f, unsigned n) { (void)f; (void)n; }
void dhcp_second(int link) { (void)link; }
void linklocal_second(int link) { (void)link; }
void tcp_segment(const uint8_t *f, unsigned n, uint32_t ms) { (void)f; (void)n; (void)ms; }
int tcp_tick(uint32_t ms) { (void)ms; return 0; }
void tcp_forget(void) { }

/* Who was called last, and with what. */
clock_now_t clk;
static char who[16]; static udp_in_t got; static unsigned calls;
static int note(const char *s, const udp_in_t *in) { strcpy(who, s); got = *in; calls++; return 0; }
int clock_packet(const udp_in_t *in, uint32_t ms) { (void)ms; return note("clock", in); }
int arc_request(const udp_in_t *in, uint32_t ms) { (void)ms; return note("arc", in); }
int txflow_request(const udp_in_t *in, uint32_t ms) { (void)ms; return note("flow", in); }
void txflow_alive(unsigned flow, const udp_in_t *in, uint32_t ms) { (void)ms; char s[16]; snprintf(s, sizeof s, "alive%u", flow); note(s, in); }
void rx_mdns(const udp_in_t *in, uint32_t ms) { (void)ms; note("rx_mdns", in); }
void mdns_query(const udp_in_t *in, uint32_t ms) { (void)ms; note("mdns", in); }
int info_request(const udp_in_t *in, uint32_t ms) { (void)ms; return note("info", in); }
void rx_reply(const udp_in_t *in, uint32_t ms) { (void)ms; note("rx_reply", in); }

/* A block of the exact size: a read past its end is seen. */
static int give(const uint8_t *f, unsigned len)
{
    uint8_t *x = malloc(len ? len : 1);
    memcpy(x, f, len);
    who[0] = 0;
    int r = udp_frame(x, len, 77, 5);
    free(x);
    return r;
}

static uint32_t le32(const uint8_t *p) { return get32(p); }
static const uint32_t OUR_IP = IPV4(169, 254, 7, 9);

static void capture(const char *name)
{
    static uint8_t d[1 << 16];
    FILE *f = fopen(name, "rb");
    assert(f);
    size_t n = fread(d, 1, sizeof d, f), o = 24;
    unsigned frames = 0;
    fclose(f);
    for (; o + 16 <= n; o += 16 + le32(d + o + 8), frames++) {
        const uint8_t *p = d + o + 16;
        unsigned len = le32(d + o + 8), udp = len - 42;
        assert(give(p, len) == 1 && !strcmp(who, "clock") && got.at == (udp == 124 ? 319 : 320) && got.len == udp && got.pos == 77);
        assert(got.ip == IPV4(169, 254, 61, 114) && got.to == GROUP_PTP);
        /* sent by us with his address: the same frame, but for the number of the packet, "do not cut" and the priority of the Follow_Up */
        uint8_t mac[6], want[256];
        memcpy(mac, net.mac, 6); memcpy(net.mac, p + 6, 6); net.ip = got.ip;
        memcpy(udp_data(), p + 42, udp);
        udp_group(GROUP_PTP, got.at, got.port, udp);      /* real units send from a port of their own choice */
        memcpy(net.mac, mac, 6); net.ip = OUR_IP;
        memcpy(want, p, len);
        assert(p[15] == (udp == 124 ? 0xe0 : 0xb8) && net_sum(out + 14, 20, 0) == 0xffff);
        want[15] = 0xe0; want[18] = want[19] = 0; want[20] = 0x40; memcpy(want + 24, out + 24, 2);
        assert(out_len == len && !memcmp(out, want, len));
        if (frames) continue;
        for (unsigned i = 0; i < len; i++) assert(!give(p, i) || !who[0]);
        for (unsigned i = 0; i < len; i++) {             /* any bit wrong: nobody gets it, but where no checksum covers it */
            uint8_t x[256]; memcpy(x, p, len); x[i] ^= 0x10;
            give(x, len);
            assert(!who[0] || i < 12);
        }
    }
    assert(frames == 116);
}

/* A datagram from another unit to ours, with the headers that udp.c itself makes. */
static unsigned make(uint8_t *f, uint32_t to, unsigned port, const void *data, unsigned len)
{
    static const uint8_t him[6] = { 2, 9, 9, 9, 9, 9 };
    uint8_t mac[6];
    memcpy(mac, net.mac, 6); memcpy(net.mac, him, 6); net.ip = IPV4(169, 254, 1, 1);
    memcpy(udp_data(), data, len);
    if ((to & 0xf0) == 0xe0) udp_group(to, port, 1234, len); else udp_send(mac, to, port, 1234, len);
    memcpy(net.mac, mac, 6); net.ip = OUR_IP;
    memcpy(f, out, out_len);
    return out_len;
}
static void resum(uint8_t *f) { put16(f + 24, 0); put16(f + 24, ~net_sum(f + 14, 20, 0)); }

static void ports(void)
{
    static const struct { unsigned port; const char *who; } table[] = {
        { 319, "clock" }, { 320, "clock" }, { 4440, "arc" }, { 8800, "arc" }, { 4455, "flow" }, { 8700, "info" }, { 14592, "rx_reply" },
        { 14848, "alive0" }, { 14855, "alive7" }, { 14856, "" }, { 14847, "" }, { 5353, "mdns" }, { 321, "" }, { 0, "" }, { 80, "" }, { 65535, "" },
    };
    uint8_t f[FRAME_ROOM], data[600];
    unsigned len;
    memset(data, 0, sizeof data);
    for (unsigned i = 0; i < sizeof table / sizeof *table; i++) {
        len = make(f, OUR_IP, table[i].port, data, 12);
        assert(give(f, len) == 1 && !strcmp(who, table[i].who));
        if (who[0]) assert(got.port == 1234 && got.at == table[i].port && got.ip == IPV4(169, 254, 1, 1) && got.len == 12);
    }
    data[2] = 0x84; len = make(f, GROUP_MDNS, 5353, data, 600);
    assert(f[22] == 255 && give(f, len) == 1 && !strcmp(who, "rx_mdns") && got.len == 600);
    len = make(f, GROUP_MDNS, 5353, data, 1); assert(give(f, len) == 1 && !strcmp(who, "mdns"));
    len = make(f, OUR_IP, 68, data, 300); assert(give(f, len) == 0 && !who[0]);
    /* not for us, or no datagram that anybody may take */
    len = make(f, OUR_IP, 4440, data, 12);
    uint8_t x[FRAME_ROOM];
#define WITH(what, result) do { memcpy(x, f, len); what; resum(x); assert(give(x, len) == (result) && !who[0]); } while (0)
    WITH(x[33] ^= 1, 1);                                 /* another address, */
    WITH(x[26] = 0, 1); WITH(x[26] = 127, 1); WITH(x[26] = 224, 1);      /* a sender that cannot be one, */
    WITH(memset(x, 0xff, 6), 1);                         /* everybody, */
    WITH(x[6] |= 1, 0); WITH(memcpy(x + 6, dev.mac, 6), 0);              /* from a group, from ourselves, */
    WITH(x[20] = 0x20, 0); WITH(x[21] = 1, 0);           /* pieces, */
    WITH(x[23] = 6, 0); WITH(x[14] = 0x46, 1); WITH(x[14] = 0x44, 0); WITH(x[14] = 0x65, 0); WITH(x[17]++, 0); WITH(x[39]++, 1);
    memcpy(x, f, len); x[25] ^= 1; assert(give(x, len) == 1 && !who[0]);  /* IP checksum */
    memcpy(x, f, len); put16(x + 40, 0); assert(give(x, len) == 1 && !strcmp(who, "arc"));      /* no UDP checksum is right */
    net.ip = 0; assert(give(f, len) == 1 && !who[0]); net.ip = OUR_IP;
    /* an answer goes back where the question came from */
    assert(give(f, len) == 1 && !strcmp(who, "arc"));
    udp_in_t in = got; in.mac = f + 6;
    udp_reply(&in, 3);
    assert(out_len == 45 && !memcmp(out, f + 6, 6) && !memcmp(out + 6, dev.mac, 6) && !memcmp(out + 30, f + 26, 4) && out[22] == 64 && out[15] == 0);
    assert(be16(out + 34) == 4440 && be16(out + 36) == 1234 && be16(out + 38) == 11);
}

/* The next frame of igmp_tick() at `ms`, as type and group; 0: none. */
static uint32_t group; static unsigned type;
static unsigned said(uint32_t ms)
{
    unsigned n = out_n, r = (unsigned)igmp_tick(ms);
    assert(out_n - n == r);
    if (!r) return 0;
    assert(out_len == 46 && !memcmp(out + 12, "\x08\0\x46\xc0\0\x20", 6) && out[22] == 1 && out[23] == 2 && !memcmp(out + 34, "\x94\x04\0\0", 4));
    assert(net_sum(out + 14, 24, 0) == 0xffff && net_sum(out + 38, 8, 0) == 0xffff && !memcmp(out, "\x01\0\x5e", 3));
    assert(out[3] == (out[31] & 0x7f) && out[4] == out[32] && out[5] == out[33]);
    type = out[38]; group = get32(out + 42);
    assert(get32(out + 30) == (type == 0x17 ? IPV4(224, 0, 0, 2) : group));
    return type;
}

static unsigned count(uint32_t from, uint32_t to, uint32_t which)
{
    unsigned n = 0;
    for (uint32_t ms = from; ms != to; ms++) if (said(ms) == 0x16 && group == which) n++;
    return n;
}

static void query(uint32_t which, uint32_t ms)
{
    uint8_t f[64] = { 1, 0, 0x5e, 0, 0, 1, 2, 9, 9, 9, 9, 9, 8, 0, 0x46, 0, 0, 32, 0, 0, 0, 0, 1, 2, 0, 0, 0, 0, 0, 0, 224, 0, 0, 1, 0x94, 4, 0, 0, 0x11, 10 };
    put32(f + 42, which);
    put16(f + 24, ~net_sum(f + 14, 24, 0)); put16(f + 40, ~net_sum(f + 38, 8, 0));
    assert(udp_frame(f, 60, 0, ms) == 1);                /* from 0.0.0.0, with padding, with the option */
}

static void groups(void)
{
    const uint32_t A = IPV4(239, 255, 201, 92), B = IPV4(239, 255, 1, 200);
    uint32_t t = 0xffffff00u;                            /* the time wraps */
    igmp_tick(t);
    assert(!said(t));
    igmp_want(IGMP_CLOCK, GROUP_PTP);
    assert(said(t) == 0x16 && group == GROUP_PTP && !said(t + 500));
    assert(count(t + 501, t + 30000, GROUP_PTP) == 2 && count(t + 30000, t + 150000, GROUP_PTP) == 2);
    t += 150000;
    igmp_want(1, A); igmp_want(2, A); igmp_want(1, A);
    assert(count(t, t + 5000, A) == 6);
    t += 5000; query(0, t);
    assert(count(t, t + 300, A) == 2);
    t += 300; query(GROUP_PTP, t); query(B, t);
    assert(count(t, t + 300, GROUP_PTP) == 1);
    t += 300; query(A, t); assert(count(t, t + 300, A) == 2);
    t += 300; igmp_want(1, B);                           /* still wanted by place 2 */
    assert(said(t) == 0x16 && group == B);
    igmp_want(2, 0); assert(said(t) == 0x17 && group == A);
    assert(count(t, t + 70000, A) == 0);
    t += 70000; igmp_restart(0);
    assert(count(t, t + 3000, GROUP_PTP) == 3);
    igmp_message((const uint8_t *)"\x11", 1, t);
}

/* Two networks: what comes in on B is for our address there, the answer leaves with it, and as long as B is not used nobody hears of anything. Each port has its own groups. */
static void second_port(void)
{
    const uint32_t B = IPV4(172, 31, 1, 2), A = IPV4(239, 255, 7, 7);
    uint8_t f[FRAME_ROOM], data[12] = { 0 };
    net.ips[SIDE_A] = OUR_IP; net.ips[SIDE_B] = B;
    net_use(SIDE_B);
    assert(net.ip == B && !net.talks && !memcmp(net.mac, "\2\x53\x3e\1\2\3", 6));
    for (side_b_used = 0; side_b_used < 2; side_b_used++) {
        net_use(SIDE_B);
        unsigned len = make(f, B, 4440, data, 12);
        net_use(SIDE_B);
        assert(give(f, len) == 1 && !strcmp(who, side_b_used ? "arc" : ""));
        len = make(f, OUR_IP, 4440, data, 12);
        net_use(SIDE_B);
        assert(give(f, len) == 1 && !who[0]);            /* the address of A is none here */
    }
    side_b_used = 1; net_use(SIDE_B);
    udp_in_t in = { f + 6, IPV4(172, 31, 9, 9), B, 1234, 4440, data, 12, 0 };
    udp_reply(&in, 3);
    assert(!memcmp(out + 6, net.mac, 6) && get32(out + 26) == B && get32(out + 30) == in.ip);
    /* Groups of B are said on B alone, with its address, and asked for there. */
    uint32_t t = 0x10000000;
    net_use(SIDE_A); while (igmp_tick(t)) { }
    igmp_want(IGMP_PLACES + 3, A);
    assert(!said(t));
    net_use(SIDE_B);
    assert(said(t) == 0x16 && group == A && get32(out + 26) == B);
    assert(count(t + 1, t + 5000, A) == 2);
    net_use(SIDE_A); assert(count(t + 5000, t + 9000, A) == 0);
    net_use(SIDE_B); igmp_restart(SIDE_B); assert(said(t + 9000) == 0x16);
    igmp_want(IGMP_PLACES + 3, 0); assert(said(t + 9001) == 0x17 && group == A);
    net_use(SIDE_A);
    side_b_used = 0; net.ips[SIDE_B] = 0;
}

int main(int argc, char **argv)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 1, 2, 3 };
    device_init(mac, OUT_1_8);
    static uint32_t frame[(42 + PKT_MAX + 3) / 4];      /* in the unit: the frame of the transmitter */
    net_init(&dev, frame, 1);
    net.ip = OUR_IP;
    capture(argc > 1 ? argv[1] : "");
    ports(); groups(); second_port();
    net.ip = OUR_IP;
    srand(1);
    for (int k = 0; k < 300000; k++) {                   /* anything: nothing is read outside */
        uint8_t f[200]; unsigned len = (unsigned)rand() % 200;
        for (unsigned i = 0; i < len; i++) f[i] = (uint8_t)rand();
        if (len > 34) { put16(f + 12, 0x0008); f[14] = 0x45 + rand() % 3; put16(f + 16, swap16(len - 14 + (unsigned)rand() % 3)); f[20] = f[21] = 0; f[23] = rand() % 2 ? 17 : 2; if (f[14] == 0x45) resum(f); }
        give(f, len);
    }
    puts("udp: headers as those of a real unit, 116 frames of it taken, damaged and foreign ones not; groups announced, repeated and left");
    return 0;
}
