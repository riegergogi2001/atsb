/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* A program of test_model.py: code and data in the memory of sim/tb_cpu_model.v, which lies where the machine "virt" of QEMU has its own. */
MEMORY { ram (rwx) : ORIGIN = 0x80000000, LENGTH = 1M }
SECTIONS {
    .text : { *(.text*) } > ram
    .data : { *(.data*) } > ram
    /DISCARD/ : { *(.riscv.attributes) *(.comment) }
}
