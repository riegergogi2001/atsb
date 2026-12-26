/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * Our Ethernet address, from the number of the GD32. */
#ifndef S32_MAC_H
#define S32_MAC_H
#include <stdint.h>

/* 02:53:xx:xx:xx:xx, locally administered. That of port B follows from it (MAC_B_XOR, hal.h). */
void s32_uid_mac(const uint32_t uid[3], uint8_t mac[6]);

#endif
