/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The wait before a stream is heard (settle.c), called as main.c calls it: turns of the main loop of 0.3 ms, and now and then one of 9.4 ms, the
 * longest there is, in which our own discovery packet is built. The packets run all along, so nothing may be taken for a hole and the outputs
 * open after 3 s. That holds only if the time is read with the counts, after the network's part of the turn: `old` = 1 shows what the time from
 * before it did, with the waits of the unit. The waits are those of settle.c, not shortened.
 * That main.c reads the time there is checked in the simulation of the whole system (sim/system_checks.py, check_end()). */
#include "settle.h"
#include <assert.h>
#include <stdio.h>

#define SHORT_US  300
#define LONG_US   9400
#define PACKET_US 333                    /* 16 samples at 48 kHz */

/* ms from the first packet until the outputs open, with a long turn every `every` us. Then the stream plays on for 20 s, and stops. */
static unsigned opens(unsigned every, int old)
{
    struct settle_in in = { 0, 0, 0, 1 };
    uint32_t us = 0, next = every, opened = 0;
    settle_again();
    while (us < 40000000) {
        uint32_t before = us / 1000;
        if (us >= next) { us += LONG_US; next += every; } else us += SHORT_US;
        in.packets = (uint16_t)(us / PACKET_US);
        int open = settle_step(&in, old ? before : us / 1000);
        if (open && !opened) opened = us / 1000;
        if (!old) assert(!opened || open);               /* nothing closes them while packets come */
    }
    uint32_t stopped = us / 1000;
    while (settle_step(&in, us / 1000)) us += SHORT_US;
    assert(us / 1000 - stopped >= 490 && us / 1000 - stopped <= 510);
    return opened;
}

int main(void)
{
    static const unsigned every[] = { 20000, 100000, 1000000, 2500000 };
    for (unsigned i = 0; i < 4; i++) {
        unsigned now = opens(every[i], 0), before = opens(every[i], 1);
        printf("a long turn every %u ms: the outputs open after %u ms; with the time from before the turn after %u ms\n", every[i] / 1000, now, before);
        assert(now >= 3000 && now < 3020);
        /* Rare long turns meet a turn without a packet by chance only. */
        assert(before >= now + (every[i] <= 100000 ? 5000 : 0));
    }
    puts("OK the wait before a stream is heard");
    return 0;
}
