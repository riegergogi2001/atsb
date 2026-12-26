/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* See rx_world.h. */
#include "rx_world.h"
#include "arc.h"
#include "clock.h"
#include "hal.h"
#include "igmp.h"
#include "info.h"
#include "names.h"
#include "net.h"
#include "platform.h"
#include "rx_parts.h"
#include "rx_world_parts.h"
#include "side.h"
#include "util.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

world_t world;
unsigned world_hz = 48000;
void (*world_tap)(uint8_t *data, unsigned len);

/* ---- the audio block and the switches */
clock_now_t clk;                                         /* of clock.c, which is not needed here */
static struct { unsigned slots, count, from, words; uint32_t group, sender; } hw_flow[NET_PORTS][RX_FLOWS];
static struct { unsigned on, flow, slot; } hw_out[RX_CHANNELS];
static uint32_t groups[NET_PORTS * IGMP_PLACES], hw_latency;
static unsigned hw_look, hw_side;                        /* AUD_LOOK: the flow, and the port that is spoken of */
static unsigned silent[RX_FLOWS];                        /* ms since a flow has brought anything over either network */

void igmp_want(unsigned place, uint32_t group) { assert(place % IGMP_PLACES && place < NET_PORTS * IGMP_PLACES); groups[place] = group; }

void info_changed(unsigned type) { assert(type == 0x0102 || type == 0x0104 || type == 0x0106 || type == 0x0103 || type == 0x0120); }

static void show(void)
{
    aud_reads[AUD_SEC] = hw_flow[hw_side][hw_look].from << 16 | (hw_flow[hw_side][hw_look].count & 0xffff);
    aud_reads[AUD_LOOK] = hw_flow[hw_side][hw_look].words;
    aud_reads[AUD_FROM_B] = hw_side ? hw_flow[SIDE_B][hw_look].sender : 0xeeeeeeee;
}

/* Inside of a turn of the program no time passes here, but for whoever waits for a packet: after so many looks at port A one more comes, once a turn. */
enum { LOOKS_A_PACKET = 40 };
static unsigned looks;
unsigned world_looks_behind;
#ifdef hal_us                            /* the program counts microseconds: 8 of them are as good as the two looks that take as long on an SD16 */
static uint32_t came;
static void packet_came(void) { came = hal_us(); }
static unsigned looks_behind(void) { return looks >= LOOKS_A_PACKET && hal_us() - came >= 8 ? 2 : 0; }
#else
static void packet_came(void) { }
static unsigned looks_behind(void) { return looks > LOOKS_A_PACKET ? looks - LOOKS_A_PACKET : 0; }
#endif

static void hw_write(unsigned n, uint32_t v)
{
    if (n == AUD_LOOK) {
        assert(v < 2 * RX_FLOWS); hw_look = v & 7; hw_side = v >> 3;
        if (!hw_side && ++looks == LOOKS_A_PACKET && silent[hw_look] < 3) { hw_flow[0][hw_look].count++; packet_came(); }
    } else if (n == AUD_OUTPUT) {
        if (hw_out[v >> 8].on && v >> 7 & 1 && hw_out[v >> 8].flow != (v >> 4 & 7)) world_looks_behind = looks_behind();
        hw_out[v >> 8].on = v >> 7 & 1; hw_out[v >> 8].flow = v >> 4 & 7; hw_out[v >> 8].slot = v & 7;
    } else if (n == AUD_RX_FLOW || n == AUD_RX_FLOW_B) {
        unsigned f = v >> 24, slots = v >> 16 & 15, side = n == AUD_RX_FLOW_B;
        assert(f < RX_FLOWS && slots <= 8 && (side || !(v & AUD_RX_254)));
        hw_flow[side][f].slots = slots;
        hw_flow[side][f].group = v >> 20 & 1 ? IPV4(239, v & AUD_RX_254 ? 254 : 255, v >> 8 & 255, v & 255) : 0;
    } else if (n == AUD_LATENCY) { assert(v >= 24 && v <= 240); hw_latency = v; }
    else assert(!"the receive side writes no other register");
    show();
}

uint32_t world_latency(void) { return hw_latency; }
uint32_t world_group(unsigned place) { return groups[place]; }

/* ---- the messages on their way */
static letter_t *mail;                                   /* oldest first */
static uint32_t last[UNITS][2][NET_PORTS];               /* when the newest letter to and from each unit arrives, on each network */

unsigned world_chance(unsigned percent) { return (unsigned)rand() % 100 < percent; }

void world_post(int unit, unsigned side, int to_us, uint32_t ip, unsigned port, unsigned at, int group, const uint8_t *data, unsigned len)
{
    /* Switches keep the order between two units, and a repeated frame follows at once. */
    uint32_t due = world.ms + 1 + (world.slow ? (unsigned)rand() % world.slow : 0), *before = &last[unit][to_us][side];
    if ((int32_t)(due - *before) < 0) due = *before;
    *before = due;
    for (int copies = world_chance(world.twice) ? 2 : 1; copies--; ) {
        if (world_chance(world.lose)) continue;
        letter_t *l = calloc(1, sizeof *l);
        assert(l && len <= PKT_MAX);
        *l = (letter_t){ 0, due, unit, to_us, side, ip, port, at, len, group, { 0 } };
        memcpy(l->data, data, len);
        letter_t **end = &mail;
        while (*end) end = &(*end)->next;
        *end = l;
    }
}

/* ---- time */
int world_reached(const unit_t *u, unsigned side) { return u->alive && !u->out[side] && (!side || u->ip_b) && net.ips[side]; }

/* Packets of a flow arrive on one network. */
static void arrive(const unit_t *u, unsigned side, unsigned at, unsigned packets, unsigned from, unsigned words)
{
    if (!world_reached(u, side) || !clk.locked) return;
    hw_flow[side][at].count += packets; hw_flow[side][at].from = from; hw_flow[side][at].words = words; hw_flow[side][at].sender = side ? u->ip_b : u->ip;
    if (packets) silent[at] = 0;
}

/* Audio of 1 ms: counts it at the flows of the audio block, and checks what the outputs get. */
static void audio(void)
{
    for (unsigned at = 0; at < RX_FLOWS; at++) if (clk.locked) silent[at]++;
    for (unsigned i = 0; i < UNITS; i++) {
        unit_t *u = &world.unit[i];
        if (!u->alive) continue;
        for (unsigned k = 0; k < UNIT_FLOWS; k++) {
            unit_flow_t *f = &u->flow[k];
            if (!f->on) continue;
            if (!u->no_expiry && world.ms - f->heard > 4000) { f->on = 0; u->expired++; continue; }
            if (world.ms - f->start < u->late) continue;
            unsigned at = f->port - PORT_RX_MEDIA, packets = 0;
            for (f->filled += world.ms % 10 ? dev.rate->hz / 1000 : dev.rate->hz / 1000 + dev.rate->hz / 100 % 10; f->filled >= f->samples; f->filled -= f->samples) packets++;
            for (unsigned side = 0; side < NET_PORTS; side++) if ((f->nets < 2 || world.ms - f->start >= u->late_on[side]) && f->to[side] == net.ips[side] && f->to[side] && hw_flow[side][at].slots && !hw_flow[side][at].group)
                arrive(u, side, at, packets, f->from, f->slots * f->samples);
        }
        for (unsigned side = 0; side < NET_PORTS; side++) for (unsigned at = 0; at < RX_FLOWS; at++) {
            uint32_t group = hw_flow[side][at].group, first = side && u->group_b ? u->group_b : u->group;
            if (!hw_flow[side][at].slots || u->bundle_port != 4321 || !((u->bundle && group == first) || (u->bundle2 && group == u->group2))) continue;
            assert(groups[side * IGMP_PLACES + 1 + at] == group);        /* or no switch would let it through */
            unsigned later = at + 1;                     /* one packet is for one flow: of two with the same group the gateware takes the last (rtl/audio/packet_in.v) */
            while (later < RX_FLOWS && !(hw_flow[side][later].slots && hw_flow[side][later].group == group)) later++;
            if (later < RX_FLOWS) continue;
            arrive(u, side, at, 3, 50000, 4 * 16);
        }
    }
    show();
    for (unsigned out = 0; out < RX_CHANNELS; out++) if (hw_out[out].on) {
        char name[4];
        unsigned at = hw_out[out].flow;
        if (silent[at] > world.gap) world.gap = silent[at];
        for (unsigned i = 0; i < UNITS; i++) for (unsigned k = 0; k < UNIT_FLOWS; k++) for (unsigned side = 0; side < NET_PORTS; side++) {
            const unit_flow_t *f = &world.unit[i].flow[k];
            if (!world_reached(&world.unit[i], side) || !f->on || f->to[side] != net.ips[side] || f->port - PORT_RX_MEDIA != at || hw_flow[side][at].group || !hw_flow[side][at].slots) continue;
            snprintf(name, sizeof name, "%02u", f->id[hw_out[out].slot]);
            if (f->slots != hw_flow[side][at].slots || strcmp(name, rx_out[out].channel) || strcmp(world.unit[i].name, rx_out[out].unit))
                if (!world.wrong++ && !world_tap) printf("at %u ms output %u wants %s of %s, gets %s of %s\n", world.ms, out, rx_out[out].channel, rx_out[out].unit, name, world.unit[i].name);
        }
    }
}

unsigned world_plays(unsigned out, const unit_t **who)
{
    unsigned at = hw_out[out].flow, slot = hw_out[out].slot;
    if (!hw_out[out].on) return 0;
    for (unsigned side = 0; side < NET_PORTS; side++) for (unsigned i = 0; i < UNITS; i++) {
        const unit_t *u = *who = &world.unit[i];
        uint32_t group = hw_flow[side][at].group;
        if (!hw_flow[side][at].slots || !world_reached(u, side)) continue;
        if (group) {
            if (u->bundle && (side && u->group_b ? u->group_b : u->group) == group) return 4 - slot;
            if (u->bundle2 && u->group2 == group) return 1 + slot;
            continue;
        }
        for (unsigned k = 0; k < UNIT_FLOWS; k++) if (u->flow[k].on && u->flow[k].to[side] == net.ips[side] && u->flow[k].port - PORT_RX_MEDIA == at) return u->flow[k].id[slot];
    }
    return 0;
}

unsigned world_flows(const unit_t *u)
{
    unsigned n = 0;
    for (unsigned k = 0; k < UNIT_FLOWS; k++) n += (unsigned)u->flow[k].on;
    return n;
}

static void collect(void)
{
    for (unsigned i = 0; i < sent_n; i++) {
        const sent_t *s = &sent[i];
        int group = s->ip == GROUP_MDNS;
        assert(s->our_ip && s->our_ip == net.ips[s->side]);              /* nothing leaves where we have no address */
        world.questions += (unsigned)group;
        for (int u = 0; u < UNITS; u++) {
            const unit_t *to = &world.unit[u];
            uint32_t ip = s->side ? to->ip_b : to->ip;
            if (to->name[0] && ip && (group || (s->ip == ip && s->mac[5] == ip >> 24))) world_post(u, s->side, 0, s->our_ip, s->from, s->port, group, s->data, s->len);
        }
    }
    sent_n = 0;
    for (unsigned i = 0; i < asks_n; i++) for (unsigned u = 0; u < UNITS; u++) {
        assert(asks[i].side == SIDE_B && asks[i].sender == net.ips[SIDE_B]);     /* on A the records of discovery say it */
        if (asks[i].target != world.unit[u].ip_b || !world_reached(&world.unit[u], SIDE_B)) continue;
        const uint8_t mac[6] = { 2, 0, 0, 0, 0, (uint8_t)(asks[i].target >> 24) };
        net_use(SIDE_B); rx_arp(asks[i].target, mac); net_use(SIDE_A);
    }
    asks_n = 0;
}

void world_run(uint32_t ms)
{
    while (ms--) {
        world.ms++;
        if (!clk.locked) world.unlocked = world.ms;
        audio();
        for (letter_t **at = &mail; *at; ) {
            letter_t *l = *at;
            if ((int32_t)(world.ms - l->due) < 0) { at = &l->next; continue; }
            *at = l->next;
            unit_t *u = &world.unit[l->unit];
            if (!world_reached(u, l->side)) { }          /* a cable is out: gone */
            else if (!l->to_us) sender_letter(u, l);
            else {
                uint8_t *copy = malloc(l->len);          /* of its exact size, for the sanitizer */
                assert(copy);
                memcpy(copy, l->data, l->len);
                if (world_tap) world_tap(copy, l->len);
                net_use(l->side);
                udp_in_t in = from(l->ip, l->port, l->at, copy, l->len);
                if (l->at == 5353) rx_mdns(&in, world.ms); else if (l->at == PORT_RX_CONTROL) rx_reply(&in, world.ms);
                net_use(SIDE_A);
                assert(!sent_n);                         /* they have no way to say that they sent */
                free(copy);
            }
            free(l);
            at = &mail;                                  /* the list may have grown */
        }
        if (net.ips[SIDE_A] || net.ips[SIDE_B]) {
            looks = 0;
            int says = rx_tick(world.ms);
            assert(sent_n + asks_n == (unsigned)says && net.port == SIDE_A);
        }
        collect();
    }
}

/* ---- the controller */
unsigned world_arc(const uint8_t *req, unsigned len, const uint8_t **reply, unsigned *n)
{
    static uint8_t last[PKT_MAX];
    uint8_t *copy = malloc(len);
    assert(copy && !sent_n);
    memcpy(copy, req, len);
    udp_in_t in = from(IPV4(169, 254, 9, 9), 50000, PORT_ARC, copy, len);
    int answered = arc_request(&in, world.ms);           /* the real one: rx_arc() has only a part of the answer */
    free(copy);
    assert(sent_n == (unsigned)answered);
    sent_n = 0;
    if (!answered) return 0;
    assert(sent[0].ip == in.ip && sent[0].len < PKT_MAX && rd16(sent[0].data + 2) == sent[0].len);
    memcpy(last, sent[0].data, sent[0].len);
    if (reply) { *reply = last; *n = sent[0].len; }
    return rd16(last + 8);
}

unsigned world_patch(unsigned out, const char *channel, const char *unit)
{
    /* As Dante Controller orders it: room for two entries, the texts from byte 52 on (docs/protocol-notes.md). */
    uint8_t r[128] = { 0x28, 0x09, 0, 0, 0, 7, 0x30, 0x10, 0, 0, 2, 1 };
    unsigned n = 52;
    w16(r + 12, out + 1);
    if (channel) {
        w16(r + 14, n); strcpy((char *)r + n, channel); n += (unsigned)strlen(channel) + 1;
        w16(r + 16, n); strcpy((char *)r + n, unit); n += (unsigned)strlen(unit) + 1;
    }
    w16(r + 2, n);
    return world_arc(r, n, 0, 0);
}

/* ---- set-up */
void world_reset(unsigned seed)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 0xa0, 0x0b, 0xff };
    srand(seed);
    while (mail) { letter_t *l = mail; mail = l->next; free(l); }
    memset(&world, 0, sizeof world); memset(hw_flow, 0, sizeof hw_flow); memset(hw_out, 0, sizeof hw_out); memset(groups, 0, sizeof groups);
    memset(rx_out, 0, sizeof rx_out); memset(rx_flow, 0, sizeof rx_flow);
    world.ms = (uint32_t)rand() * 2u;                    /* also near the wrap */
    if (seed % 4 == 1) world.ms = 0u - 5000;
    for (unsigned u = 0; u < UNITS; u++) for (unsigned k = 0; k < 4; k++) last[u][k & 1][k >> 1] = world.ms;
    clk.locked = 1;
    aud_hook = hw_write; sent_n = asks_n = 0; hw_latency = 0; hw_side = 0; side_told = 0;
    device_init(mac, OUT_1_8);
    names_clear();
    dev.rate = rate_find(world_hz);
    assert(dev.rate);
    our_ip(SIDE_B, 0); our_ip(SIDE_A, OUR_IP);
    rx_tick(world.ms);
    rx_reset();
}

void world_rate(unsigned hz)
{
    dev.rate = rate_find(hz);
    assert(dev.rate);
    if (dev.rate->dbl && dev.latency_ns > LATENCY_MOST_DBL) dev.latency_ns = LATENCY_MOST_DBL;
    rx_reset();
}

unit_t *world_unit(unsigned i, const char *name, unsigned last_byte)
{
    unit_t *u = &world.unit[i];
    *u = (unit_t){ .ip = IPV4(169, 254, 1, last_byte), .alive = 1, .channels = 16, .nchan = 8, .max_flows = UNIT_FLOWS, .port = 4455,
                   .fpp = "8,2", .enc = "24", .rate = dev.rate->hz, .latency_ns = 1000000, .bundle_port = 4321 };
    strcpy(u->name, name);
    return u;
}

unit_t *world_unit_two(unsigned i, const char *name, unsigned last_byte)
{
    unit_t *u = world_unit(i, name, last_byte);
    u->ip_b = IPV4(172, 31, 1, last_byte);
    return u;
}

void world_cable(unsigned side, int in)
{
    our_ip(side, in ? side ? OUR_IP_B : OUR_IP : 0);
    if (side && in) side_told = OUR_IP_B;
}

void world_power(unit_t *u, int on)
{
    u->alive = on;
    memset(u->flow, 0, sizeof u->flow);
}
