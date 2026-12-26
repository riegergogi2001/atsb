/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * See s32_mac.h. The words are mixed so that chips of one lot, whose numbers differ in a few bits, get addresses that look nothing alike. */
#include "s32_mac.h"

void s32_uid_mac(const uint32_t uid[3], uint8_t mac[6])
{
    uint32_t h = uid[0] ^ ((uid[1] << 11) | (uid[1] >> 21)) ^ ((uid[2] << 23) | (uid[2] >> 9));
    h ^= h >> 16;
    h *= 0x7FEB352Du;
    h ^= h >> 15;
    h *= 0x846CA68Bu;
    h ^= h >> 16;
    mac[0] = 0x02;
    mac[1] = 0x53;
    mac[2] = (uint8_t)(h >> 24);
    mac[3] = (uint8_t)(h >> 16);
    mac[4] = (uint8_t)(h >> 8);
    mac[5] = (uint8_t)h;
}
