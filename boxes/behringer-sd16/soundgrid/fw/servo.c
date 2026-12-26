/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Proportional-integral loop on the difference between the sample counter of the master and ours, measured at each
 * beacon (10 per second, to within one sample).
 *
 * The difference drifts by (f_master - f_local) samples per second; the local rate is corrected by kp·e + ki·∫e. With
 * kp = 0.4 Hz per sample and ki = 0.04 Hz per sample and per second, the loop has a natural frequency of 0.2 rad/s
 * and a damping of 1: it catches up 50 ppm in about twenty seconds, and a step of one sample in the measurement moves
 * the rate by only 8 ppm, which the audio PLL then filters.
 *
 * The beacons cross the network with a variable delay, which always shifts the measurement in the same direction: the
 * largest of the last 8 is kept (minimum delay filter).
 *
 * A jump of the difference (change of master, of rate, return after a cut) is not a drift: a new reference is taken
 * and the rate already found is kept. */
#include "servo.h"

#define KP        6554          /* 0.4 Hz per sample */
#define KI_NUM    671           /* 0.04 Hz per sample-second = 671 / 1024 unit per sample-ms */
#define JUMP      64            /* samples; 127 at 88.2 and 96 kHz: the window holds 8-bit values */

static int32_t clamp(int32_t x, int32_t max) { return x > max ? max : x < -max ? -max : x; }

void servo_reset(servo_t *v) { v->on = 0; v->integ = 0; v->trim = 0; }

int32_t servo_step(servo_t *v, uint32_t moff, uint32_t ms, unsigned hi)
{
    int32_t max = SERVO_MAX << hi, jump = hi ? 127 : JUMP;
    uint32_t dt = ms - v->ms;
    int32_t e = (int32_t)(moff - v->ref);
    v->ms = ms;
    if (!v->on || e > jump || e < -jump || dt > 2000) {
        v->on = 1; v->ref = moff; v->wn = 0;
        return v->trim = clamp(v->integ, max);
    }
    /* The delay of a beacon can only lower the measured difference: the largest of the last measurements is the one
     * that waited least on the way. */
    v->win[v->wi++ & (SERVO_WIN - 1)] = (int8_t)e;
    if (v->wn < SERVO_WIN) v->wn++;
    for (unsigned i = 0; i < v->wn; i++) if (v->win[i] > e) e = v->win[i];
    v->integ = clamp(v->integ + (e * (int32_t)dt * KI_NUM) / 1024, max);
    return v->trim = clamp(v->integ + e * KP, max);
}
