/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * What happens when the program crashes: every exception without a handler of its own silences the outputs, switches 48 V off and starts the processor again. */
#ifndef S32_FAULT_H
#define S32_FAULT_H

/* The vector of all those exceptions (s32_vectors.c). Never returns. */
void s32_fault_vector(void);
/* Crashes since power came, 0 to 255, as far as the RAM has kept the count: the bootloader runs in between and may have written there. */
unsigned s32_faults(void);
/* The start has to wait some seconds before it goes on, everything safe meanwhile: a program that crashes at each start must not make the relays chatter. True after a crash, and after any
 * reset by software, by which a crash is still known if the count is lost. Call after s32_board_init(). */
int s32_fault_pause(void);

#endif
