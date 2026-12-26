/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* device.c, msg.c, stencil.c and dns.c, and the register values of hal.h. */
#include "clock.h"
#include "device.h"
#include "dns.h"
#include "hal.h"
#include "msg.h"
#include "platform.h"
#include "stencil.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

clock_now_t clk;                         /* for side.c, which the platform needs */

static void names(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff };
    char s[3];
    device_init(mac, OUT_1_8);
    assert(!strcmp(dev.name, BOX_NAME "-a00bff") && !memcmp(dev.id, "\x02\x53\x3d\xff\xfe\xa0\x0b\xff", 8) && !dev.identify_until);
    for (unsigned ch = 1; ch <= 99; ch++) {
        char want[4];
        snprintf(want, sizeof want, "%02u", ch % 100);
        channel_name(ch, s); assert(!strcmp(s, want));
    }
}

static void packets(void)
{
    static const uint8_t req[12] = { 0x27, 0xff, 0, 12, 0x12, 0x34, 0x20, 0, 0, 0, 0, 1 };
    msg_t m;
    msg_answer(&m, req);
    msg_put(&m, 0x123456, 3);
    unsigned at = msg_text(&m, "ab");
    msg_bytes(&m, 0, 2);
    msg_at16(&m, 11, 0xbeef);
    assert(at == 13 && msg_end(&m, MSG_MORE) == 18);
    assert(!memcmp(m.p, "\x27\xff\x00\x12\x12\x34\x20\x00\x81\x12\x12\xbe\xef" "ab\0\0\0", 18));
    /* never past the end, whatever is put */
    while (!msg_full(&m)) msg_text(&m, "0123456789");
    msg_put(&m, 1, 4); msg_text(&m, "x"); msg_at16(&m, PKT_MAX - 1, 1);
    assert(m.n == PKT_MAX);

    char d[NAME_MAX_LEN];
    uint8_t *q = malloc(50);
    memset(q, 'n', 50);
    q[20] = 0;
    assert(msg_copy_text(d, q, 50, 10) == 10 && strlen(d) == 10);
    assert(!msg_copy_text(d, q, 50, 0) && !msg_copy_text(d, q, 50, 21) && !msg_copy_text(d, q, 50, 45) && !msg_copy_text(d, q, 50, 60) && !*d);
    memset(q, 'n', 50); q[31] = 0; assert(msg_copy_text(d, q, 50, 0) == 0 && msg_copy_text(d, q, 50, 1) == 30);
    q[31] = 'n'; q[32] = 0; assert(msg_copy_text(d, q, 50, 1) == 31);
    q[32] = 'n'; q[33] = 0; assert(msg_copy_text(d, q, 50, 1) == 0);
    free(q);
}

/* Each kind of step once, two rows one behind the other. */
static void tables(void)
{
    static const uint8_t rows[] = {
        2, 0xaa, 0xbb, STENCIL_ZEROS(3), STENCIL_NUMBER(1), STENCIL_NUMBER(4), STENCIL_BYTES(3), STENCIL_VALUES, STENCIL_VALUE(1, 2), STENCIL_16(0x0102), STENCIL_NUMBER(2), STENCIL_VALUE(0, 1), 0,
        STENCIL_ZEROS(63), 4, STENCIL_32(0xfffefdfcu), STENCIL_VALUES, STENCIL_VALUE(200, 32), STENCIL_BYTES(25), 0, 7
    };
    static uint8_t far[232];
    msg_start(&msg);
    stencil_put(rows, 0x112233, 0xdeadbeefu, "xyz", "ABC", 0x1234567);
    /* STENCIL_16 stands as it is in the row: one byte that follows, 2. */
    assert(msg.n == 19 && !memcmp(msg.p, "\xaa\xbb\0\0\0\x33\xde\xad\xbe\xefxyzBC\2\x45\x67" "A", 19));
    const uint8_t *next = stencil_end(rows);
    assert(next[-1] == 0 && next[0] == STENCIL_ZEROS(63) && *stencil_end(next) == 7);
    memset(far + 200, 9, 32);
    msg_start(&msg);
    stencil_put(next, far, far + 201);
    assert(msg.n == 63 + 4 + 32 + 25 && !msg.p[62] && !memcmp(msg.p + 63, "\xff\xfe\xfd\xfc\x09", 5) && msg.p[123] == 9);
}

static void dns(void)
{
    static const char full[] = "01@" "SD16-a._netaudio-chan._udp.local";
    uint8_t m[128];
    unsigned end = DNS_HEAD + dns_put(m + DNS_HEAD, "_netaudio-chan._udp.local"), at = end;
    assert(end == DNS_HEAD + 27 && dns_is(m, end, DNS_HEAD, "_NetAudio-chan._udp.local") && dns_skip(m, end, DNS_HEAD) == end);
    memcpy(m + at, "\x09" "01@sd16-A\xc0\x0c", 12); end += 12;
    assert(dns_is(m, end, at, full) && dns_skip(m, end, at) == end);
    assert(!dns_is(m, end, at, "01@" "SD16-a") && !dns_is(m, end, at, "01@" "SD16-a._netaudio-chan._udp.localx") && !dns_is(m, end, at, "01@" "SD16-ab._netaudio-chan._udp.local"));
    assert(!dns_is(m, end, at, "01@" "SD16-a._netaudio-chan._udp") && !dns_is(m, end, at, "") && !dns_is(m, end - 1, at, full) && !dns_skip(m, end - 1, at));
    /* The end of the first label: the unit's name behind "01@", through a jump too, and where the label is all of it. */
    assert(dns_label_ends(m, end, at, "SD16-A") == at + 4 && m[at + 3] == '@' && dns_label_ends(m, end, at, "01@sd16-a") == at + 1);
    assert(dns_label_ends(m, end, DNS_HEAD, "_netaudio-chan") == DNS_HEAD + 1 && m[DNS_HEAD] == 14 && dns_label_ends(m, end, at, "") == at + 10);
    assert(!dns_label_ends(m, end, at, "SD16-b") && !dns_label_ends(m, end, at, "x01@" "SD16-a") && !dns_label_ends(m, at + 9, at, "SD16-a"));
    assert(!dns_label_ends(m, end, end, "a") && !dns_label_ends(m, end, end - 1, "a"));
    memcpy(m + end, "\xc0", 1); m[end + 1] = (uint8_t)at;
    assert(dns_label_ends(m, end + 2, end, "sd16-a") == at + 4 && !dns_label_ends(m, end + 1, end, "sd16-a"));
    m[at] = 0xc0; m[at + 1] = (uint8_t)at;               /* a loop */
    assert(!dns_is(m, end, at, full) && !dns_label_ends(m, end, at, "SD16-a"));
    srand(1);
    for (int k = 0; k < 200000; k++) {                   /* anything: nothing is read outside */
        unsigned len = (unsigned)rand() % 40 + 1;
        uint8_t *x = malloc(len);
        for (unsigned i = 0; i < len; i++) x[i] = (uint8_t)(rand() % 4 ? rand() % 6 : 0xc0 + rand() % 2);
        dns_is(x, len, (unsigned)rand() % len, full); dns_skip(x, len, (unsigned)rand() % len);
        dns_label_ends(x, len, (unsigned)rand() % len, &"\1\2"[rand() % 3]);
        free(x);
    }
}

static void registers(void)
{
    assert(aud_output(7, 1, 5, 3) == 0x7d3 && aud_rx_flow(2, 8, IPV4(239, 255, 201, 92)) == 0x0218c95c && aud_rx_flow(3, 4, 0) == 0x03040000);
    assert(aud_tx_flow(7, 4, 16) == 0x714 && aud_tx_flow(1, 0, 8) == 0x100 && aud_tx_slot(2, 3, 16) == (TX_CHANNELS > 16 ? 0xa6f : 0x27f) && slot_input(aud_tx_slot(2, 3, 16)) == 16);
    assert(slot_input(aud_tx_slot(7, 7, TX_CHANNELS)) == TX_CHANNELS && !slot_input(aud_tx_slot(2, 3, 0)));
    assert(aud_tx_head(7, 42, 2) == 0x1ea02);
    for (uint32_t c = 0; c < 340; c++) {                 /* the fraction grows, and never spills into the sample */
        assert(hal_pos(5, c, 50332) >> 16 == 5 && (!c || hal_pos(5, c, 50332) >= hal_pos(5, c - 1, 50332)));
        double want = c * 65536.0 * 48000 / 16e6, got = (double)(hal_pos(5, c, 50332) & 0xffff);
        if (c < 333) assert(got > want - 2 && got < want + 2);
    }
}

int main(void)
{
    names(); packets(); tables(); dns(); registers();
    puts("packet: names, packet builder, its tables, DNS names and register values right");
    return 0;
}
