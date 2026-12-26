/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * The questions that the console (USB and USART1) answers: `s`, the state of the network, `d`, the registers, and `g`, the levels at the
 * pins of the processor with what has changed since the last `g`: a button is seen by its pin without opening the box. All of them only read. */
#ifndef S32_CONSOLE_H
#define S32_CONSOLE_H

/* Answers a character, if one has come. `mode`: enum mode (mode.h). Call on every turn of the main loop. */
void s32_console_poll(int mode);

#endif
