/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The turn of the network: one received frame or one periodic job, and one frame sent at most (udp.h). Two networks: the queues of both ports are read in turns.
 *
 * Whoever includes it has before: port_look.h, `sends`, which net_send() counts up, and change_rate(). From hal.h: the registers, and hal_frame(), the received frame. */
/* Included by the main file of a box, once, at the place where its functions stand: they are static, because as a file of its own this makes the program of the SD16 larger, which has some
 * 300 bytes left, and another one than that which ran on a box. */
#ifndef NET_TURN_H
#define NET_TURN_H

#define ROW         3                    /* frames of A one after the other while one of B waits */

static uint8_t leaving;                  /* a frame whose departure the clock wants to know is in the transmitter */

/* One frame of port `side`. Whoever handles it answers there: `net` speaks of that port meanwhile. */
static void net_received(unsigned side, uint32_t ms)
{
    const uint8_t *f = hal_frame();
    /* Hides the number of the address from the compiler: it knew it in everything that reads the frame, and loaded it anew for each byte. */
    __asm__ ("" : "+r" (f));
    look_at(side);
    net_use(side);
    unsigned len = hal_read(R_RX) & 0x7ff;
    hal_fetch(len);
    if (!udp_frame(f, len, hal_pos(hal_read(R_RX_TS), hal_read(R_RX_CYC), dev.rate->cycle) - (uint32_t)rate_scaled(POS_RX_LATE), ms)) { address_heard(f, len); net_frame(f, len, ms); }
    __asm__ volatile ("" ::: "memory");
    hal_write(R_RX, 0);
    net_use(SIDE_A);
    look_at(SIDE_A);
}

/* The queue whose turn it is: A before B, but one frame of B after a few of A. -1: nothing waits. */
static int waiting(void)
{
    static uint8_t row;
    uint32_t st = hal_read(R_STATUS) & (ST_RX_A | ST_RX_B);
    if (!st) return -1;
    if (st == ST_RX_B || (st & ST_RX_B && row >= ROW)) { row = 0; return SIDE_B; }
    if (row < ROW) row++;
    return SIDE_A;
}

/* The periodic jobs: one frame a turn at most. The addresses and the web first, on every turn as in the sd16 target: an answer of the
 * web goes out segment by segment, each on a turn of its own. Then the others in turns, until one of them has sent: most of the
 * time most have nothing to do, and a turn given to such a one made a segment or a search wait for ten of them (seen in
 * sim/test_system.py). What is said to a group is said on each network by a job of its own; the flows have both in their hands. */
static void net_job(uint32_t ms, uint32_t links)
{
    enum { FLOWS_OUT = 3, FLOWS_IN, ON_A, ON_B = ON_A + 3 };     /* 0 to 2, and 5 to 7 on B: groups, discovery, records */
    static uint8_t job, had_b;           /* had_b: B has had a cable, so net.c is to hear of it when that is out */
    uint8_t before = sends;
    unsigned jobs = side_b_used ? ON_B : ON_A;
    address_tick(ms, links & 1);
    if (!side_used(SIDE_A) && !side_used(SIDE_B)) jobs = 0;      /* nobody to talk to */
    had_b |= links & 2;
    if (sends == before && had_b) { net_use(SIDE_B); address_tick(ms, links >> 1 & 1); net_use(SIDE_A); }
    for (unsigned tried = 0; sends == before && tried < jobs; tried++) {
        job = (uint8_t)(job + 1u < jobs ? job + 1 : 0);
        if (job == FLOWS_OUT) { txflow_tick(ms); continue; }
        if (job == FLOWS_IN) { rx_tick(ms); continue; }
        unsigned side = job >= ON_A;
        if (!side_used(side)) continue;
        if (side) net_use(side);
        switch (job - (side ? ON_A : 0)) {
        case 0: igmp_tick(ms); break;
        case 1: mdns_tick(ms); break;
        default: info_tick(ms); break;
        }
        if (side) net_use(SIDE_A);
    }
}

static void net_turn(uint32_t ms, uint32_t links)
{
    static uint8_t frame_was_last;
    if (hal_read(R_TX) & 1) return;
    if (leaving) { clock_departed(hal_pos(hal_read(R_TX_TS), hal_read(R_TX_CYC), dev.rate->cycle) + (uint32_t)rate_scaled(POS_TX_EARLY), ms); leaving = 0; }
    if (dev.next_rate) change_rate(ms);  /* here nothing waits in the transmitter, and no departure is missing */
    side_step(links | (hal_read(R_STATUS) & ST_RX_B), links & 2 ? hal_steady(R_PORT) >> 8 & 0xff : 0, ms);
    restart_step(ms);
    int side = waiting(), any = side_used(SIDE_A) || side_used(SIDE_B);
    /* In turns, so that a flood of frames does not stop the clock, nor our own jobs the frames. */
    if (side >= 0 && !frame_was_last) { frame_was_last = 1; net_received((unsigned)side, ms); return; }
    frame_was_last = 0;
    int sent = any ? clock_tick(ms, hal_read(R_ST)) : 0;
    leaving = sent == 2;
    if (!sent) net_job(ms, links);
}

#endif
