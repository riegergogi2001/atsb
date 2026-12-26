/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The two networks: port A is the primary one, port B the secondary one (docs/redundancy.md). A is used as soon as it has an address, as if it was alone. B is used
 * only when nothing speaks against it, because a guess about B must never harm A: until then it answers ARP and DHCP and nothing else. */
/* Another board with two ports needs nothing here: which port a frame came through and which one it leaves through is all that the program knows of them. A board with
 * one port says that B has no link, for ever. */
#ifndef SIDE_H
#define SIDE_H
#include "net.h"
#include <stdint.h>

enum { SIDE_A, SIDE_B };
enum side_state {
    SIDE_OFF,                            /* no link */
    SIDE_LOOKS,                          /* no address yet, or not looked at for long enough */
    SIDE_USED,
    SIDE_OTHER_TIME,                     /* used, but the clock that leads there has another time than ours: its audio cannot be played */
    SIDE_SAME_NET                        /* only B: both cables end in one network. B is silent, or everything of ours would be there twice */
};
/* State of a side, for the page and the LEDs. */
unsigned side_state(unsigned side);

extern uint8_t side_b_used;              /* B is in SIDE_USED or SIDE_OTHER_TIME */
static inline int side_used(unsigned side) { return side ? side_b_used : net.ips[SIDE_A] != 0; }

/* What we tell others speaks of two networks: B has been used once since power-up, and somebody was heard there, for as long ago as it takes to hear ourselves: a switch that
 * passes nothing on for the first half minute (spanning tree) looks like a network with nobody in it, and may be that of A. It stays, so that a cable of B that is pulled changes
 * no record; only a request that we cannot read clears it (txflow.c), and then nobody asks that way any more. */
extern uint32_t side_told;               /* 0: no; else the last address of B in use, which goes on being said */

/* The address on B that a sender is given for its second copy, 0: none, it is asked for one network. While B is on its way back that is the last one it had, which it will have
 * again in most cases: whoever was asked for A alone meanwhile would send one copy until the next try with both, 10 s or a minute later (rx_flow.c). */
uint32_t side_address_b(void);

/* Once a turn. `links`: bit 0 A, bit 1 B, as address_link() lets them be seen, and ST_RX_B (hal.h): something has come in there. `own`: count of the frames with an address of
 * ours that came in at the other port (R_PORT, hal.h), 8 bits, wraps; looked at only with a link on B. */
void side_step(unsigned links, unsigned own, uint32_t ms);

#endif
