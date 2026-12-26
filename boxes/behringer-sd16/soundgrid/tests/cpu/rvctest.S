/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Test of the compressed instructions on the simulated processor, one by one, with the ends of every range of offsets and
 * constants, and of the 32-bit instructions between them. The whole list runs twice, the second time half a word further, so
 * that what was in one word is then across two. On the console: OK, then C.EBREAK stops the processor; or the letter
 * of the pass (a, b) and the number of the check that failed. */
    .option norelax                         /* the linker must not move anything by half a word */

    /* register `r` holds `value`: 32-bit instructions, whatever the assembler could shorten */
    .macro check r, value
    .set n, n + 1
    .option push
    .option norvc
    li   s10, n
    li   s11, \value
    beq  \r, s11, 1f
    j    failed
1:  .option pop
    .endm

    /* register `r` holds the address `label`, an absolute one here: a wrong pc must not spoil both sides */
    .macro check_at r, label
    .set n, n + 1
    .option push
    .option norvc
    li   s10, n
    lui  s11, %hi(\label)
    addi s11, s11, %lo(\label)
    beq  \r, s11, 1f
    j    failed
1:  .option pop
    .endm

    .macro list pass
    .set n, 0
    li   s9, 'a' + \pass

    /* constants */
    c.li a0, -32
    check a0, -32
    c.li t5, 31
    check t5, 31
    c.lui a1, 1
    check a1, 0x1000
    c.lui t4, 0x1f
    check t4, 0x1f000
    c.lui a1, 0xfffe0
    check a1, 0xfffe0000
    c.nop
    c.addi a1, 31
    check a1, 0xfffe001f
    c.addi a1, -32
    check a1, 0xfffdffff

    /* stack pointer */
    lui  sp, 0x11
    c.addi16sp sp, -512
    check sp, 0x10e00
    c.addi16sp sp, 496
    check sp, 0x10ff0
    c.addi16sp sp, 16
    c.addi16sp sp, -512
    c.addi4spn a5, sp, 4
    check a5, 0x10e04
    c.addi4spn s0, sp, 1020
    check s0, 0x111fc
    c.addi4spn s1, sp, 344
    check s1, 0x10f58
    c.addi4spn s1, sp, 680
    check s1, 0x110a8

    /* arithmetic and logic */
    li   a2, 0x80000001
    c.mv s0, a2
    check s0, 0x80000001
    c.mv t6, s0
    check t6, 0x80000001
    c.add t6, a2
    check t6, 2
    c.slli t6, 30
    check t6, 0x80000000
    c.slli s0, 1
    check s0, 2
    c.mv s0, a2
    c.srli s0, 1
    check s0, 0x40000000
    c.mv s0, a2
    c.srli s0, 31
    check s0, 1
    c.mv a5, a2
    c.srai a5, 1
    check a5, 0xc0000000
    c.srai a5, 31
    check a5, -1
    c.andi a5, 31
    check a5, 31
    c.mv a5, a2
    c.andi a5, -32
    check a5, 0x80000000
    li   a3, 0x0ff0f5a1
    li   a4, 0x12345678
    c.mv a5, a3
    c.sub a5, a4
    check a5, 0xfdbc9f29
    c.mv a5, a3
    c.xor a5, a4
    check a5, 0x1dc4a3d9
    c.mv a5, a3
    c.or a5, a4
    check a5, 0x1ff4f7f9
    c.mv a5, a3
    c.and a5, a4
    check a5, 0x02305420

    /* loads and stores: each offset bit alone, then the largest offset; read back through the other form */
    lui  s0, 0x10
    .irp o, 0, 4, 8, 16, 32, 64, 124
    addi a4, a4, 1
    c.sw a4, \o(s0)
    addi a5, s0, \o
    lw   s1, 0(a5)
    beq  s1, a4, 1f
    c.li s1, 0
1:  check s1, 0x12345678 + .Lk\pass
    .set .Lk\pass, .Lk\pass + 1
    c.sw a3, \o(s0)
    c.lw a2, \o(s0)
    check a2, 0x0ff0f5a1
    .endr
    .irp o, 0, 4, 8, 16, 32, 64, 128, 252
    addi t4, a4, \o
    c.swsp t4, \o(sp)
    addi a5, sp, \o
    lw   s1, 0(a5)
    check s1, 0x1234567f + \o
    c.swsp a3, \o(sp)
    c.lwsp t3, \o(sp)
    check t3, 0x0ff0f5a1
    .endr

    /* bytes and half-words between compressed instructions */
    c.sw a3, 0(s0)
    lb   a0, 1(s0)
    c.nop
    lhu  a1, 2(s0)
    check a0, -11
    check a1, 0x0ff0
    sb   a4, 3(s0)
    c.lw a0, 0(s0)
    check a0, 0x7ff0f5a1

    /* jumps with a link: 2 bytes further after a compressed one, 4 after the others */
    c.jal 2f
1:  c.j  3f
2:  check_at ra, 1b
    c.jr ra
3:  lla  t0, 5f
    c.jalr t0
4:  c.j  6f
5:  check_at ra, 4b
    c.jr ra
6:  jal  t1, 8f
7:  c.j  9f
8:  check_at t1, 7b
    c.jr t1
9:  lla  t0, 11f
    jalr t1, 0(t0)
10: c.j  12f
11: check_at t1, 10b
    c.jr t1
12: auipc a0, 0
    check_at a0, 12b
    /* bit 0 of the address is dropped, whether the register or the offset brings it */
    lla  t0, 13f + 1
    c.jr t0
    c.ebreak
13: auipc a0, 0
    check_at a0, 13b
    lla  t0, 14f
    jalr t1, 1(t0)
    c.ebreak
14: auipc a0, 0
    check_at a0, 14b

    /* branches, taken and not */
    c.li a0, 0
    c.li a1, 1
    c.li a2, 0
    c.beqz a0, 1f
    c.addi a2, 1
1:  c.beqz a1, 1f
    c.addi a2, 2
1:  c.bnez a1, 1f
    c.addi a2, 4
1:  c.bnez a0, 1f
    c.addi a2, 8
1:  beq  a0, a1, 1f
    c.addi a2, 16
1:  bne  a0, a1, 1f
    c.addi a2, -32
1:  check a2, 26
    /* backwards */
    c.li a0, 5
    c.li a2, 0
1:  c.addi a2, 3
    c.addi a0, -1
    c.bnez a0, 1b
    check a2, 15

    /* jumps to both halves of a word, on a compressed and on a 32-bit instruction, which adds what tells them apart */
    .irp h, 0, 1
    c.li a2, 0
    c.j  1f
    .balign 4
    .rept \h
    c.nop
    .endr
1:  addi a2, a2, 0x100
    c.j  1f
    .balign 4
    .rept \h
    c.nop
    .endr
1:  c.addi a2, 1
    addi a2, a2, 0x200
    c.addi a2, 2
    c.addi a2, 4
    addi a2, a2, 0x400
    check a2, 0x707
    .endr
    .rept \pass                             /* the alignments above have undone the shift of the second pass */
    c.nop
    .endr

    /* the longest ways: every bit of the offsets of C.J, C.BEQZ and C.BNEZ */
    c.li a0, 0
    c.li a1, 1
    .irp d, 4, 8, 16, 32, 64, 128, 252
    c.beqz a0, 1f
    .rept (\d - 2) / 2
    c.ebreak
    .endr
1:  c.bnez a1, 1f
    .rept (\d - 2) / 2
    c.ebreak
    .endr
1:
    .endr
    c.j  2f
1:  c.j  3f
    .rept 124
    c.ebreak
    .endr
2:  c.beqz a0, 1b
3:
    .irp d, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2044
    c.j  1f
    .rept (\d - 2) / 2
    c.ebreak
    .endr
1:
    .endr
    c.j  2f
1:  c.j  3f
    .rept 1020
    c.ebreak
    .endr
2:  c.j  1b
3:
    .endm

    .set .Lk0, 1
    .set .Lk1, 1

    .section .init
    .globl _start
_start:
    list 0
    j    second
failed:
    lui  t0, 0x80000
    sw   s9, 0(t0)
    li   t1, '0'
1:  addi t2, s10, -10                       /* tens, then units */
    bltz t2, 2f
    mv   s10, t2
    addi t1, t1, 1
    j    1b
2:  sw   t1, 0(t0)
    addi s10, s10, '0'
    sw   s10, 0(t0)
    li   t1, '\n'
    sw   t1, 0(t0)
3:  j    3b
    .balign 4
second:
    c.nop
    list 1
    lui  t0, 0x80000
    li   t1, 'O'
    sw   t1, 0(t0)
    li   t1, 'K'
    sw   t1, 0(t0)
    li   t1, ' '
    sw   t1, 0(t0)
    c.ebreak
