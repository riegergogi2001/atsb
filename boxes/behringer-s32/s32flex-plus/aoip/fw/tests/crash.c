/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
 * Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * A program that crashes, for test_fault.py: the start, the vectors, s32_fault.c and s32_board.c as they are, on an emulated Cortex-M3. The first start finds rubbish in the RAM, the
 * second and third the count. Crashes: an unknown instruction, a stack that points to nowhere, an access to nothing. Before each, 48 V goes on everywhere. */
#include "s32_board.h"
#include "s32_fault.h"

/* The parts of the box that this program does not have. */
void s32_usb_poll(void) { }
void s32_usb_putc(uint8_t c) { (void)c; }
int s32_usb_getc(void) { return -1; }

int main(void)
{
    unsigned n = s32_faults();
    uint8_t on[32];
    for (unsigned i = 0; i < 32; i++) on[i] = 0x80;
    s32_board_preamp_safe();             /* what the test compares with */
    s32_board_preamp_write(on);
    if (n == 0) __asm__ volatile ("udf #0");
    if (n == 1) __asm__ volatile ("msr msp, %0\n push {r0}" :: "r" (0x10000000u));
    if (n == 2) *(volatile uint32_t *)0x70000000u = 0;
    for (;;) { }
}
