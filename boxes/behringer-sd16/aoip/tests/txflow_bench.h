/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What the tests of fw/txflow.c share: the registers of the gateware as far as flows are concerned, with what must never be written to them, and the requests of a receiver.
 * Included by test_txflow.c and test_txflow_two.c, each a program of its own. */
#ifndef TXFLOW_BENCH_H
#define TXFLOW_BENCH_H
#include "device.h"
#include "hal.h"
#include "net.h"
#include "platform.h"
#include "side.h"
#include "txflow.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The registers of the gateware, as far as flows are concerned. */
static struct { unsigned slots, samples, input[8]; uint8_t head[AUD_HEAD_LEN]; unsigned starts; int not_a, b; uint8_t head_b[AUD_HEAD_LEN]; unsigned stops_a; } hw[TX_FLOWS];

static void audio(unsigned n, uint32_t v)
{
    if (n == AUD_TX_FLOW) {
        unsigned f = v >> 8;
        int a = (v & 15) && !(v & AUD_TX_NOT_A), was = hw[f].slots && !hw[f].not_a;
        assert(f < TX_FLOWS);
        if (!was && a) hw[f].starts++;
        if (was && !a) hw[f].stops_a++;
        hw[f].not_a = !!(v & AUD_TX_NOT_A); hw[f].b = (v & 15) && v & AUD_TX_B;
        hw[f].slots = v & 15; hw[f].samples = v & 16 ? 16 : 8;
    } else if (n == AUD_TX_SLOT) hw[v >> 8 & 7].input[v >> 5 & 7] = slot_input(v);
    else if (n == AUD_TX_HEAD) {
        unsigned f = v >> 14, at = v >> 8 & 63;
        assert(f < TX_FLOWS && at < AUD_HEAD_LEN);
        assert(!hw[f].slots || hw[f].not_a || (at < 6 && hw[f].head[at] == (uint8_t)v));   /* never changed under a running flow */
        hw[f].head[at] = (uint8_t)v;
    } else if (n == AUD_TX_HEAD_B) {
        unsigned f = v >> 14, at = v >> 8 & 63;
        assert(f < TX_FLOWS && at < AUD_HEAD_LEN && !hw[f].b);           /* never while it sends there, not even the same */
        for (unsigned j = 0; at >= 26 && at < 30 && j < TX_FLOWS; j++)   /* our own address is there once for all flows (tx_head_b.v): another one while any flow plays on B
                                                                            would leave with the checksum of the old one */
            assert(!hw[j].b || hw[j].head_b[at] == (uint8_t)v);
        hw[f].head_b[at] = (uint8_t)v;
    } else assert(!"other registers are not ours");
}

static uint8_t req[200];
static unsigned put(unsigned at, uint32_t v, unsigned n) { while (n--) req[at++] = (uint8_t)(v >> 8 * n); return at; }

/* A request as real receivers send it: at our rate, 24 bit. */
static unsigned build(const uint8_t *ch, unsigned n, unsigned samples, uint32_t ip, unsigned port)
{
    unsigned more = 28 + 2 * n, target = more + 20 + 8, len = target + 8;
    memset(req, 0, sizeof req);
    put(0, 0x1102, 2); put(2, len, 2); put(4, 0x55aa, 2); put(6, 0x0100, 2);
    put(10, more + 20, 2); put(12, dev.rate->hz, 4); put(16, 24, 4); put(20, 1, 2); put(22, n, 2); put(24, target, 2);
    for (unsigned i = 0; i < n; i++) put(26 + 2 * i, ch[i], 2);
    put(26 + 2 * n, more, 2);
    put(more, 0x0a00, 2); put(more + 2, 2, 2); put(more + 4, samples, 2); put(more + 6, more + 24, 2);
    memcpy(req + more + 20, "amp\0a1\0", 7);
    put(target, 0x0802, 2); put(target + 2, port, 2); memcpy(req + target + 4, &ip, 4);
    return len;
}

/* Sends `len` bytes of req from `ip`; returns the result, 0 for silence. */
static unsigned ask(uint32_t ip, unsigned len, uint32_t ms)
{
    udp_in_t in = from(ip, 40000, PORT_FLOW, req, len);
    sent_n = 0;
    if (!txflow_request(&in, ms)) { assert(!sent_n); return 0; }
    assert(sent_n == 1 && sent[0].ip == ip && sent[0].port == 40000 && sent[0].from == PORT_FLOW);
    assert(rd16(sent[0].data + 2) == sent[0].len && !memcmp(sent[0].data, req, 2) && !memcmp(sent[0].data + 4, req + 4, 4));
    return rd16(sent[0].data + 8);
}

static unsigned handle_request(unsigned op, const uint8_t *handle, unsigned len)
{
    memset(req, 0, sizeof req);
    put(0, 0x1102, 2); put(2, len, 2); put(4, 7, 2); put(6, op, 2);
    memcpy(req + 10, handle, 6);
    return len;
}

static const uint32_t A = IPV4(169, 254, 60, 249), C = IPV4(169, 254, 61, 114);

/* The sum over the IPv4 header in `h`, as a receiver makes it: 0xffff if its checksum is right. */
static unsigned header_sum(const uint8_t *h)
{
    uint32_t sum = 0;
    for (unsigned i = 14; i < 34; i += 2) sum += rd16(h + i);
    while (sum >> 16) sum = (sum & 0xffff) + (sum >> 16);
    return sum;
}

static void bench_start(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff };
    device_init(mac, OUT_1_8);
    aud_hook = audio;
}

#endif
