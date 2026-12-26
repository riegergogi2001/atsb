/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The outputs: what each is subscribed to, and the pace at which its sender is searched. See rx.h.
 *
 * An output without a flow asks for the record of its channel, after 0, 1, 2, 4, 8 and then every 16 s; an answer to anybody else's
 * question will do too. If the channel is in a multicast bundle, the record of that is asked for next, else a flow is requested
 * (rx_flow.c). Whatever goes wrong afterwards leads back here through rx_again(). */
#include "rx_parts.h"
#include "side.h"
#include "util.h"

#define SEARCH_MS 1000                   /* first pause of the search, doubled four times */

rx_out_t rx_out[RX_CHANNELS];
uint8_t rx_changes;

static uint32_t now;                     /* time of the last call, for rx_reset() */

static uint32_t pause(unsigned tries) { return SEARCH_MS << (tries < 4 ? tries : 4); }

void rx_again(rx_out_t *o, unsigned why, uint32_t ms)
{
    if (o->state == RX_RUN) { o->tries = 0; why = 0; }
    o->state = why ? RX_REFUSED : RX_SEARCH;
    o->why = (uint8_t)why;
    o->bundle[0] = 0;
    o->next = why ? ms + pause(o->tries) : ms;
    rx_changes++;
}

void rx_runs(rx_out_t *o)
{
    o->state = RX_RUN;
    o->why = 0;
    o->tries = 0;
    rx_changes++;
}

void rx_set(unsigned out, const char *channel, const char *unit, uint32_t ms)
{
    rx_out_t *o = &rx_out[out];
    unsigned n = (unsigned)strlen(channel) + 1, k = (unsigned)strlen(unit) + 1;
    int flows = o->state == RX_ASK || o->state == RX_RUN;
    if (flows && !memcmp(o->channel, channel, n) && !memcmp(o->unit, unit, k)) return;
    if (flows) rx_leave(o, ms);
    memset(o, 0, sizeof *o);
    o->place = (uint8_t)out;
    if (n > 1) {
        memcpy(o->channel, channel, n); memcpy(o->unit, unit, k);
        rx_again(o, 0, ms);
    } else rx_changes++;
}

/* The record that output `o` waits for has come: of its channel, or of the multicast bundle with it. */
static void found(rx_out_t *o, const udp_in_t *in, const rx_rec_t *r, int bundle, uint32_t ms)
{
    uint32_t slots = r->v[REC_NCHAN], samples = r->v[REC_FPP], latency = rate_samples(r->v[REC_LATENCY]), usual = 16u << dev.rate->dbl, id = r->v[REC_ID];
    int bad = r->v[REC_RATE] != dev.rate->hz || !r->bits24 || !slots || !id || samples > 64;
    rx_flow_t want;
    memset(&want, 0, sizeof want);
    want.sides = net.port ? 2 : 1;
    if (bundle) {
        id = o->pos;
        if (bad || slots > RX_SLOTS || id > slots || r->v[REC_PORT0] != PORT_MEDIA_GROUP || (r->v[REC_GROUP] & 0xffff) != IPV4(239, 255, 0, 0)) {
            o->single = 1; o->bundle[0] = 0;
            o->next = ms + SEARCH_MS;              /* nobody repeats a record within a second */
            return;
        }
        /* On B a stranger may use the same group, so it is listened to only for a sender that has two networks. Then always on both, whatever is plugged in now: the sender is not
         * asked, so a cable that comes later brings its copy by itself. */
        want.group = want.group_b = r->v[REC_GROUP];
        if (o->nred && r->v[REC_GROUP_B]) want.group_b = r->v[REC_GROUP_B];
        if ((want.group_b & 0xfeff) != IPV4(239, 254, 0, 0)) { o->nred = 0; want.group_b = want.group; }
        if (o->nred) want.sides = 3;
    } else {
        o->nred = r->v[REC_NRED] != 0;
        if (bad) { rx_again(o, WHY_FORMAT, ms); return; }
        if (r->pos && !o->single) {
            memcpy(o->bundle, r->bundle, sizeof r->bundle);
            o->pos = r->pos; o->asked = 0; o->next = ms;
            return;
        }
        /* The first number of fpp= is the smallest packet that the sender makes by one source, the largest by another: every
         * second attempt keeps to it exactly, the others prefer ours: 16, and 32 above 48 kHz, which is the same time. No attempt yet: the
         * answer to another output's question has come first, which counts as the first one. */
        if (samples < usual && (!samples || !o->tries || o->tries & 1)) samples = usual;
        if (slots > RX_ASK_SLOTS) slots = RX_ASK_SLOTS;
        want.port = r->port;
        if (o->nred && !o->plain && side_address_b()) want.sides |= 2;
    }
    /* A packet of n samples leaves n samples after its first one, and needs some time on its way: 0.5 ms. Of what the sender wants no more than this: the outputs remember 255 samples, and
     * a computer dates its packets ahead of the clock, so that the ends of them find no place. Up to 48 kHz 18 samples were seen, 31 have room. Above, one computer was up to 2.31 ms late under
     * load and later 0.4 ms early, 261 samples at 96 kHz in all, more than there are. Early goes first: it lasts, with a hole in packet after packet, while a late packet is one hole. So 39 samples
     * ahead, 0.41 ms at 96 kHz, and 2.25 ms for late ones; at 88.2 kHz 0.44 and 2.45 ms, which has room for both. */
    unsigned most = dev.rate->dbl ? 216 : 224;
    if (latency < samples + (24u << dev.rate->dbl)) latency = samples + (24u << dev.rate->dbl);
    want.latency = (uint8_t)(latency < most ? latency : most);
    want.ip = in->ip; want.slots = slots; want.samples = (uint8_t)samples;
    memcpy(want.mac, in->mac, 6);
    if (!rx_join(o, &want, id, ms)) rx_again(o, WHY_NO_RX, ms);
}

void rx_mdns(const udp_in_t *in, uint32_t ms)
{
    rx_rec_t r;
    if (net.port && side_used(SIDE_A)) return;           /* B is searched only while there is no A */
    const char *none = 0;                /* a unit of which the response has nothing */
    for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) {
        int bundle = o->bundle[0] != 0, there;
        if (o->state != RX_SEARCH || (none && !memcmp(none, o->unit, strlen(none) + 1))) continue;
        there = rx_read(in, bundle ? o->bundle : o->channel, o->unit, bundle, &r);
        if (there == RX_THERE) found(o, in, &r, bundle, ms);
        else if (there == RX_NOT_THERE) none = o->unit;
    }
}

int rx_tick(uint32_t ms)
{
    static uint8_t turn;
    now = ms;
    if (rx_flow_tick(ms)) return 1;
    unsigned side = !side_used(SIDE_A);
    if (side_state(SIDE_A) == SIDE_LOOKS) return 0;      /* it will have an address in a moment, and what is asked for over B alone stays there */
    /* The next output that has something to ask. While the unit announces itself its turns are rare, and channels patched together are to be
     * found together: one look at one output a turn took too long for twelve. */
    for (unsigned tried = 0; tried < RX_CHANNELS; tried++) {
        rx_out_t *o = &rx_out[turn = (uint8_t)(turn + 1 < RX_CHANNELS ? turn + 1 : 0)];
        if ((o->state != RX_SEARCH && o->state != RX_REFUSED) || (int32_t)(ms - o->next) < 0) continue;
        if (o->bundle[0] && !o->asked) {
            o->asked = 1;
            o->next = ms + SEARCH_MS;
            net_use(side); rx_ask(o->bundle, o->unit, 1); net_use(SIDE_A);
            return 1;
        }
        o->bundle[0] = 0;                         /* no answer: the channel may have left the bundle */
        o->state = RX_SEARCH;
        o->next = ms + pause(o->tries);
        if (o->tries < 255) o->tries++;
        net_use(side); rx_ask(o->channel, o->unit, 0); net_use(SIDE_A);
        return 1;
    }
    return 0;
}

void rx_clear(uint32_t ms) { for (unsigned i = 0; i < RX_CHANNELS; i++) rx_set(i, "", "", ms); }

ONE_COPY void rx_reset(void)
{
    rx_flow_reset(now);
    for (rx_out_t *o = rx_out; o < rx_out + RX_CHANNELS; o++) if (o->state) { o->tries = o->plain = 0; rx_again(o, 0, now); }
}
