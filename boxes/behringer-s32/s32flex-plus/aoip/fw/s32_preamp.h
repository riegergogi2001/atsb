/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * What goes into the shift chain of 16 preamps.
 * The preamp bit map and gain codes are S32 hardware facts from s32flex-plus
 * (GPL-3.0-only, s32-core/src/preamp.rs); no GPL code is used here. */
#ifndef S32_PREAMP_H
#define S32_PREAMP_H

#include <stdint.h>

#define S32_PREAMP_BYTES   18
#define S32_PREAMP_STEPS   20
#define S32_PREAMP_PHANTOM 0x80u

/* The bytes for one chain. settings[ch]: gain step 0..19, bit 7 = +48 V for input ch+1. */
void s32_preamp_image(uint8_t img[S32_PREAMP_BYTES], const uint8_t settings[16]);

#endif
