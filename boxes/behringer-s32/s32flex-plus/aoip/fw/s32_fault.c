/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * See s32_fault.h. */
#include "s32_fault.h"
#include "s32_board.h"
#include <stdint.h>

#define SCB_AIRCR    (*(volatile uint32_t *)0xE000ED0Cu)
#define RESET_KEY    0x05FA0004u                          /* SYSRESETREQ */
#define KEPT         0x46415500u                          /* above the count in `kept`; the complement in the second word */

/* Not cleared at the start (s32.ld): what lies here after power-on is no count, and the second word says so. */
static volatile uint32_t kept[2] __attribute__((section(".noinit")));

unsigned s32_faults(void) { return (kept[0] & ~255u) == KEPT && kept[1] == ~kept[0] ? kept[0] & 255 : 0; }

int s32_fault_pause(void) { return s32_faults() || (s32_board_reset_cause() & 0x10); }

/* Nothing here waits for anything, and it takes some 2 ms. 48 V goes off here and not only at the start: with USB plugged in the box may stay in its bootloader. */
__attribute__((used, noreturn)) static void fault(void)
{
    unsigned n = s32_faults();
    s32_board_outputs_cut();
    s32_board_preamp_safe();
    s32_board_start_again_note();         /* or the loader would start SoundGrid */
    kept[0] = KEPT | (n < 255 ? n + 1 : n);
    kept[1] = ~kept[0];
    __asm__ volatile ("dsb");
    SCB_AIRCR = RESET_KEY;
    __asm__ volatile ("dsb");
    for (;;) { }
}

/* The stack may be what has gone wrong: it begins anew. */
__attribute__((naked)) void s32_fault_vector(void)
{
    __asm__ volatile ("cpsid i\n ldr r0, =_estack\n msr msp, r0\n b %c0\n .ltorg" :: "i" (fault));
}
