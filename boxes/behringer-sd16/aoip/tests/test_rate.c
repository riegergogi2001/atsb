/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* fw/rate.c: the numbers of each rate against the ones that a computer works out, and the conversions with them. */
#include "clock.h"
#include "device.h"
#include "hal.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

clock_now_t clk;                         /* for side.c, which the platform needs */

int main(void)
{
    static const uint8_t mac[6] = { 2, 0x53, 0x3d, 1, 2, 3 };
    device_init(mac, OUT_1_8);
    assert(dev.rate->hz == SAMPLE_RATE && !dev.next_rate);
    for (unsigned position = OUT_9_16; position <= OUT_17_24; position++) {      /* the OUT switch at power-up */
        device_init(mac, position);
        assert(dev.position == position && dev.rate->hz == 96000 && device_default_rate() == dev.rate && dev.latency_ns == 1000000);
    }
    for (unsigned i = 0; i < RATES; i++) {
        const rate_t *r = dev.rate = &rates[i];
        double hz = r->hz, unit = 1e9 / 65536 / hz;      /* ns in 1/65536 sample */
        char text[8];
        snprintf(text, sizeof text, "%u", r->hz);
        assert(!strcmp(text, r->text) && r->dbl == (r->hz > 48000) && rate_find(r->hz) == r);
        assert(fabs(r->to_pos - pow(2, 30 - r->dbl) / unit) <= .5 && fabs(r->to_ns - unit * pow(2, 32 + r->dbl)) <= .5);
        assert(fabs(r->cycle - 65536 * hz / 16e6 * 256) <= .5 && fabs(r->scale - hz / 48000 * 256) <= .5);
        assert((i & 1) == !(r->hz % 48000) && i >> 1 == r->dbl);         /* AUD_AES_RATE: double, 48 kHz family */
        for (uint32_t ns = 0; ns < 1000000000u; ns += 999983) {
            uint64_t pos = rate_pos(ns);
            assert(fabs((double)pos - ns / unit) <= 1.95);       /* cut off, and half a unit of the factor */
            assert(fabs((double)rate_ns(pos) - ns) <= 2);        /* there and back */
        }
        for (uint32_t s = 0; s < r->hz; s += 7) assert(fabs(rate_ns((uint64_t)s << 16 | 0xffff) - (s * 65536. + 65535) * unit) <= 1.3);
        /* Every latency that a controller can choose, and the longest that a record can say. */
        static const uint32_t ns[] = { 1000000, 2000000, 4000000, 5000000, 10000000 };
        for (unsigned k = 0; k < 5; k++) assert(rate_samples(ns[k]) == ceil(ns[k] * hz / 1e9 - 1e-9));
        assert(rate_samples(0) == 0 && fabs(rate_samples(0xffffffffu) - 4.294967295 * hz) <= 1.01);
        static const int32_t some[] = { 0, 1, -1, 340, 1800, 65536, -65536, 3000000, -3000000, INT32_MAX, INT32_MIN };
        for (unsigned k = 0; k < sizeof some / sizeof *some; k++) assert(fabs(rate_diff(some[k]) - some[k] * unit) <= 1.3);
        assert(fabs(rate_diff(4 * 786) - 786 / 16384. / hz * 1e9) <= 1);          /* a correction of the rate, in parts in 10^9 */
        assert(fabs(rate_scaled(1000000) - 1e6 * hz / 48000) <= 2000 && rate_scaled(-65536) == -rate_scaled(65536));
        /* The part of a sample from the cycles of 16 MHz, whole samples never reached. */
        for (unsigned c = 0; c < 16e6 / hz; c++) {
            uint64_t pos = hal_pos(5, c, r->cycle);
            assert(pos >> 16 == 5 && fabs((double)(pos & 0xffff) - fmin(c / 16e6 * hz * 65536, 65535)) <= 2);
        }
    }
    assert(!rate_find(0) && !rate_find(47999));
    puts("rate: the numbers of 44.1, 48, 88.2 and 96 kHz, positions and times there and back");
    return 0;
}
