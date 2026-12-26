/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Test of the clock control loop: a master at 48 kHz (or the rate given), a local crystal that is off, beacons about
 * every 100 ms, dated to the sample, received with a variable delay.
 * Usage: servotest <crystal error in ppm> <delay jitter in us> [rate in Hz] */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "servo.h"

int main(int argc, char **argv)
{
    double ppm = argc > 1 ? atof(argv[1]) : 40, jitter = argc > 2 ? atof(argv[2]) : 200;
    double fm = argc > 3 ? atof(argv[3]) : 48000, fl0 = fm * (1 + ppm * 1e-6), t = 0, m = 12345.3, l = 0.7, trim_hz = 0;
    double worst = 0, sum2 = 0, maxdev = 0; int n = 0;
    servo_t v; servo_reset(&v);
    srand(1);
    for (int i = 0; i < 3000; i++) {                     /* 5 minutes */
        double dt = 0.1 + (rand() / (double)RAND_MAX - 0.5) * 1e-3;
        t += dt; m += fm * dt; l += (fl0 + trim_hz) * dt;
        /* The beacon carries the master counter when it is sent; it arrives with a variable delay. */
        double delay = 20e-6 + rand() / (double)RAND_MAX * 1e-6 * jitter;
        int32_t trim = servo_step(&v, (uint32_t)floor(m - fm * delay) - (uint32_t)floor(l), (uint32_t)(t * 1000), fm > 50000);
        trim_hz = trim / 16384.0;
        if (i >= 600) {                                  /* after one minute */
            double err = (fl0 + trim_hz - fm) / fm * 1e6;
            if (fabs(err) > worst) worst = fabs(err);
            sum2 += err * err; n++;
            double dev = fabs((m - l) - (double)v.ref);
            if (dev > maxdev) maxdev = dev;
        }
    }
    printf("%g ppm, jitter %g us: final setting %.2f ppm, frequency error max %.2f ppm, rms %.2f ppm, phase max %.2f samples\n",
           ppm, jitter, trim_hz / fm * 1e6, worst, sqrt(sum2 / n), maxdev);
    return 0;
}
