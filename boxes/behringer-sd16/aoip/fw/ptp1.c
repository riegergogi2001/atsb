/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Messages of PTPv1: see ptp1.h. Header of 40 bytes, then the body; big-endian. */
#include "ptp1.h"
#include "msg.h"
#include "stencil.h"
#include "util.h"

#define TWO_STEP  8                      /* flag of byte 35 */

enum { UUID = 22, SEQ = 30, CONTROL = 32, FLAGS = 35, BODY = 40 };

static const uint8_t domain[6] = { '_', 'D', 'F', 'L', 'T', 0 };

int ptp1_parse(const uint8_t *p, unsigned len, const uint8_t us[8], ptp1_msg_t *m)
{
    const uint8_t *time = p + BODY;
    unsigned kind;
    m->kind = PTP1_NONE;
    if (len < 52 || rd16(p) != 1 || memcmp(p + 4, domain, 6) || !memcmp(p + UUID, us, 6)) return PTP1_NONE;
    memcpy(m->source, p + UUID, 8);
    m->two_step = (p[FLAGS] & TWO_STEP) != 0;
    m->seq = rd16(p + SEQ);
    switch (kind = p[CONTROL] + 1u) {
    case PTP1_SYNC: case PTP1_DELAY_REQ:
        if (len < 124) return PTP1_NONE;
        m->rank[0] = !p[PTP1_PREFERRED]; m->rank[1] = p[PTP1_ITS_STRATUM];
        memcpy(m->rank + 2, p + PTP1_LEADER, 6);
        memcpy(m->steps, p + PTP1_STEPS, 2);
        break;
    case PTP1_FOLLOW_UP:
        m->seq = rd16(p + 42); time = p + 44;
        break;
    case PTP1_DELAY_RESP:
        if (len < 60 || memcmp(p + 50, us, 8)) return PTP1_NONE;
        m->seq = rd16(p + 58);
        break;
    default:
        return PTP1_NONE;
    }
    m->sec = rd32(time);
    m->ns = rd32(time + 4);
    if (m->ns >= 1000000000u) return PTP1_NONE;
    return (int)(m->kind = kind);
}

/* The first 40 bytes: versions; domain; port 319 (1) or 320 (2); Ethernet; address and port of the sender, number, control, flags. */
static const uint8_t head[] = { 9, 0, 1, 0, 1, '_', 'D', 'F', 'L', 'T', STENCIL_ZEROS(11), STENCIL_NUMBER(1), 1, 1, STENCIL_BYTES(8), STENCIL_NUMBER(2), STENCIL_NUMBER(1),
                                STENCIL_ZEROS(2), STENCIL_NUMBER(1), STENCIL_ZEROS(4), 0 };
static const uint8_t time_only[] = { STENCIL_NUMBER(4), STENCIL_NUMBER(4), 0 };
/* A Sync behind its time. As a real leader has it, but for the stratum, ours (byte 67) and of the clock that leads (95): address and number of the leader, a
 * variance of 0x7060, a boundary clock, not preferred, a Sync every 2^-2 s. */
static const uint8_t sync[] = { STENCIL_ZEROS(5), 1, 1, STENCIL_BYTES(6), STENCIL_ZEROS(2), STENCIL_NUMBER(2), STENCIL_ZEROS(3), 5, PTP1_STRATUM, 'D', 'F', 'L', 'T', STENCIL_ZEROS(2),
                                28, 0x70, 0x60, 0, 0, 0, 1, 0, 0, 0xff, 0xfe, 0, 0, 0x70, 0x60, 0, 0, 0, 0, 0, 0, 0, PTP1_STRATUM, 'D', 'F', 'L', 'T', 0, 1, STENCIL_BYTES(6), STENCIL_ZEROS(16), 0 };
static const uint8_t nothing[] = { STENCIL_ZEROS(42), STENCIL_ZEROS(42), 0 };
/* The number of the Sync, before its time. */
static const uint8_t follow_up[] = { STENCIL_ZEROS(2), STENCIL_NUMBER(2), 0 };
/* Behind the time: whose request, and its number. */
static const uint8_t answer[] = { 2, 0, 1, STENCIL_BYTES(8), STENCIL_NUMBER(2), 0 };

unsigned ptp1_write(uint8_t *p, unsigned kind, const uint8_t us[8], uint16_t seq, uint32_t sec, uint32_t ns, const ptp1_msg_t *req)
{
    msg.p = p; msg.n = 0;
    stencil_put(head, kind < PTP1_FOLLOW_UP ? 1 : 2, us, seq, kind - 1, kind == PTP1_DELAY_REQ ? 0 : TWO_STEP | 4);         /* 4: boundary clock */
    if (kind == PTP1_DELAY_REQ) stencil_put(nothing);
    else {
        if (kind == PTP1_FOLLOW_UP) stencil_put(follow_up, seq);
        stencil_put(time_only, sec, ns);
        if (kind == PTP1_SYNC) stencil_put(sync, us, seq, us);
        if (kind == PTP1_DELAY_RESP) stencil_put(answer, req->source, req->seq);
    }
    return msg.n;
}
