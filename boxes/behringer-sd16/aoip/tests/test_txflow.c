/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Requests for transmit flows: the answers, and the tables that the gateware gets. With two networks: test_txflow_two.c. */
#include "txflow_bench.h"

static void one_flow(void)
{
    static const uint8_t ch[4] = { 1, 2, 0, 0 }, other[4] = { TX_CHANNELS, 0, 3, 4 };
    uint8_t handle[6];
    unsigned len = build(ch, 4, 8, A, 14337);
    assert(ask(A, len, 1000) == MSG_OK && sent[0].len == 24 && rd16(sent[0].data + 10) == 1 && rd32(sent[0].data + 12));
    memcpy(handle, sent[0].data + 10, 6);
    assert(hw[0].slots == 4 && hw[0].samples == 8 && hw[0].input[0] == 1 && hw[0].input[1] == 2 && !hw[0].input[2] && !hw[0].input[3]);

    /* The header, field by field. */
    const uint8_t *h = hw[0].head;
    assert(header_sum(h) == 0xffff && !memcmp(h, "\2\0\0\0\0\xf9", 6) && !memcmp(h + 6, dev.mac, 6) && rd16(h + 12) == 0x0800);
    assert(rd16(h + 14) == 0x45b8 && rd16(h + 16) == 28 + 9 + 4 * 8 * 3 && rd32(h + 18) == 0x4000 && rd16(h + 22) == 0x2011);
    assert(!memcmp(h + 26, &net.ip, 4) && !memcmp(h + 30, &A, 4));
    assert(rd16(h + 34) == PORT_TX_MEDIA && rd16(h + 36) == 14337 && rd16(h + 38) == 8 + 9 + 96 && !rd16(h + 40) && h[42] == 2);

    /* Repeated: the same handle, nothing restarts. */
    len = build(ch, 4, 8, A, 14337);
    assert(ask(A, len, 6000) == MSG_OK && !memcmp(sent[0].data + 10, handle, 6) && hw[0].starts == 1 && txflow[0].seen == 6000);

    /* Other channels in place. */
    len = handle_request(0x0102, handle, 26);
    put(16, 4, 2);
    for (unsigned i = 0; i < 4; i++) put(18 + 2 * i, other[i], 2);
    assert(ask(A, len, 6100) == MSG_OK && hw[0].input[0] == TX_CHANNELS && !hw[0].input[1] && hw[0].input[3] == 4 && hw[0].starts == 1);
    put(16, 3, 2);
    assert(ask(A, len, 6100) == 0x0312);
    put(16, 4, 2); put(18, TX_CHANNELS + 1, 2);
    assert(ask(A, len, 6100) == 0x0301 && hw[0].input[0] == TX_CHANNELS);

    /* Stop: only with the handle, and only by the receiver. */
    len = handle_request(0x0101, handle, 16);
    assert(ask(C, len, 6200) == 0x0102 && hw[0].slots == 4);
    req[15] ^= 2;
    assert(ask(A, len, 6200) == 0x0103 && hw[0].slots == 4);
    req[15] ^= 2;
    assert(ask(A, len, 6200) == MSG_OK && sent[0].len == 10 && !hw[0].slots && !txflow[0].slots);
    assert(ask(A, len, 6300) == 0x0102);
    put(10, 9, 2); assert(ask(A, len, 6300) == 0x0102);
    put(10, 0, 2); assert(ask(A, len, 6300) == 0x0102);
}

/* What is wrong leaves everything as it was. */
static void refused(void)
{
    static const uint8_t ch[9] = { 1, 2, 3, 4, 5, 6, 7, 8, 9 }, none[2] = { 0, 0 }, wrong[2] = { 1, TX_CHANNELS + 1 };
    unsigned len, writes = aud_writes;
    len = build(ch, 9, 8, A, 14337); assert(ask(A, len, 1) == 0x0315);
    len = build(ch, 0, 8, A, 14337); assert(ask(A, len, 1) == 0x0315);
    len = build(none, 2, 8, A, 14337); assert(ask(A, len, 1) == 0x0301);
    len = build(wrong, 2, 8, A, 14337); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 4, A, 14337); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 0); assert(ask(A, len, 1) == 0x0321);
    len = build(ch, 2, 8, C, 14337); assert(ask(A, len, 1) == 0x0321);       /* at somebody else */
    len = build(ch, 2, 8, IPV4(239, 255, 1, 1), 4321); assert(ask(A, len, 1) == 0x0321);
    len = build(ch, 2, 8, A, 14337); put(12, 96000, 4); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 14337); put(16, 16, 4); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 14337); put(20, 2, 2); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 14337); put(24, len - 7, 2); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 14337); put(30, 0xffff, 2); assert(ask(A, len, 1) == 0x0301);
    len = build(ch, 2, 8, A, 14337); put(6, 0x0200, 2); assert(ask(A, len, 1) == MSG_UNKNOWN);
    len = build(ch, 2, 8, A, 14337); put(8, 1, 2); assert(!ask(A, len, 1));       /* an answer, not a request */
    len = build(ch, 2, 8, A, 14337); assert(!ask(A, len - 1, 1));                 /* cut */
    assert(writes == aud_writes);
}

static void room(void)
{
    uint8_t ch[8];
    /* Receivers of 16 channels in flows of 4 (of an SD8 its 8 inputs twice), two of them: 32 channels, 8 flows. 16 samples for whoever wants 60. */
    for (unsigned k = 0; k < 8; k++) {
        for (unsigned i = 0; i < 4; i++) ch[i] = (uint8_t)((k % 4 * 4 + i) % TX_CHANNELS + 1);
        unsigned len = build(ch, 4, k < 4 ? 8 : 60, k < 4 ? A : C, 14336 + k % 4);
        assert(ask(k < 4 ? A : C, len, 1000) == MSG_OK && rd16(sent[0].data + 10) == k + 1 && hw[k].samples == (k < 4 ? 8 : 16));
        assert(rd16(hw[k].head + 34) == PORT_TX_MEDIA + k && rd16(hw[k].head + 36) == 14336 + k % 4 && hw[k].input[3] == (k % 4 * 4 + 3) % TX_CHANNELS + 1);
    }
    unsigned len = build(ch, 1, 8, C, 20000);
    assert(ask(C, len, 60000) == 0x0315);
    /* A gives signs of life and then no more: 4 s later a place is free. One of somebody else, or for no flow, counts for nothing. */
    udp_in_t life = from(A, 14336, PORT_TX_MEDIA, (const uint8_t *)"KEEPALIVE", 10), wrong = from(C, 14336, PORT_TX_MEDIA + 1, life.data, 10);
    for (unsigned k = 0; k < 4; k++) txflow_alive(k, &life, 61000);
    txflow_alive(1, &wrong, 64000); txflow_alive(8, &life, 0);
    txflow_tick(64500);
    for (unsigned k = 0; k < 8; k++) assert(hw[k].slots == 4);
    for (unsigned k = 1; k < 4; k++) txflow_alive(k, &life, 65000);
    txflow_tick(65001);
    assert(!hw[0].slots && hw[1].slots == 4 && hw[4].slots == 4);
    len = build(ch, 1, 8, C, 20000);
    assert(ask(C, len, 65001) == MSG_OK && rd16(sent[0].data + 10) == 1 && hw[0].slots == 1 && hw[1].slots == 4);

    /* 8 channels in a flow: 32 in all, also when a flow grows. */
    txflow_reset();
    for (unsigned k = 0; k < 8; k++) assert(!hw[k].slots);
    for (unsigned i = 0; i < 8; i++) ch[i] = (uint8_t)(i + 1);
    for (unsigned k = 0; k < 5; k++) {
        len = build(ch, k < 3 ? 8 : 4, 16, A, 15000 + k);
        assert(ask(A, len, 70000) == MSG_OK);
    }
    len = build(ch, 5, 16, A, 15004); assert(ask(A, len, 70000) == 0x0315 && hw[4].slots == 4);
    len = build(ch, 2, 16, A, 15004); assert(ask(A, len, 70000) == MSG_OK && hw[4].slots == 2 && hw[4].starts && !txflow[5].slots);
    txflow_reset();
}

/* Above 48 kHz a round of packets must fit the time of 8 or 16 samples, on a line of 100 Mb/s: so says the rule of txflow.c, worked out here
 * for itself for many tables. */
static void fast(void)
{
    uint8_t ch[8];
    for (unsigned i = 0; i < 8; i++) ch[i] = (uint8_t)(i + 1);
    for (unsigned hz = 88200; hz <= 96000; hz += 7800) {
        dev.rate = rate_find(hz);
        /* 16 channels as 2 x 8 or 4 x 4, small or large packets; a second receiver of all of them is refused, and the first plays on. */
        for (unsigned slots = 4; slots <= 8; slots += 4) for (unsigned samples = 8; samples <= 32; samples += 24) {
            txflow_reset();
            for (unsigned k = 0; k < 16 / slots; k++) assert(ask(A, build(ch, slots, samples, A, 14336 + k), 1) == MSG_OK);
            unsigned refused = 0;
            for (unsigned k = 0; k < 16 / slots; k++) refused += ask(C, build(ch, slots, samples, C, 14336 + k), 1) == 0x0315;
            assert(refused);
            for (unsigned k = 0; k < 16 / slots; k++) assert(hw[k].slots == slots && hw[k].samples == (samples < 16 ? 8 : 16));
            assert(ask(A, build(ch, slots, samples, A, 14336), 1) == MSG_OK);     /* the same again is no new one */
        }
        unsigned len = build(ch, 2, 8, A, 20000);
        put(12, 48000, 4); assert(ask(A, len, 1) == 0x0301);
        srand(1);
        for (unsigned n = 0; n < 2000; n++) {
            txflow_reset();
            for (unsigned k = 0; k < 10; k++) {
                unsigned slots = 1 + (unsigned)rand() % 8, samples = rand() & 1 ? 8 : 16, round = 75 + 3 * slots * samples, line = samples == 8 ? 2 * round : round;
                unsigned port = 14336 + (unsigned)rand() % 9, used = 0, there = 0;
                for (unsigned f = 0; f < TX_FLOWS; f++) if (txflow[f].slots) {
                    if (txflow[f].port == port) { there = 1; continue; }
                    unsigned b = 75 + 3 * txflow[f].slots * txflow[f].samples;
                    used++; round += b; line += txflow[f].samples == 8 ? 2 * b : b;
                }
                int fits = round <= 1300 && line <= 1400 && (there || used < TX_FLOWS);
                assert(ask(A, build(ch, slots, samples, A, port), 1) == (fits ? MSG_OK : 0x0315));
            }
        }
    }
    txflow_reset();
    dev.rate = rate_find(44100);
    for (unsigned k = 0; k < 8; k++) assert(ask(k < 4 ? A : C, build(ch, 4, 16, k < 4 ? A : C, 14336 + k), 1) == MSG_OK);     /* as at 48 kHz */
    txflow_reset();
    dev.rate = rate_find(48000);
}

/* Receivers that have gone, each in its way: the gateware would send to them for ever, and a switch that has forgotten where they
 * were sends that audio to every port. Nothing but the time ends these flows. */
static void gone(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 };
    enum { SILENT, REPEATS, LIVES, STEP = 250, REPEAT = 38000, LIFE_ENDS = 100000, REPEAT_ENDS = 7 * REPEAT };
    udp_in_t life = from(C, 14338, PORT_TX_MEDIA + LIVES, (const uint8_t *)"KEEPALIVE", 10);
    for (unsigned k = 0; k < 3; k++) {
        unsigned len = build(ch, 4, 8, k ? C : A, 14336 + k);
        assert(ask(k ? C : A, len, 0) == MSG_OK && hw[k].slots == 4);
    }
    unsigned starts = hw[REPEATS].starts;
    for (uint32_t ms = STEP; ms <= 600000; ms += STEP) {
        if (ms % REPEAT == 0 && ms <= REPEAT_ENDS) {     /* as real receivers do: the same request again */
            unsigned len = build(ch, 4, 8, C, 14336 + REPEATS);
            assert(ask(C, len, ms) == MSG_OK && rd16(sent[0].data + 10) == REPEATS + 1);
        }
        if (ms < LIFE_ENDS) txflow_alive(LIVES, &life, ms);
        txflow_tick(ms);
        assert(hw[SILENT].slots == (ms <= 120000 ? 4 : 0));                  /* one request, then nothing: 2 minutes */
        assert(hw[REPEATS].slots == (ms <= REPEAT_ENDS + 120000 ? 4 : 0));   /* 2 minutes after its last request */
        assert(hw[LIVES].slots == (ms <= LIFE_ENDS - STEP + 4000 ? 4 : 0));  /* 4 s after its last sign of life */
    }
    assert(hw[REPEATS].starts == starts && !txflow[SILENT].slots && !txflow[REPEATS].slots && !txflow[LIVES].slots);
}

/* The checksum of the IPv4 header for every receiver of a network and many ports: carries of the carries were lost once, so that
 * one receiver in 30,000 got packets that it dropped. */
static void sums(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 };
    for (unsigned a = 0; a < 65536; a++) {
        uint32_t ip = IPV4(169, 254, a >> 8, a & 255);
        unsigned len = build(ch, 4, a & 1 ? 8 : 16, ip, a & 2 ? 14337 : 1024 + a % 64000);
        assert(ask(ip, len, 1) == MSG_OK && header_sum(hw[0].head) == 0xffff && !memcmp(hw[0].head + 30, &ip, 4));
        txflow_reset();
    }
}

int main(void)
{
    bench_start();
    one_flow(); refused(); room(); fast(); gone(); sums();
    puts("txflow: start, repeat, remap, stop, expiry and refusals right, also at 88.2 and 96 kHz, headers and tables as the gateware needs them");
    return 0;
}
