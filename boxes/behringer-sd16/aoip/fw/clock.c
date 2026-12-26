/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Network clock: who leads, and the results of the follower or of our own time. See clock.h.
 *
 * We lead when no Sync has come for SILENCE_MS, and give way to the first Sync of a better clock: preferred, then stratum, then address,
 * lowest first (ptp1.h). Our stratum is the worst that may lead, so every real unit wins, and among several of these boxes the address
 * decides. A worse leader is not driven out as long as we follow it: a change of leader is worth nothing, and another time mutes.
 *
 * The time goes on when the role changes. A follower that takes over keeps the time and the speed that it had found, so the others,
 * and its own outputs, notice nothing: SILENCE_MS is shorter than the 3 s after which follow.c gives up. And a leader that gives way
 * is a follower whose leader has changed. A unit that is preferred (dev.preferred) does drive a worse leader out, but only once it is
 * locked to it: then the change is of the same kind. The time also goes on while the link or the address is away (clock_net()).
 *
 * Two networks (docs/redundancy.md, section 5): the election is held on each of them, and what is said on both is noted, but there is one time. It comes from the leader on `src`,
 * and goes over to that of the other side without a mute when its own falls silent and the other gives the same time. A network without a leader is led by us with that time, for
 * whoever has no other: if we have it from a leader on the other side, our Syncs name that one and count one step more. So every Sync says whose time it is and how far it has come,
 * and nobody ends up following himself: in_circle(). */
#include "clock.h"
#include "device.h"
#include "follow.h"
#include "lead.h"
#include "side.h"
#include "util.h"

#define AWAY_MS 600000                   /* without any network for longer, nobody has our time any more. Far below the 6 hours after
                                            which the sample counter has gone half round at 96 kHz (12 at 48) and the seconds cannot be made up */
#ifndef SILENCE_MS                       /* shorter in the simulation of the whole system (sim/system.mk.txt), and what follows from it */
#define SILENCE_MS 2900                  /* 11 Syncs. Also the time to listen after a start */
#endif
#ifndef GONE_MS
#define GONE_MS  (SILENCE_MS * 8 / 29)   /* 800 ms, 3 Syncs: a leader is silent, if the other network has one with the same time */
#endif
#define START_MS (SILENCE_MS * 15 / 29)  /* 1.5 s: after a start a leader on B is good enough */
#define ROUND_MS 10000                   /* a time that comes back by way of others is believed no sooner after its leader was lost */

clock_now_t clk;
static follow_t follow;
static uint32_t away;                    /* when the last network went, ms */
static uint32_t since, since_ms;         /* sample counter and time of the last change of the rate */
static uint32_t steps;                   /* follow.steps when last looked at */

enum { UNKNOWN, SAME, OTHER };           /* the time of a leader against ours */
static struct side {
    uint64_t at;                         /* local position of the last Sync of the leader noted here */
    ptp1_order_t best;                   /* what that Sync said, */
    uint16_t seq;                        /* and its number, for its Follow_Up */
    uint8_t  time;                       /* what came out of it */
    uint8_t  there;                      /* one is noted since the network is used */
    uint8_t  up, begun;                  /* the network is used; clock_tick() has run since then */
    uint8_t  leads;                      /* we lead here */
    uint32_t heard;                      /* last Sync of the leader noted, */
    uint32_t good, any;                  /* of anybody whom we believe, of anybody; or when the network came, ms */
} side[NET_PORTS];
static unsigned src;                     /* the network whose leader we follow, or would */
static ptp1_order_t lost;                /* the last leader that fell silent, */
static uint32_t lost_ms;                 /* and when */
static uint8_t went;                     /* whose departure is to be told: 1 + network of a Sync, 0 a Delay_Req */

void clock_reset(void)
{
    follow_reset(&follow);
    steps = 0;
    for (unsigned i = 0; i < NET_PORTS; i++) side[i].begun = side[i].there = side[i].leads = 0;
    clk.role = CLOCK_SEARCH; clk.locked = 0; clk.trim = clk.err = clk.delay = 0;
    clk.steps++;
    memset(clk.leader, 0, 8);
}

/* The results of the follower are ours. */
static void take(void)
{
    if (follow.has_src) { clk.role = CLOCK_FOLLOWER; memcpy(clk.leader, follow.source, 8); }
    clk.locked = follow.locked; clk.trim = follow.trim;
    clk.off = follow.off; clk.sec = follow.sec; clk.sec_pos = follow.sec_pos;
    clk.err = follow.err; clk.delay = follow.delay;
    if (follow.steps != steps) { steps = follow.steps; clk.steps++; }
}

void clock_net(unsigned i, int up, uint32_t ms)
{
    struct side *const s = &side[i];
    int alone = !side[i ^ 1].up;
    s->up = up != 0; s->leads = 0;
    if (up) {
        s->begun = s->there = 0;         /* a follower listens for its leader again before it leads */
        if (!alone) return;
        if (ms - away > AWAY_MS) clock_reset();
        s->leads = clk.role == CLOCK_LEADER;     /* whoever followed us waits for it. With another network we listen first */
        if (src != i) { s->best = side[src].best; s->heard = side[src].heard; src = i; }
        return;
    }
    clk.other = 0;
    if (!alone) return;
    away = ms;
    if (clk.role != CLOCK_LEADER) { follow_alone(&follow); take(); }   /* a leader goes on leading, alone */
}

void clock_rate(const rate_t *to, uint32_t st, uint32_t ms)
{
    const rate_t *from = dev.rate;
    uint32_t sec, ns;
    since = st; since_ms = ms;
    side[0].time = side[1].time = UNKNOWN;       /* positions noted before belong to the old rate */
    side[0].seq = side[1].seq = 0;
    if (clk.role == CLOCK_SEARCH || !clk.sec) { dev.rate = to; clock_reset(); return; }  /* no time found yet: nothing to keep */
    lead_time((uint64_t)st << 16, &sec, &ns);
    dev.rate = to;
    clk.sec = sec; clk.sec_pos = sec * to->hz;
    clk.off = clk.sec_pos + (uint32_t)((rate_pos(ns) + 32768) >> 16) - st;
    clk.steps++;
    follow_rate(&follow, from, ms);
    follow.off = clk.off; follow.sec = clk.sec; follow.sec_pos = clk.sec_pos;
    if (clk.role == CLOCK_LEADER) clk.trim = follow.trim; else take();
}

/* ---- whose time is the better one */
void clock_us(uint8_t us[8]) { memcpy(us, dev.mac, 6); us[6] = 0; us[7] = (uint8_t)(net.port + 1); }

const ptp1_order_t *clock_followed(void) { return clk.role == CLOCK_LEADER ? 0 : &side[src].best; }

/* How good our own clock is. */
static void our_rank(uint8_t *r) { r[0] = !dev.preferred; r[1] = PTP1_STRATUM; memcpy(r + 2, dev.mac, 6); }

/* What our Syncs say on the network in `net`, or would. */
static void our_order(ptp1_order_t *o)
{
    *o = side[src].best;
    if (!++o->steps[1]) o->steps[0]++;
    if (clk.role == CLOCK_LEADER) { our_rank(o->rank); o->steps[0] = o->steps[1] = 0; }
    clock_us(o->source);
}

static int lower(const ptp1_order_t *a, const ptp1_order_t *b) { return memcmp(a, b, sizeof *a) < 0; }

/* `o` gives the time of the leader of `than`, but from further away. */
static int more_steps(const ptp1_order_t *o, const ptp1_order_t *than) { return !memcmp(o, than, 8) && memcmp(o->steps, than->steps, 2) > 0; }

/* The time that `o` gives may have been ours before, passed on by others: a leader that has gone would live on in a circle. */
static int in_circle(const ptp1_order_t *o, uint32_t ms)
{
    return (clk.role == CLOCK_FOLLOWER && more_steps(o, &side[src].best)) || (ms - lost_ms < ROUND_MS && more_steps(o, &lost));
}

static int we_are_better(const struct side *s)
{
    ptp1_order_t ours;
    our_order(&ours);
    return lower(&ours, &s->best);
}

static int alive(const struct side *s, uint32_t ms) { return s->up && s->there && ms - s->heard < GONE_MS; }

/* ---- where we lead */
static void lead_begin(unsigned i, uint32_t ms) { side[i].leads = 1; net_use(i); lead_start(ms); net_use(SIDE_A); }

/* Networks that have nobody better, as long as we have a time to give. Somebody worse there is left alone, for its followers would mute; but if it has our time already nobody
 * notices, and a preferred unit does not ask. */
static void lead_where(uint32_t ms)
{
    unsigned other = 0;
    for (unsigned i = 0; i < NET_PORTS; i++) {
        struct side *const s = &side[i];
        int follows = clk.role != CLOCK_LEADER && i == src, there = alive(s, ms);
        if (!s->up || !clk.locked || follows) s->leads = 0;
        else if (!s->leads && (ms - s->any >= SILENCE_MS || (there && we_are_better(s) && (s->time == SAME || (dev.preferred && clk.role == CLOCK_LEADER))))) lead_begin(i, ms);
        if (clk.locked && !s->leads && !follows && there && s->time == OTHER) other |= 1u << i;
    }
    clk.other = (uint8_t)other;
}

static void lose(uint32_t ms) { if (clk.role == CLOCK_FOLLOWER) { lost = side[src].best; lost_ms = ms; } }

static void take_over(uint32_t ms, uint32_t st)
{
    lose(ms);
    if (!clk.locked) {                   /* no time of a leader worth keeping: ours begins, at second 1 */
        clock_reset();
        clk.sec = 1; clk.sec_pos = dev.rate->hz; clk.off = dev.rate->hz - st;
        side[0].begun = side[1].begun = 1;
    }
    follow.off = clk.off;                /* what others say is measured against it: follow_same() */
    clk.trim = follow.trim = follow.integ >> 10;         /* the speed found, without what corrected the position; 0 after a start */
    clk.err = clk.delay = follow.moved = 0;
    clk.role = CLOCK_LEADER; clk.locked = 1;
    memcpy(clk.leader, dev.mac, 6); clk.leader[6] = 0; clk.leader[7] = 1;
    lead_where(ms);
}

/* ---- whom we follow */

/* Goes over to the leader of the other network if there is a reason to: ours is silent, or that one has the better clock, and nobody will hear the change; or ours is silent for so
 * long that another time is better than none. B is asked for another time only when A is out: a guess about B must not change the time of A. */
static void choose(uint32_t ms)
{
    const struct side *a = &side[src], *b = &side[src ^ 1];
    unsigned to_a = src != SIDE_A;
    if (!alive(b, ms) || in_circle(&b->best, ms)) return;
    if (clk.role == CLOCK_SEARCH) { if (!to_a && a->up && ms - a->good < START_MS) return; }
    else if (b->time == SAME) { if (ms - a->heard < GONE_MS && memcmp(&b->best, &a->best, 8) >= 0) return; }
    else if (ms - a->heard < SILENCE_MS || (!to_a && a->up)) return;
    lose(ms);
    src ^= 1;
    follow_other(&follow, ms);
}

/* A message of a leader on a network that we do not follow is only noted: who it is, and whether its time is ours. */
static void note(struct side *s, const ptp1_msg_t *m, uint64_t at, uint32_t ms)
{
    int same = !memcmp(m->source, s->best.source, 8);
    if (m->kind == PTP1_SYNC) {
        if (s->there && !same && ms - s->heard < GONE_MS && !lower(&m->order, &s->best)) return;
        if (!same) s->time = UNKNOWN;
        s->best = m->order; s->heard = ms; s->there = 1;
        s->seq = (uint16_t)m->seq; s->at = at;
        if (m->two_step) return;
    } else if (m->kind != PTP1_FOLLOW_UP || !same || m->seq != s->seq) return;
    s->time = follow_same(&follow, m, s->at) ? SAME : OTHER;
}

ONE_COPY int clock_packet(const udp_in_t *in, uint32_t ms)
{
    ptp1_msg_t m;
    ptp1_order_t ours;
    struct side *const s = &side[net.port];
    /* It waited in the queue while the rate changed: its position was counted at the old one. */
    if (ms - since_ms < 1000 && (int32_t)((uint32_t)(in->pos >> 16) - since) <= 0) return 0;
    our_order(&ours);
    ptp1_parse(in->data, in->len, ours.source, &m);
    if (m.kind == PTP1_DELAY_REQ) return s->leads ? lead_answer(&m, in->pos) : 0;
    if (m.kind == PTP1_SYNC) {
        if (!memcmp(m.rank + 2, dev.mac, 6)) return 0;           /* our own time, passed on by another box */
        s->any = ms;
        if (s->leads) {
            if (!lower(&m.order, &ours)) return 0;
            s->leads = 0;
        }
        if (in_circle(&m.order, ms)) return 0;
        s->good = ms;
    }
    int better = m.kind == PTP1_SYNC && lower(&m.order, &ours);
    /* As leader we give way to a better one on A, whatever its time. On B only if that has our time, or if there is no A. */
    if (clk.role == CLOCK_LEADER && better && (net.port == SIDE_A || !side[SIDE_A].up || (s->time == SAME && follow.has_src))) {
        src = net.port;
        follow.off = clk.off; follow.sec = clk.sec; follow.sec_pos = clk.sec_pos;
    } else if (clk.role == CLOCK_LEADER || net.port != src) { note(s, &m, in->pos, ms); return 0; }
    follow_msg(&follow, &m, in->pos, ms);
    take();
    if (m.kind != PTP1_SYNC || memcmp(m.source, clk.leader, 8)) return 0;
    if (memcmp(m.source, s->best.source, 8)) lose(ms);
    note(s, &m, in->pos, ms);
    /* We are to lead: at once when we have its time, so that nobody hears the change. */
    our_rank(ours.rank);
    if (dev.preferred && clk.locked && memcmp(m.rank, ours.rank, 8) > 0) take_over(ms, 0);
    return 0;
}

int clock_tick(uint32_t ms, uint32_t st)
{
    for (struct side *s = side; s < side + NET_PORTS; s++) if (s->up && !s->begun) { s->begun = 1; s->good = s->any = ms; }
    if (clk.role != CLOCK_LEADER) {
        if (clk.role == CLOCK_SEARCH && !side[src].up) src ^= 1;
        choose(ms);
        /* Somebody else can be heard for a moment after our leader and fall silent too, while a network finds its new one: then the lock would end before anybody has been silent for
         * long enough. Version 0.2.0 muted there. */
        if (ms - side[src].good >= SILENCE_MS || (clk.locked && ms - follow.heard >= FOLLOW_LOST_MS)) take_over(ms, st);
        else {
            int ask = follow_tick(&follow, ms);
            take();
            if (ask && side[src].up) {
                uint8_t us[8];
                net_use(src);
                clock_us(us);
                udp_group(GROUP_PTP, PORT_PTP_EVENT, PORT_PTP_EVENT, ptp1_write(udp_data(), PTP1_DELAY_REQ, us, follow.req_seq, 0, 0, 0));
                net_use(SIDE_A);
                went = 0;
                return 2;
            }
        }
    }
    if (clk.role == CLOCK_LEADER) while ((int32_t)(st + clk.off - clk.sec_pos) >= (int32_t)dev.rate->hz) { clk.sec++; clk.sec_pos += dev.rate->hz; }
    lead_where(ms);
    for (unsigned i = 0; i < NET_PORTS; i++) if (side[i].leads) {
        net_use(i);
        int sent = lead_tick(ms, st);
        net_use(SIDE_A);
        if (sent) { went = (uint8_t)(1 + i); return sent; }
    }
    return 0;
}

void clock_departed(uint64_t pos, uint32_t ms)
{
    (void)ms;
    if (!went) { follow_sent(&follow, pos); return; }
    net_use(went - 1u);
    lead_departed(pos);
    net_use(SIDE_A);
}

unsigned clock_state(unsigned i)
{
    return side[i].leads ? 6 : clk.role == CLOCK_SEARCH ? 4 : clk.role == CLOCK_FOLLOWER && src == i ? 9 : 7;
}
