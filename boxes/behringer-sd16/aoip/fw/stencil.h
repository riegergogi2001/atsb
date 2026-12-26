/* Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors */
/* Packets that are nearly always the same, written as tables: a row of steps that gives fixed bytes, zeros and what is put in between.
 * Every answer, request and record goes through here as far as it is no list, which is far smaller than code for each: a step has one byte, a call of
 * msg_put() eight or more.
 *
 * Steps, one after the other, 0 ends the row:
 *   1 to 127                that many bytes follow and are copied
 *   STENCIL_ZEROS(n)        n zeros, up to 63
 *   STENCIL_VALUES          the next argument is the address of the values, for the steps that follow:
 *   STENCIL_VALUE(at, n)    n bytes from offset `at` of the values, up to 32
 *   STENCIL_NUMBER(n)       the next argument, its lowest n bytes, 1 to 4, the highest of them first
 *   STENCIL_BYTES(n)        n bytes, 1 to 25, from the address that is the next argument */
#ifndef STENCIL_H
#define STENCIL_H
#include "msg.h"

#define STENCIL_ZEROS(n)     (0x80 | (n))
#define STENCIL_VALUE(at, n) (0xc0 + (n)), (at)
#define STENCIL_VALUES       0xff
#define STENCIL_NUMBER(n)    (0xe0 + (n))
#define STENCIL_BYTES(n)     (0xe4 + (n))
/* A number as the bytes of a fixed step. */
#define STENCIL_16(v)        (v) >> 8 & 255, (v) & 255
#define STENCIL_32(v)        (v) >> 24 & 255, (v) >> 16 & 255, STENCIL_16(v)

/* Appends what `steps` says to `msg` (msg.h). The arguments: a number (uint32_t or less) or an address for each step that wants one, in their order. */
void stencil_put(const uint8_t *steps, ...);
/* The place behind the end of a row of steps, where the next one of a table begins. */
const uint8_t *stencil_end(const uint8_t *steps);

#endif
