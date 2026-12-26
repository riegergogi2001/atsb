/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Multicast flows of ours, made and ended by a controller: the requests as netaudio builds them, the header that the gateware gets against
 * the packet of a real unit, and the records through our own receiver (rx_find.c), which must find and accept them. */
#include "arc.h"
#include "device.h"
#include "dns.h"
#include "hal.h"
#include "mdns.h"
#include "names.h"
#include "net.h"
#include "platform.h"
#include "rx_parts.h"
#include "txflow.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct { unsigned slots, samples, input[8]; uint8_t head[AUD_HEAD_LEN]; } hw[TX_FLOWS];
static void audio(unsigned n, uint32_t v)
{
    if (n == AUD_TX_FLOW) { hw[v >> 8].slots = v & 15; hw[v >> 8].samples = v & 16 ? 16 : 8; }
    else if (n == AUD_TX_SLOT) hw[v >> 8 & 7].input[v >> 5 & 7] = slot_input(v);
    else if (n == AUD_TX_HEAD) { assert(!hw[v >> 14].slots); hw[v >> 14].head[v >> 8 & 63] = (uint8_t)v; }   /* never under a running flow */
}

static uint8_t req[300];
static unsigned put(unsigned at, uint32_t v, unsigned n) { while (n--) req[at++] = (uint8_t)(v >> 8 * n); return at; }
static const uint32_t CTL = IPV4(169, 254, 7, 50);

static unsigned arc(unsigned len)
{
    udp_in_t in = from(CTL, 50000, PORT_ARC, req, len);
    put(2, len, 2);
    sent_n = 0;
    assert(arc_request(&in, 1000) && sent_n == 1 && rd16(sent[0].data + 2) == sent[0].len);
    return rd16(sent[0].data + 8);
}

/* 0x2201 as netaudio's build_create_tx_flow() writes it, version 0x2729: one record at 16. */
static unsigned make(unsigned id, const uint8_t *ch, unsigned n)
{
    unsigned at;
    memset(req, 0, sizeof req);
    put(0, 0x2729, 2); put(4, 0x1234, 2); put(6, 0x2201, 2);
    put(10, 0x0101, 2); put(12, 16, 2); put(16, id, 2); put(18, 2, 2); put(30, n, 2);
    for (at = 32; at < 32 + 2 * n; at += 2) put(at, ch[(at - 32) / 2], 2);
    put(at, at + 4, 2); put(at + 4, 0x0a00, 2); put(at + 20, 1, 2);
    return arc(at + 24);
}
static unsigned end(unsigned id)
{
    memset(req, 0, sizeof req);
    put(0, 0x2729, 2); put(4, 0x1235, 2); put(6, 0x2202, 2); put(10, 1, 2); put(14, id, 2);
    return arc(16);
}
static unsigned start(const uint8_t *ch, unsigned n, uint32_t ip, unsigned port)
{
    unsigned more = 28 + 2 * n, target = more + 20, len = target + 8;
    memset(req, 0, sizeof req);
    put(0, 0x1102, 2); put(2, len, 2); put(6, 0x0100, 2); put(12, dev.rate->hz, 4); put(16, 24, 4); put(20, 1, 2); put(22, n, 2); put(24, target, 2);
    for (unsigned i = 0; i < n; i++) put(26 + 2 * i, ch[i], 2);
    put(26 + 2 * n, more, 2); put(more, 0x0a00, 2); put(more + 4, 16, 2);
    put(target, 0x0802, 2); put(target + 2, port, 2); memcpy(req + target + 4, &ip, 4);
    udp_in_t in = from(ip, 40000, PORT_FLOW, req, len);
    sent_n = 0;
    assert(txflow_request(&in, 1000));
    return rd16(sent[0].data + 8);
}

/* Two inputs, 1 and 2, get names from a controller (0x2013). */
static int names(const char *one, const char *two)
{
    unsigned n = 24;
    memset(req, 0, sizeof req);
    put(0, 0x2809, 2); put(6, 0x2013, 2); put(10, 0x0202, 2); put(14, 1, 2); put(16, n, 2); put(20, 2, 2);
    strcpy((char *)req + n, one); n += (unsigned)strlen(one) + 1;
    put(22, n, 2); strcpy((char *)req + n, two); n += (unsigned)strlen(two) + 1;
    return arc(n) == MSG_OK;
}

/* Counts the packet just sent if its SRV record, the one after a PTR or the first, is that of `label`: as taken back or as there. */
static void said(const char *label, unsigned *back, unsigned *there)
{
    const uint8_t *d = sent[0].data;
    unsigned at = DNS_HEAD, n = rd16(d + 6);
    while (n--) {
        unsigned rest = dns_skip(d, sent[0].len, at), name = d[at] >= 0xc0 ? rd16(d + at) & 0x3fff : at;
        if (rd16(d + rest) == DNS_SRV && d[name] == strlen(label) && !memcmp(d + name + 1, label, strlen(label))) { if (rd32(d + rest + 4)) ++*there; else ++*back; }
        at = rest + 10 + rd16(d + rest + 8);
    }
}

/* Everything that discovery has to say now, each packet through our own receiver: the record of `name`. */
static int find(const char *name, int bundle, rx_rec_t *r, uint32_t *ms)
{
    int there = 0;
    for (uint32_t t = *ms; t < *ms + 3000; t++) for (sent_n = 0; mdns_tick(t); sent_n = 0) {
        rx_rec_t one;
        udp_in_t in = from(net.ip, PORT_MDNS, PORT_MDNS, sent[0].data, sent[0].len);
        if (rx_read(&in, name, dev.name, bundle, &one) == RX_THERE) { *r = one; there++; }
    }
    *ms += 3000;
    return there;
}

/* Two multicast flows of 8 channels that share no input. An SD8 has 8 in all: each of its flows has 4 of them, some twice; the last one is in the last place, as here. */
#ifdef BOX_SD8
#define LOW     { 1, 2, 3, 4, 1, 2, 3, 4 }
#define HIGH    { 5, 6, 7, 5, 6, 7, 5, 8 }
#define BETWEEN 1                        /* with 8 an input of each */
#define LAST    "08"
#else
#define LOW     { 1, 2, 3, 4, 5, 6, 7, 8 }
#define HIGH    { 9, 10, 11, 12, 13, 14, 15, 16 }
#define BETWEEN 9
#define LAST    "16"
#endif

int main(int argc, char **argv)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff }, low[8] = LOW, high[8] = HIGH;
    static const uint8_t four[4] = { 1, 2, 3, 4 }, mixed[8] = { 8, BETWEEN, 0, 0, TX_CHANNELS, TX_CHANNELS + 1, 255, 3 };
    uint32_t ms = 10000;
    rx_rec_t r;
    device_init(mac, OUT_1_8);
    aud_hook = audio;

    /* What we can do: 0x0030. */
    memset(req, 0, sizeof req); put(0, 0x2729, 2); put(6, 0x1000, 2);
    assert(arc(10) == MSG_OK && rd16(sent[0].data + 10) == 0x0030);

    /* Two receivers at 96 kHz take inputs 1 to 4 and 8, 9 (of an SD8 8, 1); then a controller makes a flow of 1 to 8 (1 to 4): the first one makes room. */
    dev.rate = &rates[3];
    assert(start(four, 4, IPV4(169, 254, 7, 60), 14336) == MSG_OK && start(mixed, 4, IPV4(169, 254, 7, 61), 14336) == MSG_OK);
    assert(hw[0].slots == 4 && hw[1].slots == 4);
    assert(make(8, low, 8) == MSG_OK && sent[0].len == 16 && rd16(sent[0].data + 10) == 1 && rd16(sent[0].data + 14) == 8);
    assert(!hw[0].slots && hw[1].slots == 4 && hw[7].slots == 8 && hw[7].samples == 16 && txflow[7].group);
    for (unsigned i = 0; i < 8; i++) assert(hw[7].input[i] == low[i]);
    /* The header, against the packet of a real unit (tests/captures/dante_audio_multicast.pcap): group address, 32 hops, priority 46, port. */
    const uint8_t *h = hw[7].head;
    uint32_t group = txflow[7].ip, sum = 0;
    for (unsigned i = 14; i < 34; i += 2) sum += rd16(h + i);
    while (sum >> 16) sum = (sum & 0xffff) + (sum >> 16);
    assert(sum == 0xffff && (group & 0xffff) == IPV4(239, 255, 0, 0) && (group >> 16 & 255) - 1 < 254);
    assert(!memcmp(h, "\x01\x00\x5e\x7f", 4) && h[4] == (group >> 16 & 255) && h[5] == group >> 24 && !memcmp(h + 6, dev.mac, 6));
    assert(rd16(h + 12) == 0x0800 && rd16(h + 14) == 0x45b8 && rd16(h + 16) == 28 + 9 + 384 && rd32(h + 18) == 0x4000 && rd16(h + 22) == 0x2011);
    assert(!memcmp(h + 26, &net.ip, 4) && !memcmp(h + 30, &group, 4) && rd16(h + 36) == 4321 && rd16(h + 38) == 401 && !rd16(h + 40) && h[42] == 2);
    /* The second half; a third flow has no room at this rate, nor has a flow whose number is taken, or none. */
    assert(make(7, high, 8) == MSG_OK && hw[6].slots == 8 && txflow[6].ip != group);
    assert(make(6, low, 8) == 0x0315 && make(7, low, 2) == 0x0315 && make(0, low, 2) == 0x0301 && make(9, low, 2) == 0x0301 && !hw[5].slots);

    /* The list of flows: kind 2, the group and its port. */
    memset(req, 0, sizeof req); put(0, 0x2729, 2); put(6, 0x2200, 2); put(11, 1, 1); put(12, 1, 2);
    assert(arc(16) == MSG_OK && sent[0].data[11] == 3);
    unsigned at = rd16(sent[0].data + 12 + 2 * 2), to = rd16(sent[0].data + at + 16);
    assert(rd16(sent[0].data + at) == 8 && rd16(sent[0].data + at + 2) == 2 && rd16(sent[0].data + at + 14) == 8 && !(at & 3) && !(to & 3));
    assert(rd16(sent[0].data + to) == 0x0802 && rd16(sent[0].data + to + 2) == 4321 && !memcmp(sent[0].data + to + 4, &group, 4));

    /* Our own receiver: the channel names its flow and position, the flow its group; all as rx.c wants it. */
    assert(find("03", 0, &r, &ms) == 3 && r.pos == 3 && !strcmp(r.bundle, "8") && r.bits24 && r.v[REC_RATE] == 96000 && r.v[REC_ID] == 3);
    mdns_announce();
    assert(find("8", 1, &r, &ms) == 3 && r.v[REC_GROUP] == group && r.v[REC_PORT0] == PORT_MEDIA_GROUP && r.v[REC_NCHAN] == 8 && r.v[REC_FPP] == 16);
    assert(r.v[REC_ID] == 8 && r.v[REC_RATE] == 96000 && r.bits24 && r.v[REC_LATENCY] == 1000000 && r.port == PORT_MEDIA_GROUP);
    mdns_announce();
    assert(find(LAST, 0, &r, &ms) == 3 && r.pos == 8 && !strcmp(r.bundle, "7"));

    /* Nobody repeats a request for such a flow: it lives on, through a new address too, from which it is sent then. */
    txflow_tick(ms + 3600000u);
    our_ip(0, 0); txflow_reset();
    assert(!hw[7].slots && !hw[6].slots && txflow[7].group && !hw[1].slots && !txflow[1].slots);
    our_ip(0, IPV4(169, 254, 7, 10)); txflow_reset();
    assert(hw[7].slots == 8 && hw[6].slots == 8 && !memcmp(hw[7].head + 26, &net.ip, 4) && txflow[7].ip == group);

    /* 48 kHz has room for four of them, 96 kHz for two: the highest numbers stay. */
    dev.rate = &rates[1]; txflow_reset();
    assert(make(6, low, 8) == MSG_OK && make(5, high, 8) == MSG_OK && make(4, low, 1) == 0x0315);
    dev.rate = &rates[3]; txflow_reset();
    assert(hw[7].slots && hw[6].slots && !hw[5].slots && !hw[4].slots && !txflow[5].group && !txflow[4].group);

    /* The end: the record is taken back, the channel names no flow any more; ending it again is no error. */
    assert(end(8) == MSG_OK && sent[0].len == 10 && !hw[7].slots && !txflow[7].slots && end(8) == MSG_OK && end(1) == MSG_OK && end(77) == MSG_OK);
    assert(!find("8", 1, &r, &ms));
    mdns_announce();
    assert(find("03", 0, &r, &ms) == 3 && !r.pos && find(LAST, 0, &r, &ms) == 0);
    /* The unit gets another name: the record of the flow is taken back under the old one and said under the new one. */
    dev.rate = &rates[3]; txflow_reset();
    assert(make(8, low, 8) == MSG_OK && find("8", 1, &r, &ms) == 3);
    names_unit("Stage1");
    unsigned back = 0, again = 0, other = 0;
    for (uint32_t t = ms; t < ms + 3000; t++) for (sent_n = 0; mdns_tick(t); sent_n = 0) said("8@" BOX_NAME "-a00bff", &back, &other), said("8@Stage1", &other, &again);
    ms += 3000;
    assert(back == 1 && again == 3 && !other);
    /* A flow has ended, and before its record is taken back two inputs get other names: it is taken back all the same. */
    assert(names("Vox", "Kick") && find("Kick", 0, &r, &ms) == 1);
    assert(end(8) == MSG_OK && names("Vox2", "Kick") && names("Vox2", "Kick2"));
    back = again = 0;
    for (uint32_t t = ms; t < ms + 3000; t++) for (sent_n = 0; mdns_tick(t); sent_n = 0) said("8@Stage1", &back, &again);
    ms += 3000;
    assert(back == 1 && !again);
    names_clear();
    find("8", 1, &r, &ms);

    /* Somebody makes and ends a flow without a pause: the unit does not announce itself more than once a second for it, but it does say
     * the last state. */
    unsigned packets = 0;
    for (uint32_t t = ms; t < ms + 10000; t++) {
        if (t % 20 == 0) assert(make(8, low, 8) == MSG_OK);
        if (t % 20 == 10) assert(end(8) == MSG_OK);
        for (sent_n = 0; mdns_tick(t); sent_n = 0) said("01@" BOX_NAME "-a00bff", &other, &packets);
    }
    ms += 10000;
    assert(packets >= 9 && packets <= 11);
    assert(find("03", 0, &r, &ms) >= 2 && !r.pos);

    /* A flow to a receiver is not a controller's to end. */
    dev.rate = &rates[1]; txflow_reset();
    assert(start(four, 4, IPV4(169, 254, 7, 60), 14336) == MSG_OK && hw[0].slots == 4 && end(1) == MSG_OK && hw[0].slots == 4);
    txflow_group_end(0);
    assert(!hw[6].slots && hw[0].slots == 4);

    /* 0 is no flow. For the unit itself it means all of them: a controller that sends it must not end the others. */
    assert(make(8, low, 8) == MSG_OK && end(0) == MSG_OK && txflow[7].group && hw[7].slots == 8 && end(8) == MSG_OK && !hw[7].slots);

    /* Damaged and random requests: nothing is read or written outside (the sanitizers), no flow but to a group of ours. */
    unsigned n = argc > 1 ? (unsigned)atoi(argv[1]) : 300000;
    srand(1);
    for (unsigned i = 0; i < n; i++) {
        unsigned len = 10 + (unsigned)rand() % 60;
        uint8_t *exact = malloc(len);
        memset(req, 0, sizeof req);
        make(1 + (unsigned)rand() % 9, rand() & 1 ? low : mixed, 1 + (unsigned)rand() % 8);
        if (rand() & 1) put(6, 0x2202, 2);
        for (unsigned k = (unsigned)rand() % 4; k--; ) req[10 + (unsigned)rand() % 50] = (uint8_t)rand();
        put(2, len, 2);
        memcpy(exact, req, len);
        udp_in_t in = from(CTL, 50000, PORT_ARC, exact, len);
        sent_n = 0;
        assert(arc_request(&in, ms) && sent_n == 1);
        free(exact);
        for (unsigned k = 0; k < TX_FLOWS; k++) if (txflow[k].slots && txflow[k].group)
            assert((txflow[k].ip & 0xffff) == IPV4(239, 255, 0, 0) && txflow[k].port == 4321 && txflow[k].slots <= 8 && hw[k].head[0] == 1);
        if (!(rand() & 7)) { sent_n = 0; mdns_tick(ms++); }
    }
    puts("txgroup: made and ended by a controller, header as a real unit's, found by our own receiver, kept through address and rate, damaged requests harmless");
    return 0;
}
