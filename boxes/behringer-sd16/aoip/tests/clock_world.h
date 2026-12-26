/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Several units on simulated networks for the tests of fw/clock.c and lead.c, each with its own crystal, the real messages between them.
 *
 * The clock is one per program, so its two files are compiled into the test and their variables exchanged for each unit: that is why this is a header with code in it, for
 * test_clock.c and test_clock_two.c. A real unit is one of ours whose Syncs carry its stratum, and that is deaf to those of the others, as one that knows that it is better,
 * unless they are preferred.
 * The network is the one of test_follow.c: 3 us of path, now and then the wait behind an audio packet or a long frame. */
#ifndef CLOCK_WORLD_H
#define CLOCK_WORLD_H
#include "../fw/clock.c"
#include "../fw/lead.c"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

enum { UNITS = 4, QUEUE = 96, REAL_STRATUM = 0x99, NETWORKS = 3 };
enum { NET_B = 2 };                      /* networks 0 and 1 are for ports A, this one for ports B */

typedef struct {
    int on, real, side, out;             /* powered; not one of ours; units with the same side hear each other; its own cable is out */
    int two, out_b;                      /* it has a second port in use, on NET_B; the cable of that one is out */
    int plain;                           /* a box of 0.2.0, which does not look at the steps of a Sync */
    double ppm, local;                   /* its crystal; its sample counter, whole and rest */
    uint64_t rest;                       /* what the counter has wrapped */
    /* the variables of clock.c and lead.c */
    clock_now_t clk; follow_t follow; __typeof__(side) sides; ptp1_order_t lost; uint32_t lost_ms, away, since, since_ms, steps; unsigned src; uint8_t went; __typeof__(lead) leads; device_t dev;
    int leaving; double left;            /* a frame whose departure it wants to know, and when that was */
    uint32_t boot; double muted, opened; /* ms; s without the lock; since when it has it */
    uint8_t opened_steps; uint32_t opened_off;
    unsigned syncs, answers;
} unit_t;
typedef struct { double at; int from, net; unsigned len; uint8_t d[PTP1_LEN_MAX], seen[UNITS]; } packet_t;

static unit_t unit[UNITS], *me;
static packet_t queue[QUEUE];
static double now;                       /* s */
static uint8_t frame[PTP1_LEN_MAX];
device_t dev;
struct net net = { .dev = &dev };
static double two_leaders, no_leader, apart; /* s; us between the times of two locked units, the worst in quiet times */
static double two_lead[NETWORKS], none_leads[NETWORKS];      /* s in which more than one unit led a network, or none although one was there */
static const rate_t *start_rate;
static int failed;
static double way_b;                     /* so many s more on the way through NET_B, both ways */

static double rnd(void) { return rand() / (RAND_MAX + 1.0); }
static double rate(const unit_t *u) { return (u->dev.rate->hz + u->clk.trim / 16384.0) * (1 + u->ppm * 1e-6); }

/* The network that port `port` of a unit is in; -1: none, or the cable is out. */
static int network(const unit_t *u, unsigned port) { return port ? (u->two && !u->out_b ? NET_B : -1) : u->out ? -1 : u->side; }

/* Local position of a unit at the time `t` near now, with the steps of 62.5 ns. */
static uint64_t local(const unit_t *u, double t)
{
    double r = rate(u);
    /* From before the counter wrapped: 2^32 more, or the number would be negative. */
    return (uint64_t)(floor((u->local + (t - now) * r + 4294967296.0) / r * 16e6) / 16e6 * r * 65536) & 0xffffffffffffull;
}

static void enter(unit_t *u)
{
    me = u;
    clk = u->clk; follow = u->follow; lost = u->lost; lost_ms = u->lost_ms; away = u->away; since = u->since; since_ms = u->since_ms; steps = u->steps; src = u->src; went = u->went; dev = u->dev;
    memcpy(side, u->sides, sizeof side); memcpy(lead, u->leads, sizeof lead);
    side_b_used = network(u, SIDE_B) >= 0;
    net_use(SIDE_A);
}
static void leave(void)
{
    assert(net.port == SIDE_A);
    me->clk = clk; me->follow = follow; me->lost = lost; me->lost_ms = lost_ms; me->away = away; me->since = since; me->since_ms = since_ms; me->steps = steps; me->src = src; me->went = went;
    me->dev = dev;
    memcpy(me->sides, side, sizeof side); memcpy(me->leads, lead, sizeof lead);
}

uint8_t *udp_data(void) { return frame; }
void udp_group(uint32_t group, unsigned port, unsigned from, unsigned len)
{
    unsigned kind = frame[32] + 1u;
    double r = rnd(), wait = r < .01 ? rnd() * 123e-6 : r < .14 ? rnd() * 21e-6 : 0;
    assert(group == GROUP_PTP && from == port && port == (kind < PTP1_FOLLOW_UP ? 319 : 320));
    assert(len == (kind < PTP1_FOLLOW_UP ? 124 : kind == PTP1_FOLLOW_UP ? 52 : 60));
    assert(network(me, net.port) >= 0 && !memcmp(frame + 22, me->dev.mac, 6) && frame[29] == net.port + 1);
    if (kind == PTP1_SYNC) me->syncs++;
    if (kind == PTP1_DELAY_RESP) me->answers++;
    if (me->real && kind == PTP1_SYNC && !memcmp(frame + 54, me->dev.mac, 6)) frame[67] = frame[95] = REAL_STRATUM;
    me->left = now + wait;               /* behind an audio packet of our own: the departure is measured after it */
    for (int i = 0; i < QUEUE; i++) if (!queue[i].len) {
        r = rnd();
        queue[i].at = me->left + 3e-6 + (network(me, net.port) == NET_B ? way_b : 0) + rnd() * 2e-7 + (r < .01 ? rnd() * 123e-6 : r < .14 ? rnd() * 21e-6 : 0);
        queue[i].from = (int)(me - unit); queue[i].net = network(me, net.port); queue[i].len = len;
        memcpy(queue[i].d, frame, len); memset(queue[i].seen, 0, UNITS);
        return;
    }
    assert(!"the network is full");
}

static uint32_t ms_of(const unit_t *u) { return u->boot + (uint32_t)(int64_t)(now * 1000 * (1 + u->ppm * 1e-6)); }

static void power(int i, double ppm, int real, unsigned last)
{
    unit_t *u = &unit[i];
    uint8_t mac[6] = { 2, 0x53, 0x3d, 0, 0, (uint8_t)last };
    memset(u, 0, sizeof *u);
    u->on = 1; u->ppm = ppm; u->real = real;
    u->local = rnd() * 4294967296.0;     /* any counter: one of them wraps on the way */
    u->boot = (uint32_t)rand();
    memcpy(u->dev.mac, mac, 6);
    u->dev.rate = start_rate;
    enter(u); clock_reset(); clock_net(SIDE_A, 1, ms_of(u)); leave();
    u->steps = 0;
}

/* The cable of one of ours goes or comes back, as main.c sees it: its address goes with the link and comes back with it, the clock
 * is told, and without an address nothing is received and clock_tick() is not called. */
static void cable(int i, int out)
{
    unit[i].out = out;
    enter(&unit[i]); clock_net(SIDE_A, !out, ms_of(&unit[i])); leave();
}

/* The network time of a unit, s. */
static double time_of(const unit_t *u)
{
    double whole = floor(u->local);
    return u->clk.sec + ((int32_t)((uint32_t)(int64_t)whole + u->clk.off - u->clk.sec_pos) + u->local - whole) / u->dev.rate->hz;
}

static void check(unit_t *u)
{
    /* main.c closes the audio when `steps` changes, and only then: everything else must go on as it was */
    if (!u->clk.locked) { u->opened = 0; u->muted += 1e-3; return; }
    if (!u->opened || u->opened_steps != u->clk.steps) { u->opened = now; u->opened_steps = u->clk.steps; u->opened_off = u->clk.off; }
    assert(u->clk.off == u->opened_off && u->clk.sec_pos == u->clk.sec * u->dev.rate->hz);
    uint32_t in = (uint32_t)(int64_t)u->local + u->clk.off - u->clk.sec_pos;
    /* The second is a present one: of a follower the last that it was told, and on two networks two leaders can fall silent one after the other. */
    assert((int32_t)in > -(int32_t)u->dev.rate->hz && (int32_t)in < (int32_t)u->dev.rate->hz * (u->two ? 10 : 4));
}

/* One frame for `u`, if one waits. Returns 1 if it has answered. */
static int receive(unit_t *u, uint32_t ms)
{
    int i = (int)(u - unit);
    for (int j = 0; j < QUEUE; j++) for (unsigned port = 0; port < NET_PORTS; port++) {
        packet_t *q = &queue[j];
        if (!q->len || q->from == i || network(u, port) != q->net || q->at > now) continue;
        if (u->real && q->d[32] == 0 && !q->d[PTP1_PREFERRED]) continue;
        if (q->seen[i]) continue;
        q->seen[i] = 1;
        uint8_t d[PTP1_LEN_MAX];
        memcpy(d, q->d, q->len);
        if (u->plain && d[32] == 0) d[PTP1_STEPS] = d[PTP1_STEPS + 1] = 0;
        udp_in_t in = { .data = d, .len = q->len, .pos = local(u, q->at) };
        net_use(port);
        int sent = clock_packet(&in, ms);
        net_use(SIDE_A);
        if (sent) return 1;              /* it answers one frame a turn, as main.c */
    }
    return 0;
}

/* `seconds` of life. `quiet`: units that share a network must agree. */
static void run(double seconds, int quiet)
{
    for (int k = 0; k < seconds * 1000; k++, now += 1e-3) {
        int leaders = 0, powered = 0, there[NETWORKS] = { 0 }, leading[NETWORKS] = { 0 };
        for (int i = 0; i < UNITS; i++) if (unit[i].on) {
            unit_t *u = &unit[i];
            uint32_t ms = ms_of(u);
            if (network(u, SIDE_A) < 0 && network(u, SIDE_B) < 0) {      /* alone with its clock: no call, no judgement */
                if (!u->clk.locked) u->muted += 1e-3;
                u->local = fmod(u->local + rate(u) * 1e-3, 4294967296.0);
                continue;
            }
            powered++;
            enter(u);
            if (u->leaving) { u->leaving = 0; clock_departed(local(u, u->left), ms); }
            if (!receive(u, ms)) u->leaving = clock_tick(ms, (uint32_t)(int64_t)u->local) == 2;
            leave();
            check(u);
            if (u->clk.role == CLOCK_LEADER) leaders++;
            for (unsigned port = 0; port < NET_PORTS; port++) { int n = network(u, port); if (n >= 0) { there[n]++; leading[n] += u->sides[port].leads; } }
            u->local += rate(u) * 1e-3;
            if (u->local >= 4294967296.0) u->local -= 4294967296.0;
        }
        for (int j = 0; j < QUEUE; j++) if (queue[j].len && queue[j].at < now - 0.03) queue[j].len = 0;
        if (leaders > 1) two_leaders += 1e-3;
        if (!leaders && powered) no_leader += 1e-3;
        for (int n = 0; n < NETWORKS; n++) { if (leading[n] > 1) two_lead[n] += 1e-3; if (there[n] && !leading[n]) none_leads[n] += 1e-3; }
        if (quiet) for (int i = 0; i < UNITS; i++) for (int j = 0; j < i; j++) {
            unit_t *a = &unit[i], *b = &unit[j];
            int share = 0;
            for (unsigned port = 0; port < NET_PORTS; port++) share |= network(a, port) >= 0 && network(a, port) == network(b, port);
            if (!a->on || !b->on || !share || !a->clk.locked || !b->clk.locked) continue;
            double e = fabs(time_of(a) - time_of(b)) * 1e6;
            if (e > apart) apart = e;
            if (a->clk.sec != b->clk.sec && abs((int)(a->clk.sec - b->clk.sec)) > (a->two ? 10 : 4)) failed = 1;
        }
    }
}

static void begin(const char *name)
{
    printf("%s\n", name);
    memset(unit, 0, sizeof unit); memset(queue, 0, sizeof queue);
    now = 1; two_leaders = no_leader = apart = 0;
    memset(two_lead, 0, sizeof two_lead); memset(none_leads, 0, sizeof none_leads);
}

static void need(int ok, const char *what, double value)
{
    printf("  %-4s %-58s %.3f\n", ok ? "ok" : "FAIL", what, value);
    if (!ok) failed = 1;
}

static int leads(int i) { return unit[i].clk.role == CLOCK_LEADER; }
static int follows(int i, int whom) { return unit[i].clk.role == CLOCK_FOLLOWER && !memcmp(unit[i].clk.leader, unit[whom].dev.mac, 6); }

/* The first argument: the seed, the second: the sample rate. */
static void world_start(int argc, char **argv)
{
    srand(argc > 1 ? (unsigned)atoi(argv[1]) : 1);
    start_rate = rate_find(argc > 2 ? (unsigned)atoi(argv[2]) : 48000);
    assert(start_rate);
}

#endif
