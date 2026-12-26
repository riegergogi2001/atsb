/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő
 * Partly a port of WavesProtocol, Copyright (c) 2026 shaneyake, MIT licence: THIRD_PARTY_NOTICES.md */
/* What the device says of its running streams: the tables that a controller reads back after a stream.set_config
 * (get_rx_table, get_tx_table), and their state, polled 5 times per second (get_rx_status). No I/O. The first word of each reply is
 * the status, 0: accepted. */
#include "sg_tables.h"
#include "sg_config.h"
#include "util.h"

#define RX_STATUS_MAX 48                 /* streams in one reply */
_Static_assert(36 + 12 + 28 * RX_STATUS_MAX <= SG_MAXREPLY, "the longest reply of all does not fit");

static uint8_t *table_head(const sg_t *s, uint8_t *b, unsigned returned, unsigned total)
{
    put_word(b, 0); put_word(b + 4, s->token);
    if (s->cfg_len >= 36) memcpy(b + 8, s->cfg + 20, 16); else memset(b + 8, 0, 16);   /* GUID of the controller */
    put_word(b + 24, 1); put_half(b + 28, returned); put_half(b + 30, total);
    return b + 32;
}

static unsigned listed_rx(const sg_t *s)
{
    struct cfg_it it; const uint8_t *e; unsigned n, count = 0;
    cfg_begin(s, &it); cfg_skip_tx(&it);
    while (cfg_next_rx(&it, &e, &n)) if (half(e + 12) != ROUTED_RX_FLAGS) count++;
    return count;
}

/* Both tables, `rx`: that of the received streams. The entries of the last set_config are laid out differently for the two kinds
 * (sg_config.h), those of the reply are the same. */
static uint8_t *table(const sg_t *s, uint8_t *b, const uint8_t *end, const uint8_t *q, int rx)
{
    unsigned first = half(q), max = half(q + 2), idx = 0, returned = 0, n;
    struct cfg_it it; const uint8_t *e;
    uint8_t *head = b;
    b = table_head(s, b, 0, rx ? listed_rx(s) : 0);
    cfg_begin(s, &it);
    if (rx) cfg_skip_tx(&it);
    while (rx ? cfg_next_rx(&it, &e, &n) : cfg_next_tx(&it, &e, &n)) {
        if (rx && half(e + 12) == ROUTED_RX_FLAGS) continue;
        if (idx++ < first || returned >= max) continue;
        unsigned size = (16 + 2 * n + 3) & ~3u;
        if (b + size > end) break;
        memset(b, 0, size);
        put_half(b, half(e + 6)); memcpy(b + 2, e, 6);     /* number of the stream, address of the other side */
        put_half(b + 8, half(e + (rx ? 10 : 8))); put_half(b + 10, half(e + 12)); put_half(b + 12, n);
        e += rx ? 16 : 20;                               /* the channels of the stream */
        for (unsigned i = 0; i < n; i++, e += rx ? 4 : 2) put_half(b + 16 + 2 * i, half(e));
        b += size; returned++;
    }
    put_half(head + 28, returned);
    if (!rx) put_half(head + 30, returned);                 /* the reference gives the same number twice */
    return b;
}

uint8_t *sg_rx_table(const sg_t *s, uint8_t *b, const uint8_t *end, const uint8_t *q) { return table(s, b, end, q, 1); }
uint8_t *sg_tx_table(const sg_t *s, uint8_t *b, const uint8_t *end, const uint8_t *q) { return table(s, b, end, q, 0); }

uint8_t *sg_rx_status(sg_t *s, uint8_t *b, const uint8_t *q, uint32_t st)
{
    unsigned want = half(q + 2);
    uint32_t token = sg_running(s, st);
    unsigned total = token == s->token ? listed_rx(s) : 0;
    unsigned n = want < total ? want : total;
    if (n > RX_STATUS_MAX) n = RX_STATUS_MAX;
    put_word(b, 0); put_word(b + 4, token); put_half(b + 8, n); put_half(b + 10, total);
    b += 12;
    /* Records of 7 u32: number of the stream, packets lost, 0, gaps, 0, 0, arrival offset. The host adds the counts of
     * every reply to its own, so each loss is reported once: reading clears it. Same walk as sg_audio_program: stream
     * `slot` of the audio block is the slot-th one accepted. */
    struct cfg_it it; const uint8_t *e; unsigned len, slot = 0, i = 0;
    cfg_begin(s, &it); cfg_skip_tx(&it);
    while (i < n && cfg_next_rx(&it, &e, &len)) {
        uint32_t lost = rx_accepted(e, slot) ? sg_rx_losses(slot++) : 0;
        if (half(e + 12) == ROUTED_RX_FLAGS) continue;
        if (sg_clock_state(s) != 1) lost = 0;            /* not locked: nothing plays, and dates mean nothing */
        memset(b, 0, 28);
        put_word(b, i++); put_word(b + 4, lost & 0xffff); put_word(b + 12, lost >> 16); put_word(b + 24, 8);
        b += 28;
    }
    return b;
}
