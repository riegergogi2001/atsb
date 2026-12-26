/* Copyright (c) 2026 Norman Alié and the OpenStagebox contributors
 * SD16 port: Rieger Gergő */
/* Small tools without a C library: bytes, memory, console. */
#ifndef UTIL_H
#define UTIL_H
#include <stdint.h>
#include <stddef.h>

/* For a function that several places call, or a large one that a larger one calls: the compiler would put it into them, which costs
 * program memory here (measured), and says nothing about the speed of a call. */
#define APART __attribute__((noinline))

/* Little-endian numbers at any address. */
static inline uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static inline uint32_t get32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static inline void put16(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void put32(uint8_t *p, uint32_t v) { put16(p, v); put16(p + 2, v >> 16); }

/* The same at an even address, half(), and at a multiple of 4, word(), without going byte by byte. The processor does not notice a wrong place and
 * gives something else: only where the place is sure. On the host every test stops at a wrong one. */
typedef uint16_t __attribute__((may_alias)) half_t;
typedef uint32_t __attribute__((may_alias)) word_t;
#ifdef __riscv
#define PLACED(p, n) ((void)0)
#else
#define PLACED(p, n) do { if ((uintptr_t)(p) % (n)) __builtin_trap(); } while (0)
#endif
static inline uint32_t half(const uint8_t *p) { PLACED(p, 2); return *(const half_t *)(const void *)p; }
static inline uint32_t halves(const uint8_t *p) { return half(p) | half(p + 2) << 16; }
static inline void put_half(uint8_t *p, uint32_t v) { PLACED(p, 2); *(half_t *)(void *)p = (uint16_t)v; }
static inline void put_halves(uint8_t *p, uint32_t v) { put_half(p, v); put_half(p + 2, v >> 16); }
static inline uint32_t word(const uint8_t *p) { PLACED(p, 4); return *(const word_t *)(const void *)p; }
static inline void put_word(uint8_t *p, uint32_t v) { PLACED(p, 4); *(word_t *)(void *)p = v; }

/* As in the C library. */
void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
/* An Ethernet address: copied; 1 if both are the same. */
void mac_copy(uint8_t *d, const uint8_t *s);
int mac_same(const uint8_t *a, const uint8_t *b);
size_t strlen(const char *s);

/* Console: provided by the platform (hardware or test). */
extern const uint8_t BCAST[6];                           /* the Ethernet address of everybody */
void con_putc(char c);
/* A string; the last `digits` hexadecimal digits of `v`; both, as most lines have them; an Ethernet address. */
void con_puts(const char *s);
void con_hex(uint32_t v, int digits);
void con_val(const char *s, uint32_t v, int digits);
void con_mac(const uint8_t *m);

#endif
