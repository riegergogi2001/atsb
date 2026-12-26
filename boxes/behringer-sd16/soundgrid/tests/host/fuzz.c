/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Random traffic for the control plane and the audio block programming, built with the address and undefined behaviour
 * sanitizers: half-right set_config, clock commands, beacons, properties and raw frames up to 1,514 bytes.
 *
 *   fuzz <seed> <frames>
 *
 * Fails on a report of a sanitizer, a frame sent longer than SG_MAXREPLY, a write to an unknown register of the audio block,
 * or a call that does not return within 20 s. Every frame lies in a block of its exact size, so that a read past its end is
 * seen. What the answers must be is the business of the other tests. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "audio.h"
#include "identity.h"
#include "sg.h"
#include "sg_gain.h"
#include "sg_status.h"
#include "util.h"

static uint32_t now, ms, seed, sent, longest, extra;
static void need(int ok, const char *what) { if (!ok) { fprintf(stderr, "fuzz: %s\n", what); abort(); } }
static uint32_t rnd(uint32_t n) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return seed % n; }

void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t rate) { need(rate >= 44100 && rate <= 96000, "rate that does not exist"); }
void sg_clock_trim(int32_t trim) { (void)trim; }
void audio_hw(unsigned n, uint32_t v) { (void)v; need(n < 28, "unknown audio register"); }
uint32_t audio_ms(void) { return ms++; }                 /* time passes while audio.c waits */
uint32_t sg_now(void) { return now++; }
uint32_t sg_meter(unsigned ch) { need(ch < SG_NPRE + SG_NOUT, "unknown meter"); return ch; }
void sg_preamp_changed(void) { uint32_t w[15]; sg_preamp_msg(w); }
int sg_preamp_taken(void) { return (int)rnd(2); }
void sg_level(unsigned ch, unsigned level) { need(ch < SG_NPRE + SG_NOUT && level < 65536, "level"); }
uint32_t sg_rx_losses(unsigned slot) { need(slot < 4, "unknown stream"); return rnd(9); }
unsigned sg_chain_len(void) { return 144; }
void sg_hw_status(uint32_t w[SG_STATUS_HW]) { for (unsigned i = 0; i < SG_STATUS_HW; i++) w[i] = i; }
void sg_send_at(const uint8_t *f, unsigned len, unsigned word)
{
    uint8_t copy[SG_MAXFRAME + 4];
    need(len <= SG_MAXREPLY + extra && 4 * word + 4 <= len, "frame sent too long, or stamped outside");
    memcpy(copy, f, len); sent++;
    if (len > longest) longest = len;
}

static const uint8_t MACS[4][6] = { { 2, 0x53, 0x3a, 0, 0, 1 }, { 10, 0, 0, 0, 0, 1 }, { 0, 0x1c, 0xd1, 0xaa, 0, 1 }, { 255, 255, 255, 255, 255, 255 } };
/* Service and operation of what LV1, a master and a slave send; the odd ones are not known to the firmware. */
static const uint8_t OPS[][2] = { { 0, 2 }, { 0, 5 }, { 0, 6 }, { 0, 8 }, { 0, 10 }, { 1, 0x10 }, { 1, 0x14 }, { 1, 0x17 }, { 1, 0x18 }, { 1, 0x1c },
    { 1, 0x1c }, { 1, 0x1e }, { 1, 0x1e }, { 1, 0x1e }, { 2, 0x11 }, { 2, 0x12 }, { 2, 0x16 }, { 2, 0x16 }, { 2, 0x20 }, { 4, 1 }, { 4, 2 }, { 9, 1 },
    { 9, 1 }, { 9, 2 }, { 9, 3 }, { 9, 4 }, { 10, 1 }, { 10, 2 }, { 10, 3 }, { 16, 0x30 }, { 3, 1 }, { 2, 0x7f } };
static const uint32_t RATE[] = { 44100, 48000, 88200, 96000, 0, 32000 }, PROP[] = { 0x45, 0x46, SG_STATUS_PROP, 0x20, 0x0a };

/* Bytes of a request that is right in most places; returns its length. */
static unsigned body(uint8_t *b, unsigned svc, unsigned op, const sg_t *s)
{
    unsigned n = rnd(8) ? 12 + rnd(64) : rnd(1478);
    for (unsigned i = 0; i < n; i++) b[i] = (uint8_t)rnd(rnd(2) ? 256 : 4);
    if (svc == 1 && op == 0x1e) {
        unsigned ntx = rnd(8), nrx = rnd(8);
        memset(b, 0, 44); put32(b + 4, 1 + rnd(5)); put16(b + 40, rnd(20) ? ntx : rnd(65536)); put16(b + 42, rnd(20) ? nrx : rnd(65536));
        n = 44;
        for (unsigned i = 0; i < ntx + nrx && n < 1300; i++) {
            unsigned ch = rnd(10) ? rnd(17) : rnd(300), head = i < ntx ? 20 : 16;
            memcpy(b + n, MACS[1 + rnd(2)], 6); put16(b + n + 6, i); put16(b + n + 8, rnd(64)); put16(b + n + 10, i < ntx ? 0 : 8u << rnd(4));
            put16(b + n + 12, i < ntx ? 8u << rnd(4) : rnd(2) ? 0x20 : 0x380); put16(b + n + 14, rnd(2) ? 0x20 : 0x380);
            put16(b + n + head - 2, rnd(40) ? ch : rnd(65536)); n += head;
            for (unsigned k = 0; k < (i < ntx ? (ch + 1) & ~1u : 2 * ch) && n < 1470; k++, n += 2) put16(b + n, rnd(20));
        }
        n -= rnd(10) ? 0 : rnd(n);
    } else if (svc == 1 && op == 0x1c) put32(b, 1 + rnd(5));
    else if (svc == 2 && (op == 0x11 || op == 0x20)) { memcpy(b, MACS[rnd(3)], 6); put32(b + 8, RATE[rnd(6)]); n = n < 16 && rnd(9) ? 16 : n; }
    else if (svc == 2 && op == 0x16) {
        unsigned len = rnd(4) ? (n > 8 ? n - 8 : 0) : rnd(65536);
        put32(b, PROP[rnd(5)]); put16(b + 4, rnd(5) ? len : 0); put16(b + 6, rnd(9));
        if (rnd(2)) {                                    /* a frame of the IONIC controller with a right checksum */
            unsigned sum = 0;
            for (unsigned i = 0; i < 34; i++) { b[8 + 2 * i] = i ? 2 : 3; if (!i) b[9] = (uint8_t)rnd(12); if (i < 33) sum += b[9 + 2 * i]; }
            b[75] = (uint8_t)sum; put32(b, 0x45); put16(b + 4, 68); n = 76;
        }
    } else if (svc == 9 && op == 1) {
        put32(b, now + rnd(200) * rnd(4)); put32(b + 16, rnd(9) ? s->rate : RATE[rnd(6)]); put32(b + 28, rnd(6)); put32(b + 32, rnd(6));
        put32(b + 36, now + rnd(9000)); n = rnd(9) ? 48 : n;
    } else if (svc == 9 && op == 3) { put32(b, 0); put32(b + 4, s->sync_t1); n = n < 28 ? 28 : n; }
    return n;
}

int main(int argc, char **argv)
{
    static sg_t s;
    static uint8_t f[4096];
    seed = argc > 1 ? (uint32_t)atoi(argv[1]) * 2654435761u | 1 : 1;
    unsigned count = argc > 2 ? (unsigned)atoi(argv[2]) : 100000;
    sg_init(&s, MACS[0], &sg_id_ionic, 2 + rnd(2));
    now = rnd(0xffffffff); ms = 0xffff0000u;             /* across the end of the milliseconds */
    for (unsigned i = 0; i < count; i++) {
        const uint8_t *op = OPS[rnd(sizeof OPS / 2)];
        /* Every other thousand without a change of master, so that a slave has the time to lock. */
        if (i / 1000 & 1 && op[0] == 2 && (op[1] == 0x11 || op[1] == 0x20)) op = OPS[24];
        unsigned at = 12, clock = op[0] == 9 ? op[1] <= 3 : op[0] == 10 && op[1] == 2, len;
        memcpy(f, MACS[clock || !rnd(8) ? (rnd(2) ? 0 : 3) : op[1] == 6 ? 3 : 0], 6); memcpy(f + 6, MACS[op[0] == 9 ? 2 : 1 + rnd(2)], 6);
        if (!rnd(3)) { put32(f + at, 0x00e00081); at += 4; }
        f[at] = 0x89; f[at + 1] = 8; at += 2;
        memset(f + at, 0, 22); put32(f + at, 0x00030501); f[at + 4] = 1; f[at + 6] = op[0]; f[at + 8] = (uint8_t)(clock ? op[0] : 0x64 + op[0]);
        f[at + 10] = op[1]; f[at + 11] = 2;
        len = at + 22 + body(f + at + 22, op[0], op[1], &s);
        if (!rnd(20)) for (unsigned k = rnd(6); k--; ) f[rnd(len)] = (uint8_t)rnd(256);      /* damaged */
        if (!rnd(50)) len = rnd(len + 1);                                                    /* cut */
        if (len > 1514) len = 1514;
        uint8_t *exact = malloc(len ? len : 1);
        memcpy(exact, f, len);
        alarm(20);
        /* A property that comes back is 4 bytes longer than its request: too long only for requests that the receive queue
         * drops (SG_MAXCFG + 36 is the longest it lets through), kept here for what they make the program read. */
        extra = len > SG_MAXCFG + 36 ? 4 : 0;
        sg_handle(&s, exact, len, now, ms);
        free(exact);
        now += rnd(rnd(30) ? 500 : 30000); ms += rnd(rnd(30) ? 10 : 600);
        sg_tick(&s, now, ms); sg_gain_tick(ms); audio_follow(&s, rnd(200) ? 0 : rnd(65536));
        need(s.cfg_len <= SG_MAXCFG, "configuration longer than its place");
    }
    printf("seed %s: %u frames, %u sent, the longest %u bytes\n", argc > 1 ? argv[1] : "0", count, sent, longest);
    return 0;
}
