/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The receive flows: which outputs share one, the requests to the sender on its port 4455, the signs of life, and the audio block.
 *
 *   FLOW_NEW    a place is taken; the request waits a moment for other channels of the same sender
 *   FLOW_ASKED  the request is out. Audio without an answer is as good: then only the answer was lost
 *   FLOW_ON     audio, or waiting for it; a multicast flow begins here
 *   FLOW_STOP   nobody needs it. The place is not used again before it has been silent, because the audio block tells flows apart
 *               by their UDP port alone: what an old sender still sends must not reach a new listener
 *
 * The audio block takes and counts packets only while the clock is locked. Until then no flow is asked for, and those that are there
 * are kept without a judgement about their audio.
 *
 * Two networks: a flow that the sender can send twice is asked for with two targets, and the audio block takes both copies. It lives as long as one of them comes. While A brings
 * audio nothing of it is touched; when A falls silent the signs of life, and the request itself, go to the sender over B. A sender that does not play then, because it refuses two
 * targets or is still starting, is asked again as if there was A alone. What plays from A alone is not left so: after a while a second flow with both targets is asked for beside it, at another
 * port of ours, and takes over once both networks bring it. The one that plays is not touched for that, since nobody knows what a genuine unit does with it then.
 *
 * One transaction a flow at a time. The layout of the requests follows netaudio (public domain), see docs/protocol-notes.md. */
#include "clock.h"
#include "hal.h"
#include "igmp.h"
#include "net.h"
#include "net_arp.h"
#include "rx_parts.h"
#include "side.h"
#include "stencil.h"
#include "util.h"

#ifndef GATHER_MS                        /* shorter in the simulation of the whole system (sim/system.mk.txt), like the next one */
#define GATHER_MS     200                /* channels patched together are asked for together */
#endif
#ifndef FIRST_MS
#define FIRST_MS      20                 /* from the answer of the sender to the first look at its audio */
#endif
#define ANSWER_MS     1000               /* to repeat a request without an answer */
#define ALIVE_MS      250                /* between two signs of life */
#define SILENT_MS     3000               /* without audio for so long, the flow has ended */
#define QUIET_MS      50                 /* without audio for so long after its end, no more will come */
#define AWAY_MS       1000               /* without audio from A for so long, the sender is spoken to over B */
#define AGAIN_MS      3000               /* and gets the request itself so often: real receivers do it, and which of the two a sender wants there is not known. Sooner than the 4 s
                                            after which senders give a silent receiver up */
#define TRIES         3
#define SOON_MS       10000              /* from the begin of a flow from A alone to the first try with both networks: a sender that has just started may have been late only */
#define RETRY_MS      60000              /* after a refusal, and between two tries: the sender may be one that never does it */
enum { OP_START = 0x0100, OP_STOP = 0x0101, OP_CHANGE = 0x0102 };

rx_flow_t rx_flow[RX_FLOWS];
uint32_t rx_latency;
static uint16_t number;                  /* of the last request */
static uint32_t unlocked;                /* last time without a locked clock, ms */

int rx_uses(const rx_out_t *o, const rx_flow_t *p)
{
    return (o->state == RX_ASK || o->state == RX_RUN) && o->flow == p->place;
}

/* Reads the audio block about flow `p` on one network: number of packets since the last time. */
static unsigned count(rx_flow_t *p, unsigned side)
{
    aud_write(AUD_LOOK, p->place | (side ? AUD_LOOK_B : 0));
    uint32_t v = aud_read(AUD_SEC);
    unsigned news = (AUD_LOOK_COUNT(v) - p->count[side]) & 0xffff;
    p->count[side] = (uint16_t)AUD_LOOK_COUNT(v);
    if (news) p->from[side] = (uint16_t)AUD_LOOK_PORT(v);        /* else it may be the one of an earlier sender */
    return news;
}

/* The same on the networks that it was asked for on: of A if A brings any, else of B, and AUD_LOOK speaks of that one afterwards. */
static unsigned look(rx_flow_t *p, uint32_t ms)
{
    unsigned b = 0, a = 0;
    if (p->sides & 2) {
        b = count(p, SIDE_B);
        uint32_t ip = b ? aud_read(AUD_FROM_B) : p->ip_b;
        if (ip != p->ip_b) { p->ip_b = ip; p->known_b = 0; if (!p->instead) p->again = ms; }
    }
    if (p->sides & 1) a = count(p, SIDE_A);
    if (a) p->heard_a = ms;
    else if (b) aud_write(AUD_LOOK, p->place | AUD_LOOK_B);
    unsigned ways = (a != 0) | (b != 0) << 1;
    if (p->sides == 3 && ways != p->ways && side_address_b()) rx_changes++;      /* a controller reads the outputs again, which say where the audio comes from */
    p->ways = ways;
    return a ? a : b;
}

uint32_t rx_bytes(unsigned side)
{
    uint32_t sum = 0;
    for (const rx_flow_t *p = rx_flow; p < rx_flow + RX_FLOWS; p++)
        if (p->state == FLOW_ON && p->ways >> side & 1 && p->samples) sum += wire(p->slots * p->samples) * (dev.rate->hz / p->samples);
    return sum;
}

unsigned rx_ways(unsigned out) { return rx_out[out].state == RX_RUN ? rx_flow[rx_out[out].flow].ways : 0; }

static void set_state(rx_flow_t *p, unsigned state, uint32_t next)
{
    p->state = state; p->next = next; p->tries = 0;
}

/* The audio block lets go of flow `p`, and the place is free. */
static void release(rx_flow_t *p)
{
    if (p->sides & 1) aud_write(AUD_RX_FLOW, aud_rx_flow(p->place, 0, 0));
    if (p->sides & 2) aud_write(AUD_RX_FLOW_B, aud_rx_flow(p->place, 0, 0));
    p->state = FLOW_OFF;
}

/* Nobody needs flow `p` any more. */
static void retire(rx_flow_t *p, uint32_t ms)
{
    if (p->group) { igmp_want(1u + p->place, 0); igmp_want(IGMP_PLACES + 1u + p->place, 0); }
    if (p->group || p->state == FLOW_NEW) release(p);
    else set_state(p, FLOW_STOP, ms);
}

void rx_leave(rx_out_t *left, uint32_t ms)
{
    rx_flow_t *p = &rx_flow[left->flow];
    aud_write(AUD_OUTPUT, aud_output(left->place, 0, 0, 0));
    left->state = RX_SEARCH;
    for (const rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (rx_uses(o, p)) return;
    retire(p, ms);
}

/* Flow `p` ends by itself: its outputs search again. One that was asked for on two networks and never played: at once, over A alone. A try that ends has no outputs yet: the next one after a minute, or
 * soon if it was not the sender's doing (`why` 0). */
static void end(rx_flow_t *p, unsigned why, uint32_t ms)
{
    for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (rx_uses(o, p)) {
        aud_write(AUD_OUTPUT, aud_output(o->place, 0, 0, 0));
        int plain = why && !p->group && p->sides == 3 && o->state == RX_ASK;
        if (plain) o->plain = why == WHY_NO_CONNECTION ? PLAIN_SILENT : PLAIN_REFUSED;
        else if (why && (o->state == RX_RUN || o->plain == PLAIN_SILENT)) o->plain = PLAIN_NOT;
        rx_again(o, plain ? 0 : why, ms);
    }
    if (p->instead) for (rx_flow_t *q = rx_flow; q < rx_flow + RX_FLOWS; q++) if (q->ip == p->ip && !rx_two(q)) q->again = ms + (why ? RETRY_MS : SOON_MS);
    retire(p, ms);
}

/* Flow `p` cannot be changed, by its sender or because nobody knows what the sender has: a new one for all of its outputs. None of them takes a place next in a running flow that would have
 * to be changed for it: that one would end the same way, and two flows of one sender ended each other without end. */
static void end_whole(rx_flow_t *p, uint32_t ms)
{
    for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (rx_uses(o, p)) o->whole = 1;
    end(p, 0, ms);
}

/* The slot of `p` for channel `id`: the one that has it, else one that nobody listens to; -1: full. */
static int slot_for(const rx_flow_t *p, unsigned id)
{
    int free = -1;
    if (p->group) return (int)id - 1;
    for (int s = p->slots; s--; ) {
        if (p->id[s] == id) return s;
        const rx_out_t *o = rx_out;
        while (o < rx_out + RX_CHANNELS && !(rx_uses(o, p) && o->slot == s)) o++;
        if (o == rx_out + RX_CHANNELS) free = s;
    }
    return free;
}

/* Flow `p` can bring what `want` is. A group is there once on each network, whoever sends it: the gateware gives a packet to one flow. A unicast flow comes from the same sender, and is
 * asked for on as many networks: one from before B was there stays as it is, two are asked for beside it. */
static int like(const rx_flow_t *p, const rx_flow_t *want)
{
    if (p->state == FLOW_STOP || p->instead || p->group != want->group || p->port != want->port || p->slots != want->slots) return 0;
    if (p->group) return p->sides & want->sides;
    return p->ip == want->ip && (p->sides & 1) == (want->sides & 1) && (want->sides != 3 || (p->sides == 3 && p->plain != PLAIN_NOW));
}

/* Puts the flow `want` into the first free place, the lowest number first, as genuine units give them. 0: all are taken. `instead`: rx_parts.h. */
ONE_COPY static rx_flow_t *take_place(const rx_flow_t *want, unsigned instead, uint32_t ms)
{
    rx_flow_t *p = rx_flow;
    while (p->state) if (++p == rx_flow + RX_FLOWS) return 0;
    *p = *want;
    p->instead = (uint8_t)instead;
    if (instead) { p->sides = 3; p->plain = p->owned = p->done = p->known_b = 0; }
    p->place = (uint32_t)(p - rx_flow);
    if (p->sides & 1) aud_write(AUD_RX_FLOW, aud_rx_flow(p->place, p->slots, p->group));
    if (p->sides & 2) aud_write(AUD_RX_FLOW_B, aud_rx_flow(p->place, p->slots, p->group_b) | ((p->group_b >> 8 & 255) == 254 ? AUD_RX_254 : 0));
    if (p->group && p->sides & 1) igmp_want(1u + p->place, p->group);
    if (p->group && p->sides & 2) igmp_want(IGMP_PLACES + 1u + p->place, p->group_b);
    set_state(p, p->group ? FLOW_ON : FLOW_NEW, ms + GATHER_MS);
    look(p, ms);
    p->ip_b = 0; p->from[SIDE_A] = p->from[SIDE_B] = 0;  /* that was the last sender in this place, or the flow that a try stands beside */
    p->heard = p->heard_a = p->again = ms;
    return p;
}

int rx_join(rx_out_t *o, const rx_flow_t *want, unsigned id, uint32_t ms)
{
    int slot;
    rx_flow_t *p;
    int whole = o->whole;
    o->whole = 0;
    for (p = rx_flow; p < rx_flow + RX_FLOWS; p++)
        if (p->state && like(p, want) && (slot = slot_for(p, id)) >= 0 && !(whole && !p->group && p->state != FLOW_NEW && p->id[slot] != id)) goto join;
    if (!(p = take_place(want, 0, ms))) return 0;
    if (!rx_two(p)) p->again += o->plain == PLAIN_REFUSED ? RETRY_MS : SOON_MS;
    slot = slot_for(p, id);
join:
    if (!p->group && p->id[slot] != id) {
        p->id[slot] = (uint16_t)id;
        if (p->state != FLOW_NEW) p->changed = 1;
        if (p->state == FLOW_ON) p->tries = 0;
    }
    if (p->latency < want->latency) p->latency = want->latency;
    o->flow = p->place; o->slot = (uint8_t)slot; o->state = RX_ASK;
    rx_changes++;
    return 1;
}

/* ---- requests */

/* The network over which the sender of `p` is spoken to. */
static unsigned route(const rx_flow_t *p, uint32_t ms) { return p->sides == 2 || (rx_two(p) && p->known_b && side_used(SIDE_B) && ms - p->heard_a >= AWAY_MS); }

/* Sends `len` bytes from udp_data() there, to its port `port`. Returns 0 if that network is gone: nothing has left. */
static int send(const rx_flow_t *p, unsigned side, unsigned port, unsigned from, unsigned len)
{
    int other = side && p->sides == 3;
    if (!side_used(side)) return 0;
    net_use(side);
    udp_send(other ? p->mac_b : p->mac, other ? p->ip_b : p->ip, port, from, len);
    net_use(SIDE_A);
    return 1;
}

static int send_request(rx_flow_t *p, unsigned op, uint32_t ms)
{
    static const uint8_t head[] = { 4, 0x11, 2, 0, 0, STENCIL_NUMBER(2), STENCIL_NUMBER(2), STENCIL_ZEROS(2), 0 };
    /* Offset of our name, rate, bits, networks, slots, 0 for the offset of our address on each network. */
    static const uint8_t wanted[] = { STENCIL_NUMBER(2), STENCIL_NUMBER(4), 4, STENCIL_32(SAMPLE_BITS), STENCIL_NUMBER(2), STENCIL_NUMBER(2), STENCIL_ZEROS(2), 0 };
    /* Behind the channels: offset of this block, the block with the samples a packet. */
    static const uint8_t block[] = { STENCIL_NUMBER(2), 5, 0x0a, 0, 0, 2, 0, STENCIL_NUMBER(1), STENCIL_ZEROS(14), 0 };
    static const uint8_t flow_name[] = { STENCIL_NUMBER(1), 3, '_', '0', 0, 0 };         /* "1_0" and on */
    static const uint8_t here[] = { 2, 8, 2, STENCIL_NUMBER(2), STENCIL_BYTES(4), 0 };
    unsigned n = p->slots, two = rx_two(p), extra = 28 + 2 * (n + two);
    uint32_t on_b = side_address_b();
    msg_t *const m = &msg;
    msg_start(m);
    stencil_put(head, p->number, op);
    if (op == OP_START) { stencil_put(wanted, extra + 20, dev.rate->hz, 1 + two, n); msg_bytes(m, 0, 2 * two); }
    else {
        msg_bytes(m, p->handle, 6);
        if (op == OP_CHANGE) msg_put(m, n, 2);
    }
    if (op != OP_STOP) for (unsigned s = 0; s < n; s++) msg_put(m, p->id[s], 2);
    if (op == OP_START) {
        stencil_put(block, extra, p->samples);
        msg_text(m, dev.name);
        msg_at16(m, extra + 6, m->n);
        stencil_put(flow_name, '1' + p->place);
        msg_bytes(m, 0, -m->n & 7);
        /* On A the address that we have, or had: while our cable is out the sender is to keep it. */
        if (side_used(SIDE_A)) p->own = net.ips[SIDE_A];
        for (unsigned at = 24, side = p->sides == 2; side <= two + (p->sides == 2); side++, at += 2) {
            msg_at16(m, at, m->n);
            stencil_put(here, PORT_RX_MEDIA + p->place, side ? &on_b : &p->own);
        }
    }
    return send(p, route(p, ms), p->port, PORT_RX_CONTROL, msg_end(m, 0));
}

void rx_reply(const udp_in_t *in, uint32_t ms)
{
    const uint8_t *d = in->data;
    rx_flow_t *p = rx_flow;
    if (in->len < MSG_HEAD) return;
    unsigned op = rd16(d + 6), result = rd16(d + 8);
    int good = result == MSG_OK || result & 0x8000;      /* 0x8...: done, but for some of the channels */
    while (p->state < FLOW_ASKED || !(p->sides >> net.port & 1) || in->ip != (net.port && p->sides == 3 ? p->ip_b : p->ip) || p->number != rd16(d + 4)) if (++p == rx_flow + RX_FLOWS) return;
    if (!result) return;
    /* Another handle for a request that was repeated: the last one counts. A sender that has started again meanwhile knows no other, and could not be told to stop. */
    if (op == OP_START && p->owned && good && in->len >= 16 && memcmp(p->handle, d + 10, 6)) { p->twice = 1; memcpy(p->handle, d + 10, 6); }
    if (op == OP_START && !p->owned && in->len >= (good ? 16 : MSG_HEAD)) {
        if (good) { memcpy(p->handle, d + 10, 6); p->owned = 1; }
        else p->done = !p->twice;                        /* the repeated request may still be taken */
        if (p->state == FLOW_STOP) p->next = ms;
        else if (!good) end(p, result == 0x0315 || result == 0x03f0 ? WHY_NO_TX : WHY_TX_FAIL, ms);
        else if (p->state == FLOW_ASKED) { look(p, ms); p->heard = ms; set_state(p, FLOW_ON, ms + FIRST_MS); }
    } else if (op == OP_CHANGE && p->state == FLOW_ON && p->changed == 2) {
        if (good) p->changed = 0;
        else end_whole(p, ms);                           /* it cannot change a flow: a new one for all */
    } else if (op == OP_STOP && p->state == FLOW_STOP) {
        p->done = 1;
        look(p, ms);
        p->heard = ms; p->next = ms + QUIET_MS;
    }
}

/* ---- from A alone to both networks */

/* Asks for the same as `p`, which plays from A alone, with both networks, if its sender has two. */
static void try_two(rx_flow_t *p, uint32_t ms)
{
    const rx_out_t *o = rx_out;
    p->again = ms + RETRY_MS;
    while (!(rx_uses(o, p) && o->nred)) if (++o == rx_out + RX_CHANNELS) return;
    take_place(p, p->place + 1, ms);
}

/* Returns right behind a packet of flow `p` from A, once it has been copied too, which takes 8 us (audio_rx.v), or 2 ms after `begin` (hal_us()) if none comes. */
static void behind_a_packet(rx_flow_t *p, uint32_t begin)
{
    count(p, SIDE_A);
#ifdef hal_us
    while (!count(p, SIDE_A) && hal_us() - begin < 2000) { }
    for (uint32_t seen = hal_us(); hal_us() - seen < 9; ) { }    /* 9 begun are 8 whole ones */
#else
    /* The reads are the clock here: some 5 us for each count(). With a faster processor or another bus define hal_us(): two of them must not take less than 8 us. */
    (void)begin;
    for (unsigned i = 0; i < 400 && !count(p, SIDE_A); i++) { }
    count(p, SIDE_A); count(p, SIDE_A);
#endif
}

/* Outputs that go over behind one packet. All of them have to be over before the next one comes, 330 us later as a rule: with a slow bus that is so for some only, and the others wait for that
 * next packet. An output that has gone over plays the same, so it does not matter that they do not go together. */
#ifdef hal_us
#define AT_ONCE (dev.rate->dbl ? 2u : 4u)        /* above 48 kHz a packet can come every 83 us, and two outputs take some 60 */
#define NOW_US hal_us()
#else
enum { AT_ONCE = RX_CHANNELS };
#define NOW_US 0
#endif

/* The try `q` plays from both networks: the outputs go over to it, without a hole, and the flow from A alone ends. */
static void take_over(rx_flow_t *q, uint32_t ms)
{
    rx_flow_t *p = &rx_flow[q->instead - 1];
    if (p->state != FLOW_ON || p->changed || p->ip != q->ip || memcmp(p->id, q->id, sizeof p->id)) { end(q, 0, ms); return; }        /* something else is there now */
    /* A packet of either flow counts for an output that is set to it when it comes. Right behind a packet of the old one nothing is missing, whichever of the two its sender sends first: what the new
     * one brings next is that packet again, or the one after it. */
    uint32_t begin = NOW_US;
    unsigned over = 0;
    behind_a_packet(p, begin);
    q->instead = 0;
    for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (rx_uses(o, p)) {
        if (AT_ONCE < RX_CHANNELS && over++ == AT_ONCE) { behind_a_packet(p, begin); over = 1; }
        aud_write(AUD_OUTPUT, aud_output(o->place, o->state == RX_RUN, q->place, o->slot));
        o->flow = (uint8_t)q->place;
        o->plain = PLAIN_NOT;
    }
    rx_changes++;
    retire(p, ms);
}

/* ---- steps */
/* One delay for all outputs: the one chosen in the controller, or more if a sender needs it. */
static void write_latency(void)
{
    uint32_t most = rate_samples(dev.latency_ns);
    if (most < 24) most = 24;
    for (const rx_flow_t *p = rx_flow; p < rx_flow + RX_FLOWS; p++)
        if (p->state && p->state != FLOW_STOP && p->latency > most) most = p->latency;
    if (most > 240) most = 240;
    if (most != rx_latency) aud_write(AUD_LATENCY, rx_latency = most);
}

int rx_flow_tick(uint32_t ms)
{
    static uint8_t turn;
    rx_flow_t *p = &rx_flow[turn = (uint8_t)((turn + 1) % RX_FLOWS)];
    write_latency();
    if (!clk.locked) unlocked = ms;
    if (!p->state || (int32_t)(ms - p->next) < 0) return 0;
    unsigned news = look(p, ms);
    /* Half as many samples again as one flow makes, 72 a millisecond and channel at 48 kHz: two flows. By the size of the packets that come: a sender
     * may send smaller ones than we ask for (txflow.c does), and more of them. */
    if (p->state == FLOW_ON && news * aud_read(AUD_LOOK) > (uint32_t)rate_scaled(72) * p->slots * (ms - p->heard)) p->twice = 1;
    if (news || !clk.locked) p->heard = ms;              /* nobody knows without a clock: as if there was some */
    if (!clk.locked) p->heard_a = ms;
    p->next = ms + ANSWER_MS;
    switch (p->state) {
    case FLOW_NEW:
        if (!news && ms - p->heard < GATHER_MS) { p->next = p->heard + GATHER_MS; return 0; }
        p->number = ++number;
        p->state = FLOW_ASKED;
        if (news) { end(p, 0, ms); return 0; }           /* before we ask: from an earlier life of ours. Another place */
        /* fall through */
    case FLOW_ASKED:
        if (news && p->tries) { set_state(p, FLOW_ON, ms); return 0; }
        if (p->tries++ == TRIES) { end(p, WHY_NO_CONNECTION, ms); return 0; }
        p->twice = p->tries > 1;
        if (!side_address_b()) p->plain |= PLAIN_NOW;
        if (p->sides == 3 && p->tries == TRIES) {        /* perhaps the sender does not understand two networks, and says nothing */
            if (p->instead) { end(p, WHY_NO_CONNECTION, ms); return 0; }
            p->plain = PLAIN_ONLY; p->again = ms + SOON_MS;
            for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (rx_uses(o, p)) o->plain = PLAIN_SILENT;
        }
        return send_request(p, OP_START, ms);
    case FLOW_STOP:
        if (ms - p->heard >= QUIET_MS && (p->done || p->tries >= TRIES)) { release(p); return 0; }
        if (p->tries < TRIES) p->tries++;
        if (!p->owned || p->done) return 0;
        p->number = ++number;
        return send_request(p, OP_STOP, ms);
    default: break;
    }
    if (ms - p->heard > SILENT_MS || (p->instead && ms - p->again > 2 * SILENT_MS)) { end(p, WHY_NO_CONNECTION, ms); return 0; }
    if (p->instead && p->ways == 3) { take_over(p, ms); p->next = ms; return 0; }        /* its first sign of life is due: some senders give up 4 s after the request */
    if (news && !p->changed) for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (o->state == RX_ASK && rx_uses(o, p)) {
        aud_write(AUD_OUTPUT, aud_output(o->place, 1, p->place, o->slot));
        rx_runs(o);
    }
    p->next = ms + ALIVE_MS;
    if (p->group) return 0;
    if (p->sides & 1 && !rx_two(p) && news && !p->changed && (int32_t)(ms - p->again) >= 0) {
        if (side_used(SIDE_B)) try_two(p, ms);
        else p->again = ms;              /* due as soon as B is there, and never so old that it seems to be in the future */
    }
    /* Changes and signs of life in turns. No change before the packets of a whole interval have been counted: see `twice`. */
    if (p->changed && news && ms - unlocked > 2 * ALIVE_MS) {
        p->next = ms + ALIVE_MS / 2;
        if (!p->owned || p->twice || p->tries >= 4 * TRIES) { end_whole(p, ms); return 0; }
        if (!(p->tries++ & 1)) {
            p->number = ++number; p->changed = 2;
            return send_request(p, OP_CHANGE, ms);
        }
    }
    unsigned side = route(p, ms);
    if (rx_two(p) && !p->instead) {      /* a try has nothing to do on B: it is over in a moment, and `again` is its begin */
        int due = (int32_t)(ms - p->again) >= 0;
        if (p->ip_b && !p->known_b && due && side_used(SIDE_B)) {        /* before A is needed */
            p->again = ms + ANSWER_MS;
            net_use(SIDE_B); arp_ask(net.ip, p->ip_b); net_use(SIDE_A);
            return 1;
        }
        if (!side && p->known_b) p->again = ms;
        if (side && due && !p->changed) { p->again = ms + AGAIN_MS; return send_request(p, OP_START, ms); }
    }
    if (!p->from[side]) return 0;
    msg_t *const m = &msg;
    msg_start(m);
    msg_text(m, "KEEPALIVE");
    return send(p, side, p->from[side], PORT_RX_MEDIA + p->place, m->n);
}

void rx_arp(uint32_t ip, const uint8_t *mac)
{
    if (net.port) for (rx_flow_t *p = rx_flow; p < rx_flow + RX_FLOWS; p++) if (p->sides == 3 && p->ip_b == ip) { memcpy(p->mac_b, mac, 6); p->known_b = 1; }
}

void rx_flow_reset(uint32_t ms)
{
    for (rx_flow_t *p = rx_flow; p < rx_flow + RX_FLOWS; p++) if (p->state && p->state != FLOW_STOP) end(p, 0, ms);
    rx_latency = 0;
    write_latency();
}
