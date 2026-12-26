/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/clock.c and lead.c with two networks (clock_world.h): cables that go and come back, leaders on one of them, time passed on from one to the other. The lock is never
 * lost by a single cable, one unit leads each network, and nobody ends up following himself. */
#include "clock_world.h"

/* A unit with a cable in both networks. B is used from the start: how long the unit waits for that is the matter of side.c. */
static void both(int i, double ppm, int real, unsigned last)
{
    power(i, ppm, real, last);
    unit[i].two = 1;
    enter(&unit[i]); clock_net(SIDE_B, 1, ms_of(&unit[i])); leave();
}

static void cable_b(int i, int out)
{
    unit[i].out_b = out;
    enter(&unit[i]); clock_net(SIDE_B, !out, ms_of(&unit[i])); leave();
}

static void pull(int i, unsigned port, int out) { if (port) cable_b(i, out); else cable(i, out); }

static int leads_on(int i, unsigned port) { return unit[i].sides[port].leads; }
static double muted_all(void) { double all = 0; for (int i = 0; i < UNITS; i++) all += unit[i].muted; return all; }
/* Whose time a unit has: last byte of the address of the clock that leads. */
static unsigned time_from(int i) { return unit[i].clk.role == CLOCK_LEADER ? unit[i].dev.mac[5] : unit[i].sides[unit[i].src].best.rank[7]; }
static void fresh(void) { two_leaders = apart = 0; memset(two_lead, 0, sizeof two_lead); memset(none_leads, 0, sizeof none_leads); }

/* Each cable of a unit out and back, one after the other, for some seconds and for longer than a leader is waited for. */
static void cables_of(int i, const char *who)
{
    for (unsigned port = 0; port < NET_PORTS; port++) for (int away_s = 1; away_s <= 100; away_s *= 10) {
        double muted = muted_all();
        uint8_t steps[UNITS];
        for (int k = 0; k < UNITS; k++) steps[k] = unit[k].clk.steps;
        fresh();
        pull(i, port, 1); run(away_s, 1); pull(i, port, 0); run(12, 1);
        printf("  %s, cable %c out for %d s: ", who, 'A' + (int)port, away_s);
        int same = 1;
        for (int k = 0; k < UNITS; k++) same &= steps[k] == unit[k].clk.steps;
        need(muted_all() == muted && same && apart < 30, "no lock lost, no jump; us apart", apart);
        need(two_lead[0] < 1 && two_lead[NET_B] < 1, "two leaders on a network for, s", two_lead[0] + two_lead[NET_B]);
        need(none_leads[0] < 7 && none_leads[NET_B] < 7, "a network without a leader for, s", fmax(none_leads[0], none_leads[NET_B]));
    }
    run(30, 0); fresh(); run(60, 1); need(apart < 10, "all agree in the end, us", apart);
}

static void follower_and_leader(void)
{
    begin("a real unit with two networks leads, two of ours follow");
    both(3, -20, 1, 200); both(0, 25, 0, 1); both(1, -40, 0, 5);
    run(60, 0); need(follows(0, 3) && follows(1, 3) && unit[0].clk.locked && unit[1].clk.locked && !unit[0].src, "both follow it, on A", unit[0].muted);
    need(leads_on(3, 0) && leads_on(3, 1) && !leads_on(0, 1) && !leads_on(1, 1), "it leads both networks", 1);
    cables_of(0, "follower");
    cables_of(3, "leader");
    need(time_from(0) == 200 && time_from(1) == 200, "and the time is still his", time_from(0));

    begin("one of ours leads two networks, another one follows");
    both(0, 25, 0, 1); run(6, 0); both(1, -40, 0, 5);
    run(60, 0); need(leads(0) && follows(1, 0) && leads_on(0, 0) && leads_on(0, 1), "one leader for both networks", unit[1].muted);
    cables_of(1, "follower");
    cables_of(0, "leader");
    need(leads(0) && follows(1, 0), "the same one leads", 0);
}

/* A leader that is only in one of the two networks: the other one gets his time from us. */
static void leader_on_one(void)
{
    for (unsigned port = 0; port < NET_PORTS; port++) {
        begin(port ? "a real unit that is only on B" : "a real unit that is only on A");
        both(3, -20, 1, 200); pull(3, port ^ 1, 1); run(5, 0);
        both(0, 25, 0, 9); both(1, -40, 0, 5);
        run(60, 0);
        need(follows(0, 3) + follows(1, 3) == 2, "ours follow it", unit[0].muted);
        fresh(); run(60, 1);
        need(leads_on(0, port ^ 1) + leads_on(1, port ^ 1) == 1 && !leads_on(0, port) && !leads_on(1, port), "one of ours leads the other network with his time", leads_on(0, port ^ 1));
        need(two_lead[port ^ 1] == 0 && apart < 10, "us apart", apart);
        /* The one that passes the time on loses the cable on his side; the other one of ours has to do it from now on. */
        int by = leads_on(0, port ^ 1) ? 0 : 1;
        double muted = unit[by].muted, others = unit[by ^ 1].muted;
        fresh(); pull(by, port, 1); run(40, 1);
        need(unit[by].muted == muted && unit[by ^ 1].muted == others && leads_on(by ^ 1, port ^ 1) && !leads_on(by, port ^ 1), "it goes on with the time from the other one, two leaders for, s", two_lead[port ^ 1]);
        need(time_from(by) == 200 && apart < 60, "nobody muted; us apart", apart);
        pull(by, port, 0); run(30, 1);
        need(unit[by].muted == muted && unit[by ^ 1].muted == others, "and back without a mute", apart);
    }
    /* A box that has nothing but B, and one of version 0.2.0 on A. */
    begin("a box of 0.2.0 on A, one of ours in both, one only on B");
    power(0, 30, 0, 9); unit[0].plain = 1; both(1, -40, 0, 5); both(2, 10, 0, 7); cable(2, 1);
    run(6, 0);
    fresh(); run(60, 0);
    need(time_from(0) == time_from(1) && time_from(1) == time_from(2) && unit[0].clk.locked && unit[1].clk.locked && unit[2].clk.locked, "one time for all three", time_from(1));
    fresh(); run(60, 1); need(apart < 15 && two_lead[0] == 0 && two_lead[NET_B] == 0, "us apart", apart);
}

/* Two leaders with different times, one in each network: A counts, B is left as it is and shown. */
static void other_time(void)
{
    begin("another leader with another time on each network");
    both(3, -20, 1, 200); pull(3, 1, 1); run(3.7, 0);
    power(2, 60, 1, 100); unit[2].two = 1; cable(2, 1); enter(&unit[2]); clock_net(SIDE_B, 1, ms_of(&unit[2])); leave();
    run(5, 0); both(0, 25, 0, 1);
    run(60, 0); need(follows(0, 3) && unit[0].clk.locked && !unit[0].src, "we follow the one on A", unit[0].muted);
    double muted = unit[0].muted;
    run(30, 0); need(unit[0].muted == muted && unit[0].clk.other == 2 && !leads_on(0, 1), "and say that B has another time", unit[0].clk.other);
    /* The one on A goes, but not our cable: we lead A ourselves. */
    unit[3].on = 0; run(20, 0);
    need(leads(0) && leads_on(0, 0) && !leads_on(0, 1) && unit[0].muted == muted && unit[0].clk.other == 2, "without it we lead A, and do not touch B", unit[0].muted);
    /* Our cable of A goes too: the time on B is better than none. */
    cable(0, 1); run(60, 0); need(follows(0, 2) && unit[0].clk.locked && !unit[0].clk.other, "A out: we follow the one on B", unit[0].muted - muted);
    muted = unit[0].muted;
    cable(0, 0); run(20, 0); need(follows(0, 2) && leads_on(0, 0) && unit[0].muted == muted, "A back, with nobody there: his time goes to A", 0);

    begin("a preferred unit drives the other time out");
    both(0, 25, 0, 9); run(6, 0); unit[0].dev.preferred = 1;
    both(1, -30, 0, 5); cable(1, 1); run(20, 0);
    need(leads(0) && leads_on(0, 0) && leads_on(0, 1) && follows(1, 0), "it leads both networks", 1);
}

/* The leader dies: his time must not go on in a circle, passed from one box to the next and back. */
static void circles(void)
{
    begin("the leader dies, four boxes pass his time on");
    for (int round = 0; round < 6; round++) {
        begin("  once more");
        for (int i = 0; i < UNITS; i++) { both(i, 60 * rnd() - 30, i == 3, i == 3 ? 200u : (unsigned)(20 + i + 7 * round % 5)); }
        run(60, 0);
        /* One is only on A, one only on B, one in both, or all in both: whatever comes out. */
        if (round & 1) cable_b(0, 1);
        if (round & 2) cable(1, 1);
        if (round & 4) cable_b(3, 1);
        run(20, 0);
        double muted[UNITS];
        for (int i = 0; i < UNITS; i++) muted[i] = unit[i].muted;
        unit[3].on = 0; fresh(); run(40, 0);
        unsigned dead = 0; int bad = 0;
        for (int i = 0; i < 3; i++) { dead += time_from(i) == 200; bad += unit[i].muted != muted[i]; }
        need(!dead && !bad, "nobody has his time any more, nobody muted", dead);
        need(two_lead[0] < 2 && two_lead[NET_B] < 2, "two leaders for, s", fmax(two_lead[0], two_lead[NET_B]));
        need(none_leads[0] < 7 && none_leads[NET_B] < 7, "none for, s", fmax(none_leads[0], none_leads[NET_B]));
        unsigned whose = time_from(2);
        need(unit[2].clk.locked && time_from(0) == whose && time_from(1) == whose, "one time for all", whose);
        fresh(); run(60, 1); need(apart < 20 && !two_lead[0] && !two_lead[NET_B], "us apart", apart);
    }
}

/* The way through one network is longer than through the other: more switches, a converter on the way. Our time does not move by that when the clock goes over, for the dates of what we
 * send would move with it, and beyond 167 us the lock would end. */
static void longer_way(void)
{
    static const double us[] = { 0, 20, 100, 400, 800 };
    for (unsigned i = 0; i < sizeof us / sizeof *us; i++) {
        begin("the way through network B is longer");
        way_b = us[i] * 1e-6;
        both(3, -20, 1, 200); both(0, 25, 0, 1);
        run(90, 0);
        double muted = unit[0].muted, worst = 0, first = time_of(&unit[0]) - time_of(&unit[3]);
        uint8_t steps = unit[0].clk.steps;
        for (int k = 0; k < 4000; k++) {
            if (k % 1000 == 0) cable(0, k / 1000 % 2 == 0);      /* A out for 100 s, back, out, back */
            if (k == 1500) cable_b(0, 1);                        /* and over to A again */
            if (k == 1900) cable_b(0, 0);
            run(.1, 0);
            double moved = fabs(time_of(&unit[0]) - time_of(&unit[3]) - first) * 1e6;
            if (moved > worst) worst = moved;
        }
        printf("  %.0f us longer: ", us[i]);
        need(unit[0].muted == muted && unit[0].clk.steps == steps && worst < 5, "no lock lost; our time moved by, us", worst);
        way_b = 0;
    }
}

/* Cables at random, also while the networks still look for their leaders after the last one. A network is there for every unit at any time, so no lock is ever lost once everybody
 * has it. */
static void anything(void)
{
    begin("cables at random, one of a unit at a time");
    both(0, 25, 0, 9); both(1, -40, 0, 5); both(2, 10, 0, 7); both(3, -20, 1, 200);
    run(80, 0);
    double muted = muted_all(), worst = 0;
    for (int k = 0; k < 150; k++) {
        int i = rand() % UNITS, out = rand() % 3;       /* 0, 1: that one out; 2: both in */
        for (int off = 0; off < 2; off++)                /* first in, then out: never both out */
            for (int port = 0; port < NET_PORTS; port++) if ((out == port) == off && (port ? unit[i].out_b : unit[i].out) != off) pull(i, (unsigned)port, off);
        fresh(); run(rnd() * 15, 1);
        if (apart > worst) worst = apart;
    }
    need(muted_all() == muted, "s without a lock", muted_all() - muted);
    for (int i = 0; i < UNITS; i++) { if (unit[i].out) cable(i, 0); if (unit[i].out_b) cable_b(i, 0); }
    run(40, 0); fresh(); run(60, 1);
    need(apart < 10 && !two_lead[0] && !two_lead[NET_B] && none_leads[0] < .1 && none_leads[NET_B] < .1, "all agree in the end; at worst meanwhile, us", worst);
}

int main(int argc, char **argv)
{
    world_start(argc, argv);
    follower_and_leader(); leader_on_one(); other_time(); circles(); longer_way(); anything();
    printf("clock on two networks at %u Hz: %s\n", start_rate->hz, failed ? "FAILED" : "one time, one leader on each, and no lock lost by a single cable");
    return failed;
}
