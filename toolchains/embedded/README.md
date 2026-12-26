# Embedded compiler

RISC-V GCC with `rv32ic` / `ilp32`, for the processor program of the SD16. Version used: 16.2.0. The program nearly fills its
memory, so another version may not fit (13.2.0 of Ubuntu 24.04 does not); it gives a different, still correct, binary.

The usual prefixes are found by themselves, another one goes into `CROSS`: see [build and test](../../boxes/behringer-sd16/soundgrid/docs/build-and-test.md).
