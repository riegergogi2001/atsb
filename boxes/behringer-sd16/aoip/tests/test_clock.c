/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/clock.c and lead.c: several units on one simulated network (clock_world.h). Who leads, for how long two do, and whether everybody has the same time afterwards. With two
 * networks: test_clock_two.c. */
#include "clock_world.h"

/* The rate of a unit changes, as main.c does it. */
static void change_rate(int i, unsigned hz)
{
    unit_t *u = &unit[i];
    enter(u); clock_rate(rate_find(hz), (uint32_t)(int64_t)u->local, ms_of(u)); leave();
}

/* One of ours leads, others follow it; it goes and another one takes over. */
static void one_then_the_next(void)
{
    begin("one of our boxes leads, two follow, the leader goes");
    power(0, 40, 0, 9);
    run(2.8, 0); need(!leads(0) && !unit[0].syncs, "listens first, s", 2.8);
    run(1, 0); need(leads(0) && unit[0].clk.locked && !unit[0].clk.trim, "then leads", no_leader);
    power(1, -50, 0, 5); power(2, 10, 0, 7);
    run(60, 0); need(follows(1, 0) && follows(2, 0) && unit[1].clk.locked && unit[2].clk.locked, "the others are locked, although their address is lower", now);
    apart = 0; run(240, 1);
    need(apart < 10 && two_leaders == 0, "all three within, us", apart);
    need(fabs(unit[0].syncs / (now - 4.8) - 4) < .02, "Syncs a second", unit[0].syncs / (now - 4.8));
    need(unit[0].answers > 550, "requests answered", unit[0].answers);
    double muted[2] = { unit[1].muted, unit[2].muted };
    unit[0].on = 0; no_leader = 0;
    run(20, 1);
    need((leads(1) && follows(2, 1)) || (leads(2) && follows(1, 2)), "without a leader, s", no_leader);
    need(two_leaders < .3, "two leaders at once, s", two_leaders);
    need(unit[1].muted == muted[0] && unit[2].muted == muted[1], "nobody mutes for it, us apart at worst", apart);
    run(60, 0); apart = 0; run(120, 1); need(apart < 10, "and then, us", apart);
    power(0, 40, 0, 9);
    run(80, 0); need(follows(0, 1) || follows(0, 2), "the first one comes back and follows", unit[0].clk.locked);
}

static void together(void)
{
    begin("three of our boxes start at the same moment");
    power(0, 0, 0, 9); power(1, 30, 0, 3); power(2, -30, 0, 6);
    run(5, 0);
    need(leads(1) && follows(0, 1) && follows(2, 1), "the lowest address leads", 1);
    need(two_leaders < .3, "two leaders at once, s", two_leaders);
    run(60, 0); apart = 0; run(60, 1); need(unit[0].clk.locked && unit[2].clk.locked && apart < 10, "within, us", apart);
    begin("two halves of a network come together");
    power(0, 0, 0, 9); power(1, 30, 0, 3); unit[1].side = 1;
    run(30, 0); need(leads(0) && leads(1), "each leads its half", 2);
    unit[1].side = 0; two_leaders = 0;
    run(3, 0); need(leads(1) && follows(0, 1), "two leaders for, s", two_leaders);
    need(!unit[0].clk.locked, "muted, for the time is another one", unit[0].muted);
    run(60, 0); apart = 0; run(60, 1); need(unit[0].clk.locked && apart < 10, "within, us", apart);
}

/* A real unit has the highest address here: its stratum alone must win. */
static void real_units(void)
{
    begin("a real unit comes while we lead");
    power(0, 25, 0, 1);
    run(30, 0); need(leads(0), "we lead", 1);
    power(3, -20, 1, 200);
    run(4, 0); need(follows(0, 3), "we give way, two leaders for, s", two_leaders);
    run(56, 0); need(unit[0].clk.locked && !leads(0), "locked to it", unit[0].muted);
    apart = 0; run(120, 1); need(apart < 10, "within, us", apart);
    double muted = unit[0].muted;
    for (int i = 0; i < 3; i++) {        /* it goes and comes back with the time that it had: the cable was out */
        two_leaders = 0; unit[3].side = 1;
        run(20, 0); need(leads(0) && unit[0].muted == muted, "its cable is out: we lead, not muted", now);
        two_leaders = 0; unit[3].side = 0;
        run(20, 0); need(follows(0, 3) && two_leaders < .3, "back: we give way within, s", two_leaders);
    }
    run(60, 0); apart = 0; run(60, 1); need(unit[0].clk.locked && apart < 10, "within, us", apart);
    need(unit[0].muted == muted, "20 s alone cost no lock, muted for, s", unit[0].muted - muted);
}

/* Our own cable is out for a while. A follower finds its leader with the time and the speed that it kept; a leader goes on with its
 * own time, which a unit that cannot lead (a computer) still has. Once the clock was started again each time: half a minute of
 * silence, and another time for whoever followed us. */
static void own_cable(void)
{
    begin("our own cable is out");
    power(3, -20, 1, 200); power(0, 25, 0, 1);
    run(60, 0); need(follows(0, 3) && unit[0].clk.locked, "we follow a real unit", unit[0].muted);
    for (int away_s = 3; away_s <= 300; away_s *= 10) {
        uint8_t steps = unit[0].clk.steps;
        two_leaders = 0;
        cable(0, 1); need(!unit[0].clk.locked, "cable out: not locked at once, for s", away_s);
        run(away_s, 0); cable(0, 0);
        double muted = unit[0].muted;
        run(12, 0);
        need(follows(0, 3) && unit[0].clk.locked && unit[0].muted - muted < 8, "back: locked again after, s", unit[0].muted - muted);
        need(unit[0].clk.steps == steps && two_leaders == 0, "with the time that it had, and never a leader", two_leaders);
        apart = 0; run(30, 1); need(apart < 10, "within, us", apart);
    }
    cable(0, 1); run(660, 0); cable(0, 0);
    run(60, 0); need(follows(0, 3) && unit[0].clk.locked, "after 11 minutes it starts again, and is locked a minute later", unit[0].muted);

    begin("our own cable is out while we lead");
    power(0, 25, 0, 1);
    run(30, 0); need(leads(0) && unit[0].clk.locked, "we lead", unit[0].clk.sec);
    for (int away_s = 5; away_s <= 500; away_s *= 10) {
        uint32_t sec = unit[0].clk.sec, off = unit[0].clk.off;
        unsigned syncs = unit[0].syncs;
        cable(0, 1); run(away_s, 0); need(leads(0) && unit[0].syncs == syncs, "cable out: we lead on, alone and silent, for s", away_s);
        cable(0, 0); run(1, 0);
        need(leads(0) && unit[0].clk.locked && unit[0].syncs - syncs >= 3, "back: Syncs again within a second", unit[0].syncs - syncs);
        need(unit[0].clk.off == off && unit[0].clk.sec - sec - (uint32_t)away_s <= 2, "and our time has gone on, s", unit[0].clk.sec - sec);
    }
    power(1, -40, 0, 5);
    run(60, 0); need(follows(1, 0) && unit[1].clk.locked, "another one of ours follows us", unit[1].muted);
    double muted = unit[1].muted;
    uint8_t steps = unit[1].clk.steps;
    cable(0, 1); run(2, 0); cable(0, 0); two_leaders = 0;
    run(20, 0);
    need(unit[1].muted == muted && unit[1].clk.steps == steps && two_leaders < .3, "2 s without us cost it nothing; two leaders for, s", two_leaders);
    need(leads(0) + leads(1) == 1 && unit[0].clk.locked && unit[1].clk.locked, "one of the two leads, both are locked", unit[0].muted);
    cable(0, 1); run(660, 0); cable(0, 0);
    run(4, 0); need(leads(1) && !leads(0), "after 11 minutes we start again and listen first", unit[0].clk.sec);
    run(60, 0); need(follows(0, 1) && unit[0].clk.locked, "and follow the one that leads now", unit[0].muted);
}

/* The sample rate changes: the time goes on. One after the other, so that units with different rates share a time meanwhile. */
static void rates_change(void)
{
    static const unsigned hz[] = { 96000, 44100, 88200, 48000 };
    begin("the sample rate changes, of the leader and of a follower");
    power(0, 25, 0, 1);
    run(6, 0);
    power(1, -40, 0, 5);
    run(60, 0); need(leads(0) && follows(1, 0) && unit[1].clk.locked, "one leads, one follows", unit[1].muted);
    for (int k = 0; k < 4; k++) {
        double muted = unit[1].muted, own = unit[0].muted, before = time_of(&unit[0]);
        uint8_t steps = unit[1].clk.steps, old = unit[0].clk.steps;
        change_rate(0, hz[k]);
        need(fabs(time_of(&unit[0]) - before) * hz[k] <= 2.2, "leader: its time moves, samples", (time_of(&unit[0]) - before) * hz[k]);
        need(unit[0].clk.locked && unit[0].clk.steps != old && unit[0].clk.sec_pos == unit[0].clk.sec * hz[k], "it stays locked, and says that the count is another one", hz[k]);
        apart = 0; run(20, 1);
        need(unit[0].muted == own && unit[1].muted == muted && unit[1].clk.steps == steps && apart < 60, "its follower goes on as if nothing was, us apart", apart);
        before = time_of(&unit[1]);
        int32_t trim = unit[1].clk.trim;
        double share = trim / (double)unit[1].dev.rate->hz;
        change_rate(1, hz[k]);
        need(fabs(time_of(&unit[1]) - before) * hz[k] <= 2.2 && !unit[1].clk.locked, "follower: its time moves, samples; not locked at once", (time_of(&unit[1]) - before) * hz[k]);
        need(fabs(unit[1].clk.trim / (double)hz[k] - share) * 1e6 / 16384 < 1, "the speed found is kept, within ppm", fabs(unit[1].clk.trim / (double)hz[k] - share) * 1e6 / 16384);
        run(20, 0);
        need(follows(1, 0) && unit[1].clk.locked && unit[1].muted - muted < 16, "locked again after, s", unit[1].muted - muted);
        apart = 0; run(30, 1); need(apart < 10, "within, us", apart);
        double silent = unit[1].muted; unsigned syncs = unit[0].syncs;
        run(1, 0); need(unit[1].muted == silent && unit[0].syncs - syncs >= 3, "and Syncs go on", unit[0].syncs - syncs);
    }
    /* What came or left before the change counts for nothing: at the new rate its position is another time. */
    unit_t *u = &unit[1];
    enter(u);
    uint32_t st = (uint32_t)(int64_t)u->local, ms = ms_of(u);
    ptp1_msg_t m = { 0 };
    udp_in_t in = { .data = frame, .len = 124 };
    follow.has_sync = follow.has_req = 1;
    clock_rate(rate_find(96000), st, ms);
    need(!follow.has_sync && !follow.has_req && !follow.a.n && !follow.b.n, "a Sync and a request that wait for their partner are forgotten", 0);
    uint8_t his[8] = { [7] = 1 };
    memcpy(his, unit[0].dev.mac, 6);
    ptp1_write(frame, PTP1_SYNC, his, 77, clk.sec, 0, &m);
    follow.sync_seq = 0; in.pos = ((uint64_t)st << 16) + 65535; clock_packet(&in, ms + 5);
    int dropped = follow.sync_seq != 77;
    in.pos = (uint64_t)(st + 1) << 16; clock_packet(&in, ms + 5);
    need(dropped && follow.sync_seq == 77, "a Sync from before is dropped, one from after is taken", 1);
    /* Without any clock yet there is nothing to keep, and the counter may stand anywhere. */
    clock_reset(); clk.sec = 0; clock_rate(rate_find(44100), 0xf0000000u, ms);
    need(clk.role == CLOCK_SEARCH && dev.rate->hz == 44100 && !clk.locked, "a change before anybody led", 0);
}

/* A controller makes one of ours the preferred leader. */
static void preferred(void)
{
    begin("one of our boxes that follows a real unit is made the preferred leader");
    power(3, -20, 1, 200); power(0, 25, 0, 9); power(1, 5, 0, 5);
    run(60, 0); need(follows(0, 3) && follows(1, 3) && unit[0].clk.locked && unit[1].clk.locked, "both follow the real unit", unit[0].muted);
    double muted[2] = { unit[0].muted, unit[1].muted };
    unit[0].dev.preferred = 1; two_leaders = 0;
    apart = 0; run(20, 1);
    need(leads(0) && follows(1, 0) && follows(3, 0), "it leads, the others follow; two leaders for, s", two_leaders);
    need(two_leaders < .3 && unit[0].muted == muted[0] && unit[1].muted == muted[1] && apart < 167, "nobody mutes for it, us apart at worst", apart);
    run(60, 0); apart = 0; run(60, 1); need(apart < 10, "within, us", apart);
    begin("a preferred box starts beside a leader: it locks first, then leads");
    power(1, 5, 0, 5); run(30, 0);
    power(0, 25, 0, 9); unit[0].dev.preferred = 1;
    run(12, 0); need(leads(1) && follows(0, 1) && !unit[0].clk.locked, "not locked: it does not lead", unit[0].muted);
    double silent = unit[0].muted;
    run(60, 0); need(leads(0) && follows(1, 0) && unit[0].muted < 40, "locked: it leads", unit[0].muted);
    /* A box of ours that had only led has no speed of a leader to go on with, so it searches for one: as whenever such a box gives way. */
    need(unit[1].clk.locked && unit[1].muted < 40 && unit[0].muted >= silent, "the other, which had never followed, is locked again after, s", unit[1].muted);
}

int main(int argc, char **argv)
{
    world_start(argc, argv);
    one_then_the_next(); together(); real_units(); own_cable(); rates_change(); preferred();
    printf("clock at %u Hz: %s\n", start_rate->hz, failed ? "FAILED" : "one leader, whoever comes and goes, and the time goes on through a change of the rate");
    return failed;
}
