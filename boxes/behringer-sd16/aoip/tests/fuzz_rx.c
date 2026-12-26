/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Damaged messages for every parser of the receive side, under the sanitizers: records, answers to our requests, orders of a
 * controller. Damaged in a running world (rx_world.c), whose senders check that what we send stays right, and that all works again once
 * the damage ends; and pure noise straight into the functions. */
#include "platform.h"
#include "rx_parts.h"
#include "rx_world.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned dice(unsigned n) { return (unsigned)rand() % n; }

static void damage(uint8_t *d, unsigned len)
{
    static const uint8_t nasty[] = { 0, 1, 0x7f, 0x80, 0xc0, 0xff, '=', '.', '9', 0x3f };
    if (!len || dice(3) == 0) return;
    for (unsigned n = 1 + dice(6); n--; ) {
        unsigned at = dice(4) ? dice(len) : dice(len < 40 ? len : 40);
        d[at] = dice(2) ? nasty[dice(sizeof nasty)] : (uint8_t)rand();
    }
}

static void damaged_world(unsigned seed)
{
    static const unsigned hz[] = { 48000, 96000, 44100, 88200 };
    world_hz = hz[seed % 4];
    world_reset(seed);
    unit_t *a = world_unit(0, "Mixer", 1), *b = world_unit(1, "Box-2", 2);
    b->bundle = 32; b->group = IPV4(239, 255, 201, 92);
    world_tap = damage;
    for (unsigned k = 0; k < 15; k++) {
        char name[4];
        snprintf(name, sizeof name, "%02u", 1 + dice(16));
        world_patch(dice(RX_CHANNELS), name, dice(2) ? "Mixer" : "Box-2");
        world_run(500 + dice(2000));
        uint8_t r[80] = { 0x28, 0x09, 0, 80, 0, 7, 0x30, (uint8_t)(dice(2) ? 0x10 : dice(2) ? 0x14 : 0), 0, 0, 2, 2, 0, 1, 0, 52, 0, 55, 0, 2, 0, 55, 0, 52 };
        memcpy(r + 52, "01\0Box-2", 9);
        for (unsigned i = 0; i < 20; i++) { uint8_t q[80]; memcpy(q, r, 80); damage(q + 10, 70); q[3] = (uint8_t)(10 + dice(71)); world_arc(q, q[3], 0, 0); }
    }
    world_tap = 0;
    for (unsigned i = 0; i < RX_CHANNELS; i++) world_patch(i, 0, 0);
    world_patch(0, "01", "Mixer"); world_patch(1, "02", "Box-2");
    world_run(20000);
    const unit_t *who = 0;
    if (rx_out[0].state != RX_RUN || world_plays(0, &who) != 1 || who != a || rx_out[1].state != RX_RUN || world_plays(1, &who) != 2 || who != b) {
        printf("seed %u: does not work after the damage\n", seed);
        exit(1);
    }
}

static void noise(unsigned rounds)
{
    world_reset(1);
    unit_t *a = world_unit(0, "A", 1);
    world_patch(0, "01", "A"); world_run(1000);
    while (rounds--) {
        unsigned len = dice(80);
        uint8_t *d = malloc(len ? len : 1);
        assert(d);
        for (unsigned i = 0; i < len; i++) d[i] = (uint8_t)(dice(3) ? dice(6) : 0xb8 + dice(72));
        udp_in_t in = from(a->ip, 4455, PORT_RX_CONTROL, d, len);
        if (len > 7 && dice(2)) { d[4] = (uint8_t)(rx_flow[0].number >> 8); d[5] = (uint8_t)rx_flow[0].number; d[6] = 1; d[7] = (uint8_t)dice(3); }
        rx_reply(&in, world.ms);
        rx_mdns(&in, world.ms);
        free(d);
        if (dice(64) == 0) { world_patch(dice(RX_CHANNELS), "01", "A"); world_run(dice(50)); }
    }
}

int main(int argc, char **argv)
{
    unsigned seeds = argc > 1 ? (unsigned)atoi(argv[1]) : 30, first = argc > 2 ? (unsigned)atoi(argv[2]) : 1;
    noise(100000);
    for (unsigned s = first; s < first + seeds; s++) damaged_world(s);
    printf("rx fuzz: noise and %u worlds with damaged messages, no fault, all work again\n", seeds);
    return 0;
}
