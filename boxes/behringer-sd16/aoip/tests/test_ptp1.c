/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/ptp1.c against a capture of real hardware, then against damaged messages. Argument: the capture. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "device.h"
#include "ptp1.h"

device_t dev;                            /* for follow.c and rate.c, which are linked too */
uint8_t *udp_data(void) { return 0; }    /* for msg.c, which writes the messages: never called here */

static const uint8_t us[8] = { 2, 0x53, 0x3a, 0, 0, 1, 0, 1 }, us_b[8] = { 2, 0x53, 0x3a, 0, 0, 1, 0, 2 };      /* our clock on port A and on port B */
static uint32_t le32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

int main(int argc, char **argv)
{
    static uint8_t d[1 << 16], sync[124], follow_up[52];
    FILE *f = fopen(argc > 1 ? argv[1] : "", "rb");
    assert(f);
    size_t n = fread(d, 1, sizeof d, f), o = 24;
    unsigned syncs = 0, follows = 0;
    uint16_t seq = 0;
    int64_t before = 0, rough = 0;
    ptp1_msg_t m;
    fclose(f);
    assert(n > 24 && le32(d) == 0xa1b2c3d4u);
    while (o + 16 <= n) {
        unsigned len = le32(d + o + 8);
        const uint8_t *p = d + o + 16 + 14;              /* after the Ethernet header */
        unsigned ip = (p[0] & 15) * 4, udp = p[ip + 4] << 8 | p[ip + 5];
        int kind = ptp1_parse(p + ip + 8, udp - 8, us, &m);
        int64_t t = m.sec * 1000000000ll + m.ns;
        if (kind == PTP1_SYNC) {
            assert(m.two_step && (!syncs || m.seq == (uint16_t)(seq + 1)));
            seq = m.seq; rough = t; syncs++;
            memcpy(sync, p + ip + 8, sizeof sync);
        } else {
            assert(kind == PTP1_FOLLOW_UP && m.seq == seq);
            assert(t > rough && t - rough < 1000000);    /* the exact time is just after the announced one */
            memcpy(follow_up, p + ip + 8, sizeof follow_up);
            if (follows) assert(llabs(t - before - 250000000) < 1000000);
            before = t; follows++;
        }
        assert(m.source[0] == 0x00 && m.source[1] == 0x1d && m.source[7] == 1);
        /* sent by us: ignored */
        assert(ptp1_parse(p + ip + 8, udp - 8, p + ip + 8 + 22, &m) == PTP1_NONE);
        o += 16 + len;
    }
    assert(syncs == 58 && follows == 58);

    /* What we send as a leader, against the real one: with its address, number and time every byte is the same but the two strata. */
    uint8_t q[PTP1_LEN_MAX];
    const uint8_t *his = sync + 22;
    uint16_t n16 = (uint16_t)(sync[30] << 8 | sync[31]);
    ptp1_parse(sync, sizeof sync, us, &m);
    assert(!memcmp(m.rank, "\x01\x99\x00\x1d\xc1\xa1\x72\x3c", 8));
    assert(ptp1_write(q, PTP1_SYNC, his, n16, m.sec, m.ns, 0) == 124 && q[67] == PTP1_STRATUM && q[95] == PTP1_STRATUM && sync[67] == 0x99);
    q[67] = sync[67]; q[95] = sync[95];
    assert(!memcmp(q, sync, 124));
    ptp1_parse(follow_up, sizeof follow_up, us, &m);
    assert(ptp1_write(q, PTP1_FOLLOW_UP, his, m.seq, m.sec, m.ns, 0) == 52 && !memcmp(q, follow_up, 52));
    /* and it is read back as it was written; a preferred clock ranks before everything else */
    ptp1_write(q, PTP1_SYNC, us, 0xfffe, 0x12345678, 999999999, 0);
    assert(ptp1_parse(q, 124, us, &m) == PTP1_NONE && ptp1_parse(q, 124, his, &m) == PTP1_SYNC);
    assert(m.two_step && m.seq == 0xfffe && m.sec == 0x12345678 && m.ns == 999999999 && !memcmp(m.source, us, 6) && m.source[7] == 1);
    assert(m.rank[0] == 1 && m.rank[1] == PTP1_STRATUM && !memcmp(m.rank + 2, us, 6));
    q[77] = 1; ptp1_parse(q, 124, his, &m); assert(!m.rank[0]);
    /* A time that has come by way of others: the steps, high byte first, between rank and sender in the order of the election. */
    assert(!m.steps[0] && !m.steps[1] && !sync[PTP1_STEPS] && !sync[PTP1_STEPS + 1] && !memcmp(sync + PTP1_PARENT, his, 6) && !memcmp(sync + PTP1_LEADER, his, 6));
    q[PTP1_STEPS] = 1; q[PTP1_STEPS + 1] = 2; ptp1_parse(q, 124, his, &m);
    assert(m.steps[0] == 1 && m.steps[1] == 2 && sizeof m.order == 18 && m.order.source == m.source && (const uint8_t *)&m.order + 8 == m.steps);
    /* On port B the same clock with another port: its own on either is nobody else's, an answer is for the port that asked. */
    assert(ptp1_write(q, PTP1_SYNC, us_b, 1, 2, 3, 0) == 124 && q[29] == 2 && ptp1_parse(q, 124, us, &m) == PTP1_NONE && ptp1_parse(q, 124, us_b, &m) == PTP1_NONE);
    ptp1_write(q, PTP1_DELAY_REQ, us_b, 9, 0, 0, 0); ptp1_parse(q, 124, his, &m);
    ptp1_write(q, PTP1_DELAY_RESP, his, 7, 5, 6, &m);
    assert(ptp1_parse(q, 60, us_b, &m) == PTP1_DELAY_RESP && ptp1_parse(q, 60, us, &m) == PTP1_NONE);

    /* Our request has the header of a real Sync, but for the sender, number, kind and flags. The leader reads it and its answer is for us. */
    assert(ptp1_write(q, PTP1_DELAY_REQ, us, 0x1234, 0, 0, 0) == 124);
    assert(!memcmp(q, sync, 22) && !memcmp(q + 22, us, 6) && q[30] == 0x12 && q[31] == 0x34 && q[32] == 1);
    assert(ptp1_parse(q, 124, his, &m) == PTP1_DELAY_REQ && m.seq == 0x1234);
    assert(ptp1_write(q, PTP1_DELAY_RESP, his, 7, 5, 6, &m) == 60 && !memcmp(q, sync, 20) && q[20] == 2 && q[49] == 1);
    assert(ptp1_parse(q, 60, us, &m) == PTP1_DELAY_RESP && m.seq == 0x1234 && m.sec == 5 && m.ns == 6);
    assert(ptp1_parse(q, 60, (const uint8_t *)"abcdef\0\1", &m) == PTP1_NONE);

    /* An answer: only for our address. */
    uint8_t r[60];
    memcpy(r, sync, 40);
    r[32] = 3; memset(r + 40, 0, 20); r[43] = 7; r[47] = 9; memcpy(r + 50, us, 6); r[57] = 1; r[58] = 0x12; r[59] = 0x34;
    assert(ptp1_parse(r, 60, us, &m) == PTP1_DELAY_RESP && m.seq == 0x1234 && m.sec == 7 && m.ns == 9);
    r[55] ^= 1; assert(ptp1_parse(r, 60, us, &m) == PTP1_NONE); r[55] ^= 1;
    memset(r + 44, 0xff, 4); assert(ptp1_parse(r, 60, us, &m) == PTP1_NONE);

    /* Any length, any content: nothing is read outside (address sanitizer). */
    srand(1);
    for (int k = 0; k < 200000; k++) {
        unsigned len = rand() % 125;
        uint8_t *x = malloc(len ? len : 1);
        memcpy(x, sync, len);
        for (int j = 0; len && j < 3; j++) x[rand() % len] = rand();
        ptp1_parse(x, len, us, &m);
        free(x);
    }
    puts("ptp1: 58 Sync and 58 Follow_Up of the capture read and written again, damaged messages refused");
    return 0;
}
