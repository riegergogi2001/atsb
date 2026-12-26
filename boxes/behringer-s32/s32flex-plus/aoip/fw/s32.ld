/* Copyright (c) 2026 S32 AoIP port contributors
 * License: PolyForm Noncommercial 1.0.0.
 *
 * S32 GD32F303 AoIP application image linker script.
 * The Makefile says where the image lies, SLOT_BASE and SLOT_BYTES: alone in
 * the box at 0x08002000, where the stock bootloader starts it, or behind the
 * SoundGrid program at 0x0801D000, where the loader of ../../mcu/s32-loader
 * does. The image is packed with mcu_image.py before flashing. RAM is 48 KB.
 * Nothing here flashes the box. */
MEMORY
{
    FLASH (rx) : ORIGIN = SLOT_BASE, LENGTH = SLOT_BYTES
    RAM  (rwx) : ORIGIN = 0x20000000, LENGTH = 48K
}

ENTRY(Reset_Handler)

_estack = ORIGIN(RAM) + LENGTH(RAM);
_min_stack = 0x1000;

SECTIONS
{
    .vector_table ORIGIN(FLASH) :
    {
        KEEP(*(.vector_table))
    } > FLASH

    .text :
    {
        *(.text .text.*)
        . = ALIGN(4);
    } > FLASH

    .rodata :
    {
        *(.rodata .rodata.*)
        *(.data.rel.ro .data.rel.ro.*)
        . = ALIGN(4);
    } > FLASH

    .data : ALIGN(4)
    {
        _sdata = .;
        *(.data .data.*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT > FLASH
    _sidata = LOADADDR(.data);

    .bss (NOLOAD) : ALIGN(4)
    {
        _sbss = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* Kept over a reset (s32_fault.c), if the bootloader leaves it alone. */
    .noinit (NOLOAD) : ALIGN(4)
    {
        *(.noinit)
        _enoinit = .;
    } > RAM

    /DISCARD/ :
    {
        *(.ARM.exidx .ARM.exidx.*)
        *(.ARM.extab .ARM.extab.*)
    }
}

ASSERT(ADDR(.vector_table) == ORIGIN(FLASH), "vector table must sit at the app base")
ASSERT(SIZEOF(.vector_table) == 84 * 4, "vector table must hold 16 + 68 entries")
ASSERT(_enoinit + _min_stack <= _estack, "less than 4 KB RAM left for the stack")
/* The loader has its stack and two buffers of 4 KB at the top of the RAM: what is to outlive a reset lies below them. */
ASSERT(SLOT_BASE != 0x0801D000 || _enoinit <= 0x20009000, "the loader would write over .noinit")
