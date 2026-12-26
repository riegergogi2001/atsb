/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The records that a unit repeats by itself, from port 8700: a controller builds its list from them. Heartbeat every second to
 * 224.0.0.233:8708 (clock, traffic of each port, peaks, delay and late packets of the receive flows), description of the unit every 2 s to 224.0.0.231:8702, one record at a time. The same on each network that is used. */
#ifndef INFO_H
#define INFO_H
#include "udp.h"

/* A request on port 8700, over the network in `net`: for one of the records, which then goes to the group there soon, to identify the unit, or to change something
 * (info_set.c), which is answered with the record that shows it. Sends nothing itself: returns 0. */
int info_request(const udp_in_t *in, uint32_t ms);
/* The record `type` goes to the group soon, on both networks: something in it has changed. One of the repeated ones, or one that only says that something is to
 * be read again: 0x0102 outputs, 0x0103 names of inputs, 0x0106 properties, 0x0120 the unit. */
void info_changed(unsigned type);
/* Sends one record on the network in `net` if it is due. Returns 1 if it sent. */
int info_tick(uint32_t ms);

/* info_set.c: carries out the request `d` of `len` bytes, 32 at least, of the type `type`; does nothing if it only asks or is wrong. */
void info_order(unsigned type, const uint8_t *d, unsigned len, uint32_t ms);
extern uint8_t info_cleared;             /* what the last request to clear did, for its record: 0 only asked, 1 all, 2 all but the address */

#endif
