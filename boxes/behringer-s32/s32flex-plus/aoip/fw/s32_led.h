/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0. */
/* What the LEDs of the ports A and B show, from the state of the box to a number of 4 bits, and from that to the four LEDs. The number: bits 1:0 port A, bits 3:2 port B,
 * 0 green, 1 or 2 red, 3 off. In place of led.h of the SD16, whose LEDs hang on another controller. */
#ifndef S32_LED_H
#define S32_LED_H
#include <stdint.h>

/* What there is to show. */
typedef struct {
    int      mode;                       /* enum mode (mode.h of the sd16 target) */
    unsigned links;                      /* bit 0 port A, bit 1 port B */
    int      identify;                   /* somebody wants to see which box this is */
    int      activity;                   /* port A has received something in the last 100 ms */
    unsigned b;                          /* side_state() of port B (side.h) */
} s32_led_in_t;

/* The number for time `ms`. Call every 50 ms. */
unsigned s32_led_reg(const s32_led_in_t *in, uint32_t ms);
/* The LEDs for it, a bit each: 0 A green, 1 A red, 2 B green, 3 B red. */
uint8_t s32_led_pins(unsigned reg);

#endif
