/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Transmit flows. See txflow.h. The layout of the requests: docs/protocol-notes.md. */
#include "txflow.h"
#include "device.h"
#include "hal.h"
#include "info.h"
#include "mdns.h"
#include "msg.h"
#include "net.h"
#include "net_arp.h"
#include "side.h"
#include "stencil.h"
#include "util.h"
#include <stddef.h>

#define ALIVE_MS    4000                 /* a receiver that gives signs of life does so every 250 ms */
#define FORGET_MS   120000               /* one that gives none repeats its request at least every 38 s (docs/protocol-notes.md):
                                            three of them may be lost. Shorter than the 5 minutes after which a switch forgets
                                            where the receiver was and sends our audio to every port */

#define ARP_MS      1000                 /* between two questions for the Ethernet address of a receiver */
#define CHECKS      6                    /* questions whether a receiver is still there, A and B in turns, twice as fast: 3 s */

#define ROUND_MOST  1300                 /* bytes: see fits() */
#define LINE_MOST   1400

enum { START = 0x0100, STOP = 0x0101, REMAP = 0x0102 };
/* Results; the receiver shows its user a text for each. */
enum { NO_FLOW = 0x0102, OLD_FLOW = 0x0103, BAD_FORMAT = 0x0301, OTHER_SLOTS = 0x0312, NO_ROOM = 0x0315, BAD_ADDRESS = 0x0321 };

txflow_t txflow[TX_FLOWS];

/* Flow `k` leaves on the ports that it plays on. */
static void play(unsigned k)
{
    const txflow_t *f = &txflow[k];
    aud_write(AUD_TX_FLOW, f->plays ? aud_tx_flow(k, f->slots, f->samples) | (f->plays & 2 ? AUD_TX_B : 0) | (f->plays & 1 ? 0 : AUD_TX_NOT_A) : aud_tx_flow(k, 0, 0));
}

static void off(unsigned k)
{
    txflow[k].plays = 0;
    play(k);
    txflow[k].slots = 0;
}

/* Writes the headers of flow `k` for a port. The packet buffer serves as scratch. `mac` = 0: the receiver stays, only we have another address. */
static void headers(unsigned k, unsigned side, const uint8_t *mac)
{
    /* Ethernet; IPv4: DSCP 46, length, number 0, do not cut, 32 hops, UDP, sum (below), addresses; UDP: ports, length, no checksum; the first byte of the content. */
    static const uint8_t layout[] = { STENCIL_BYTES(6), STENCIL_BYTES(6), 4, 0x08, 0, 0x45, 0xb8, STENCIL_NUMBER(2), 8, 0, 0, 0x40, 0, 32, 17, 0, 0, STENCIL_BYTES(4), STENCIL_BYTES(4),
                                      STENCIL_NUMBER(2), STENCIL_NUMBER(2), STENCIL_NUMBER(2), STENCIL_ZEROS(2), 1, 2, 0 };
    enum { SUM = 24, BEHIND_ADDRESSES = 34 };
    const txflow_t *f = &txflow[k];
    unsigned bytes = 9 + f->slots * f->samples * 3, here = net.port;
    uint32_t sum = 0;
    msg_t *const m = &msg;
    net_use(side);
    msg_start(m);
    stencil_put(layout, mac ? mac : net.mac, net.mac, 28 + bytes, &net.ip, &f->to[side].ip, PORT_TX_MEDIA + k, f->to[side].port, 8 + bytes);
    net_use(here);
    /* Not net_sum() of net.c: the tests on the computer build this file without net.c, and so check the sum that the unit makes.
     * The carries are added twice: adding them once can carry again. */
    for (unsigned i = 14; i < 34; i += 2) sum += rd16(m->p + i);
    sum = (sum & 0xffff) + (sum >> 16);
    msg_at16(m, SUM, ~(sum + (sum >> 16)));
    for (unsigned i = mac ? 0 : SUM; i < (mac ? AUD_HEAD_LEN : BEHIND_ADDRESSES); i++) aud_write(side ? AUD_TX_HEAD_B : AUD_TX_HEAD, aud_tx_head(k, i, m->p[i]));
}

static void channels(unsigned k)
{
    for (unsigned i = 0; i < txflow[k].slots; i++) aud_write(AUD_TX_SLOT, aud_tx_slot(k, i, txflow[k].input[i]));
}

/* Flow `k` begins on one port, or goes on there with another header, while the other port plays on. The gateware reads a header during the first 4 us of a packet: it takes
 * longer than that to work out the new one. */
static void begin(unsigned k, unsigned side, const uint8_t *mac)
{
    txflow[k].plays &= (uint8_t)~(1u << side);
    play(k);
    headers(k, side, mac);
    txflow[k].plays |= (uint8_t)(1u << side);
    play(k);
}

/* The `n` channel numbers at `p` are ours, and not all of them 0. */
static int channels_right(const uint8_t *p, unsigned n)
{
    unsigned any = 0;
    for (; n--; p += 2) { unsigned ch = rd16(p); if (ch > TX_CHANNELS) return 0; any |= ch; }
    return any != 0;
}

/* The line has time for a flow of `slots` channels in packets of `samples` beside those that are there, the places of the bits in `but` not
 * counted. Up to 48 kHz that is a matter of the slots alone. Above, all packets of a round must have begun before the input ring writes
 * over their samples (ROUND_MOST), and what leaves in the time of 16 samples, small packets twice, may not fill the line (LINE_MOST). */
static int fits(unsigned slots, unsigned samples, unsigned but)
{
    unsigned round = wire(slots * samples), line = round << (samples == 8);
    for (unsigned k = 0; k < TX_FLOWS; k++) {
        const txflow_t *f = &txflow[k];
        if (!f->slots || but >> k & 1) continue;
        unsigned bytes = wire(f->slots * f->samples);
        slots += f->slots; round += bytes; line += bytes << (f->samples == 8);
    }
    return slots <= TX_SLOTS_ALL && !(dev.rate->dbl && (round > ROUND_MOST || line > LINE_MOST));
}

uint32_t txflow_bytes(unsigned side)
{
    uint32_t sum = 0;
    for (const txflow_t *f = txflow; f < txflow + TX_FLOWS; f++) if (f->plays >> side & 1) sum += wire(f->slots * f->samples) * (dev.rate->hz / f->samples);
    return sum;
}

/* A place for the flow `w`: the one that goes to the same port of the receiver already, on the network in `net`, or the lowest free one.
 * TX_FLOWS: there is none, or the line has no time for it. */
static unsigned place(const txflow_t *w)
{
    unsigned best = TX_FLOWS, same = 0;
    for (unsigned k = TX_FLOWS; k--; ) {
        const txflow_t *f = &txflow[k];
        if (!f->slots) { if (!same) best = k; }
        else if (!memcmp(&f->to[net.port], &w->to[net.port], sizeof f->to[0])) { same = 1u << k; best = k; }
    }
    return fits(w->slots, w->samples, same) ? best : TX_FLOWS;
}

/* A flow of the `n` channels at `ch`, 16 bits each, with zeros in the rest of it, also between its fields: start() compares whole flows. */
ONE_COPY static void fill(txflow_t *f, const uint8_t *ch, unsigned n, unsigned samples)
{
    memset(f, 0, sizeof *f);
    f->slots = (uint8_t)n; f->samples = (uint8_t)samples;
    for (unsigned i = 0; i < n; i++) f->input[i] = ch[2 * i + 1];
}

/* Reads a START with the layout for `nets` networks, of whose targets the first `targets` count. The one on the network that the request came over must be the asker itself: its
 * Ethernet address is the only one we know, and nobody can point our audio at others. The other one is asked before anything leaves. */
static unsigned read_start(txflow_t *f, const udp_in_t *in, unsigned len, unsigned nets, unsigned targets)
{
    const uint8_t *req = in->data;
    unsigned n = rd16(req + 22), at = 24 + 2 * nets, more, samples;
    if (n - 1 >= TX_SLOTS) return NO_ROOM;
    if (at + 2 + 2 * n > len) return BAD_FORMAT;
    more = rd16(req + at + 2 * n);
    if (!more) more = at + 2 + 2 * n;    /* the block that has the samples per packet */
    if (more + 6 > len) return BAD_FORMAT;
    samples = rd16(req + more + 4);
    if (rd32(req + 12) != dev.rate->hz || rd32(req + 16) != SAMPLE_BITS || samples < 8 || !channels_right(req + at, n)) return BAD_FORMAT;
    fill(f, req + at, n, samples < 16 ? 8 : 16);         /* the receiver sorts by time stamp: smaller packets than asked for are right too */
    for (unsigned i = 0; i < targets; i++) {
        unsigned t = rd16(req + 24 + 2 * i), side = nets == 1 ? net.port : i;
        if (t + 8 > len) return BAD_FORMAT;
        uint32_t ip = get32(req + t + 4);
        unsigned port = rd16(req + t + 2), first = ip & 255;
        if (side != net.port && (!ip || !port)) continue;        /* it has two networks, and no address on the other one now */
        if (rd16(req + t) != 0x0802 || !port || (side == net.port ? ip != in->ip : !first || first == 127 || first >= 224)) return BAD_ADDRESS;
        f->to[side].ip = ip; f->to[side].port = port;
    }
    return MSG_OK;
}

/* START. Everything is checked before a flow is touched. */
static unsigned start(msg_t *m, const udp_in_t *in, const uint8_t *req, unsigned len, uint32_t ms)
{
    txflow_t wanted;
    unsigned k, nets, result, side = net.port;
    /* With B in use also before anybody was told, or after we have stopped saying so: a receiver may know it from before our last start, or ask the same again. */
    if (len < 28 || !(nets = rd16(req + 20)) || nets > (side_told || side_b_used ? 2 : 1)) return BAD_FORMAT;
    result = read_start(&wanted, in, len, nets, nets);
    /* How a request with two networks looks nobody has seen yet. If it is not as we think, A plays all the same, and nobody asks that way any more. */
    if (result != MSG_OK && nets > 1 && side == SIDE_A && (read_start(&wanted, in, len, 2, 1) == MSG_OK || read_start(&wanted, in, len, 1, 1) == MSG_OK)) {
        result = MSG_OK; nets = 1; side_told = 0;
    }
    if (result != MSG_OK) return result;
    if ((k = place(&wanted)) == TX_FLOWS) return NO_ROOM;
    txflow_t *f = &txflow[k];
    if (side && nets == 1 && f->slots) wanted.to[SIDE_A] = f->to[SIDE_A];        /* asked over B alone: nothing is said about A */
    if (!f->slots || memcmp(f, &wanted, offsetof(txflow_t, to))) {
        off(k);
        *f = wanted;
        f->cookie = (uint16_t)ms | 1;
        f->next = ms;
        headers(k, SIDE_A, in->mac);     /* also for B alone: most of it is the same on both ports, and is kept once */
        channels(k);
        if (side) headers(k, SIDE_B, in->mac);
        f->plays = (uint8_t)(1u << side);
        play(k);
    } else for (unsigned i = 0; i < NET_PORTS; i++) {    /* a repeated request must not disturb the audio, and what is new on one port not the other one */
        if (memcmp(&f->to[i], &wanted.to[i], sizeof f->to[i])) {
            f->to[i] = wanted.to[i];
            f->next = ms;
            if (f->plays >> i & 1) { f->plays &= (uint8_t)~(1u << i); play(k); }
        }
        if (i != side) continue;
        if (!(f->plays >> i & 1)) begin(k, i, in->mac);
        else if (!i) for (unsigned b = 0; b < 6; b++) aud_write(AUD_TX_HEAD, aud_tx_head(k, b, in->mac[b]));      /* another unit may have got its address */
    }
    /* Handle, networks, each of them works: B is asked for behind the back of the receiver, who may hear nothing there for a while. */
    static const uint8_t one[] = { STENCIL_NUMBER(2), STENCIL_NUMBER(4), 4, 0, 1, 0, 1, STENCIL_ZEROS(4), 0 }, two[] = { STENCIL_NUMBER(2), STENCIL_NUMBER(4), 6, 0, 2, 0, 1, 0, 1, STENCIL_ZEROS(4), 0 };
    f->seen = ms;
    msg_answer(m, req);
    stencil_put(nets > 1 ? two : one, k + 1, f->cookie);
    return MSG_OK;
}

/* STOP and REMAP: for the flow with the handle that START gave. */
static unsigned change(msg_t *m, const udp_in_t *in, const uint8_t *req, unsigned len, int stop, uint32_t ms)
{
    if (len < 16) return NO_FLOW;
    unsigned k = rd16(req + 10) - 1;
    if (k >= TX_FLOWS) return NO_FLOW;
    txflow_t *f = &txflow[k];
    if (!f->slots || f->to[net.port].ip != in->ip) return NO_FLOW;
    if (rd32(req + 12) != f->cookie) return OLD_FLOW;
    if (stop) { off(k); return MSG_OK; }
    if (len < 18u + 2 * f->slots || rd16(req + 16) != f->slots) return OTHER_SLOTS;
    if (!channels_right(req + 18, f->slots)) return BAD_FORMAT;
    f->seen = ms;
    for (unsigned i = 0; i < f->slots; i++) f->input[i] = req[19 + 2 * i];
    channels(k);
    msg_bytes(m, req + 10, 6); msg_bytes(m, 0, 6);
    return MSG_OK;
}

int txflow_request(const udp_in_t *in, uint32_t ms)
{
    unsigned len = msg_request(in->data, in->len), op, result;
    msg_t *const m = &msg;
    if (!len) return 0;
    op = rd16(in->data + 6);
    msg_answer(m, in->data);
    if (op == START) result = start(m, in, in->data, len, ms);
    else result = op == STOP || op == REMAP ? change(m, in, in->data, len, op == STOP, ms) : MSG_UNKNOWN;
    udp_reply(in, msg_end(m, result));
    return 1;
}

void txflow_alive(unsigned flow, const udp_in_t *in, uint32_t ms)
{
    if (flow >= TX_FLOWS || !txflow[flow].slots || txflow[flow].to[net.port].ip != in->ip) return;
    txflow[flow].seen = ms;
    txflow[flow].alive = 1;
}

/* The receiver of `f` is asked for its Ethernet address on a port. Returns 0 if we are not there. */
static int ask(const txflow_t *f, unsigned side)
{
    if (!side_used(side)) return 0;
    net_use(side);
    arp_ask(net.ip, f->to[side].ip);
    net_use(SIDE_A);
    return 1;
}

/* The time of flow `k` is up. Returns 1 if it has asked. With two networks a cable can be out: ours, then it cannot say anything, or that of the receiver, then it answers on B alone. If it answers on A it is
 * there and does not want the flow any more. */
static int missed(unsigned k, uint32_t ms)
{
    txflow_t *f = &txflow[k];
    if (!f->to[0].ip || !f->to[1].ip) { off(k); return 0; }
    if (!side_used(SIDE_A)) { f->seen = ms; return 0; }
    if (f->asks && (int32_t)(ms - f->next) < 0) return 0;
    f->next = ms + ARP_MS / 2;
    if (!f->asks) f->answered = 0;
    if (f->asks++ < CHECKS) return ask(f, ~f->asks & 1); /* A first */
    if (f->answered != 2) off(k);
    f->asks = 0; f->seen = ms;
    return 0;
}

void txflow_tick(uint32_t ms)
{
    for (unsigned k = 0; k < TX_FLOWS; k++) {
        txflow_t *f = &txflow[k];
        if (!f->slots || f->group) continue;
        if (ms - f->seen > (f->alive ? ALIVE_MS : FORGET_MS)) { if (missed(k, ms)) return; continue; }
        f->asks = 0;
        if ((int32_t)(ms - f->next) < 0) continue;
        for (unsigned side = 0; side < NET_PORTS; side++) if (f->to[side].ip && !(f->plays >> side & 1) && ask(f, side)) { f->next = ms + ARP_MS; return; }
    }
}

void txflow_arp(uint32_t ip, const uint8_t *mac)
{
    unsigned side = net.port;
    for (unsigned k = 0; k < TX_FLOWS; k++) {
        txflow_t *f = &txflow[k];
        if (!f->slots || f->group || f->to[side].ip != ip || !side_used(side)) continue;
        f->answered |= (uint8_t)(1u << side);
        if (!(f->plays >> side & 1)) begin(k, side, mac);
    }
}

/* ---- multicast flows: made and ended by a controller (arc.c), found by receivers in discovery (mdns.c) */

/* The Ethernet address of the multicast group `ip` follows from it. */
static void group_mac(uint8_t mac[6], uint32_t ip)
{
    mac[0] = 0x01; mac[1] = 0x00; mac[2] = 0x5e; mac[3] = ip >> 8 & 0x7f; mac[4] = (uint8_t)(ip >> 16); mac[5] = (uint8_t)(ip >> 24);
}

/* Sends the multicast flow in place `k` from the addresses that we have now; without one it waits. The group is the same on both networks. */
static void group_on(unsigned k)
{
    txflow_t *f = &txflow[k];
    uint8_t mac[6];
    f->plays = 0;
    play(k);
    if (!side_used(SIDE_A) && !side_used(SIDE_B)) return;
    group_mac(mac, f->ip);
    headers(k, SIDE_A, mac);
    channels(k);
    if (side_used(SIDE_B)) headers(k, SIDE_B, mac);
    f->plays = (uint8_t)(side_used(SIDE_A) | side_used(SIDE_B) << 1);
    play(k);
}

/* Ends the multicast flow in place `k` and takes its record back; whoever watches us reads the flows again. */
static void group_off(unsigned k)
{
    off(k);
    txflow[k].group = 0;
    mdns_group(k, 0);
    info_changed(0x0104);
}

unsigned txflow_group(unsigned id, const uint8_t *ch, unsigned n)
{
    static uint8_t made;                 /* a flow that is made again gets another group: the cure if two units have chosen the same */
    unsigned k = id - 1, gone = 0;
    if (k >= TX_FLOWS || n - 1 >= TX_SLOTS || !channels_right(ch, n)) return BAD_FORMAT;
    if (txflow[k].slots) return NO_ROOM;
    /* A receiver of nothing but these inputs finds them in the group from now on and leaves its own flow (manual of Dante Controller): such
     * flows end here and now, so that the line has room for the new one. */
    for (unsigned j = 0; j < TX_FLOWS; j++) {
        const txflow_t *f = &txflow[j];
        unsigned all = f->slots && !f->group;
        for (unsigned i = 0; all && i < f->slots; i++) {
            unsigned s = 0;
            while (f->input[i] && s < n && ch[2 * s + 1] != f->input[i]) s++;
            all = s < n;
        }
        gone |= all << j;
    }
    if (!fits(n, 16, gone)) return NO_ROOM;
    for (unsigned j = 0; j < TX_FLOWS; j++) if (gone >> j & 1) off(j);
    txflow_t *f = &txflow[k];
    /* 239.255.x.y, as real units: x from our address, never 0 or 255, where others have fixed groups; y differs for every place. */
    fill(f, ch, n, 16);
    f->ip = IPV4(239, 255, 64 | (dev.mac[4] & 127), (uint8_t)((dev.mac[5] + made++) << 3 | k)); f->port = PORT_MEDIA_GROUP;
    f->to[SIDE_B] = f->to[SIDE_A];       /* the same group on both networks */
    f->group = 1;
    group_on(k);
    mdns_group(k, 1);
    info_changed(0x0104);
    return MSG_OK;
}

void txflow_group_end(unsigned id)
{
    for (unsigned k = 0; k < TX_FLOWS; k++) if (txflow[k].group && (!id || id == k + 1)) group_off(k);
}

unsigned txflow_group_of(unsigned ch, unsigned *pos)
{
    for (unsigned k = 0; k < TX_FLOWS; k++)
        for (unsigned i = 0; txflow[k].group && i < txflow[k].slots; i++)
            if (txflow[k].input[i] == ch) { *pos = i + 1; return k + 1; }
    return 0;
}

void txflow_reset(void)
{
    for (unsigned k = 0; k < TX_FLOWS; k++) if (!txflow[k].group) off(k);
    /* From the highest number down, which a controller gives first: each one beside those above it. */
    for (unsigned k = TX_FLOWS; k--; ) {
        if (!txflow[k].group) continue;
        if (fits(txflow[k].slots, 16, (2u << k) - 1)) group_on(k); else group_off(k);
    }
}

/* ---- one of our networks comes or goes while the other one stays */
void txflow_side_a(int moved)
{
    uint8_t mac[6];
    for (unsigned k = 0; k < TX_FLOWS; k++) {
        const txflow_t *f = &txflow[k];
        group_mac(mac, f->ip);
        if (!f->slots) continue;
        if (f->plays & 1 && moved) begin(k, SIDE_A, 0);
        else if (f->group && !(f->plays & 1)) begin(k, SIDE_A, mac);
    }
}

void txflow_side_b(void)
{
    uint8_t mac[6];
    /* All of them stop there before the first header is written: the gateware keeps our address on B once for all flows (tx_head_b.v), and whoever played on would send the new
     * one with the checksum of the old. */
    for (unsigned k = 0; k < TX_FLOWS; k++) if (txflow[k].plays & 2) { txflow[k].plays &= 1; play(k); }
    for (unsigned k = 0; k < TX_FLOWS; k++) {
        txflow_t *f = &txflow[k];
        if (!f->slots) continue;
        group_mac(mac, f->ip);
        f->next = f->seen;               /* the receiver is asked again at once: our address is in the header, and that of the receiver may be another one too */
        if (f->group && side_used(SIDE_B)) begin(k, SIDE_B, mac);
    }
}
