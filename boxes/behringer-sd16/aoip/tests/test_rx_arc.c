/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/rx_arc.c: the lists that a controller reads about our outputs, byte by byte, and where their parts lie. The flows are put into the
 * table directly, so that every number of flows and slots is seen; that the table is filled right: test_rx.c. */
#include "hal.h"
#include "net.h"
#include "platform.h"
#include "rx_parts.h"
#include "rx_world.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t *a; static unsigned n;             /* the last answer */

static unsigned ask(unsigned op, unsigned first)
{
    const uint8_t req[16] = { 0x28, 0x09, 0, 16, 0x74, 0x87, (uint8_t)(op >> 8), (uint8_t)op, 0, 0, 0, 1, 0, (uint8_t)first, 0, 0 };
    unsigned result = world_arc(req, 16, &a, &n);
    assert(n < PKT_MAX && rd16(a + 2) == n && rd16(a + 4) == 0x7487 && rd16(a + 6) == op);
    return result;
}

/* Flow `f` (from 0) runs with `slots` channels; output `f` + s plays slot s of it. */
static void flow(unsigned f, unsigned slots, uint32_t group)
{
    rx_flow[f] = (rx_flow_t){ .state = FLOW_ON, .place = (uint8_t)f, .slots = (uint8_t)slots, .group = group };
    for (unsigned s = 0; s < slots && f + s < RX_CHANNELS; s++)
        rx_out[f + s] = (rx_out_t){ .state = RX_RUN, .place = (uint8_t)(f + s), .flow = (uint8_t)f, .slot = (uint8_t)s };
}

/* The answer worked out by hand from the layout of genuine units (docs/protocol-notes.md): Dante Controller asked for ours without
 * end while two of its records lay beside a multiple of 4. */
static void example(void)
{
    static const uint8_t want[92] =
        "\x28\x01\x00\x5c\x74\x87\x32\x00\x00\x01\x08\x01\x00\x1c\0\0\0\0\0\0\0\0\0\0\0\0\0\0"
        "\x00\x01\x00\x01\x00\x00\xbb\x80\x00\x00\x00\x18\x00\x01\x00\x04\x00\x01\x00\x3c\x00\x44\x00\x46\x00\x48\x00\x4a\x00\x4c\x00\x00"
        "\x08\x02\x38\x00\xa9\xfe\xfc\x96\x00\x01\x00\x02\x00\x04\x00\x08\x00\x09\x00\x01\x08\x00\x00\x00\x00\x1e\x84\x80\0\0\0";
    uint32_t ip = net.ip;
    world_reset(1);
    our_ip(0, IPV4(169, 254, 252, 150));
    dev.latency_ns = 2000000;            /* as in the example */
    flow(0, 4, 0);
    assert(ask(0x3200, 1) == MSG_OK && n == 92 && !memcmp(a, want, 92));
    rx_out[0].state = rx_out[1].state = rx_out[2].state = rx_out[3].state = RX_ASK;       /* no audio yet */
    ask(0x3200, 1); assert(!memcmp(a, want, 76) && rd32(a + 76) == 0x00080000);
    our_ip(0, ip);
    world_reset(1);
    assert(ask(0x3200, 1) == MSG_OK && n == 28 && a[1] == 1 && a[10] == RX_FLOWS && !a[11]);
}

static void name_output(unsigned ch, const char *name)
{
    uint8_t req[64] = { 0x28, 0x09, 0, 0, 0, 1, 0x30, 1, 0, 0, 1, 1, 0, (uint8_t)ch, 0, 16 };
    strcpy((char *)req + 16, name);
    req[3] = (uint8_t)(17 + strlen(name));
    assert(world_arc(req, req[3], &a, &n) == MSG_OK);
}

/* The list of outputs, 20 bytes each and their texts behind: whole outputs only, and where the next page begins is said by the number of
 * the last. */
static void pages(void)
{
    char name[32];
    world_reset(1);
    assert(ask(0x3000, 1) == MSG_OK && a[10] == RX_CHANNELS && a[11] == RX_CHANNELS && !rd16(a + 14));     /* bit 0x0400 would forbid other names */
    for (unsigned length = 1; length < 32; length++) {
        for (unsigned o = 0; o < RX_CHANNELS; o++) {
            memset(name, 'a', sizeof name); name[length] = 0;
            if (length > 1) name[0] = (char)('A' + o); else name[0] = (char)('a' + o);
            name_output(o + 1, name);
            if (o % 3) { rx_out[o].state = RX_SEARCH; memcpy(rx_out[o].channel, name, 32); memcpy(rx_out[o].unit, name, 32); }
        }
        unsigned next = 1, asked = 0;
        for (unsigned result = MSG_MORE; result != MSG_OK; asked++) {
            result = ask(0x3000, next);
            assert((result == MSG_OK || result == MSG_MORE) && a[10] == a[11] && a[11] && asked < 4);
            for (unsigned k = 0; k < a[11]; k++, next++) {
                const uint8_t *item = a + 12 + 20 * k;
                assert(rd16(item) == next && rd16(item + 4) + 16u <= n && !(rd16(item + 4) & 3) && rd32(a + rd16(item + 4)) == 48000);
                memset(name, 'a', sizeof name); name[length] = 0;
                name[0] = (char)((length > 1 ? 'A' : 'a') + next - 1);
                assert(rd16(item + 10) + length < n && !strcmp((const char *)a + rd16(item + 10), name));
                if ((next - 1) % 3) assert(!strcmp((const char *)a + rd16(item + 6), name) && !strcmp((const char *)a + rd16(item + 8), name));
                else assert(!rd16(item + 6) && !rd16(item + 8));
            }
            assert(result == (next > RX_CHANNELS ? MSG_OK : MSG_MORE));
        }
        /* 12 outputs need a second page when their names are long, 8 never. */
        assert(asked == (length < 11 || RX_CHANNELS == 8 ? 1 : asked) && (length < 31 || asked == (RX_CHANNELS == 8 ? 1 : 2)));
    }
    assert(ask(0x3000, RX_CHANNELS + 1) == MSG_OK && !a[11] && ask(0x3000, 255) == MSG_OK && !a[11]);
}

/* 1 to 8 flows of 1 to 8 slots: whole, in the order of their numbers, every 32-bit value on a multiple of 4. */
static void every_size(void)
{
    for (unsigned flows = 1; flows <= RX_FLOWS; flows++) for (unsigned slots = 1; slots <= RX_SLOTS; slots++) {
        world_reset(1);
        for (unsigned f = 0; f < flows; f++) flow(f, slots, f & 1 ? IPV4(239, 255, 1, f) : 0);
        assert(ask(0x3200, 1) == MSG_OK && a[10] == RX_FLOWS && a[11] == flows);
        for (unsigned f = 0; f < flows; f++) {
            unsigned r = rd16(a + 12 + 2 * f), address = rd16(a + r + 18), state = rd16(a + r + 20 + 2 * slots);
            assert(!(r & 3) && !(address & 3) && !(state & 3) && address >= r + 22 + 2 * slots && state + 16 <= n);
            assert(rd16(a + r) == f + 1 && rd16(a + r + 2) == 1 && rd32(a + r + 4) == 48000 && rd32(a + r + 8) == 24);
            assert(rd16(a + r + 12) == 1 && rd16(a + r + 14) == slots && rd16(a + r + 16) == 1);
            assert(rd16(a + address) == 0x0802 && rd16(a + address + 2) == (f & 1 ? PORT_MEDIA_GROUP : PORT_RX_MEDIA + f));
            assert(rd16(a + state) == (f & 1 ? 10 : 9) && rd32(a + state + 8) == 1000000);
            for (unsigned s = 0; s < slots; s++) assert(rd16(a + r + 20 + 2 * s) == address + 8 + 2 * s);
        }
        ask(0x3200, flows); assert(a[11] == 1 && rd16(a + rd16(a + 12)) == flows);      /* asked for from the last one on */
        ask(0x3200, flows + 1); assert(!a[11]);
    }
}

int main(void)
{
    example(); every_size(); pages();
    puts("rx lists: the receive flows as genuine units list theirs, 1 to 8 of them with 1 to 8 slots; the outputs in pages when their names are long");
    return 0;
}
