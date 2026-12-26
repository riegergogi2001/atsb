/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Transmit flows to receivers with two networks: what happens on B must never be seen on A, and a flow lives as long as its receiver can be there. */
#include "txflow_bench.h"

static const uint32_t A2 = IPV4(172, 31, 60, 249);
static const uint8_t MAC_A2[6] = { 2, 0, 0, 0, 1, 0xf9 };

/* The same with a target on each network, as we send it ourselves (docs/redundancy.md, section 6). */
static unsigned build_two(const uint8_t *ch, unsigned n, unsigned samples, uint32_t a, uint32_t b, unsigned port)
{
    unsigned more = 30 + 2 * n, target = more + 20 + 8, len = target + 16;
    build(ch, n, samples, a, port);
    memset(req + 24, 0, sizeof req - 24);
    put(2, len, 2); put(10, more + 20, 2); put(20, 2, 2); put(24, target, 2); put(26, target + 8, 2);
    for (unsigned i = 0; i < n; i++) put(28 + 2 * i, ch[i], 2);
    put(28 + 2 * n, more, 2);
    put(more, 0x0a00, 2); put(more + 2, 2, 2); put(more + 4, samples, 2); put(more + 6, more + 24, 2);
    memcpy(req + more + 20, "amp\0a1\0", 7);
    put(target, 0x0802, 2); put(target + 2, port, 2); memcpy(req + target + 4, &a, 4);
    put(target + 8, 0x0802, 2); put(target + 10, port, 2); memcpy(req + target + 12, &b, 4);
    return len;
}

static unsigned ask_on(unsigned side, uint32_t ip, unsigned len, uint32_t ms)
{
    net_use(side);
    unsigned result = ask(ip, len, ms);
    if (result) assert(sent[0].side == side);
    net_use(SIDE_A);
    return result;
}

/* Time goes by in steps of 50 ms. The receiver answers ARP on the networks in `there`, a bit each. Returns how often it was asked on B. */
static unsigned live(uint32_t *ms, uint32_t span, unsigned there)
{
    unsigned b = 0;
    for (uint32_t end = *ms + span; *ms != end; *ms += 50) {
        asks_n = 0;
        txflow_tick(*ms);
        assert(asks_n <= 1);
        if (!asks_n) continue;
        assert(asks[0].target == (asks[0].side ? A2 : A) && asks[0].sender == net.ips[asks[0].side]);
        b += asks[0].side;
        if (!(there >> asks[0].side & 1)) continue;
        net_use(asks[0].side);
        txflow_arp(asks[0].target, asks[0].side ? MAC_A2 : (const uint8_t *)"\2\0\0\0\0\xf9");
        net_use(SIDE_A);
    }
    return b;
}

static void second_begins(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 };
    uint32_t ms = 1000;
    uint8_t one[AUD_HEAD_LEN], handle[6];
    txflow_reset();
    unsigned len = build(ch, 4, 16, A, 14337);
    assert(ask(A, len, ms) == MSG_OK); memcpy(one, hw[0].head, sizeof one); txflow_reset();
    /* Nobody has heard of two networks: refused as in 0.2.0, whatever the request looks like. */
    side_told = 0;
    len = build_two(ch, 4, 16, A, A2, 14337); assert(ask(A, len, ms) == 0x0301 && !hw[0].slots);
    /* B in use, but others not told yet: it may know it from before our last start. */
    our_ip(SIDE_B, OUR_IP_B); assert(ask(A, len, ms) == MSG_OK && rd16(sent[0].data + 16) == 2 && !side_told); txflow_reset();
    /* A is as with one target, at once; B follows when the receiver has said where it is there. */
    our_ip(SIDE_B, OUR_IP_B); side_told = OUR_IP_B;
    assert(ask(A, len, ms) == MSG_OK && sent[0].len == 26 && rd16(sent[0].data + 16) == 2 && rd16(sent[0].data + 18) == 1 && rd16(sent[0].data + 20) == 1);
    memcpy(handle, sent[0].data + 10, 6);
    assert(hw[0].slots == 4 && !hw[0].not_a && !hw[0].b && !memcmp(hw[0].head, one, sizeof one));
    unsigned starts = hw[0].starts, stops = hw[0].stops_a;
    assert(live(&ms, 5000, 0) == 5 && !hw[0].b);
    assert(live(&ms, 2000, 2) == 1 && hw[0].b);
    const uint8_t *h = hw[0].head_b;
    assert(header_sum(h) == 0xffff && !memcmp(h, MAC_A2, 6) && h[6] == dev.mac[0] && h[8] == (dev.mac[2] ^ 3) && !memcmp(h + 26, &net.ips[1], 4) && !memcmp(h + 30, &A2, 4) && rd16(h + 36) == 14337);
    for (unsigned i = 12; i < AUD_HEAD_LEN; i++) if (i < 24 || (i > 33 && i != 36 && i != 37)) assert(h[i] == one[i]);      /* what the gateware keeps once */
    /* The same request again, over either network: nothing happens to the audio. */
    len = build_two(ch, 4, 16, A, A2, 14337);
    assert(ask(A, len, ms) == MSG_OK && !memcmp(sent[0].data + 10, handle, 6) && hw[0].b);
    assert(ask_on(SIDE_B, A2, len, ms) == MSG_OK && !memcmp(sent[0].data + 10, handle, 6) && hw[0].b);
    len = build(ch, 4, 16, A2, 14337);
    assert(ask_on(SIDE_B, A2, len, ms) == MSG_OK && !memcmp(sent[0].data + 10, handle, 6) && hw[0].b);
    /* Another target on B, then none, then B goes and comes with another address: A plays on. */
    len = build_two(ch, 4, 16, A, A2, 15000); put(len - 14, 14337, 2);   /* the port on A as it was */
    assert(ask(A, len, ms) == MSG_OK && !hw[0].b); assert(live(&ms, 1000, 2) == 1 && hw[0].b && rd16(hw[0].head_b + 36) == 15000);
    len = build(ch, 4, 16, A, 14337); assert(ask(A, len, ms) == MSG_OK && !hw[0].b && !live(&ms, 3000, 2));
    len = build_two(ch, 4, 16, A, 0, 14337); assert(ask(A, len, ms) == MSG_OK && side_told && !live(&ms, 3000, 2));      /* it has no address there: no reason to doubt the layout */
    len = build_two(ch, 4, 16, A, A2, 14337); assert(ask(A, len, ms) == MSG_OK && live(&ms, 1000, 2) == 1 && hw[0].b);
    our_ip(SIDE_B, 0); txflow_side_b(); assert(!hw[0].b && !live(&ms, 5000, 3));
    our_ip(SIDE_B, OUR_IP_B + (1u << 24)); txflow_side_b(); assert(live(&ms, 1000, 2) == 1 && hw[0].b && !memcmp(hw[0].head_b + 26, &net.ips[1], 4));
    assert(hw[0].starts == starts && hw[0].stops_a == stops);
    /* Other channels: the handle holds over both networks. */
    len = handle_request(0x0102, handle, 26); put(16, 4, 2); for (unsigned i = 0; i < 4; i++) put(18 + 2 * i, 5 + i, 2);
    assert(ask_on(SIDE_B, A2, len, ms) == MSG_OK && hw[0].input[0] == 5 && ask_on(SIDE_B, A, len, ms) == 0x0102);
    len = handle_request(0x0101, handle, 16); assert(ask_on(SIDE_B, A2, len, ms) == MSG_OK && !hw[0].slots);
}

/* Two networks that cannot be read: A plays, and we stop saying that we have two. */
static void not_understood(void)
{
    static const uint8_t ch[2] = { 5, 6 };
    unsigned len;
    for (unsigned k = 0; k < 4; k++) {
        txflow_reset();
        our_ip(SIDE_B, OUR_IP_B); side_told = OUR_IP_B;
        if (k == 0) { len = build(ch, 2, 16, A, 14340); put(20, 2, 2); }         /* laid out as for one */
        else {
            len = build_two(ch, 2, 16, A, A2, 14340);
            if (k == 1) put(len - 8, 0x0777, 2);                                 /* the second target is something else, */
            if (k == 2) put(26, len, 2);                                         /* is not there, */
            if (k == 3) { uint32_t group = IPV4(239, 255, 1, 1); memcpy(req + len - 4, &group, 4); }     /* or is none that we may send to */
        }
        assert(ask(A, len, 1) == MSG_OK && sent[0].len == 24 && rd16(sent[0].data + 16) == 1 && !side_told);
        assert(hw[0].slots == 2 && hw[0].input[0] == 5 && hw[0].input[1] == 6 && !hw[0].b && rd16(hw[0].head + 36) == 14340);
        unsigned stops = hw[0].stops_a;
        assert(ask(A, len, 1) == MSG_OK && sent[0].len == 24 && !side_told && hw[0].slots == 2 && hw[0].stops_a == stops);    /* the same once more, as receivers do: not refused, nothing touched */
    }
    /* A target on A that is somebody else, a wrong rate: refused, and no reason to doubt the layout. */
    side_told = OUR_IP_B; txflow_reset();
    len = build_two(ch, 2, 16, C, A2, 14340); assert(ask(A, len, 1) == 0x0321 && side_told && !hw[0].slots);
    len = build_two(ch, 2, 16, A, A2, 14340); put(12, 96000, 4); assert(ask(A, len, 1) == 0x0301 && side_told);
    /* Over B nobody can point us at others either, on neither network without its word. */
    len = build_two(ch, 2, 16, A, C, 14340); assert(ask_on(SIDE_B, A2, len, 1) == 0x0321 && !hw[0].slots);
    put(20, 3, 2); assert(ask(A, len, 1) == 0x0301);
}

/* When a flow ends: ten minutes with a cable of the receiver out, or of ours, with signs of life and without. */
static void which_cable(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 };
    for (unsigned lives = 0; lives < 2; lives++) for (unsigned what = 0; what < 5; what++) {
        uint32_t ms = 5000;
        uint32_t ip = what == 4 ? A2 : A;
        txflow_reset(); our_ip(SIDE_A, OUR_IP); our_ip(SIDE_B, OUR_IP_B); side_told = OUR_IP_B;
        unsigned len = build_two(ch, 4, 16, A, A2, 14337);
        assert(ask(A, len, ms) == MSG_OK); live(&ms, 1000, 3); assert(hw[0].b);
        udp_in_t life = from(ip, 14337, PORT_TX_MEDIA, (const uint8_t *)"KEEPALIVE", 10);
        if (lives) { net_use(what == 4); txflow_alive(0, &life, ms); net_use(SIDE_A); }
        switch (what) {
        case 0: live(&ms, 600000, 3); assert(!hw[0].slots); break;               /* it is there and does not want it any more */
        case 1: live(&ms, 600000, 0); assert(!hw[0].slots); break;               /* it is gone */
        case 2: live(&ms, 600000, 2); assert(hw[0].slots == 4 && hw[0].b);       /* its cable of A is out: the flow stays */
                live(&ms, 200000, 3); assert(!hw[0].slots); break;               /* back, and it does not ask */
        case 3: our_ip(SIDE_A, 0); live(&ms, 300000, 2); assert(hw[0].slots == 4 && hw[0].b);     /* ours */
                live(&ms, 300000, 0); assert(hw[0].slots == 4);                  /* also if the receiver is not heard on B either: it may be A that it has */
                our_ip(SIDE_A, OUR_IP); txflow_side_a(0); live(&ms, 4000, 3); assert(hw[0].slots == 4); break;     /* its signs of life have time to come back */
        case 4: for (unsigned k = 0; k < 2400; k++) {                            /* it speaks over B alone, and that counts */
                    net_use(SIDE_B);
                    if (lives) txflow_alive(0, &life, ms); else if (k % 150 == 0) assert(ask(A2, build_two(ch, 4, 16, A, A2, 14337), ms) == MSG_OK);
                    net_use(SIDE_A);
                    assert(!live(&ms, 250, 0));
                }
                assert(hw[0].slots == 4 && hw[0].b);
        }
    }
    our_ip(SIDE_A, OUR_IP);
}

/* A receiver that we know from B alone, while there is no A; then A comes, for it and with another address of ours; and the flows of a controller. */
static void without_a(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 }, group[4] = { 0, 5, 0, 6 };
    uint32_t ms = 1000;
    txflow_reset();
    our_ip(SIDE_A, 0); our_ip(SIDE_B, OUR_IP_B); side_told = OUR_IP_B;
    assert(ask_on(SIDE_B, A2, build(ch, 4, 16, A2, 14337), ms) == MSG_OK && hw[0].slots == 4 && hw[0].not_a && hw[0].b && !memcmp(hw[0].head_b + 30, &A2, 4));
    assert(!live(&ms, 3000, 3) && hw[0].not_a);
    assert(ask_on(SIDE_B, A2, build_two(ch, 4, 16, A, A2, 14338), ms) == MSG_OK && hw[1].not_a && hw[1].b);
    assert(txflow_group(8, group, 2) == MSG_OK && hw[7].not_a && hw[7].b && !memcmp(hw[7].head_b + 26, &net.ips[1], 4) && !memcmp(hw[7].head_b, "\1\0\x5e", 3));
    our_ip(SIDE_A, OUR_IP); txflow_side_a(1);
    assert(!hw[7].not_a && hw[7].b && !memcmp(hw[7].head + 26, &net.ips[0], 4) && header_sum(hw[7].head) == 0xffff);
    live(&ms, 1000, 3);
    assert(hw[0].not_a && !hw[1].not_a && hw[1].b && header_sum(hw[1].head) == 0xffff && !memcmp(hw[1].head + 30, &A, 4) && hw[1].head[5] == 0xf9);
    /* A goes and comes back with another address: only the sender in the header of A changes, and B goes on. */
    uint8_t before[AUD_HEAD_LEN], b[AUD_HEAD_LEN];
    memcpy(before, hw[1].head, sizeof before); memcpy(b, hw[1].head_b, sizeof b);
    our_ip(SIDE_A, 0); live(&ms, 5000, 2); our_ip(SIDE_A, OUR_IP + (1u << 24)); txflow_side_a(1);
    assert(!hw[1].not_a && hw[1].b && header_sum(hw[1].head) == 0xffff && !memcmp(hw[1].head + 26, &net.ips[0], 4) && !memcmp(hw[1].head_b, b, sizeof b));
    assert(!memcmp(hw[1].head, before, 24) && !memcmp(hw[1].head + 30, before + 30, AUD_HEAD_LEN - 30));
    our_ip(SIDE_A, OUR_IP); our_ip(SIDE_B, 0); side_told = 0;
    txflow_group_end(0); txflow_reset();
}

/* B gets another address without a cable being out, as from a DHCP server that gives another one: every flow there has to stop before the first header is written. */
static void other_address_on_b(void)
{
    static const uint8_t ch[4] = { 1, 2, 3, 4 }, group[4] = { 0, 5, 0, 6 };
    uint32_t ms = 1000;
    txflow_reset(); our_ip(SIDE_B, OUR_IP_B); side_told = OUR_IP_B;
    assert(txflow_group(1, group, 2) == MSG_OK && ask(A, build_two(ch, 4, 16, A, A2, 14337), ms) == MSG_OK);
    live(&ms, 1000, 2); assert(hw[0].b && hw[1].b);
    unsigned starts = hw[0].starts + hw[1].starts, stops = hw[0].stops_a + hw[1].stops_a;
    our_ip(SIDE_B, OUR_IP_B + (1u << 24)); txflow_side_b(); live(&ms, 1000, 2);
    for (unsigned k = 0; k < 2; k++) assert(hw[k].b && header_sum(hw[k].head_b) == 0xffff && !memcmp(hw[k].head_b + 26, &net.ips[1], 4));
    assert(hw[0].starts + hw[1].starts == starts && hw[0].stops_a + hw[1].stops_a == stops);
    our_ip(SIDE_B, 0); side_told = 0; txflow_side_b(); txflow_group_end(0); txflow_reset();
}

int main(void)
{
    bench_start();
    second_begins(); not_understood(); which_cable(); without_a(); other_address_on_b();
    puts("txflow, two networks: B begins and ends without A noticing, what cannot be read is served on A, a flow outlives any one cable");
    return 0;
}
