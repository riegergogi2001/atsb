/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * The red button MUTE ALL: while it is held, all outputs are silent, as with the original firmware. s32_main.c closes them and has them wait again after the release, as after a pause of
 * the stream. No access to the hardware: s32_board_mute_all() reads the pin.
 *
 * The lamp beside each input is not served: it may hang on the 48 V itself (docs/hardware-test.md). */
#ifndef S32_FRONT_H
#define S32_FRONT_H
#include <stdint.h>

/* 1 while the button is held. `pressed`: the pin now. A change counts once it has lasted 20 ms, so that a contact that bounces is one press. Call on every turn of the main loop. */
int s32_front_mute_all(int pressed, uint32_t ms);

#endif
