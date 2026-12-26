/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* IGMP version 2: tells the switches which multicast groups we want. Without it a switch with IGMP snooping keeps the clock
 * and the audio from us. */
#ifndef IGMP_H
#define IGMP_H
#include <stdint.h>

#define IGMP_CLOCK    0                  /* place of 224.0.1.129; 1 + f belongs to receive flow f */
#define IGMP_PLACES   9                  /* on each port: those of A, then those of B in the same order */

/* Wants `group` in this place, 0: nothing any more. A change is announced by the next igmp_tick() for its port. The same group may be in
 * several places: a port leaves it with the last of its own. */
void igmp_want(unsigned place, uint32_t group);
/* A received query or report, from its IGMP header on: about the groups of the port in `net`. */
void igmp_message(const uint8_t *p, unsigned len, uint32_t ms);
/* Announces and answers what is due on the port in `net`. May send: returns 1 if it did. */
int igmp_tick(uint32_t ms);
/* The address of a port has changed or its link was away: everything is announced again there. */
void igmp_restart(unsigned port);

#endif
