/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Address of our own choice, 169.254.x.y, as long as no DHCP server answers (RFC 3927): on a show network without a
 * server the page is reachable all the same. The search for a server goes on, and its address replaces this one.
 * A fixed address (net_fix()) goes the same way: it is the first one tried, and there is no search. */
#ifndef NET_LINKLOCAL_H
#define NET_LINKLOCAL_H
#include <stdint.h>

/* Once a second. */
void linklocal_second(int link);
/* The fixed address has just been tried (net_choice.c): it is taken with the next second. Call it right after net_fix(). */
void linklocal_tried(void);
/* What an ARP frame of somebody else says: its sender address, and the address it asks for (0: it does not ask). Returns
 * 1 if it concerned our choice, which is then defended or given up. */
int linklocal_conflict(uint32_t sender, uint32_t asked);

#endif
