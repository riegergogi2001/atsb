/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The receive side with two networks, against the senders of rx_world.c: no flow ends by a single cable, wherever it is; and a sender that does not understand a request with
 * two targets, in whatever way, plays over A all the same, and soon. */
#include "clock.h"
#include "hal.h"
#include "msg.h"
#include "platform.h"
#include "rx_parts.h"
#include "rx_world.h"
#include "side.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Packets come at least every other millisecond, at every rate: longer, and something has stopped. */
enum { STEADY = 3 };

static int plays(unsigned out, const unit_t *u, unsigned channel)
{
    const unit_t *who = 0;
    return rx_out[out].state == RX_RUN && world_plays(out, &who) == channel && who == u;
}

static uint32_t status(unsigned out)
{
    const uint8_t req[16] = { 0x28, 0x09, 0, 16, 0, 1, 0x30, 0, 0, 0, 0, 1, 0, (uint8_t)(out + 1), 0, 0 };
    const uint8_t *a; unsigned n;
    unsigned result = world_arc(req, 16, &a, &n);
    assert(result == MSG_OK || result == MSG_MORE);
    return rd32(a + 24);
}

/* Lets time pass in which the outputs that play must not miss a packet. */
static void unbroken(uint32_t ms) { world.gap = 0; world_run(ms); assert(world.gap <= STEADY && !world.wrong); }

static unit_t *begin(unsigned seed)
{
    world_reset(seed);
    world_cable(SIDE_B, 1);
    return world_unit_two(0, "Mixer", 1);
}

/* Every cable out for a second and for ten minutes: ours and that of the sender, on A and on B. */
static void cables(void)
{
    for (unsigned group = 0; group < 3; group++) for (unsigned life_on_a = 0; life_on_a < 2; life_on_a++) {
        unit_t *a = begin(1 + group);
        a->life_on_a = (int)life_on_a;                   /* a sender that takes only the request over B for a sign of life */
        if (group) { a->bundle = 32; a->group = IPV4(239, 255, 201, 92); a->group_b = group == 2 ? IPV4(239, 254, 201, 92) : 0; }
        world_patch(0, "01", "Mixer"); world_patch(5, "04", "Mixer"); world_run(1500);
        assert(plays(0, a, 1) && plays(5, a, 4) && a->started == (group ? 0 : 1) && a->asked == a->asked_two && status(0) == (group ? 0x0303000au : 0x03030009u) && rx_ways(0) == 3);
        /* Four channels each: 16 samples a packet as we ask for them, 8 as the record of the bundle says. */
        assert(rx_bytes(SIDE_A) == (group ? (75 + 3 * 4 * 8) * 6000u : (75 + 3 * 4 * 16) * 3000u) && rx_bytes(SIDE_B) == rx_bytes(SIDE_A));
        if (group) assert(world_group(1 + rx_out[0].flow) == a->group && world_group(10 + rx_out[0].flow) == (group == 2 ? a->group_b : a->group));
        for (unsigned side = 0; side < NET_PORTS; side++) for (unsigned ours = 0; ours < 2; ours++) for (unsigned away = 1000; away <= 600000; away += 599000) {
            uint8_t changes = rx_changes;
            if (ours) world_cable(side, 0); else a->out[side] = 1;
            unbroken(away);
            assert(rx_ways(0) == (side ? 1u : 2u) && status(0) == (group ? 0x0300000au : 0x03000009u) + ((side ? 1u : 2u) << 16) && rx_changes != changes);
            if (ours) world_cable(side, 1); else a->out[side] = 0;
            unbroken(3000);
            assert(rx_ways(0) == 3 && a->started == (group ? 0 : 1) && !a->expired && !a->stopped);
        }
        /* Another channel while our A is out: the sender is found over B, and a flow of its own comes from there. */
        world_cable(SIDE_A, 0); unbroken(2000);
        if (!group) { world_patch(1, "07", "Mixer"); unbroken(3000); assert(plays(1, a, 7) && rx_ways(1) == 2 && plays(0, a, 1) && world.alive_b); }
        world_cable(SIDE_A, 1); unbroken(2000);
        for (unsigned i = 0; i < RX_CHANNELS; i++) world_patch(i, 0, 0);
        world_run(3000);
        assert(!world_flows(a) && !world_group(1) && !world_group(10));
    }
}

/* While A brings audio nothing is said on B but the question for an Ethernet address. */
static void quiet_on_b(void)
{
    unit_t *a = begin(4);
    world_patch(0, "01", "Mixer"); world_run(60000);
    assert(plays(0, a, 1) && !world.alive_b && !a->again && a->asked == 1 && world.alive_signs > 200);
}

/* Our address on A is another one when the cable comes back. The flow has gone on over B, and the sender is told the new one there. */
static void moved(void)
{
    unit_t *a = begin(5);
    world_patch(0, "01", "Mixer"); world_run(1500);
    world_cable(SIDE_A, 0); unbroken(5000);
    our_ip(SIDE_A, IPV4(169, 254, 7, 77)); unbroken(12000);
    assert(plays(0, a, 1) && rx_ways(0) == 3 && a->started == 1 && world_flows(a) == 1);
}

/* Senders that do not do what we think. A plays within the time that docs/redundancy.md gives, and goes on without a hole while both are tried again: beside what plays, once a minute at most. */
static void not_understood(void)
{
    for (unsigned what = 0; what < 5; what++) for (unsigned seed = 0; seed < 4; seed++) {
        static const uint32_t within[] = { 1500, 3000, 4500, 800, 800 };
        unit_t *a = begin(10 + seed);
        if (what == 0) a->refuse_two = seed & 1 ? 0x0301 : 0x0022;
        if (what == 1) a->silent_two = 1;
        if (what == 2) a->no_audio_two = 1;
        if (what == 3) a->only_side = 1;
        if (what == 4) a->only_side = 2;
        world_patch(0, "03", "Mixer");
        for (uint32_t ms = 0; ms < within[what] && !plays(0, a, 3); ms++) world_run(1);
        assert(plays(0, a, 3));
        unbroken(8000);
        assert(plays(0, a, 3) && world_flows(a) == 1 && rx_ways(0) == (what == 4 ? 2 : 1));
        unsigned two = a->asked_two;
        assert(what == 4 || two == (what == 1 ? 2 : 1));                 /* over B the request itself is repeated */
        unbroken(600000);
        assert(plays(0, a, 3) && world_flows(a) == 1 && rx_ways(0) == (what == 4 ? 2 : 1));
        if (what < 3) assert(a->asked_two > two + 7 && a->asked_two <= two + (what == 1 ? 2 : 1) * 11);
        two = a->asked_two;
        world_power(a, 0); world_run(5000); world_power(a, 1); world_run(40000);         /* and it finds its sender again */
        assert(plays(0, a, 3));
        if (what < 3) assert(a->asked_two <= two + 4);   /* once for the new start, and a try */
        /* It understands two targets from now on: another program in it, or it was busy. Without anybody patching anything both networks bring it, and the cable of A may go. */
        a->refuse_two = 0; a->silent_two = a->no_audio_two = a->only_side = 0;
        if (what > 2) continue;
        unbroken(75000);
        assert(plays(0, a, 3) && rx_ways(0) == 3 && world_flows(a) == 1 && !rx_out[0].plain);
        world_cable(SIDE_A, 0); unbroken(60000); world_cable(SIDE_A, 1); unbroken(3000);
        assert(plays(0, a, 3) && rx_ways(0) == 3);
    }
}

/* A sender whose audio comes only 4 or 10 s after it was asked, as one that still looks for its clock when its records are there already: once at the first patch, then after a restart with
 * a goodbye or without, when it is late once more. Four outputs in one flow and one in another, as on the box where outputs 1 to 4 stayed on A for good. Without a word from anybody all of them come over both networks again, and the
 * cable of A may go. */
static void slow_to_start(void)
{
    for (unsigned late = 4000; late <= 10000; late += 6000) for (unsigned seed = 0; seed < 4; seed++) {
        unit_t *a = begin(40 + seed);
        a->late = late;
        for (unsigned i = 0; i < 5; i++) { const char name[] = { '0', (char)('1' + i), 0 }; world_patch(i, name, "Mixer"); }
        for (unsigned restart = 0; restart < 3; restart++) {
            if (restart && seed & 1) { world_goodbye(a); world_run(100); }
            if (restart) { world_power(a, 0); world_run(restart == 1 ? 1000 : 20000); world_power(a, 1); a->late = late; }
            world_run(5000); a->late = 0;                /* it is ready now, for what was asked and what will be */
            world_run(40000);
            for (unsigned i = 0; i < 5; i++) assert(plays(i, a, 1 + i) && rx_ways(i) == 3);
            assert(world_flows(a) == 2 && !world.wrong);
            world_cable(SIDE_A, 0); unbroken(20000); world_cable(SIDE_A, 1); unbroken(3000);
            for (unsigned i = 0; i < 5; i++) assert(plays(i, a, 1 + i) && rx_ways(i) == 3);
        }
    }
}

/* A sender that refuses to change a running flow (0x0102), as Inferno-FPGA does. After one or two outputs get another channel everything plays again soon, and then goes on without a
 * hole: in 0.3.1 two flows of it ended each other for ever, some 260 ms of sound and 470 of silence. */
static void refuses_changes(void)
{
    for (unsigned channels = 6; channels <= 16; channels += 10) for (unsigned seed = 0; seed < 40; seed++) {
        unsigned now[16];
        unit_t *a = begin(100 + seed);
        a->no_change = 1;
        if (channels > RX_CHANNELS) channels = RX_CHANNELS;
        for (unsigned i = 0; i < channels; i++) {
            const char name[] = { (char)('0' + (i + 1) / 10), (char)('0' + (i + 1) % 10), 0 };
            now[i] = i + 1; world_patch(i, name, "Mixer");
        }
        world_run(5000);
        for (unsigned turn = 0; turn < 3; turn++) {
            for (unsigned k = 0; k <= (seed & 1); k++) {
                unsigned out = (seed * 5 + turn * 3 + k * 7) % channels, ch = 1 + (seed * 3 + turn * 5 + k) % 16;
                const char name[] = { (char)('0' + ch / 10), (char)('0' + ch % 10), 0 };
                now[out] = ch; world_patch(out, name, "Mixer"); world_run(seed * 13 % 400);
            }
            world_run(6000);
            unbroken(20000);
            for (unsigned i = 0; i < channels; i++) assert(plays(i, a, now[i]) && rx_ways(i) == 3);
        }
    }
}

/* Senders with one network, or that say nothing about a second one: as in 0.2.0, and B is not listened to, for there may be a stranger. */
static void plain_ones(void)
{
    world_reset(20); world_cable(SIDE_B, 1);
    unit_t *a = world_unit(0, "Old", 1), *b = world_unit_two(1, "Other", 2);
    a->bundle = 32; a->group = b->group = IPV4(239, 255, 1, 1); b->bundle = 7; b->out[0] = 1;      /* the stranger, on B alone */
    world_patch(0, "09", "Old"); world_patch(1, "01", "Old"); world_run(2000);
    assert(plays(0, a, 9) && plays(1, a, 1) && !a->asked_two && status(0) == 0x01010009 && status(1) == 0x0101000a && rx_ways(0) == 1 && !world_group(10 + rx_out[1].flow));
    a->out[0] = 1; world_run(8000);
    const unit_t *who;
    assert(!world_plays(0, &who) && !world_plays(1, &who) && rx_out[1].state != RX_RUN);         /* never the stranger with the same group on B */
}

/* A flow from before the cable of B came goes on from A alone and gets both networks after a while, without a hole; what is patched later has both at once. */
static void later(void)
{
    unit_t *a = begin(6);
    world_cable(SIDE_B, 0); side_told = 0;
    world_patch(0, "01", "Mixer"); world_run(1500);
    assert(plays(0, a, 1) && !a->asked_two && status(0) == 0x01010009);
    world_cable(SIDE_B, 1); unbroken(5000); assert(!a->asked_two && rx_ways(0) == 1 && status(0) == 0x01010009);
    world_patch(1, "02", "Mixer"); unbroken(2000); assert(plays(1, a, 2) && rx_ways(1) == 3 && rx_ways(0) == 1 && a->asked_two == 1);
    world_patch(0, 0, 0); world_patch(0, "01", "Mixer"); world_run(2000); assert(plays(0, a, 1) && plays(1, a, 2) && rx_ways(0) == 3 && world_flows(a) == 1);
    world_cable(SIDE_B, 0); side_told = 0;
    for (unsigned i = 0; i < 2; i++) world_patch(i, 0, 0);
    world_run(3000); world_patch(0, "01", "Mixer"); world_run(60000);
    assert(plays(0, a, 1) && rx_ways(0) == 1);
    world_cable(SIDE_B, 1); unbroken(3000); assert(plays(0, a, 1) && rx_ways(0) == 3 && world_flows(a) == 1);
}

/* A multicast flow of a sender with two networks. While we have never had B nobody is told of a pause of its audio, as with 0.2.0. A cable that comes in, B after A or A after B, brings its
 * copy without patching, because the sender is not asked for anything; and a further output of the same bundle never takes the group away from the first. */
static void groups_by_themselves(void)
{
    for (unsigned first = 0; first < NET_PORTS; first++) for (unsigned own = 0; own < 2; own++) {
        unit_t *a = begin(8 + first);
        a->bundle = 32; a->group = IPV4(239, 255, 201, 92); a->group_b = own ? IPV4(239, 254, 201, 92) : 0;
        world_cable(first ^ 1, 0);
        if (!first) side_told = 0;
        world_patch(0, "01", "Mixer"); world_run(1500);
        unsigned f = rx_out[0].flow; uint8_t changes = rx_changes;
        assert(plays(0, a, 1) && rx_ways(0) == 1 + first);
        a->out[first] = 1; world_run(1000); a->out[first] = 0; world_run(1000);
        assert(plays(0, a, 1) && (first || rx_changes == changes));
        world_cable(first ^ 1, 1); unbroken(1000);
        assert(rx_ways(0) == 3);
        world_patch(1, "03", "Mixer"); unbroken(20000);
        assert(plays(0, a, 1) && plays(1, a, 3) && rx_out[1].flow == f && rx_ways(1) == 3);
        world_cable(first, 0); unbroken(60000);
        assert(plays(0, a, 1) && plays(1, a, 3));
    }
    /* One that sends nothing for a while is no reason to listen on one network alone. */
    unit_t *a = begin(10);
    a->bundle = 32; a->group = IPV4(239, 255, 201, 92); a->out[0] = a->out[1] = 0; a->bundle_port = 4321;
    world_patch(0, "01", "Mixer"); world_run(700); world_power(a, 0); world_run(10000); world_power(a, 1); world_run(20000);
    assert(plays(0, a, 1) && rx_ways(0) == 3 && !rx_out[0].plain);
}

/* Both cables were out, or a controller has restarted us: A is there some seconds before B is used, or half a minute. Everything is asked for on both at once, with the address that we had on
 * B, and when B is back its copy comes. The same for what is patched while only B is out. A sender that does not like that plays over A. */
static void b_comes_later(void)
{
    for (unsigned group = 0; group < 2; group++) for (uint32_t away = 2000; away <= 32000; away += 30000) {
        unit_t *a = begin(30 + group);
        if (group) { a->bundle = 32; a->group = IPV4(239, 255, 201, 92); }
        world_patch(0, "01", "Mixer"); world_run(1500);
        assert(plays(0, a, 1) && rx_ways(0) == 3);
        world_cable(SIDE_A, 0); world_cable(SIDE_B, 0); world_run(3000);
        world_cable(SIDE_A, 1); rx_reset(); world_run(1500);
        assert(plays(0, a, 1) && rx_ways(0) == 1);
        world_patch(1, "03", "Mixer"); unbroken(away);
        assert(plays(1, a, 3) && a->asked == a->asked_two);
        world_cable(SIDE_B, 1); unbroken(1000);
        assert(rx_ways(0) == 3 && rx_ways(1) == 3 && a->asked == a->asked_two);
        world_cable(SIDE_A, 0); unbroken(60000); world_cable(SIDE_A, 1); unbroken(3000);
        assert(plays(0, a, 1) && plays(1, a, 3) && rx_ways(0) == 3);
    }
    unit_t *a = begin(33);
    world_cable(SIDE_B, 0); a->refuse_two = 0x0301;
    world_patch(0, "01", "Mixer"); world_run(1500);
    assert(plays(0, a, 1) && a->asked_two == 1 && rx_out[0].plain);
    a->refuse_two = 0; world_cable(SIDE_B, 1); unbroken(30000);
    assert(rx_ways(0) == 1 && a->asked_two == 1);        /* not again within a minute */
    rx_reset(); world_run(3000);
    assert(plays(0, a, 1) && rx_ways(0) == 3);           /* everything starts again, and so does this */
}

/* Only B has a cable: senders are found and asked there. A comes: what plays goes on. Later A alone. */
static void only_b(void)
{
    unit_t *a = begin(7), *b = world_unit_two(1, "Box-2", 2);
    b->bundle = 32; b->group = IPV4(239, 255, 201, 92);
    world_cable(SIDE_A, 0);
    world_patch(0, "05", "Mixer"); world_patch(1, "02", "Box-2"); world_run(2000);
    assert(plays(0, a, 5) && plays(1, b, 2) && rx_ways(0) == 2 && rx_ways(1) == 2 && a->started == 1 && status(0) == 0x02020009);
    world_cable(SIDE_A, 1); unbroken(5000);
    assert(plays(0, a, 5) && a->started == 1);
    world_patch(0, 0, 0); world_run(500); assert(!world_flows(a));
}

/* Everything at random for a minute, with cables and moods; then quiet: all plays, and no flow is left behind. No sender here that cannot change a flow: two outputs of such a
 * one can end each other's flow without end, since 0.2.0 (about one of 1,000 scenes of test_rx.c). */
static void anything(unsigned seed)
{
    unit_t *u[4]; char name[8], wanted[RX_CHANNELS][2][8];
    world_reset(seed); world_cable(SIDE_B, 1);
    memset(wanted, 0, sizeof wanted);
    for (unsigned i = 0; i < 4; i++) {
        snprintf(name, sizeof name, "U-%u", i); u[i] = rand() % 4 ? world_unit_two(i, name, 10 + i) : world_unit(i, name, 10 + i);
        u[i]->nchan = 4u + (unsigned)rand() % 5; u[i]->life_on_a = rand() & 1;
        if (!(rand() % 3)) { u[i]->bundle = 32 + i; u[i]->group = IPV4(239, 255, 1, i); if (rand() & 1) u[i]->group_b = IPV4(239, 254, 1, i); }
    }
    world.lose = (unsigned)rand() % 30; world.twice = (unsigned)rand() % 40; world.slow = (unsigned)rand() % 1000;
    for (unsigned k = 0; k < 60; k++) {
        unsigned i = (unsigned)rand() % 4, out = (unsigned)rand() % RX_CHANNELS;
        switch (rand() % 8) {
        case 0: world_power(u[i], !u[i]->alive); break;
        case 1: u[i]->refuse_two = u[i]->refuse_two ? 0 : 0x0301; break;
        case 2: u[i]->silent_two ^= 1; break;
        case 3: { unsigned side = rand() & 1; world_cable(side, !net.ips[side]); if (!net.ips[0] && !net.ips[1]) { world_cable(side, 1); } break; }
        case 4: u[i]->out[rand() & 1] ^= 1; break;
        case 5: world_patch(out, 0, 0); wanted[out][0][0] = 0; break;
        default:
            snprintf(wanted[out][0], sizeof wanted[out][0], "%02u", 1 + (unsigned)rand() % 16); strcpy(wanted[out][1], u[i]->name);
            world_patch(out, wanted[out][0], wanted[out][1]);
        }
        world_run(1 + (unsigned)rand() % 2000);
    }
    world.lose = world.twice = world.slow = 0;
    if (!net.ips[0]) world_cable(SIDE_A, 1);
    if (!net.ips[1]) world_cable(SIDE_B, 1);
    for (unsigned i = 0; i < 4; i++) { u[i]->out[0] = u[i]->out[1] = u[i]->silent_two = 0; u[i]->refuse_two = 0; if (!u[i]->alive) world_power(u[i], 1); }
    world_run(45000);
    unsigned taken = 0;
    for (unsigned f = 0; f < RX_FLOWS; f++) taken += rx_flow[f].state == FLOW_ON;
    for (unsigned i = 0; i < RX_CHANNELS; i++) {
        const unit_t *who = 0;
        if (!wanted[i][0][0]) { assert(!world_plays(i, &who)); continue; }
        if (taken == RX_FLOWS && (status(i) & 255) == WHY_NO_RX) continue;
        if (rx_out[i].state != RX_RUN || world_plays(i, &who) != (unsigned)atoi(wanted[i][0]) || strcmp(who->name, wanted[i][1])) { printf("seed %u: output %u state %u\n", seed, i, rx_out[i].state); exit(1); }
    }
    if (world.wrong) { printf("seed %u: a wrong channel at an output, %u times\n", seed, world.wrong); exit(1); }
    for (unsigned i = 0; i < 4; i++) for (unsigned k = 0; k < UNIT_FLOWS; k++) if (u[i]->flow[k].on) {
        unsigned used = 0;
        for (unsigned o = 0; o < RX_CHANNELS; o++) used |= rx_out[o].state == RX_RUN && rx_out[o].flow == u[i]->flow[k].port - PORT_RX_MEDIA;
        if (!used) { printf("seed %u: a flow of nobody\n", seed); exit(1); }
    }
}

int main(int argc, char **argv)
{
    unsigned seeds = argc > 1 ? (unsigned)atoi(argv[1]) : 20, first = argc > 2 ? (unsigned)atoi(argv[2]) : 1;
    cables(); quiet_on_b(); moved(); not_understood(); slow_to_start(); refuses_changes(); plain_ones(); later(); groups_by_themselves(); b_comes_later(); only_b();
    static const unsigned hz[] = { 48000, 44100, 48000, 88200, 96000 };
    for (unsigned s = first; s < first + seeds; s++) { world_hz = hz[s % 5]; anything(s); }
    printf("rx, two networks: no flow ended by a single cable in 10 minutes, whoever does not understand two targets plays over A; %u random scenes\n", seeds);
    return 0;
}
