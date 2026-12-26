/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * s32_mac.c: an address for each chip, always the same one. */
#include "s32_mac.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    uint32_t uid[3] = { 0x12345678u, 0x9abcdef0u, 0x0fedcba9u };
    uint8_t m1[6], m2[6];
    s32_uid_mac(uid, m1);
    s32_uid_mac(uid, m2);
    assert(memcmp(m1, m2, 6) == 0);
    assert(m1[0] == 0x02u && m1[1] == 0x53u);
    uid[0] ^= 1;
    s32_uid_mac(uid, m2);
    assert(memcmp(m1, m2, 6) != 0);
    puts("mac: address made of the number of the chip right");
    return 0;
}
