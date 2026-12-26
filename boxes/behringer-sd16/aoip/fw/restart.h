/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What begins again when an address, a cable or a network comes or goes. The table of docs/redundancy.md, section 4: as long as one of the two networks is there, no
 * flow ends and the clock keeps its lock. With one network alone everything begins again with it. */
#ifndef RESTART_H
#define RESTART_H
#include <stdint.h>

/* All flows end and are asked for again, and everybody hears where we are and at what rate. */
void restart_all(void);
/* Looks at the addresses, once a turn, behind side_step(). Sends nothing. */
void restart_step(uint32_t ms);

#endif
