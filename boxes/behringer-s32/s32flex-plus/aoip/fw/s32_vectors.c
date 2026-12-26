/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * Vector table for the S32 GD32F303 (16 core + 68 IRQ entries, as in
 * s32flex-plus rt.rs). SysTick is the only interrupt that this program uses; USB is asked in the main loop. Everything else is a crash (s32_fault.h). */
#include "s32_fault.h"
#include <stdint.h>

extern uint8_t _estack;
extern void Reset_Handler(void);
extern void s32_systick_isr(void);

#define D s32_fault_vector

__attribute__((section(".vector_table"), used))
const void *const __VECTORS[84] = {
    &_estack, Reset_Handler, D, D, D, D, D, 0,
    0, 0, 0, D, D, 0, D, s32_systick_isr,
    /* IRQ 0..67 */
    D, D, D, D, D, D, D, D, D, D, D, D, D, D, D, D,
    D, D, D, D, D, D, D, D, D, D, D, D, D, D, D,
    D, D, D, D, D, D, D, D, D, D, D, D, D, D, D, D,
    D, D, D, D, D, D, D, D, D, D, D, D, D, D, D, D,
    D, D, D, D, D
};
