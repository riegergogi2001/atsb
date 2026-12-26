/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* side.c over a long time: a port B that has its cable and its address stays in use when the milliseconds begin at 0 again, after 49.7 days, twice. */
#include "clock.h"
#include "device.h"
#include "hal.h"
#include "net.h"
#include "platform.h"
#include "side.h"
#include <assert.h>
#include <stdio.h>

clock_now_t clk;

int main(void)
{
    enum { STEP = 500 };                 /* ms: B would be away for 3 s */
    net.ips[SIDE_A] = OUR_IP; net.ips[SIDE_B] = OUR_IP_B;
    for (uint64_t t = 0; t < 2ull << 32; t += STEP) {
        side_step(3 | ST_RX_B, 0, (uint32_t)t);
        assert(side_b_used == (t >= 3000));
    }
    puts("side: port B in use for 99 days without a break");
    return 0;
}
