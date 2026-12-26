/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* What rx_world.c and rx_sender.c share among themselves: the messages on their way. */
#ifndef RX_WORLD_PARTS_H
#define RX_WORLD_PARTS_H
#include "rx_world.h"

typedef struct letter {
    struct letter *next;
    uint32_t due;
    int      unit, to_us;                                /* the other unit, and whether it goes to us or to it */
    unsigned side;                                       /* the network: 0 A, 1 B */
    uint32_t ip; unsigned port, at, len;                 /* sender, its port, port at the target */
    int      group;
    uint8_t  data[PKT_MAX];
} letter_t;

/* Writes 16 bits, the high ones first. */
static inline void w16(uint8_t *p, unsigned v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; }
/* A message to or from unit `unit` on network `side` leaves now. */
void world_post(int unit, unsigned side, int to_us, uint32_t ip, unsigned port, unsigned at, int group, const uint8_t *data, unsigned len);
/* One has arrived at `u`. */
void sender_letter(unit_t *u, const letter_t *l);
/* True in so many of 100 cases. */
unsigned world_chance(unsigned percent);

#endif
