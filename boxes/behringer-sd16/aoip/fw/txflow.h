/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Our inputs on their way to others: the table of the transmit flows, the requests that fill it (port 4455), and the programming
 * of the gateware. Receivers ask for unicast flows, one per receiver and group of up to 4 channels; a controller makes multicast flows (arc.c).
 *
 * The gateware sends as long as a flow is on; a receiver that has gone silent must therefore be found here: every unicast flow ends when
 * its receiver has neither repeated its request nor given a sign of life for a time (txflow_tick()).
 *
 * A receiver with two networks names a target on each. The network that its request came over is served at once; the Ethernet address on the other one is asked for by ARP, and
 * the same packets leave there too as soon as somebody answers. What happens on B changes nothing on A. */
/* A flow is one stream of packets to one receiver, or to a multicast group. The program does what happens once (who gets what, the 43 bytes in front), the gateware what
 * happens thousands of times a second (audio_tx.v). The limits below are those of 100 Mbit/s and of the round in audio_tx.v, not of the protocol. */
#ifndef TXFLOW_H
#define TXFLOW_H
#include "net.h"
#include "udp.h"

#define TX_FLOWS       8
#define TX_SLOTS       8                 /* channels in one flow */
#define TX_SLOTS_ALL   32                /* channels in all flows together: what the round of 16 samples has time for */
#define TX_LATENCY_NS  1000000u          /* the least latency a receiver should use with us, said in all records: 16 samples and the
                                            wait behind the other flows, on a port with 100 Mb/s */

typedef struct {
    uint8_t  slots;                      /* channels per packet, 1 to TX_SLOTS; 0: the place is free */
    uint8_t  samples;                    /* per packet: 8 or 16 */
    uint8_t  input[TX_SLOTS];            /* channel of each slot, 1 to 16; 0: silence */
    union {
        struct { uint32_t ip, port; };   /* of the receiver, or the multicast group: on A */
        struct { uint32_t ip, port; } to[NET_PORTS];     /* on A and on B; `ip` 0: it has named none there */
    };
    uint16_t cookie;                     /* handle given to the receiver, with the number of the flow; never 0 there */
    uint8_t  plays;                      /* it leaves on: bit 0 A, bit 1 B */
    uint8_t  asks, answered;             /* before a flow to two networks ends: questions whether the receiver is there, 0: none; ports, as in `plays`, where it said so */
    uint32_t next;                       /* date of the next question for its Ethernet address, ms */
    uint32_t seen;                       /* its last request or sign of life, over either network, ms */
    uint8_t  alive;                      /* a sign of life on the source port has come: such a receiver is missed after seconds,
                                            one that only repeats its request after minutes */
    uint32_t group;                      /* made by a controller and sent to the multicast group `ip`: no receiver keeps it alive, and
                                            only a controller, or the way back to the defaults, ends it */
} txflow_t;
extern txflow_t txflow[TX_FLOWS];

/* Bytes a second that our audio takes on the line of a port, for the heartbeat. */
uint32_t txflow_bytes(unsigned side);
/* A request on port 4455, over the network in `net`: a new flow, its end, other channels for it. Always answers: returns 1 if it sent. */
int txflow_request(const udp_in_t *in, uint32_t ms);
/* A datagram on PORT_TX_MEDIA + `flow`: the receiver is still there. */
void txflow_alive(unsigned flow, const udp_in_t *in, uint32_t ms);
/* Ends the flows whose receiver has gone: no sign of life for 4 s from one that gave some, no request for 2 minutes from one
 * that gave none. With two networks not before it was asked on both, for it can be a cable that is missing. Sends one question at most. */
void txflow_tick(uint32_t ms);
/* `ip` on the network in `net` has said that its Ethernet address is `mac`. */
void txflow_arp(uint32_t ip, const uint8_t *mac);
/* A is back after everything has gone on over B; `moved`: with another address. */
void txflow_side_a(int moved);
/* B is used, or no more, or has another address: what leaves there begins again, and A does not notice. */
void txflow_side_b(void);
/* Our address or the sample rate has changed, or the link was away: the flows to receivers end. Those to groups go on from the new
 * address, as far as the line still has time for them at this rate; the others of them end, the lowest numbers first. */
void txflow_reset(void);

/* A controller makes multicast flow `id` (1 to TX_FLOWS, a number that it chose and that must be free) of the `n` inputs at `ch`, 16 bits
 * each, 0: silence. Flows to receivers that carry nothing but these inputs make room for it. Returns the result for the controller. */
unsigned txflow_group(unsigned id, const uint8_t *ch, unsigned n);
/* Ends multicast flow `id`, or all of them for 0. One that is not there is no error: a controller that is refused asks without end. */
void txflow_group_end(unsigned id);
/* Input `ch` (from 1) is in a multicast flow: its number, and at `*pos` the position in it, from 1. 0: in none. */
unsigned txflow_group_of(unsigned ch, unsigned *pos);

#endif
