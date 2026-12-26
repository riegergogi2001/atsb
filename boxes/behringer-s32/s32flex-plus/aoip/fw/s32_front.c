/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * See s32_front.h. */
#include "s32_front.h"

enum { STEADY_MS = 20 };

int s32_front_mute_all(int pressed, uint32_t ms)
{
    static int held;
    static uint32_t same;                /* when the pin last agreed with `held` */
    if (!pressed == !held) same = ms;
    else if (ms - same >= STEADY_MS) { held = !held; same = ms; }
    return held;
}
