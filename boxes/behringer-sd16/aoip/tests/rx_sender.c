/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* A simulated sender of rx_world.c: its records in discovery and its answers to requests for flows, checked like a strict unit does. */
#include "dns.h"
#include "msg.h"
#include "net.h"
#include "platform.h"
#include "rx_parts.h"
#include "rx_world.h"
#include "rx_world_parts.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- a sender: its records */
static unsigned lives = 120;                             /* seconds that they are good for; 0: they are taken back */
static unsigned add_txt(uint8_t *d, unsigned n, const char *s) { d[n] = (uint8_t)strlen(s); memcpy(d + n + 1, s, d[n]); return n + 1 + d[n]; }

/* One record behind `n` bytes of `d`; its name is at `name`, or is written if that is 0. */
static unsigned add_record(uint8_t *d, unsigned n, unsigned name, const char *full, unsigned type, const uint8_t *data, unsigned len)
{
    if (name) { w16(d + n, 0xc000 | name); n += 2; } else n += dns_put(d + n, full);
    w16(d + n, type); w16(d + n + 2, 0x8001); w16(d + n + 4, 0); w16(d + n + 6, lives); w16(d + n + 8, len);
    memcpy(d + n + 10, data, len);
    return n + 10 + len;
}

/* The records of channel `channel`, or of the multicast bundle `bundle` to `group` if that is 0. */
static void unit_records(unit_t *u, unsigned side, const char *full, unsigned channel, unsigned bundle, uint32_t group)
{
    uint8_t d[PKT_MAX] = { 0 }, txt[300], srv[60] = { 0 };
    unsigned n = DNS_HEAD, t = 0, s = 6;
    char e[64];
    if (channel) {
        t = add_txt(txt, t, "txtvers=2"); t = add_txt(txt, t, "dbcp1=0x1102");
        snprintf(e, sizeof e, "id=%u", channel); t = add_txt(txt, t, e);
        snprintf(e, sizeof e, "nchan=%u", u->nchan); t = add_txt(txt, t, e);
        if (u->bundle2 && channel <= 4) { snprintf(e, sizeof e, "b.%u=%u", u->bundle2, channel); t = add_txt(txt, t, e); }
        if (u->ip_b) t = add_txt(txt, t, "nred=1");
        if (u->bundle && channel <= 4) { snprintf(e, sizeof e, "b.%u=%u", u->bundle, 5 - channel); t = add_txt(txt, t, e); }
    } else {
        t = add_txt(txt, t, "txtvers=1"); t = add_txt(txt, t, "nchan=4"); snprintf(e, sizeof e, "id=%u", bundle); t = add_txt(txt, t, e);
        snprintf(e, sizeof e, "a.0=%u.%u.%u.%u", group & 255, group >> 8 & 255, group >> 16 & 255, group >> 24); t = add_txt(txt, t, e);
        if (u->group_b && bundle == u->bundle) {
            snprintf(e, sizeof e, "a.1=%u.%u.%u.%u", u->group_b & 255, u->group_b >> 8 & 255, u->group_b >> 16 & 255, u->group_b >> 24); t = add_txt(txt, t, e);
        }
        snprintf(e, sizeof e, "p.0=%u", u->bundle_port); t = add_txt(txt, t, e);
    }
    snprintf(e, sizeof e, "fpp=%s", u->fpp); t = add_txt(txt, t, e);
    snprintf(e, sizeof e, "enc=%s", u->enc); t = add_txt(txt, t, e);
    snprintf(e, sizeof e, "rate=%u", u->rate); t = add_txt(txt, t, e);
    snprintf(e, sizeof e, "latency_ns=%u", u->latency_ns); t = add_txt(txt, t, e);
    t = add_txt(txt, t, "at2");
    w16(srv + 4, u->port); s += dns_put(srv + s, "host.local");
    d[2] = 0x84; w16(d + 6, 2);
    unsigned name = n;
    if (world_chance(50)) {                                    /* either may come first */
        n = add_record(d, n, 0, full, DNS_SRV, srv, s);
        n = add_record(d, n, u->plain_names ? 0 : name, full, DNS_TXT, txt, t);
    } else {
        n = add_record(d, n, 0, full, DNS_TXT, txt, t);
        n = add_record(d, n, u->plain_names ? 0 : name, full, DNS_SRV, srv, s);
    }
    world_post((int)(u - world.unit), side, 1, side ? u->ip_b : u->ip, 5353, 5353, 1, d, n);
}

void world_goodbye(unit_t *u)
{
    char full[128];
    lives = 0;
    for (unsigned side = 0; side < NET_PORTS; side++) for (unsigned c = 1; c <= u->channels; c++) {
        snprintf(full, sizeof full, "%02u@%s._netaudio-chan._udp.local", c, u->name);
        unit_records(u, side, full, c, 0, 0);
    }
    lives = 120;
}

static void unit_question(unit_t *u, const letter_t *l)
{
    char full[128];
    assert(l->len > DNS_HEAD && !(l->data[2] & 0x80) && rd16(l->data + 4) >= 1);
    for (unsigned c = 1; c <= u->channels; c++) {
        snprintf(full, sizeof full, "%02u@%s._netaudio-chan._udp.local", c, u->name);
        if (dns_is(l->data, l->len, DNS_HEAD, full)) unit_records(u, l->side, full, c, 0, 0);
    }
    snprintf(full, sizeof full, "%u@%s._netaudio-bund._udp.local", u->bundle, u->name);
    if (u->bundle && dns_is(l->data, l->len, DNS_HEAD, full)) unit_records(u, l->side, full, 0, u->bundle, u->group);
    snprintf(full, sizeof full, "%u@%s._netaudio-bund._udp.local", u->bundle2, u->name);
    if (u->bundle2 && dns_is(l->data, l->len, DNS_HEAD, full)) unit_records(u, l->side, full, 0, u->bundle2, u->group2);
}

/* ---- a sender: the requests for flows, checked like a strict one does */
static void unit_request(unit_t *u, const letter_t *l)
{
    const uint8_t *d = l->data;
    uint8_t a[32] = { 0 };
    unsigned op = rd16(d + 6), result = 1, n = 10;
    assert(l->len >= 16 && rd16(d) == 0x1102 && rd16(d + 2) == l->len && rd16(d + 8) == 0 && l->port == 14592);
    memcpy(a, d, 8);
    unit_flow_t *f = u->flow;
    if (op == 0x0100) {
        /* One network or two: the targets, then the channels (docs/redundancy.md, section 6). */
        unsigned nets = rd16(d + 20), slots = rd16(d + 22), at_ch = 24 + 2 * nets, ext = rd16(d + at_ch + 2 * slots), some = 0;
        uint32_t to[NET_PORTS] = { 0 };
        unsigned port = 0;
        u->asked++; u->asked_two += nets == 2;
        assert(rd32(d + 12) == dev.rate->hz && rd32(d + 16) == 24 && (nets == 1 || (nets == 2 && u->ip_b)) && slots >= 1 && slots <= RX_ASK_SLOTS);
        assert(ext == at_ch + 2 + 2 * slots && d[ext] == 10 && rd16(d + ext + 2) == 2);
        unsigned host = rd16(d + 10), name = rd16(d + ext + 6);
        assert(host >= ext + 20 && name > host && name < l->len && d[host] && d[name] && !strcmp((const char *)d + host, dev.name));
        for (unsigned k = 0; k < nets; k++) {
            unsigned t = rd16(d + 24 + 2 * k), side = nets == 1 ? l->side : k;
            assert(t >= ext + 20 && !(t & 3) && t + 8 * (nets - k) == l->len && d[t] == 8 && d[t + 1] == 2 && (!k || rd16(d + t + 2) == port));
            memcpy(&to[side], d + t + 4, 4); port = rd16(d + t + 2);
            if (side == l->side) assert(to[side] == l->ip);      /* on the network that the request comes over it is the asker */
            else assert(to[side]);
        }
        for (unsigned s = 0; s < slots; s++) some |= rd16(d + at_ch + 2 * s);
        assert(some);
        if (nets == 2 && u->silent_two) return;
        uint32_t *not_to = nets == 2 && u->only_side ? &to[u->only_side & 1] : 0;       /* 1: sends on A alone, 2: on B alone */
        /* A request that is there already, from whichever network: the same flow, with whatever is new in its targets. */
        while (f < u->flow + UNIT_FLOWS && !(f->on && f->nets == 2 && nets == 2 && f->to[l->side] == to[l->side] && f->port == port)) f++;
        if (f < u->flow + UNIT_FLOWS) {
            for (unsigned s = 0; s < slots; s++) assert(f->id[s] == rd16(d + at_ch + 2 * s));
            memcpy(f->to, to, sizeof to); f->heard = world.ms; u->again++;
            if (not_to) f->to[not_to - to] = 0;
            w16(a + 10, (unsigned)(f - u->flow)); w16(a + 12, f->handle >> 16); w16(a + 14, f->handle);
            w16(a + 2, 16); w16(a + 8, 1);
            world_post((int)(u - world.unit), l->side, 1, l->side ? u->ip_b : u->ip, l->at, l->port, 0, a, 16);
            return;
        }
        f = u->flow;
        while (f < u->flow + UNIT_FLOWS && f->on) f++;
        if (u->refuse) result = u->refuse;
        else if (nets == 2 && u->refuse_two) result = u->refuse_two;
        else if (u->only_samples && rd16(d + ext + 4) != u->only_samples) result = 0x0301;
        else if (world_flows(u) >= u->max_flows || slots > u->nchan) result = 0x0315;
        else {
            static unsigned handle;
            unsigned at = (unsigned)(f - u->flow);
            memset(f, 0, sizeof *f);
            f->on = 1; f->handle = ++handle; f->slots = slots; f->samples = rd16(d + ext + 4); f->port = port; f->nets = nets;
            memcpy(f->to, to, sizeof to);
            if (not_to) f->to[not_to - to] = 0;
            if (nets == 2 && u->no_audio_two) f->to[0] = f->to[1] = 0;
            if (u->most_samples && f->samples > u->most_samples) f->samples = u->most_samples;
            f->from = 40000 + at + ((unsigned)rand() % 100) * 32; f->heard = f->start = world.ms;
            assert(f->port >= PORT_RX_MEDIA && f->port < PORT_RX_MEDIA + RX_FLOWS);
            for (unsigned s = 0; s < slots; s++) f->id[s] = rd16(d + at_ch + 2 * s);
            u->started++;
            w16(a + 10, at); w16(a + 12, f->handle >> 16); w16(a + 14, f->handle);
            n = 16;
        }
    } else {
        unsigned at = rd16(d + 10), handle = rd32(d + 12);
        assert(op == 0x0101 || op == 0x0102);
        f += at;
        if (at >= UNIT_FLOWS || !f->on || f->handle != handle) result = 0x0103;
        else if (op == 0x0101) { assert(l->len == 16); f->on = 0; u->stopped++; }
        else if (u->no_change) result = 0x0022;
        else {
            assert(rd16(d + 16) == f->slots && l->len == 18 + 2 * f->slots);
            for (unsigned s = 0; s < f->slots; s++) f->id[s] = rd16(d + 18 + 2 * s);
            u->changed++;
            memcpy(a + 10, d + 10, 6);
            n = 16;
        }
    }
    w16(a + 2, n); w16(a + 8, result);
    world_post((int)(u - world.unit), l->side, 1, l->side ? u->ip_b : u->ip, l->at, l->port, 0, a, n);
}

void sender_letter(unit_t *u, const letter_t *l)
{
    if (l->group) { if (l->at == 5353) unit_question(u, l); return; }
    if (l->ip != net.ips[l->side]) return;
    if (l->at == u->port) { unit_request(u, l); return; }
    for (unsigned i = 0; i < UNIT_FLOWS; i++) if (u->flow[i].on && u->flow[i].from == l->at) {
        assert(l->len == 10 && !memcmp(l->data, "KEEPALIVE", 10));
        if (l->port != u->flow[i].port) {                /* for a flow from before a restart that had the same port: ours ends 3 s
                                                            after it, not counting the time without a clock, when nobody can judge */
            uint32_t since = world.ms - u->flow[i].start, locked = world.ms - world.unlocked;
            assert((since < locked ? since : locked) <= 3300 + world.slow);
            continue;
        }
        if (!(l->side && u->life_on_a && u->flow[i].nets == 2)) u->flow[i].heard = world.ms;
        world.alive_signs++; world.alive_b += l->side;
    }
}
