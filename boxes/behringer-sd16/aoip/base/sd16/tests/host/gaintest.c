/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Bench of the input gain (fw/sg_gain.c): relays that move late, at an unknown moment, and trims that ramp as in
 * rtl/audio/level.v. The level of every channel is computed every ms, as the sum in dB of the relays really in place and
 * of the trim really reached. Checked:
 *  - every gain of the panel, -3 to 60 dB, is reached within 0.001 dB, and the trim stays from -0.5 to 2 dB up to 45 dB;
 *  - between two gains the level never passes the higher of the two, nor falls more than 2 dB under the lower;
 *  - all of it with several channels at once, and with requests that come in the middle of a change. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "sg.h"
#include "sg_gain.h"

#define FASTEST 16 * 44                              /* level units per ms, at 44.1 kHz: the slowest ramp */
static uint32_t ms = 1000;
static double asked[BOX_INPUTS], used[BOX_INPUTS];         /* trims, 8192 = 0 dB */
static unsigned msg[BOX_INPUTS], relays[BOX_INPUTS];       /* steps in the message, steps in place */
static int full, taken_in, move_in, messages;        /* mailbox full, ms until it is read, until the relays move */
static int errors;

void sg_level(unsigned ch, unsigned level) { asked[ch] = level; }
void sg_preamp_changed(void)
{
    messages++;
    for (int i = 0; i < BOX_INPUTS; i++) msg[i] = sg_gain_relay(i);
    full = 1; taken_in = 1 + rand() % 45;
}
int sg_preamp_taken(void) { return !full; }
unsigned sg_phantom(void) { return 0; }
unsigned sg_phantom_waits(void) { return 0; }

static double dbs(int ch) { return -2.5 + 2.5 * relays[ch] + 20 * log10(used[ch] / SG_LEVEL_0DB); }
static void fail(const char *what, int ch, double got, double want)
{
    if (errors++ < 20) printf("ERROR %s: channel %d, %.3f dB, expected %.3f\n", what, ch, got, want);
}

static void one_ms(void)
{
    ms++;
    sg_gain_tick(ms);
    for (int i = 0; i < BOX_INPUTS; i++) {
        double d = asked[i] - used[i];
        used[i] += d > FASTEST ? FASTEST : d < -(FASTEST) ? -(FASTEST) : d;
    }
    if (full && --taken_in == 0) { full = 0; move_in = 1 + rand() % 95; }
    if (move_in && --move_in == 0) for (int i = 0; i < BOX_INPUTS; i++) relays[i] = msg[i];
}

int main(void)
{
    double from[BOX_INPUTS], to[BOX_INPUTS];
    int worst_ms = 0;
    srand(7);
    for (int i = 0; i < BOX_INPUTS; i++) { asked[i] = used[i] = SG_LEVEL_0DB; relays[i] = msg[i] = i < SG_SAFE_FIRST; from[i] = to[i] = i < SG_SAFE_FIRST ? 0 : -3; }
    for (int i = 0; i < 300; i++) one_ms();
    if (messages) fail("a message without a request", 0, messages, 0);
    /* Every pair of gains (LV1's byte, dB + 3), 16 channels at once with pairs of their own. */
    for (int k = 0; k < 64 * 64; k++) {
        int last = 0;
        for (int i = 0; i < BOX_INPUTS; i++) {
            int b = (i & 1 ? k / 64 : k % 64) + 5 * i;
            to[i] = b % 64 - 3;
            sg_gain_want(i, 2 * (b % 64));
        }
        for (int t = 0; t < 300; t++) {
            one_ms();
            for (int i = 0; i < BOX_INPUTS; i++) {
                double l = dbs(i), hi = fmax(from[i], to[i]), lo = fmin(from[i], to[i]);
                if (l > hi + 0.001) fail("above both gains", i, l, hi);
                if (l < lo - 2.001) fail("far under both gains", i, l, lo);
                if (fabs(l - to[i]) > 0.001) last = t;
            }
        }
        if (last > worst_ms) worst_ms = last;
        for (int i = 0; i < BOX_INPUTS; i++) {
            double t = 20 * log10(used[i] / SG_LEVEL_0DB);
            if (fabs(dbs(i) - to[i]) > 0.001) fail("gain reached", i, dbs(i), to[i]);
            if (to[i] <= 45 && (t > 2.001 || t < (to[i] < -2.5 ? -0.501 : -0.001))) fail("trim too large", i, t, 0);
            from[i] = to[i];
        }
    }
    /* A fader that never stops: requests at any time. The level stays under the highest gain asked for since the last
     * rest, and ends on the last one. */
    for (int k = 0; k < 300; k++) {
        double top = from[2];
        for (int n = 0; n < 40; n++) {
            int b = rand() % 64;
            sg_gain_want(2, 2 * b);
            to[2] = b - 3; top = fmax(top, to[2]);
            for (int t = rand() % 60; t >= 0; t--) { one_ms(); if (dbs(2) > top + 0.001) fail("moving fader", 2, dbs(2), top); }
        }
        for (int t = 0; t < 500; t++) one_ms();
        if (fabs(dbs(2) - to[2]) > 0.001) fail("after the fader", 2, dbs(2), to[2]);
        from[2] = to[2];
    }
    /* Out of range: the ends of the scale; a channel that does not exist: nothing. */
    int before = messages;
    sg_gain_want(BOX_INPUTS, 126); sg_gain_want(200, 126);
    if (BOX_INPUTS < 16) sg_gain_want(16, 126);
    for (int t = 0; t < 300; t++) one_ms();
    if (messages != before) fail("unknown channel", 16, 0, 0);
    sg_gain_want(0, 510);
    for (int t = 0; t < 300; t++) one_ms();
    if (fabs(dbs(0) - 60) > 0.001) fail("above the scale", 0, dbs(0), 60);
    printf("input gain: 4096 changes on %d channels, longest %d ms\n%s\n", BOX_INPUTS, worst_ms, errors ? "FAILED" : "OK");
    return errors != 0;
}
