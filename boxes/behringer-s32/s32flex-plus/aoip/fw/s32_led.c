/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0. */
/* The LEDs of the ports. See s32_led.h.
 *
 * Port A: green with a link, red without one. Port B without a cable: a green flash for what port A receives, as in the SoundGrid firmware of this box. With a cable in B its own
 * network is more important: green when it is used, green with a short red while it looks for an address or has another clock, red when both cables lead into one network. */
#include "s32_led.h"
#include "mode.h"
#include "side.h"

enum { GREEN = 0, FAULT = 1, NO_LINK = 2, OFF = 3 };

unsigned s32_led_reg(const s32_led_in_t *in, uint32_t ms)
{
    unsigned a, b, slow = ms & 1023;
    if (in->mode == MODE_WAIT) a = b = OFF;
    else if (!mode_network(in->mode)) a = b = slow < 512 ? NO_LINK : OFF;   /* fault of the unit: both red, slowly */
    else if (in->identify) a = b = GREEN;                                   /* s32_main.c lights all four */
    else {
        a = in->links & 1 ? GREEN : NO_LINK;
        b = in->b == SIDE_OFF ? (in->activity ? GREEN : OFF) : in->b == SIDE_USED ? GREEN : in->b == SIDE_SAME_NET ? FAULT : slow < 256 ? FAULT : GREEN;
    }
    return b << 2 | a;
}

uint8_t s32_led_pins(unsigned reg)
{
    unsigned a = reg & 3u, b = reg >> 2 & 3u;
    return (uint8_t)((a == GREEN) | (a == FAULT || a == NO_LINK) << 1 | (b == GREEN) << 2 | (b == FAULT || b == NO_LINK) << 3);
}
