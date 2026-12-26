/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* The LEDs of the ports A and B for this firmware. ../base/sd16/fw/led.c shows the state of a SoundGrid session, so only the code of
 * R_LED (hal.h) is common. */
#ifndef LED_H
#define LED_H
#include <stdint.h>

/* What there is to show. */
typedef struct {
    int      mode;                       /* enum mode (mode.h of the sd16 target) */
    unsigned links;                      /* bit 0 port A, bit 1 port B */
    int      identify, locked;           /* clock.h: `locked` */
    unsigned a, b;                       /* side_state() of the ports (side.h) */
} led_in_t;

/* Value of R_LED at time `ms`. Call every 50 ms. */
unsigned led_reg(const led_in_t *in, uint32_t ms);

#endif
