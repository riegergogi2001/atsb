/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Bench of the wait before a received stream is heard (fw/settle.c): everything that must begin it, everything that must not,
 * and that it always ends. A turn of the main loop every ms, or slower where it says so; packets as at 96 kHz. */
#include <stdio.h>
#include "settle.h"

static struct settle_in in;
static uint32_t ms;
static int open_, turn = 1, errors;

/* `n` ms, with packets or without. */
static void run(unsigned n, int packets)
{
    for (unsigned i = 0; i < n; i += (unsigned)turn) {
        ms += (uint32_t)turn;
        if (packets) in.packets = (uint16_t)(in.packets + 3 * turn);
        open_ = settle_step(&in, ms);
    }
}
static void want(int open, const char *what)
{
    if (open_ == open) return;
    errors++; printf("ERROR %s: the outputs are %s\n", what, open_ ? "open" : "silent");
}
/* From now on the stream runs without a fault: silent for 3 s less a few turns, then open. */
static void opens(const char *what)
{
    run(2980, 1); want(0, what); run(40, 1); want(1, what);
}

static void all(uint32_t start)
{
    ms = start; in = (struct settle_in){ 65500, 65535, 65535, 1 };
    settle_again();
    run(20000, 0); want(0, "no stream");
    opens("start-up");

    /* While it plays: nothing but a stop of 500 ms begins the wait. */
    for (int i = 0; i < 3000; i++) {
        if (i % 7 == 0) in.gaps++;
        if (i % 11 == 0) in.damaged++;
        run(10, 1); want(1, "losses while it plays");
    }
    in.locked = 0; run(100, 1); in.locked = 1; want(1, "not locked for a moment, the clocks unchanged");
    for (unsigned n = 1; n < 499; n += 7) { run(n, 0); want(1, "pause under 500 ms"); run(1, 1); want(1, "end of a pause under 500 ms"); }
    run(499, 0); want(1, "499 ms without a packet"); run(5000, 1); want(1, "after 499 ms without a packet");
    run(500, 0); want(0, "500 ms without a packet");
    opens("stream back after 500 ms");
    run(71000, 0); want(0, "cable out"); opens("cable back after 71 s");

    /* Faults during the wait: the 3 s begin again. */
    for (int k = 0; k < 4; k++) {
        settle_again(); run(2900, 1); want(0, "wait");
        if (k == 0) in.gaps++;
        if (k == 1) in.damaged++;
        if (k == 2) { in.locked = 0; run(1, 1); in.locked = 1; }
        if (k == 3) run(6, 0);
        opens("3 s after a fault");
    }
    settle_again(); run(1500, 1); run(4, 0); run(1510, 1); want(1, "4 ms without a packet are no fault");

    /* Faults that do not stop: open after 10 s, and it stays so. Counted from the first packet. */
    settle_again(); run(4000, 0);
    for (int i = 0; i < 99; i++) { in.gaps++; run(100, 1); want(0, "faults without end, under 10 s"); }
    for (int i = 0; i < 100; i++) { in.gaps++; run(100, 1); if (i > 1) want(1, "faults without end, after 10 s"); }

    /* Changes of rate one after the other, each during the wait of the one before, the last one late in it. */
    static const unsigned AFTER[] = { 2, 10, 300, 1000, 2900, 2999, 5, 2990 };
    for (unsigned i = 0; i < sizeof AFTER / sizeof *AFTER; i++) { settle_again(); run(AFTER[i] - 1, 1); want(0, "changes of rate in a row"); }
    settle_again(); opens("after the last change of rate");
    settle_again(); run(9000, 0); settle_again(); opens("a change of rate without a stream");
}

int main(void)
{
    static const uint32_t STARTS[] = { 0, 0xffffffff - 25000, 0x7fffffff - 25000, 0xffffffff - 120000 };
    for (turn = 1; turn <= 10; turn += 9)            /* 10 ms: the longest turn there is */
        for (unsigned i = 0; i < 4; i++) {
            if (turn > 1) {                          /* its steps are too coarse for the limits above */
                ms = STARTS[i]; in = (struct settle_in){ 0, 0, 0, 1 }; settle_again();
                opens("slow turns"); run(400, 0); want(1, "slow turns, pause"); run(200, 0); want(0, "slow turns, stop"); opens("slow turns, back");
            } else all(STARTS[i]);
        }
    puts(errors ? "FAILED" : "wait before a stream is heard: OK");
    return errors != 0;
}
