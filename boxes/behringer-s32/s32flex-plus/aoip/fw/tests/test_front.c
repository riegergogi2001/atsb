/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * s32_front.c: a press that bounces, a knock, a release, and time that wraps. */
#include "s32_front.h"
#include <assert.h>
#include <stdio.h>

int main(void)
{
    uint32_t ms = 0xffffffe0u;           /* wraps on the way */
    assert(!s32_front_mute_all(0, ms));
    for (int i = 0; i < 19; i++) assert(!s32_front_mute_all(1, ++ms));             /* a knock */
    assert(!s32_front_mute_all(0, ++ms));
    for (int i = 0; i < 30; i++) assert(!s32_front_mute_all(i % 3 == 0, ++ms));    /* it bounces */
    assert(!s32_front_mute_all(0, ++ms));
    for (int i = 0; i < 19; i++) assert(!s32_front_mute_all(1, ++ms));
    for (int i = 0; i < 1000; i++) assert(s32_front_mute_all(1, ++ms));            /* held */
    for (int i = 0; i < 19; i++) assert(s32_front_mute_all(0, ++ms));
    for (int i = 0; i < 1000; i++) assert(!s32_front_mute_all(0, ++ms));
    printf("front: MUTE ALL held, released, bouncing\n");
    return 0;
}
