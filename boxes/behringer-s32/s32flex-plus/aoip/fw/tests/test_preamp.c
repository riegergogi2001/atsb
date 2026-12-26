/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * s32_preamp.c: the bytes for a chain of 16 preamps. */
#include "s32_preamp.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    uint8_t set[16] = { 0 }, img0[18], img1[18], img2[18];
    s32_preamp_image(img0, set);
    assert(img0[0] | img0[1] | img0[2]);              /* minimum gain is a real code */
    set[0] = 19; s32_preamp_image(img1, set);
    assert(memcmp(img0, img1, 18) != 0);
    set[0] = 0x80; s32_preamp_image(img2, set);
    assert(memcmp(img0, img2, 18) != 0);
    set[0] = 0xFF; s32_preamp_image(img1, set);
    set[0] = 0x80; s32_preamp_image(img2, set);
    assert(memcmp(img1, img2, 18) == 0);              /* out-of-range gain uses step 0 */
    puts("preamp: gain steps and 48 V in the chain right");
    return 0;
}
