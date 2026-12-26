/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Program and constants in ROM (loaded with the bitstream), data and stack in RAM. In place of ../base/sd16/fw/link.ld: 38 KB of ROM.
 * The RAM starts at zero: no initialised data is allowed (nothing is copied at start-up).
 * Of its 8 KB the last one is the frame to send (hal.h, TX_FRAME; rtl/soc.v), so 7 KB are left for data and stack. */
MEMORY {
    rom (rx)  : ORIGIN = 0x00000000, LENGTH = DEFINED(UNORDERED) ? 42K : 38K         /* the first of the two links, whose calls are still long, is never run (Makefile) */
    ram (rw)  : ORIGIN = 0x00010000, LENGTH = 7K
}
SECTIONS {
    .init : { KEEP(*(.init)) } > rom     /* the processor starts at 0 */
    /* Constants in the first 2 KB are named with one instruction, counted from x0, instead of two: so the small ones come first, up to
     * -msmall-data-limit bytes each, and the texts. The larger ones are named once or twice. A section of its own: it is no code, and nobody
     * who reads the program back takes it for some. */
    .near : { *(.rodata.*.str*) *(.srodata .srodata.*) } > rom
    /* order.ld names the functions, those that call each other near each other (order_functions.py). _code_end: behind it lie constants again. The checks of
     * the Makefile read the code up to it. */
    .text : { INCLUDE order.ld *(.text .text.*) _code_end = .; *(.rodata .rodata.*) } > rom
    .data : { *(.data .data.* .sdata .sdata.*) } > ram
    /* Variables within 2 KB of gp are reached with one instruction instead of two. The large ones (-msmall-data-limit of the Makefile says
     * which) come first and the small ones last, with gp 2 KB below their end: every small one is within reach. */
    .bss  : { . = ALIGN(4); _bss_start = .; *(.bss .bss.* COMMON) *(.sbss .sbss.*) . = ALIGN(4); _bss_end = .; } > ram
    _end = .;
    __global_pointer$ = MAX(ORIGIN(ram) + 0x800, _bss_end - 0x800);
    _stack_top = ORIGIN(ram) + LENGTH(ram);
    ASSERT(SIZEOF(.data) == 0, "a variable starts with a value other than zero: the RAM starts empty")
    ASSERT(_stack_top - _end >= STACK_BYTES, "too little is left for the stack: STACK_BYTES of the Makefile")
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.riscv.attributes) }
}
