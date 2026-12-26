/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Host bench of the web page and of the IPv4 under it (fw/net*.c, fw/web*.c, fw/peaks.c). One command per line on standard
 * input; every answer is any number of "F <frame in hexadecimal>" (frames sent), then what is given here:
 *
 *   I <address> <secret, hex>           start: our Ethernet address -> "ok"
 *   R <ms> <frame in hexadecimal>       a received frame, and what the TCP sends at the next turn -> "ok"
 *   T <ms> <link> <port in use>         one periodic call -> "ok"
 *   A                                   -> "ip <our address as it lies in a frame, 0: none>"
 *   B <address as it lies in a frame, hex>     choice_switch(), 0: none -> "ok"
 *   P <channel> <peak>                  a peak in the audio block, 24 bits -> "ok"
 *   H <channel>                         LV1 reads the peak -> "peak <value>"
 *   D <owner> <master> <has master> <R_PRE> <damaged> <gaps> <identify until ms> <rate> <mode>    what the page shows -> "ok"
 *   G <channel> <gain>, V <channel> <0 or 1>     as LV1 sets them -> "ok"
 *   N <kind> <detail> <number> <ms>    an event -> "ok"
 *   E <R_STATUS> <damaged> <gaps> <queue> <cuts, hex> <ms>    one look at the state for the event log -> "ok"
 *   S <time to spare, hex>              of the received streams -> "ok"
 *   C <command> <d0> <d1>               a controller command of LV1 (sg_preamp.c) -> "ok"
 *   X <ms> <frame in hexadecimal>       a received SoundGrid frame -> "ok"
 *   L <port_status(), hex> <losses of stream 1>     for the details of the page -> "ok"
 *   Q                                   what the unit does: "does <48 V, hex> <messages to the controller> <level of outputs 1 to 8> <gain of
 *                                       inputs 1 to 16, half dB>"
 *   Z <seed> <frames>                   damaged frames at random -> "ok"
 *
 * Built with the sanitizers: a received frame lies in a block of its exact size, so that a read past its end is seen. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "box.h"
#include "identity.h"
#include "crc32.h"
#include "event_watch.h"
#include "events.h"
#include "net.h"
#include "net_choice.h"
#include "net_tcp.h"
#include "page_rom.h"
#include "peaks.h"
#include "sg_gain.h"
#include "sg_preamp.h"
#include "sg_status.h"
#include "util.h"
#include "web_state.h"

static sg_t dev;
static uint32_t buf[NET_BUF / 4 + 1], hw_peak[SG_NPRE + SG_NOUT], spare = 0xffffffff, state, pre, damaged, gaps;
static const char *program;
static int quiet;
static uint32_t now;                         /* time of the last command that had one, ms */
static unsigned messages, level[SG_NPRE + SG_NOUT];
static unsigned sent;
static uint32_t next_seq, next_ack;         /* what a well-behaved host would send after the last segment of the SD16 */

static void need(int ok, const char *what) { if (!ok) { fprintf(stderr, "nettest: %s\n", what); abort(); } }

void con_putc(char c) { (void)c; }
void sg_set_rate(uint32_t rate) { (void)rate; }
void sg_clock_trim(int32_t trim) { (void)trim; }
void sg_audio_reg(unsigned n, uint32_t v) { (void)n; (void)v; }
uint32_t sg_now(void) { return 0; }
uint32_t sg_meter(unsigned ch) { return peaks_host(ch); }
void sg_preamp_changed(void) { messages++; }
int sg_preamp_taken(void) { return 1; }
unsigned sg_chain_len(void) { return BOX_CHAIN; }
void sg_level(unsigned ch, unsigned to) { level[ch] = to; }
uint32_t page_beside(unsigned i)
{
    static uint32_t page[PAGE_BESIDE];
    static int read;
    if (!read) {                             /* made with the header, next to this program */
        char name[1000];
        snprintf(name, sizeof name, "%.*sweb_page.bin", (int)(strrchr(program, '/') + 1 - program), program);
        FILE *f = fopen(name, "rb");
        need(f && fread(page, 1, sizeof page, f) > 0, "no web_page.bin");
        read = 1; fclose(f);
    }
    need(i < PAGE_BESIDE, "page read past its end");
    return page[i];
}
uint32_t sg_rx_losses(unsigned slot) { (void)slot; need(0, "a counter of LV1 was read"); return 0; }
void sg_send_at(const uint8_t *f, unsigned len, unsigned word) { (void)f; (void)len; (void)word; }
uint32_t port_status(void) { return state; }
uint32_t rx_spare(void) { uint32_t v = spare; spare = 0xffffffff; return v; }
uint32_t peaks_take(unsigned ch) { uint32_t v = hw_peak[ch]; hw_peak[ch] = 0; return v; }
void sg_hw_status(uint32_t w[SG_STATUS_HW])
{
    memset(w, 0, 4 * SG_STATUS_HW);
    for (unsigned i = 0; i < SG_STATUS_HW; i++) w[i] = 0x01020304u * (i + 1);
    w[8] = pre; w[10] = damaged; w[11] = gaps;
}

void net_send(const uint32_t *head, unsigned n, const uint32_t *rest, unsigned len)
{
    uint8_t f[NET_FRAME_MAX];
    need(len >= 42 && len <= sizeof f, "length of a frame sent");
    need(++sent == 1, "two frames sent in one call");
    unsigned a = 4 * n < len ? 4 * n : len;
    memcpy(f, head, a); memcpy(f + a, rest, len - a);
    if (f[13] == 0 && f[23] == PROTO_TCP) {
        next_seq = be32(f + 42);
        next_ack = be32(f + 38) + len - 34 - (f[46] >> 4 << 2) + (f[47] & 1) + (f[47] >> 1 & 1);
    }
    if (quiet) return;
    printf("F ");
    for (unsigned i = 0; i < len; i++) printf("%02x", f[i]);
    putchar('\n');
}

static void receive(const uint8_t *f, unsigned len, uint32_t ms)
{
    uint8_t *exact = malloc(len ? len : 1);
    memcpy(exact, f, len);
    memset(buf, 0xa5, sizeof buf); buf[NET_BUF / 4] = 0x600dc0de;
    sent = 0;
    net_frame(exact, len, ms);
    need(buf[NET_BUF / 4] == 0x600dc0de, "net.buf overrun");
    free(exact);
}

static uint32_t seed;
static uint32_t rnd(uint32_t n) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return seed % n; }

/* Frames that are right up to a point: lengths and checksums mostly agree with what is there, contents are random. */
static void damaged_frames(unsigned count)
{
    static uint8_t f[1600];
    static const char *const ask[] = { "GET / HTTP/1.1\nHost:1\n\n   ", "GET /s HTTP/1.1\nHost:1\n\n  ", "GET /e HTTP/1.1\nHost:1\n\n  ",
        "GET /d HTTP/1.1\nHost:1\n\n  ", "PUT /gain/9/33 \nHost:1\n\n  ", "PATCH /gain/16/up \nHost:1\n\n" };
    uint32_t ms = 0;
    quiet = 1;
    for (unsigned k = 0; k < count; k++) {
        unsigned kind = rnd(5), len = 60 + rnd(rnd(4) ? 60 : 540), l4 = len - L4;
        for (unsigned i = 0; i < len; i++) f[i] = (uint8_t)rnd(rnd(2) ? 256 : 3);
        memcpy(f, dev.mac, 6); f[6] = 2; f[12] = 8; f[13] = 0;
        if (kind == 0) {
            f[13] = 6; put32(f + 12, 0x01000608); put32(f + 16, 0x04060008); f[20] = 0; f[21] = (uint8_t)(1 + rnd(2));
            if (rnd(2)) put32(f + 28, net.ip);
            if (rnd(2)) put32(f + 38, net.ip);
        } else {
            f[14] = 0x45; put16(f + 16, swap16(len - 14)); put16(f + 20, 0x0040);
            f[23] = kind == 1 ? PROTO_ICMP : kind == 2 ? PROTO_UDP : PROTO_TCP;
            f[26] = 10; put32(f + 30, net.ip);
            if (kind == 1) put16(f + 34, 8);
            if (kind == 2) {
                put32(f + 34, 0x44004300); put16(f + 38, swap16(l4)); put16(f + 40, 0);
                if (l4 > 248) {
                    f[42] = 2; put32(f + 46, crc32_eth(dev.mac, 6) + 1 + rnd(3)); memcpy(f + 70, dev.mac, 6); put32(f + 278, 0x63538263);
                    if (l4 > 270) { f[282] = 53; f[283] = 1; f[284] = (uint8_t)(1 + rnd(7)); f[285] = 54; f[286] = 4; f[291] = 51; f[292] = 4; }
                }
            }
            if (kind >= 3) {
                /* Mostly the right numbers, so that whole answers are fetched. */
                put16(f + 34, 0x1234 + !rnd(9)); put16(f + 36, 0x5000); put32(f + 26, 0x0100000a); f[46] = (uint8_t)(rnd(9) ? 0x50 : rnd(256));
                f[47] = (uint8_t)(rnd(3) ? 16 : rnd(2) ? 2 : rnd(32));
                uint32_t seq = next_seq + !rnd(9), ack = next_ack - !rnd(9);
                put16(f + 38, swap16(seq >> 16)); put16(f + 40, swap16(seq)); put16(f + 42, swap16(ack >> 16)); put16(f + 44, swap16(ack));
                if (rnd(2) && len > 80) memcpy(f + 54, ask[rnd(sizeof ask / sizeof *ask)], 26);
            }
            if (!rnd(20)) f[14 + rnd(20)] = (uint8_t)rnd(256);
            put16(f + 24, 0); put16(f + 24, ~net_sum(f + 14, 20, 0));
            if (kind >= 3) {
                put16(f + 50, 0); put16(f + 50, ~net_sum(f + 26, 8 + l4, (PROTO_TCP << 8) + swap16(l4)));
            }
        }
        receive(f, rnd(30) ? len : rnd(len + 1), ms);
        ms += rnd(rnd(20) ? 5 : 3000);
        sent = 0;
        net_tick(ms, rnd(5000) != 0, rnd(500) == 0);
    }
    quiet = 0;
}

int main(int argc, char **argv)
{
    (void)argc; program = argv[0];
    static char line[8192];
    static uint8_t f[4000];
    setvbuf(stdout, 0, _IOLBF, 0);
    while (fgets(line, sizeof line, stdin)) {
        unsigned a, b, c, d, e, g, h, i, j;
        alarm(line[0] == 'Z' ? 120 : 5);                 /* a call that does not return: the unit would hang */
        char mac[13];
        if (line[0] == 'I' && sscanf(line + 1, "%12s %x", mac, &a) == 2) {
            uint8_t m[6];
            for (i = 0; i < 6; i++) { sscanf(mac + 2 * i, "%2x", &b); m[i] = (uint8_t)b; }
            sg_init(&dev, m, &sg_id_ionic, SG_NORMAL);
            net_init(&dev, buf, a);
        } else if (line[0] == 'R') {
            char *p = line + 1;
            uint32_t ms = (uint32_t)strtoul(p, &p, 10);
            unsigned n = 0;
            while (*p == ' ') p++;
            while (n < sizeof f && sscanf(p, "%2x", &b) == 1) { f[n++] = (uint8_t)b; p += 2; }
            now = ms;
            receive(f, n, ms);
            sent = 0;
            tcp_tick(ms);
        } else if (line[0] == 'X') {
            char *p = line + 1;
            unsigned n = 0;
            now = (uint32_t)strtoul(p, &p, 10);
            while (*p == ' ') p++;
            while (n < sizeof f && sscanf(p, "%2x", &b) == 1) { f[n++] = (uint8_t)b; p += 2; }
            sg_handle(&dev, f, n, 0, now);
        } else if (line[0] == 'T' && sscanf(line + 1, "%u %u %u", &a, &b, &c) == 3) { sent = 0; now = a; sg_tick(&dev, 0, now); net_tick(a, (int)b, (int)c); }
        else if (line[0] == 'B' && sscanf(line + 1, "%x", &a) == 1) choice_switch(a);
        else if (line[0] == 'A') { printf("ip %08x\n", net.ip); continue; }
        else if (line[0] == 'P' && sscanf(line + 1, "%u %u", &a, &b) == 2) { if (b > hw_peak[a]) hw_peak[a] = b; }
        else if (line[0] == 'H' && sscanf(line + 1, "%u", &a) == 1) { printf("peak %u\n", sg_meter(a)); continue; }
        else if (line[0] == 'D' && sscanf(line + 1, "%u %u %u %u %u %u %u %u %u", &a, &b, &c, &d, &e, &g, &h, &i, &j) == 9) {
            dev.has_owner = dev.has_ctrl = (uint8_t)a; dev.ctrl_ms = now; dev.is_master = (uint8_t)b; dev.has_master = (uint8_t)c;
            pre = d; damaged = e; gaps = g; dev.dev_state = h != 0; dev.ident_until = h; dev.rate = i; dev.mode = (uint8_t)j;
        } else if (line[0] == 'G' && sscanf(line + 1, "%u %u", &a, &b) == 2) sg_gain_want(a, b);
        else if (line[0] == 'V' && sscanf(line + 1, "%u %u", &a, &b) == 2) sg_preamp_set(a, 0, (int)b);
        else if (line[0] == 'N' && sscanf(line + 1, "%u %u %u %u", &a, &b, &c, &d) == 4) event_note(a, b, c, d);
        else if (line[0] == 'E' && sscanf(line + 1, "%u %u %u %u %x %u", &a, &b, &c, &d, &e, &g) == 6) {
            struct ev_seen seen = { a, (uint16_t)b, (uint16_t)c, (uint16_t)d, e };
            event_watch(&dev, &seen, g);
        } else if (line[0] == 'S' && sscanf(line + 1, "%x", &a) == 1) spare = a;
        else if (line[0] == 'C' && sscanf(line + 1, "%u %u %u", &a, &b, &c) == 3) {
            uint8_t t[IONIC_FRAME];
            for (i = 0; i < IONIC_FRAME; i++) t[i] = i & 1 ? 0 : 2;
            t[0] = 3; t[1] = (uint8_t)a; t[3] = (uint8_t)b; t[5] = (uint8_t)c;
            /* Command 3 names 12 outputs: all to d1, but output d0. */
            if (a == IONIC_CMD_LEVEL) for (i = 0; i < 12; i++) t[3 + 2 * i] = (uint8_t)(i == b ? !c : c);
            for (i = 1; i < IONIC_FRAME - 1; i += 2) t[IONIC_FRAME - 1] = (uint8_t)(t[IONIC_FRAME - 1] + t[i]);
            sg_tunnel_ionic(&dev, t);
        } else if (line[0] == 'L' && sscanf(line + 1, "%x %u", &a, &b) == 2) { state = a; event_lost(1, b, 0); }
        else if (line[0] == 'Q') {
            printf("does %x %u", sg_phantom(), messages);
            for (i = 16; i < 24; i++) printf(" %u", level[i]);
            for (i = 0; i < SG_NPRE; i++) printf(" %u", sg_gain_asked(i));
            putchar('\n');
            continue;
        }
        else if (line[0] == 'Z' && sscanf(line + 1, "%u %u", &a, &b) == 2) { seed = a * 2654435761u | 1; damaged_frames(b); }
        else return 2;
        puts("ok");
    }
    return 0;
}
