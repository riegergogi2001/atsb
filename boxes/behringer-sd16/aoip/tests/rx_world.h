/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* A network with simulated senders around the receive side (rx*.c): they answer the search and the requests for flows, send
 * "audio" (who sends which channel to which port), and lose, delay, repeat and refuse messages. Also a model of the receive part of
 * the audio block. Written from docs/protocol-notes.md, not from the code under test, and stricter than real units.
 *
 * The world checks the one thing that must never happen at each step: an output that plays another channel than its own. */
#ifndef RX_WORLD_H
#define RX_WORLD_H
#include "rx.h"
#include <stdint.h>

#define UNITS      6
#define UNIT_FLOWS 16

typedef struct {
    int      on;
    unsigned handle, slots, samples, from, port;         /* `from`: UDP port that it sends from, `port`: ours */
    unsigned id[8], filled;                              /* samples waiting for the next packet */
    unsigned nets; uint32_t to[2];                       /* networks asked for; our address on each, 0: nothing goes there */
    uint32_t start, heard;
} unit_flow_t;

typedef struct {
    char     name[NAME_MAX_LEN];
    uint32_t ip;
    int      alive;
    unsigned channels, nchan, max_flows, port;           /* channels it has; per flow; flows; its port for requests */
    const char *fpp, *enc; unsigned rate, latency_ns;    /* of its records */
    unsigned bundle, bundle_port; uint32_t group;        /* multicast bundle with channels 1 to 4 in the order 4, 3, 2, 1; 0: none */
    unsigned bundle2; uint32_t group2;                   /* a second one with the same channels in the order 1, 2, 3, 4, listed
                                                            first in their records; 0: none */
    unsigned refuse;                                     /* result code for every request for a flow, 0: accept */
    unsigned only_samples;                               /* accepts only packets of that size, 0: any */
    unsigned most_samples;                               /* takes a request for larger packets, but sends them no larger than this; 0: as asked */
    int      no_change, no_expiry, plain_names;          /* no 0x0102; sends for ever; names without compression */
    unit_flow_t flow[UNIT_FLOWS];
    /* Two networks. */
    uint32_t ip_b;                                       /* its address on B; 0: it has one network */
    int      out[2];                                     /* its cables */
    uint32_t group_b;                                    /* the bundle has another group on B, 0: the same */
    unsigned refuse_two;                                 /* result code for a request with two targets, 0: accept */
    int      silent_two, no_audio_two, only_side;        /* does not answer such a request; accepts and sends nothing; sends on A (1) or B (2) alone */
    uint32_t late;                                       /* the audio of a flow begins so many ms after its request, whichever */
    uint32_t late_on[2];                                 /* of a flow for two networks, the copy on that one comes so much later */
    int      life_on_a;                                  /* signs of life over B do not keep a flow, but the request does */
    unsigned asked, started, stopped, changed, expired;  /* counters */
    unsigned asked_two, again;                           /* requests with two targets; those for a flow that was there */
} unit_t;

typedef struct {
    unit_t   unit[UNITS];
    uint32_t ms;
    unsigned lose, twice, slow;                          /* % of the messages lost, repeated; longest delay in ms, the order stays */
    unsigned questions, alive_signs, alive_b, wrong;     /* counters; alive_b: those over B; `wrong`: steps with a wrong channel at an output */
    unsigned gap;                                        /* longest time without a packet for an output that is on, ms. A test sets it back */
    uint32_t unlocked;                                   /* last time without a locked clock */
} world_t;
extern world_t world;
/* Sees, and may damage, each message to us just before it arrives; 0: none. */
extern void (*world_tap)(uint8_t *data, unsigned len);

/* What the program did when it set an output that plays to another flow: how often it had looked at the old one behind the last packet of it; 0: no packet had come while it looked, or
 * there was no such change since the test set this back to 0. */
extern unsigned world_looks_behind;

/* Sample rate of the unit and of new senders, from the next world_reset() on; 48000 at first. */
extern unsigned world_hz;
/* Everything new: the world, and the receive side as after a start. */
void world_reset(unsigned seed);
/* The sample rate of the unit changes, as far as main.c has the receive side do something about it. */
void world_rate(unsigned hz);
/* Adds a sender with 16 channels, "01" to "16", that does everything right. */
unit_t *world_unit(unsigned i, const char *name, unsigned last_byte);
/* The same with a second network, on our port B. */
unit_t *world_unit_two(unsigned i, const char *name, unsigned last_byte);
/* Our own cable: B is out after world_reset(). */
void world_cable(unsigned side, int in);
/* The unit and we can hear each other there. */
int world_reached(const unit_t *u, unsigned side);
/* It takes the records of all of its channels back, on both networks, as a unit does before it goes. */
void world_goodbye(unit_t *u);
/* Switches it off or on again; its flows are forgotten. */
void world_power(unit_t *u, int on);
/* Lets `ms` milliseconds pass. */
void world_run(uint32_t ms);
/* What output `out` plays: channel number and unit; 0: silence. */
unsigned world_plays(unsigned out, const unit_t **u);
/* Number of flows on at `u`. */
unsigned world_flows(const unit_t *u);
/* Value last written for the latency; the groups wanted from the switches. */
uint32_t world_latency(void);
uint32_t world_group(unsigned place);

/* A request of a controller to port 4440: returns the result code, 0 without an answer; the answer in *reply. */
unsigned world_arc(const uint8_t *req, unsigned len, const uint8_t **reply, unsigned *n);
/* Subscribes output `out` (from 0) as a controller does; channel 0 ends it. */
unsigned world_patch(unsigned out, const char *channel, const char *unit);

#endif
