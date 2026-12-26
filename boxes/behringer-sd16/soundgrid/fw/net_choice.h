/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Which address the unit is to have: what the OUT switch says, or what somebody has chosen on the web page since. Nothing is stored: a turn of the
 * switch and power-off both end the choice.
 *
 * A chosen address is tried while the old one goes on, so that a request for one that another device has costs nothing. After the change-over
 * somebody has to open the page there within 60 s, else the address before comes back: a typing error locks nobody out. The search for a server
 * has no such return: the user cannot know its address in time, and the switch on 9-16 always leads back to a known one. */
#ifndef NET_CHOICE_H
#define NET_CHOICE_H
#include <stdint.h>

/* For the web page: nothing chosen; being tried; in use; another device has it; nobody came, back to the address before. */
enum { CHOICE_NONE, CHOICE_TRY, CHOICE_SET, CHOICE_TAKEN, CHOICE_BACK };
int choice_state(void);

/* What the switch says, as for net_fix(). Can be said again on every turn: only a change counts, and ends what was chosen. */
void choice_switch(uint32_t ip);
/* The position of the switch is the one with the fixed address, for setting up. */
int choice_setup(void);
/* An address as it lies in a frame, with `bits` leading ones in its netmask; or 0, a DHCP server. The caller has checked that a host can have it. The
 * change comes some seconds later, after the answer to the request. */
void choice_set(uint32_t ip, unsigned bits);
/* Netmask of the address in use if it is a fixed one, as it lies in a frame. */
uint32_t choice_mask(void);

/* Once a second. 1: a frame was sent. */
int choice_second(void);
/* As linklocal_conflict(), for the address that is being tried. */
int choice_conflict(uint32_t sender, uint32_t asked);
/* A request has come to our address. */
void choice_opened(void);

#endif
